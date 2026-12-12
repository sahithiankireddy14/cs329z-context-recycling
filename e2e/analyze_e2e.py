from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from context_recycling.detector import detect_candidates
from context_recycling.sweagent import convert_trajectory

ARMS = ("baseline", "fix")


def sign_test(down: int, up: int) -> float:
    n = down + up
    if n == 0:
        return 1.0
    k = min(down, up)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def arm_metrics(traj_path: Path, eval_path: Path) -> dict:
    payload = json.loads(traj_path.read_text())
    stats = payload["info"]["model_stats"]
    events = convert_trajectory(payload, traj_path.stem)
    file_rereads = [c for c in detect_candidates(events) if c.match_type == "file_view"]
    result = json.loads(eval_path.read_text()) if eval_path.exists() else {}
    return {
        "resolved": bool(result.get("resolved")),
        "harness_error": bool(result.get("harness_error")),
        "exit_status": payload["info"].get("exit_status"),
        "api_calls": stats["api_calls"],
        "cost_usd": stats["instance_cost"],
        "tokens_sent": stats["tokens_sent"],
        "file_views": sum(e.tool == "view_file" for e in events),
        "file_rereads": len(file_rereads),
        "rereads_after_hidden": sum(c.distance_steps > 5 for c in file_rereads),
        "unchanged_no_edit_rereads": sum(bool(c.content_unchanged) and not c.target_modified for c in file_rereads),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="gpt41")
    args = parser.parse_args()
    run_root = ROOT / "e2e/runs" / args.name
    eval_root = ROOT / "e2e/eval" / args.name
    tasks = [t["instance_id"] for t in json.loads((ROOT / "e2e/tasks.json").read_text()) if not t.get("excluded")]
    per_task = {}
    for iid in tasks:
        paths = {arm: run_root / arm / iid / f"{iid}.traj" for arm in ARMS}
        evals = {arm: eval_root / f"{arm}__{iid}.json" for arm in ARMS}
        if all(paths[a].exists() and evals[a].exists() for a in ARMS):
            per_task[iid] = {arm: arm_metrics(paths[arm], evals[arm]) for arm in ARMS}
    summary: dict = {"tasks_completed": len(per_task), "per_task": per_task, "arms": {}, "paired": {}}
    if not per_task:
        print("No completed tasks yet.")
        return
    keys = ["api_calls", "cost_usd", "tokens_sent", "file_views", "file_rereads", "rereads_after_hidden", "unchanged_no_edit_rereads"]
    for arm in ARMS:
        rows = [per_task[t][arm] for t in per_task]
        summary["arms"][arm] = {
            "resolved": sum(r["resolved"] for r in rows),
            "harness_errors": sum(r["harness_error"] for r in rows),
            **{f"total_{k}": sum(r[k] for r in rows) for k in keys},
            **{f"median_{k}": statistics.median(r[k] for r in rows) for k in keys},
        }
    only_base = sum(per_task[t]["baseline"]["resolved"] and not per_task[t]["fix"]["resolved"] for t in per_task)
    only_fix = sum(per_task[t]["fix"]["resolved"] and not per_task[t]["baseline"]["resolved"] for t in per_task)
    summary["paired"]["resolved"] = {"only_baseline": only_base, "only_fix": only_fix, "mcnemar_p": sign_test(only_base, only_fix)}
    for k in keys:
        down = sum(per_task[t]["fix"][k] < per_task[t]["baseline"][k] for t in per_task)
        up = sum(per_task[t]["fix"][k] > per_task[t]["baseline"][k] for t in per_task)
        summary["paired"][k] = {"fix_lower": down, "fix_higher": up, "sign_test_p": sign_test(down, up)}

    out = ROOT / "e2e" / f"e2e_summary_{args.name}.json"
    out.write_text(json.dumps(summary, indent=1))
    b, f = summary["arms"]["baseline"], summary["arms"]["fix"]
    n = len(per_task)
    lines = [f"# End-to-end results ({args.name}, {n} tasks)", "",
             "| Metric | Baseline (Last-5) | Fix (valid file views) | Tasks fix lower / higher | p |", "|---|---:|---:|---|---:|",
             f"| Resolved | {b['resolved']}/{n} | {f['resolved']}/{n} | only-baseline {only_base} / only-fix {only_fix} | {summary['paired']['resolved']['mcnemar_p']:.3f} |"]
    labels = {"api_calls": "Steps (API calls)", "cost_usd": "Cost (USD)", "tokens_sent": "Prompt tokens", "file_views": "File views",
              "file_rereads": "File-view rereads", "rereads_after_hidden": "…after earlier view hidden", "unchanged_no_edit_rereads": "…unchanged, no edit"}
    for k in keys:
        p = summary["paired"][k]
        fmt = (lambda v: f"${v:.2f}") if k == "cost_usd" else (lambda v: f"{v:,.0f}")
        lines.append(f"| {labels[k]} (total) | {fmt(b['total_' + k])} | {fmt(f['total_' + k])} | {p['fix_lower']} / {p['fix_higher']} | {p['sign_test_p']:.3f} |")
    lines += ["", "| Task | Base resolved | Fix resolved | Base steps | Fix steps | Base rereads | Fix rereads | Base $ | Fix $ |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for t, d in per_task.items():
        lines.append(f"| {t} | {'✅' if d['baseline']['resolved'] else '–'} | {'✅' if d['fix']['resolved'] else '–'} | {d['baseline']['api_calls']} | {d['fix']['api_calls']} | "
                     f"{d['baseline']['file_rereads']} | {d['fix']['file_rereads']} | {d['baseline']['cost_usd']:.2f} | {d['fix']['cost_usd']:.2f} |")
    text = "\n".join(lines)
    (ROOT / "e2e" / f"e2e_tables_{args.name}.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
