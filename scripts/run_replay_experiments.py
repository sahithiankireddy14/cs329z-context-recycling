from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from context_recycling.replay import (
    append_to_last_user,
    build_condition,
    classify_next_action,
    last_n_observations,
    context_before,
    load_trajectory,
    parse_action,
    probe_prompt,
    probe_span,
    score_recall,
    visible_steps,
)

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
TRAJ_DIR = Path("data/raw/sweagent_gpt4_20240402/trajs")


def api_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key and Path(".env").exists():
        for line in Path(".env").read_text().splitlines():
            if line.startswith("OPENROUTER_API_KEY="):
                key = line.split("=", 1)[1]
    key = key.strip().strip("'\"").strip()
    if not key:
        raise SystemExit("Set OPENROUTER_API_KEY")
    return key


def chat(messages, model, *, temperature, max_tokens, key, retries=5):
    body = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "usage": {"include": True},
    }).encode()
    for attempt in range(retries):
        request = urllib.request.Request(ENDPOINT, data=body, method="POST", headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        })
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                payload = json.load(response)
            if "choices" not in payload:
                raise RuntimeError(str(payload)[:300])
            usage = payload.get("usage", {})
            return {
                "text": payload["choices"][0]["message"].get("content") or "",
                "model_returned": payload.get("model"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                "cost_usd": usage.get("cost"),
                "latency_ms": (time.perf_counter() - started) * 1000,
            }
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, RuntimeError) as error:
            detail = error.read().decode(errors="replace")[:300] if isinstance(error, urllib.error.HTTPError) else str(error)
            if attempt == retries - 1:
                raise RuntimeError(f"API failure after {retries} attempts: {detail}") from error
            time.sleep(2 ** attempt + 1)


def load_expansions(path: Path | None) -> dict[str, dict[int, str]]:
    if not path or not path.exists():
        return {}
    data = json.loads(path.read_text())
    return {cid: {int(k): v for k, v in lines.items()} for cid, lines in data.items()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("results/replay/replay_runs.jsonl"))
    parser.add_argument("--model", default="openai/gpt-4.1")
    parser.add_argument("--conditions", default="baseline")
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--budget", type=float, required=True, help="Stop when this run's cost (USD) exceeds it")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--expansions", type=Path, default=Path("results/replay/view_size_expansions.json"))
    args = parser.parse_args()

    cases = json.loads(args.cases.read_text())
    if args.limit:
        cases = cases[: args.limit]
    conditions = [c.strip() for c in args.conditions.split(",") if c.strip()]
    expansions = load_expansions(args.expansions)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    baselines: dict[tuple, dict] = {}
    if args.output.exists():
        for line in args.output.read_text().splitlines():
            row = json.loads(line)
            if not row.get("error"):
                done.add((row["candidate_id"], row["condition"], row["model"], row["sample"], row["temperature"]))
                if row["condition"] == "baseline":
                    baselines[(row["candidate_id"], row["model"], row["sample"], row["temperature"])] = row

    key = api_key()
    trajectories: dict[str, object] = {}
    lock = threading.Lock()
    spent = [0.0]
    stop = threading.Event()

    def trajectory(tid):
        with lock:
            if tid not in trajectories:
                trajectories[tid] = load_trajectory(TRAJ_DIR / f"{tid}.traj")
            return trajectories[tid]

    jobs = []
    for case in cases:
        for condition in conditions:
            for sample in range(args.samples):
                if (case["candidate_id"], condition, args.model, sample, args.temperature) not in done:
                    jobs.append((case, condition, sample))
    print(f"{len(jobs)} queries to run ({len(done)} cached)", flush=True)

    def run(job):
        case, condition, sample = job
        if stop.is_set():
            return None
        traj = trajectory(case["trajectory_id"])
        prev_step, step = case["prev_step"], case["cur_step"]
        row = {
            "candidate_id": case["candidate_id"], "set": case["set"], "condition": condition,
            "model": args.model, "sample": sample, "temperature": args.temperature,
        }
        if condition == "probe":
            span = probe_span(traj, prev_step, step)
            if not span:
                return None
            target = traj.step(prev_step).view[0]
            messages = append_to_last_user(last_n_observations(context_before(traj, step)), probe_prompt(target, span))
            max_tokens = 900
        else:
            messages = build_condition(traj, prev_step, step, condition, expanded_lines=expansions.get(case["candidate_id"]))
            if messages is None:
                return None
            max_tokens = 600
            base = baselines.get((case["candidate_id"], args.model, sample, args.temperature))
            if condition != "baseline" and base is not None:
                base_messages = build_condition(traj, prev_step, step, "baseline")
                if [m.to_api() for m in base_messages] == [m.to_api() for m in messages]:
                    return {**base, "condition": condition, "identical_to_baseline": True, "cost_usd": 0.0}
        row["prev_visible"] = prev_step in visible_steps(messages)
        row["prompt_chars"] = sum(len(m.content) for m in messages)
        try:
            result = chat([m.to_api() for m in messages], args.model, temperature=args.temperature,
                          max_tokens=max_tokens, key=key)
        except RuntimeError as error:
            row["error"] = str(error)
            return row
        row.update(result)
        if condition == "probe":
            truth = traj.step(prev_step).lines
            row["probe_span"] = list(span)
            row["recall"] = score_recall(result["text"], truth, span)
        else:
            action = parse_action(result["text"])
            outcome = classify_next_action(traj, prev_step, step, action)
            row.update({
                "action": action, "verb": outcome.verb, "is_file_view": outcome.is_file_view,
                "rereads_target": outcome.rereads_target, "exact_repeat": outcome.exact_repeat,
                "reread": outcome.rereads_target or outcome.exact_repeat,
                "predicted_window": outcome.predicted_window,
            })
        with lock:
            spent[0] += result.get("cost_usd") or 0.0
            if spent[0] > args.budget:
                stop.set()
        return row

    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool, args.output.open("a") as out:
        futures = [pool.submit(run, job) for job in jobs]
        for future in as_completed(futures):
            row = future.result()
            if row is None:
                continue
            with lock:
                out.write(json.dumps(row) + "\n")
                out.flush()
            completed += 1
            if completed % 25 == 0:
                print(f"{completed}/{len(jobs)} done, ${spent[0]:.2f} spent", flush=True)
    print(f"Finished {completed} queries; run cost ${spent[0]:.2f}" + (" (budget stop)" if stop.is_set() else ""))


if __name__ == "__main__":
    main()
