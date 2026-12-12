from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "external/SWE-agent"))
from context_recycling.detector import detect_candidates
from context_recycling.sweagent import convert_trajectory
from sweagent.agent.history_processors import LastNObservations, ValidFileViewsLastN

PROCESSORS = {"baseline": LastNObservations(n=5), "fix": ValidFileViewsLastN(n=5)}


def text(content) -> str:
    if isinstance(content, list):
        return "".join(c.get("text", "") for c in content if isinstance(c, dict))
    return str(content)


def classify(arm: str, traj_path: Path) -> list[dict]:
    payload = json.loads(traj_path.read_text())
    history = payload["history"]
    assistant_idx = [i for i, m in enumerate(history) if m["role"] == "assistant" and not m.get("is_demo")]
    events = convert_trajectory(payload, traj_path.stem)
    out = []
    for c in detect_candidates(events):
        if c.match_type != "file_view":
            continue
        p, s = c.previous.step, c.current.step
        prefix = history[: assistant_idx[s - 1]]
        obs_idx = assistant_idx[p - 1] + 1
        processed = PROCESSORS[arm](prefix)
        hidden = text(processed[obs_idx]["content"]).startswith("Old environment output")
        unchanged = bool(c.content_unchanged) and not c.target_modified
        same_window = (c.previous.line_start, c.previous.line_end) == (c.current.line_start, c.current.line_end)
        category = ("after_edit" if not unchanged else "hidden" if hidden else
                    "visible_exact" if same_window else "visible_partial")
        out.append({"task": traj_path.stem, "arm": arm, "prev_step": p, "step": s, "distance": s - p,
                    "file": c.current.target, "category": category,
                    "prev_action": str(c.previous.metadata.get("raw_action", "")).splitlines()[0][:80],
                    "action": str(c.current.metadata.get("raw_action", "")).splitlines()[0][:80],
                    "next_is_edit_same_file": any(e.step in (s + 1, s + 2) and e.tool == "edit_file" and e.target == c.current.target for e in events)})
    return out


def main() -> None:
    tasks = [t["instance_id"] for t in json.loads((ROOT / "e2e/tasks.json").read_text()) if not t.get("excluded")]
    rows = []
    for arm in PROCESSORS:
        for iid in tasks:
            path = ROOT / "e2e/runs/gpt41" / arm / iid / f"{iid}.traj"
            if path.exists():
                rows += classify(arm, path)
    cats = ["after_edit", "hidden", "visible_exact", "visible_partial"]
    lines = ["| Arm | Rereads | " + " | ".join(cats) + " | followed by edit of that file (≤2 steps) |", "|---|---:|" + "---:|" * (len(cats) + 1)]
    summary = {}
    for arm in PROCESSORS:
        r = [x for x in rows if x["arm"] == arm]
        cnt = Counter(x["category"] for x in r)
        summary[arm] = {"rereads": len(r), **{k: cnt.get(k, 0) for k in cats},
                        "followed_by_edit": sum(x["next_is_edit_same_file"] for x in r)}
        lines.append(f"| {arm} | {len(r)} | " + " | ".join(str(cnt.get(k, 0)) for k in cats) + f" | {summary[arm]['followed_by_edit']} |")
    lines += ["", "Visible-but-reread cases under the fix:", ""]
    for x in rows:
        if x["arm"] == "fix" and x["category"].startswith("visible") or (x["arm"] == "fix" and x["category"] == "hidden"):
            lines.append(f"- {x['task']} [{x['category']}] d={x['distance']}: `{x['prev_action']}` → `{x['action']}`" + (" → edit" if x["next_is_edit_same_file"] else ""))
    text_out = "\n".join(lines)
    (ROOT / "e2e/remaining_rereads_gpt41.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    (ROOT / "e2e/remaining_rereads_gpt41.md").write_text(text_out + "\n")
    print(text_out)


if __name__ == "__main__":
    main()
