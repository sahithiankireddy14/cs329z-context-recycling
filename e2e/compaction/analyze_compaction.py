from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "external/SWE-agent"))
from context_recycling.current_harnesses import load_sweagent, rereads
import argparse

import yaml
from sweagent.agent.history_processors import BudgetSummarizeKeepViews, BudgetTruncate, BudgetValidViews

ARMS = ("full", "truncate", "valid_views", "summarize")
RUN = ROOT / "e2e/compaction/runs/gpt41"
EVAL = ROOT / "e2e/compaction/eval/gpt41"
FULL_RUN, FULL_EVAL = RUN, EVAL


def arm_config(arm: str) -> dict:
    procs = yaml.safe_load((ROOT / f"e2e/compaction/{arm}.yaml").read_text())["agent"]["history_processors"]
    return next((p for p in procs if p["type"].startswith("budget_")), {})


def run_dir(arm):
    return (FULL_RUN, FULL_EVAL) if arm == "full" else (RUN, EVAL)


def cuts(arm: str, iid: str) -> list[tuple[int, int]]:
    path = run_dir(arm)[0] / arm / f"{iid}.compaction.jsonl"
    if not path.exists():
        return []
    return [(r["history_len"], r["upto"]) for r in map(json.loads, path.read_text().splitlines()) if r["event"] == "cut"]


def summary_cost(arm: str, iid: str) -> float:
    path = run_dir(arm)[0] / arm / f"{iid}.compaction.jsonl"
    if not path.exists():
        return 0.0
    return sum((r.get("cost") or 0) for r in map(json.loads, path.read_text().splitlines()) if r["event"] == "summary")


def visible_fn(arm: str, iid: str, history: list, assistant_idx: list[int]):
    cfg = arm_config(arm)
    if not cfg:
        return lambda s, p: True
    if cfg["type"].startswith("budget_summarize"):
        cs = cuts(arm, iid)
        keeper = BudgetSummarizeKeepViews(**{k: v for k, v in cfg.items() if k != "type"}) if cfg["type"] == "budget_summarize_views" else None

        def f(s, p):
            n = assistant_idx[s - 1]
            upto = max([u for hl, u in cs if hl <= n], default=0)
            obs = assistant_idx[p - 1] + 1
            if obs >= upto:
                return True
            return bool(keeper and upto and obs in keeper.kept_views(history[:n], upto))
        return f
    proc = {"budget_truncate": BudgetTruncate, "budget_valid_views": BudgetValidViews}[cfg["type"]](max_chars=cfg["max_chars"])
    cache = {}

    def f(s, p):
        if s not in cache:
            cache[s] = proc(history[: assistant_idx[s - 1]])
        e = cache[s][assistant_idx[p - 1] + 1]
        text = e["content"] if isinstance(e["content"], str) else "".join(c.get("text", "") for c in e["content"])
        return not text.startswith("Old environment output")
    return f


def task_metrics(arm: str, iid: str) -> dict | None:
    run, evd = run_dir(arm)
    traj_path = run / arm / iid / f"{iid}.traj"
    ev = evd / f"{arm}__{iid}.json"
    if not traj_path.exists():
        return None
    payload = json.loads(traj_path.read_text())
    history = payload["history"]
    assistant_idx = [i for i, m in enumerate(history) if m["role"] == "assistant" and not m.get("is_demo")]
    traj = load_sweagent(traj_path)
    rows = rereads(traj)
    vis = visible_fn(arm, iid, history, assistant_idx)
    hidden = visible = 0
    for r in rows:
        if r["nothing_new"]:
            p = r["step"] - r["distance"]
            if r["step"] - 1 < len(assistant_idx) and vis(r["step"], p):
                visible += 1
            else:
                hidden += 1
    stats = payload["info"]["model_stats"]
    res = json.loads(ev.read_text()) if ev.exists() else {}
    return {"resolved": bool(res.get("resolved")), "steps": stats["api_calls"],
            "cost": stats["instance_cost"] + summary_cost(arm, iid), "summary_cost": summary_cost(arm, iid),
            "tokens_sent": stats["tokens_sent"], "file_views": len(rows),
            "nothing_new": hidden + visible, "nn_hidden": hidden, "nn_visible": visible,
            "compactions": len(cuts(arm, iid)), "exit": payload["info"].get("exit_status")}


def sign_p(down: int, up: int) -> float:
    n = down + up
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(down, up) + 1)) / 2 ** n)


def main() -> None:
    global RUN, EVAL, FULL_RUN, FULL_EVAL, ARMS
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="gpt41")
    ap.add_argument("--full-name", default=None, help="run whose full arm is the reference (default: --name)")
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--tasks-file", default=str(ROOT / "e2e/compaction/tasks_compaction.json"))
    ap.add_argument("--title", default="32k-char history budget")
    args = ap.parse_args()
    RUN, EVAL = ROOT / "e2e/compaction/runs" / args.name, ROOT / "e2e/compaction/eval" / args.name
    fn = args.full_name or args.name
    FULL_RUN, FULL_EVAL = ROOT / "e2e/compaction/runs" / fn, ROOT / "e2e/compaction/eval" / fn
    ARMS = tuple(args.arms.split(","))
    tasks = json.loads(Path(args.tasks_file).read_text())["tasks"]
    per = {}
    for iid in tasks:
        m = {arm: task_metrics(arm, iid) for arm in ARMS}
        if all(m.values()) and all((run_dir(a)[1] / f"{a}__{iid}.json").exists() or m[a]["exit"] != "submitted" for a in ARMS):
            per[iid] = m
    n = len(per)
    keys = ["steps", "cost", "tokens_sent", "file_views", "nothing_new", "nn_hidden", "nn_visible", "compactions"]
    arms = {a: {"resolved": sum(per[t][a]["resolved"] for t in per), **{k: sum(per[t][a][k] for t in per) for k in keys}} for a in ARMS}
    lines = [f"# Compaction (gpt-4.1, SWE-agent 1.1 default config, {n} tasks, {args.title})", "",
             "| Arm | Resolved | Steps | Cost | Prompt tokens | File views | Nothing-new rereads | …earlier view hidden | …still visible | Compactions |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for a in ARMS:
        s = arms[a]
        lines.append(f"| {a} | {s['resolved']}/{n} | {s['steps']} | ${s['cost']:.2f} | {s['tokens_sent']:,} | {s['file_views']} | "
                     f"{s['nothing_new']} ({100 * s['nothing_new'] / max(1, s['file_views']):.1f}/100 views) | {s['nn_hidden']} | {s['nn_visible']} | {s['compactions']} |")
    lines += ["", "Paired vs. full history (tasks lower / higher; sign test p):", ""]
    for a in ARMS[1:]:
        cells = []
        for k in ("steps", "cost", "nothing_new"):
            down = sum(per[t][a][k] < per[t]["full"][k] for t in per); up = sum(per[t][a][k] > per[t]["full"][k] for t in per)
            cells.append(f"{k} {down}/{up} (p={sign_p(down, up):.2f})")
        ob = sum(per[t]["full"]["resolved"] and not per[t][a]["resolved"] for t in per)
        oa = sum(per[t][a]["resolved"] and not per[t]["full"]["resolved"] for t in per)
        cells.append(f"resolved only-full {ob} / only-{a} {oa}")
        lines.append(f"- **{a}**: " + "; ".join(cells))
    lines += ["", "| Task | " + " | ".join(f"{a} (res/steps/rereads hidden+visible)" for a in ARMS) + " |", "|---|" + "---|" * len(ARMS)]
    for t, m in per.items():
        lines.append(f"| {t} | " + " | ".join(f"{'✅' if m[a]['resolved'] else '–'} {m[a]['steps']} {m[a]['nn_hidden']}+{m[a]['nn_visible']}" for a in ARMS) + " |")
    text = "\n".join(lines)
    (ROOT / f"e2e/compaction/summary_{args.name}.json").write_text(json.dumps({"tasks": n, "arms": arms, "per_task": per}, indent=1))
    (ROOT / f"e2e/compaction/tables_{args.name}.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
