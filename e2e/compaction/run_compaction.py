from __future__ import annotations

import argparse
import glob
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "e2e"))
from run_e2e import cleanup_build_cache, cleanup_images, evaluate, free_gb, image_for, log, wait_for_first_step

ARMS = ("full", "truncate", "valid_views", "summarize")


def spent(run_root: Path) -> tuple[float, int]:
    total, tasks = 0.0, set()
    for path in glob.glob(str(run_root / "*/*/*.traj")):
        try:
            total += json.loads(Path(path).read_text())["info"]["model_stats"]["instance_cost"]
            tasks.add(Path(path).stem)
        except Exception:
            pass
    for path in glob.glob(str(run_root / "*/*.compaction.jsonl")):
        for line in Path(path).read_text().splitlines():
            rec = json.loads(line)
            total += rec.get("cost") or 0.0
    return total, len(tasks)


def run_arm(arm, iid, model, per, run_root) -> subprocess.Popen:
    out = run_root / arm
    out.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen([str(ROOT / "e2e/compaction/run_arm.sh"), arm, model, str(per), iid, str(out)],
                            stdout=(run_root / f"{arm}_{iid}.log").open("w"), stderr=subprocess.STDOUT)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="openai/gpt-4.1")
    ap.add_argument("--per-instance-limit", type=float, default=1.5)
    ap.add_argument("--budget", type=float, default=30.0)
    ap.add_argument("--tasks", type=int, default=10)
    ap.add_argument("--name", default="gpt41")
    ap.add_argument("--arms", default=",".join(ARMS), help="comma list; run two at a time in this order")
    ap.add_argument("--tasks-file", default=None, help="JSON with a 'tasks' list (default: e2e/tasks.json)")
    args = ap.parse_args()
    arms = tuple(args.arms.split(","))
    pairs = [arms[i:i + 2] for i in range(0, len(arms), 2)]
    run_root = ROOT / "e2e/compaction/runs" / args.name
    eval_root = ROOT / "e2e/compaction/eval" / args.name
    run_root.mkdir(parents=True, exist_ok=True)
    eval_root.mkdir(parents=True, exist_ok=True)
    if args.tasks_file:
        tasks = json.loads(Path(args.tasks_file).read_text())["tasks"][: args.tasks]
    else:
        tasks = [t["instance_id"] for t in json.loads((ROOT / "e2e/tasks.json").read_text()) if not t.get("excluded")][: args.tasks]
    for n, iid in enumerate(tasks, start=1):
        if all((eval_root / f"{arm}__{iid}.json").exists() for arm in arms):
            continue
        cost, done = spent(run_root)
        projected = max(2.5, 1.5 * cost / done) if done else 4.0
        if cost + projected > args.budget:
            log(f"Budget stop before {iid}: spent ${cost:.2f} of ${args.budget:.2f} (next task ≈ ${projected:.2f})")
            break
        if free_gb() < 8:
            log(f"Disk stop before {iid}: only {free_gb():.1f} GB free")
            break
        log(f"[{n}/{len(tasks)}] {iid}: pulling image (spent so far ${cost:.2f})")
        subprocess.run(["docker", "pull", "--platform", "linux/amd64", "-q", image_for(iid)], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for pair in pairs:
            procs = {}
            for arm in pair:
                if (run_root / arm / iid / f"{iid}.pred").exists():
                    continue
                subprocess.run(["rm", "-rf", str(run_root / arm / iid)])
                (run_root / arm / f"{iid}.compaction.jsonl").unlink(missing_ok=True)
                procs[arm] = run_arm(arm, iid, args.model, args.per_instance_limit, run_root)
                if len(procs) == 1:
                    wait_for_first_step(run_root / arm / iid, procs[arm])
            for arm, proc in procs.items():
                proc.wait()
                log(f"  {arm} agent finished (exit {proc.returncode})")
        for arm in arms:
            res = evaluate(arm, iid, run_root, eval_root)
            traj = run_root / arm / iid / f"{iid}.traj"
            if res is None and traj.exists():
                exit_status = json.loads(traj.read_text())["info"].get("exit_status")
                res = {"instance_id": iid, "arm": arm, "resolved": False, "harness_error": False, "no_patch": exit_status}
                (eval_root / f"{arm}__{iid}.json").write_text(json.dumps(res))
            log(f"  {arm}: {res}")
        cleanup_images(keep=set())
        cleanup_build_cache()
        log(f"  cleaned images; {free_gb():.1f} GB free")
    log(f"Done. Total recorded spend ${spent(run_root)[0]:.2f}")


if __name__ == "__main__":
    main()
