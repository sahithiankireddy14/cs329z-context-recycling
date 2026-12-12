from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from context_recycling.current_harnesses import Edit, View, load_mini
from context_recycling.replay import probe_prompt, score_recall
from run_replay_experiments import ENDPOINT, api_key

RUN = ROOT / "data/raw/current/20260217_mini-v2.0.0_claude-4-6-opus/trajs"
OUT = ROOT / "results/current_harnesses"
ARCHIVE = ROOT / "artifacts/final/current_harnesses"
MODEL = "anthropic/claude-opus-4.6"
BASH_TOOL = [{"type": "function", "function": {
    "name": "bash", "description": "Execute a bash command",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}}]
SPAN = 20


def span_of(lines: dict[int, str], length: int = SPAN) -> tuple[int, int]:
    nums = sorted(lines)
    if len(nums) <= length:
        return nums[0], nums[-1]
    start = nums[(len(nums) - length) // 2]
    return start, start + length - 1


def states(traj):
    seen: dict[str, dict[int, tuple[str, int]]] = {}
    ranges: dict[str, list[tuple[int, int]]] = {}
    for rec in traj.records:
        if isinstance(rec, Edit):
            if rec.path == "*":
                seen.clear(); ranges.clear()
            else:
                seen.pop(rec.path, None); ranges.pop(rec.path, None)
            continue
        yield rec, {p: dict(v) for p, v in seen.items()}, {p: list(v) for p, v in ranges.items()}
        prior = seen.setdefault(rec.path, {})
        for n, text in rec.lines.items():
            prior[n] = (text, rec.step)
        ranges.setdefault(rec.path, []).append((min(rec.lines), max(rec.lines)))


def build_cases(seed: int, n_cases: int) -> list[dict]:
    rng = random.Random(seed)
    pool = []
    for path in sorted(RUN.glob("*/*.traj.json")):
        traj = load_mini(path)
        views = [r for r in traj.records if isinstance(r, View)]
        for rec, seen, ranges in states(traj):
            prior = seen.get(rec.path, {})
            if len(rec.lines) < 10 or not all(n in prior and prior[n][0] == t for n, t in rec.lines.items()):
                continue
            if (min(rec.lines), max(rec.lines)) in ranges.get(rec.path, []):
                continue
            distance = rec.step - max(prior[n][1] for n in rec.lines)
            if distance < 1:
                continue
            span = span_of(rec.lines)
            truth = {n: rec.lines[n] for n in range(span[0], span[1] + 1) if n in rec.lines}
            later = [v for v in views if v.step >= rec.step]
            options = []
            for p, lines in seen.items():
                by_step: dict[int, dict[int, str]] = {}
                for n, (t, s) in lines.items():
                    by_step.setdefault(s, {})[n] = t
                for s, block in by_step.items():
                    if len(block) < 10 or s >= rec.step:
                        continue
                    cspan = span_of(block)
                    if p == rec.path and not (cspan[1] < span[0] or cspan[0] > span[1]):
                        continue
                    if any(v.path == p and any(cspan[0] <= n <= cspan[1] for n in v.lines) for v in later):
                        continue
                    options.append((abs((rec.step - s) - distance), p, s, cspan, block))
            if not options:
                continue
            options.sort(key=lambda o: o[0])
            _, cpath, cstep, cspan, block = options[0]
            pool.append({
                "instance_id": traj.instance_id, "file": str(path.relative_to(ROOT)), "step": rec.step,
                "case": {"path": rec.path, "span": span, "truth": truth, "distance": distance, "command": rec.command},
                "control": {"path": cpath, "span": cspan, "distance": rec.step - cstep,
                            "truth": {n: block[n] for n in range(cspan[0], cspan[1] + 1) if n in block}},
            })
    rng.shuffle(pool)
    near, far, used = [], [], set()
    for c in pool:
        if c["instance_id"] in used:
            continue
        bucket = near if c["case"]["distance"] <= 5 else far
        if len(bucket) < n_cases // 2:
            bucket.append(c); used.add(c["instance_id"])
    return near + far


def history_before(file: str, step: int) -> list[dict]:
    payload = json.loads((ROOT / file).read_text())
    out, count = [], 0
    for m in payload["messages"]:
        if m.get("role") == "assistant":
            count += 1
            if count == step:
                break
            out.append({"role": "assistant", "content": m.get("content") or "",
                        "tool_calls": [{"id": tc["id"], "type": "function",
                                        "function": {"name": tc["function"]["name"], "arguments": tc["function"]["arguments"]}}
                                       for tc in (m.get("tool_calls") or [])]})
            if not out[-1]["tool_calls"]:
                del out[-1]["tool_calls"]
        elif m.get("role") == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"] if isinstance(m["content"], str) else json.dumps(m["content"])})
        elif m.get("role") in ("system", "user"):
            out.append({"role": m["role"], "content": m["content"]})
    return out


def call(messages, key, retries=5):
    body = json.dumps({"model": MODEL, "messages": messages, "tools": BASH_TOOL, "tool_choice": "none",
                       "temperature": 0, "max_tokens": 1500, "usage": {"include": True},
                       "provider": {"require_parameters": False}}).encode()
    for attempt in range(retries):
        req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                payload = json.load(r)
            if "choices" not in payload:
                raise RuntimeError(str(payload)[:300])
            u = payload.get("usage", {})
            return {"text": payload["choices"][0]["message"].get("content") or "", "model_returned": payload.get("model"),
                    "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"), "cost_usd": u.get("cost")}
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, RuntimeError) as e:
            detail = e.read().decode(errors="replace")[:300] if isinstance(e, urllib.error.HTTPError) else str(e)
            if attempt == retries - 1:
                raise RuntimeError(detail) from e
            time.sleep(2 ** attempt + 1)


def anchor_setup(truth: dict[int, str]) -> tuple[str, list[str]] | None:
    nums = sorted(truth)
    norm = lambda s: " ".join(s.split())
    texts = [norm(truth[n]) for n in nums]
    for i, n in enumerate(nums[: len(nums) - 8]):
        if len(texts[i]) >= 12 and texts.count(texts[i]) == 1:
            return truth[n], [truth[m] for m in nums[i + 1:]]
    return None


def anchor_prompt(path: str, anchor: str, k: int) -> str:
    return (
        "[Harness recall probe: do NOT issue a command this turn.]\n"
        f"Earlier in this session you viewed {path}. One of the lines you saw was:\n"
        f"```\n{anchor}\n```\n"
        f"Without running any command, write out the {k} lines that came immediately after that line, "
        "exactly as they appeared, inside a single ``` block, one source line per line (no line numbers). "
        "Write UNKNOWN for any line you cannot recall. Then answer in JSON on the final line, e.g. "
        '{"confidence": 0-100, "would_view_again": true/false, "reason": "<one of not_available, confirm_current, '
        'need_unseen_lines, navigation_habit, no_reread_needed>"}'
    )


def score_anchor(text: str, expected: list[str]) -> dict:
    import difflib
    norm = lambda s: " ".join(s.split())
    blocks = re.findall(r"```[^\n]*\n(.*?)```", text or "", re.S)
    got = [norm(l) for l in (blocks[0] if blocks else "").split("\n")]
    got = [g for g in got if g]
    want = [norm(l) for l in expected if norm(l)]
    matcher = difflib.SequenceMatcher(a=want, b=got, autojunk=False)
    matched = sum(b.size for b in matcher.get_matching_blocks())
    positional = sum(1 for a, b in zip(want, got) if a == b)
    meta = {}
    for line in reversed((text or "").strip().splitlines()):
        line = line.strip().strip("`")
        if line.startswith("{") and line.endswith("}"):
            try:
                meta = json.loads(line)
            except json.JSONDecodeError:
                pass
            break
    return {"lines": len(want), "exact_nonblank_rate": matched / len(want) if want else None,
            "positional_rate": positional / len(want) if want else None,
            "unknown": sum("UNKNOWN" in g for g in got),
            "confidence": meta.get("confidence"), "would_view_again": meta.get("would_view_again"), "reason": meta.get("reason")}


def analyze(rows: list[dict]) -> dict:
    by = {}
    for r in rows:
        by.setdefault(r["case_index"], {})[r["arm"]] = r
    pairs = [v for v in by.values() if "case" in v and "control" in v]

    def agg(rs):
        rates = [r["score"]["exact_nonblank_rate"] for r in rs if r["score"]["exact_nonblank_rate"] is not None]
        conf = [r["score"]["confidence"] for r in rs if isinstance(r["score"]["confidence"], (int, float))]
        again = [r["score"]["would_view_again"] for r in rs if isinstance(r["score"]["would_view_again"], bool)]
        reasons = {}
        for r in rs:
            reasons[str(r["score"]["reason"])] = reasons.get(str(r["score"]["reason"]), 0) + 1
        return {"n": len(rs), "mean_exact_recall": statistics.mean(rates) if rates else None,
                "share_perfect": sum(x == 1 for x in rates) / len(rates) if rates else None,
                "share_below_half": sum(x < 0.5 for x in rates) / len(rates) if rates else None,
                "mean_confidence": statistics.mean(conf) if conf else None,
                "would_view_again": sum(again) / len(again) if again else None, "reasons": reasons}

    out = {"pairs": len(pairs)}
    for label, sel in (("all", lambda p: True), ("near_d_le_5", lambda p: p["case"]["distance"] <= 5),
                       ("far_d_gt_5", lambda p: p["case"]["distance"] > 5)):
        ps = [p for p in pairs if sel(p)]
        out[label] = {"case": agg([p["case"] for p in ps]), "control": agg([p["control"] for p in ps])}
        diffs = [(p["case"]["score"]["exact_nonblank_rate"] or 0) - (p["control"]["score"]["exact_nonblank_rate"] or 0) for p in ps]
        lower = sum(d < 0 for d in diffs); higher = sum(d > 0 for d in diffs)
        import math
        n = lower + higher; k = min(lower, higher)
        out[label]["case_recall_lower_higher"] = [lower, higher]
        out[label]["sign_test_p"] = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0
    out["cost_usd"] = sum(r.get("cost_usd") or 0 for r in rows)
    out["mean_prompt_tokens"] = statistics.mean(r["prompt_tokens"] for r in rows if r.get("prompt_tokens"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=40)
    ap.add_argument("--budget", type=float, default=15.0)
    ap.add_argument("--seed", type=int, default=329)
    ap.add_argument("--estimate-only", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--probe", choices=["lines", "anchor"], default="lines")
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    name = "probe_runs.jsonl" if args.probe == "lines" else "probe_anchor_runs.jsonl"
    if args.offline:
        rows = [json.loads(line) for line in (ARCHIVE / name).read_text().splitlines()]
        summary = analyze(rows)
        (OUT / ("probe_summary.json" if args.probe == "lines" else "probe_anchor_summary.json")).write_text(json.dumps(summary, indent=1))
        print(json.dumps(summary, indent=1))
        return
    cases_path = OUT / "probe_cases.json"
    if cases_path.exists():
        cases = json.loads(cases_path.read_text())
        for c in cases:
            for arm in ("case", "control"):
                c[arm]["truth"] = {int(k): v for k, v in c[arm]["truth"].items()}
                c[arm]["span"] = tuple(c[arm]["span"])
    else:
        cases = build_cases(args.seed, args.cases)
        cases_path.write_text(json.dumps(cases, indent=1))
    chars = [sum(len(json.dumps(m)) for m in history_before(c["file"], c["step"])) for c in cases]
    est_tokens = sum(chars) / 3.5 * 2
    print(f"{len(cases)} cases (near {sum(c['case']['distance'] <= 5 for c in cases)}, far {sum(c['case']['distance'] > 5 for c in cases)}); "
          f"median context ≈ {statistics.median(chars) / 3.5:,.0f} tokens; estimated cost ≈ ${est_tokens * 5e-6:.2f}")
    if args.estimate_only:
        return
    runs_path = OUT / ("probe_runs.jsonl" if args.probe == "lines" else "probe_anchor_runs.jsonl")
    done = set()
    rows = []
    if runs_path.exists():
        for line in runs_path.open():
            r = json.loads(line); rows.append(r); done.add((r["case_index"], r["arm"]))
    key, lock, spent = api_key(), threading.Lock(), [sum(r.get("cost_usd") or 0 for r in rows)]
    usable = [i for i in range(len(cases)) if args.probe == "lines" or
              (anchor_setup(cases[i]["case"]["truth"]) and anchor_setup(cases[i]["control"]["truth"]))]
    print(f"{len(usable)} usable pairs")
    jobs = [(i, arm) for i in usable for arm in ("case", "control") if (i, arm) not in done]

    def run(job):
        i, arm = job
        if spent[0] > args.budget:
            return None
        c = cases[i]; probe = c[arm]
        if args.probe == "lines":
            prompt = probe_prompt(probe["path"], probe["span"])
        else:
            setup = anchor_setup(probe["truth"])
            if setup is None:
                return None
            prompt = anchor_prompt(probe["path"], setup[0], len(setup[1]))
        messages = history_before(c["file"], c["step"]) + [{"role": "user", "content": prompt}]
        result = call(messages, key)
        score = (score_recall(result["text"], probe["truth"], probe["span"]) if args.probe == "lines"
                 else score_anchor(result["text"], setup[1]))
        row = {"case_index": i, "arm": arm, "instance_id": c["instance_id"], "step": c["step"], "path": probe["path"],
               "span": probe["span"], "distance": probe["distance"], "probe": args.probe, **result, "score": score}
        with lock:
            spent[0] += result.get("cost_usd") or 0
            with runs_path.open("a") as f:
                f.write(json.dumps(row) + "\n")
        return row

    with ThreadPoolExecutor(args.workers) as pool:
        for fut in as_completed([pool.submit(run, j) for j in jobs]):
            try:
                r = fut.result()
                if r:
                    rows.append(r)
                    print(f"  {len(rows)}/{2 * len(cases)} {r['arm']:7s} recall={r['score']['exact_nonblank_rate']} conf={r['score']['confidence']} spent=${spent[0]:.2f}", flush=True)
            except Exception as e:
                print("  error:", str(e)[:200], flush=True)
    summary = analyze(rows)
    (OUT / ("probe_summary.json" if args.probe == "lines" else "probe_anchor_summary.json")).write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
