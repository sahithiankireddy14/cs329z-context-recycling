from __future__ import annotations

import argparse
import glob
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / "external/SWE-agent/.venv/bin/python"


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def spent(run_root: Path) -> float:
    total = 0.0
    for path in glob.glob(str(run_root / "*/*/*.traj")):
        try:
            total += json.loads(Path(path).read_text())["info"]["model_stats"]["instance_cost"]
        except Exception:
            pass
    return total


def free_gb() -> float:
    import shutil
    return shutil.disk_usage("/System/Volumes/Data").free / 1e9


def is_run_image(image_id: str) -> bool:
    tags = subprocess.run(["docker", "image", "inspect", "-f", "{{join .RepoTags \" \"}}", image_id],
                          capture_output=True, text=True).stdout
    if "swebench/sweb.eval." in tags:
        return True
    if tags.strip():
        return False
    history = subprocess.run(["docker", "history", "--no-trunc", "--format", "{{.CreatedBy}}", image_id],
                             capture_output=True, text=True).stdout
    return "/root/python3.11" in history


def cleanup_images(keep: set[str]) -> None:
    protected = set((ROOT / "e2e/protected_images.txt").read_text().split())
    ids = subprocess.run(["docker", "images", "-q", "--no-trunc"], capture_output=True, text=True).stdout.split()
    for image_id in ids:
        short = image_id.split(":")[-1][:12]
        if short in protected or short in keep:
            continue
        if is_run_image(image_id):
            subprocess.run(["docker", "rmi", "-f", image_id], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


RUN_CACHE_MARKERS = ("swerex", "python3.11", "Python-3.11", "python:3.11", "apt-get update", "local source for",
                     "WORKDIR /build", "./configure", "wget https://www.python.org")


def cleanup_build_cache() -> None:
    out = subprocess.run(["docker", "buildx", "du", "--verbose"], capture_output=True, text=True).stdout
    descriptions = [line.split(":", 1)[1].strip() for line in out.splitlines() if line.startswith("Description:")]
    if descriptions and all(any(m in d for m in RUN_CACHE_MARKERS) for d in descriptions):
        subprocess.run(["docker", "builder", "prune", "-f", "--filter", "until=10m"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif descriptions:
        log("  build cache contains entries not from this run; leaving it alone")


def wait_for_first_step(arm_dir: Path, proc: subprocess.Popen, timeout: float = 3600) -> None:
    start = time.time()
    while time.time() - start < timeout and proc.poll() is None:
        logs = list(arm_dir.glob("*.info.log"))
        if logs and "STEP" in logs[0].read_text(errors="ignore"):
            return
        time.sleep(15)


def image_for(instance_id: str) -> str:
    repo, rest = instance_id.split("__", 1)
    return f"docker.io/swebench/sweb.eval.x86_64.{repo}_1776_{rest}:latest".lower()


def run_arm(arm: str, instance_id: str, model: str, per_limit: float, run_root: Path) -> subprocess.Popen:
    out = run_root / arm
    log_path = run_root / f"{arm}_{instance_id}.log"
    return subprocess.Popen(
        [str(ROOT / "e2e/run_arm.sh"), arm, model, str(per_limit), str(per_limit), f"^{instance_id}$", str(out)],
        stdout=log_path.open("w"), stderr=subprocess.STDOUT,
    )


def evaluate(arm: str, instance_id: str, run_root: Path, eval_root: Path) -> dict | None:
    report = eval_root / f"{arm}__{instance_id}.json"
    if report.exists():
        return json.loads(report.read_text())
    traj_dir = run_root / arm / instance_id
    pred_file = traj_dir / f"{instance_id}.pred"
    if not pred_file.exists():
        return None
    pred = json.loads(pred_file.read_text())
    preds_path = eval_root / f"{arm}__{instance_id}.preds.json"
    preds_path.write_text(json.dumps({instance_id: pred}))
    run_id = f"{arm}_{instance_id}"
    if not (pred.get("model_patch") or "").strip():
        result = {"instance_id": instance_id, "arm": arm, "resolved": False, "empty_patch": True}
    else:
        subprocess.run(
            [str(PY), "-m", "swebench.harness.run_evaluation", "--dataset_name", "SWE-bench/SWE-bench_Verified",
             "--split", "test", "--predictions_path", str(preds_path), "--instance_ids", instance_id,
             "--max_workers", "1", "--run_id", run_id, "--timeout", "1800"],
            cwd=eval_root, stdout=(eval_root / f"{run_id}.log").open("w"), stderr=subprocess.STDOUT,
        )
        harness = list(eval_root.glob(f"*.{run_id}.json"))
        data = json.loads(harness[0].read_text()) if harness else {}
        result = {
            "instance_id": instance_id, "arm": arm,
            "resolved": instance_id in data.get("resolved_ids", []),
            "harness_error": not harness or instance_id in data.get("error_ids", []) + data.get("infra_failure_ids", []),
        }
    report.write_text(json.dumps(result))
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tasks", type=Path, default=ROOT / "e2e/tasks.json")
    parser.add_argument("--model", default="openai/gpt-4.1")
    parser.add_argument("--per-instance-limit", type=float, default=1.0)
    parser.add_argument("--budget", type=float, default=60.0)
    parser.add_argument("--name", default="gpt41")
    args = parser.parse_args()

    run_root = ROOT / "e2e/runs" / args.name
    eval_root = ROOT / "e2e/eval" / args.name
    run_root.mkdir(parents=True, exist_ok=True)
    eval_root.mkdir(parents=True, exist_ok=True)
    tasks = json.loads(args.tasks.read_text())
    for n, task in enumerate(tasks, start=1):
        iid = task["instance_id"]
        if task.get("excluded"):
            log(f"[{n}/{len(tasks)}] {iid}: skipped ({task['excluded']})")
            continue
        done = all((eval_root / f"{arm}__{iid}.json").exists() for arm in ("baseline", "fix"))
        if done:
            continue
        current = spent(run_root)
        if free_gb() < 8:
            log(f"Disk stop before {iid}: only {free_gb():.1f} GB free")
            break
        if current + 2 * args.per_instance_limit > args.budget:
            log(f"Budget stop before {iid}: spent ${current:.2f} of ${args.budget:.2f}")
            break
        log(f"[{n}/{len(tasks)}] {iid}: pulling image (spent so far ${current:.2f})")
        image = image_for(iid)
        subprocess.run(["docker", "pull", "--platform", "linux/amd64", "-q", image], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs = {}
        for arm in ("baseline", "fix"):
            if not (run_root / arm / iid / f"{iid}.pred").exists():
                subprocess.run(["rm", "-rf", str(run_root / arm / iid)])
                procs[arm] = run_arm(arm, iid, args.model, args.per_instance_limit, run_root)
                if arm == "baseline":
                    wait_for_first_step(run_root / "baseline" / iid, procs[arm])
        for arm, proc in procs.items():
            proc.wait()
            log(f"  {arm} agent finished (exit {proc.returncode})")
        for arm in ("baseline", "fix"):
            result = evaluate(arm, iid, run_root, eval_root)
            log(f"  {arm}: {result}")
        cleanup_images(keep=set())
        cleanup_build_cache()
        log(f"  cleaned images; {free_gb():.1f} GB free")
    log(f"Done. Total recorded spend ${spent(run_root):.2f}")


if __name__ == "__main__":
    main()
