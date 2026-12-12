from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from context_recycling.replay import load_trajectory

ROWS = "https://datasets-server.huggingface.co/rows?dataset=princeton-nlp%2FSWE-bench_Verified&config=default&split=test&offset={offset}&length=100"
RAW = "https://raw.githubusercontent.com/{repo}/{commit}/{path}"
TRAJ_DIR = Path("data/raw/sweagent_gpt4_20240402/trajs")


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "context-recycling-research"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def base_commits(cache: Path) -> dict[str, dict[str, str]]:
    if cache.exists():
        return json.loads(cache.read_text())
    commits = {}
    for offset in range(0, 500, 100):
        for row in json.loads(get(ROWS.format(offset=offset)))["rows"]:
            r = row["row"]
            commits[r["instance_id"]] = {"repo": r["repo"], "base_commit": r["base_commit"]}
    cache.write_text(json.dumps(commits, indent=1))
    return commits


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=Path("results/replay/cases.json"))
    parser.add_argument("--output", type=Path, default=Path("results/replay/view_size_expansions.json"))
    parser.add_argument("--extra", type=int, default=100)
    args = parser.parse_args()

    commits = base_commits(args.output.parent / "swebench_verified_base_commits.json")
    file_cache: dict[tuple[str, str], list[str] | None] = {}
    expansions, skipped = {}, {}
    for case in json.loads(args.cases.read_text()):
        traj = load_trajectory(TRAJ_DIR / f"{case['trajectory_id']}.traj")
        prev = traj.step(case["prev_step"])
        meta = commits.get(case["trajectory_id"])
        if not prev.view or not meta:
            skipped[case["candidate_id"]] = "no view or commit"
            continue
        key = (case["trajectory_id"], prev.view[0])
        if key not in file_cache:
            try:
                url = RAW.format(repo=meta["repo"], commit=meta["base_commit"], path=urllib.parse.quote(prev.view[0]))
                file_cache[key] = get(url).decode("utf-8", errors="replace").split("\n")
            except Exception:
                file_cache[key] = None
        lines = file_cache[key]
        if lines is None:
            skipped[case["candidate_id"]] = "file not at base commit (likely agent-created)"
            continue
        if any(n > len(lines) or lines[n - 1] != text for n, text in prev.lines.items()):
            skipped[case["candidate_id"]] = "earlier view differs from base commit (edited)"
            continue
        first = max(1, prev.view[1] - args.extra)
        last = min(len(lines) - (1 if lines and lines[-1] == "" else 0), prev.view[2] + args.extra)
        expansions[case["candidate_id"]] = {n: lines[n - 1] for n in range(first, last + 1)}
    args.output.write_text(json.dumps(expansions))
    print(f"{len(expansions)} expansions written; {len(skipped)} skipped")
    reasons: dict[str, int] = {}
    for reason in skipped.values():
        reasons[reason] = reasons.get(reason, 0) + 1
    print(reasons)


if __name__ == "__main__":
    main()
