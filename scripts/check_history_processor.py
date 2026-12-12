from __future__ import annotations

import argparse
import glob
import json
import statistics
from pathlib import Path


def prompt_chars(history: list[dict], n: int | None) -> int:
    total = 0
    for index, message in enumerate(history):
        if message["role"] != "assistant" or message.get("is_demo"):
            continue
        prefix = history[:index]
        observations = [i for i, m in enumerate(prefix) if m["role"] == "user" and not m.get("is_demo")]
        keep = set(observations) if n is None else set(observations[:1]) | set(observations[-n:])
        for i, m in enumerate(prefix):
            if m["role"] == "user" and not m.get("is_demo") and i not in keep:
                total += len(f"Old output omitted ({len(m['content'].splitlines())} lines)")
            else:
                total += len(m["content"])
    return total


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trajs", default="data/raw/sweagent_gpt4_20240402/trajs")
    parser.add_argument("--min-calls", type=int, default=15)
    parser.add_argument("--output", type=Path, default=Path("results/replay/history_processor_check.json"))
    args = parser.parse_args()

    hypotheses = {"full_history": None, "last_3": 3, "last_5": 5, "last_8": 8}
    ratios = {name: [] for name in hypotheses}
    used = 0
    for path in sorted(glob.glob(f"{args.trajs}/*.traj")):
        payload = json.loads(Path(path).read_text())
        stats = payload["info"].get("model_stats") or {}
        history = payload["history"]
        calls = sum(m["role"] == "assistant" and not m.get("is_demo") for m in history)
        if not stats or calls != stats.get("api_calls") or calls < args.min_calls:
            continue
        used += 1
        for name, n in hypotheses.items():
            ratios[name].append(prompt_chars(history, n) / stats["tokens_sent"])
    summary = {
        "trajectories_used": used,
        "min_calls": args.min_calls,
        "chars_per_token": {
            name: {
                "median": statistics.median(values),
                "stdev": statistics.pstdev(values),
                "cv": statistics.pstdev(values) / statistics.mean(values),
            }
            for name, values in ratios.items()
        },
    }
    best = min(summary["chars_per_token"], key=lambda k: summary["chars_per_token"][k]["cv"])
    summary["best_fit"] = best
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
