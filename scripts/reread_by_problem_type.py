from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from context_recycling.current_harnesses import load_mini, load_openhands, load_sweagent, rereads
from current_harness_rereads import load_2024

CUR = ROOT / "data/raw/current"
META = json.loads((CUR / "meta/verified_meta.json").read_text())


def resolved_set(name: str) -> set[str]:
    p = CUR / "meta" / f"{name}.results.json"
    if p.exists():
        return set(json.loads(p.read_text()).get("resolved", []))
    d = json.loads((CUR / "meta" / f"{name}.details.json").read_text())
    return {k for k, v in d.items() if v.get("resolved")}


RUNS = [
    ("SWE-agent 0.x + GPT-4 Turbo (2024, Last-5)", "2024", None, "20240402_sweagent_gpt4"),
    ("SWE-agent 1.0 + Claude 4 Sonnet", load_sweagent, "20250522_sweagent_claude-4-sonnet-20250514/trajs/*/*.traj", "20250522_sweagent_claude-4-sonnet-20250514"),
    ("mini-SWE-agent 2.0 + Claude Opus 4.6", load_mini, "20260217_mini-v2.0.0_claude-4-6-opus/trajs/*/*.traj.json", "20260217_mini-v2.0.0_claude-4-6-opus"),
    ("mini-SWE-agent 2.0 + GPT-5.2", load_mini, "20260217_mini-v2.0.0_gpt-5-2-high/trajs/*/*.traj.json", "20260217_mini-v2.0.0_gpt-5-2-high"),
    ("OpenHands + Claude Opus 4.5 (upper bound)", load_openhands, "20251127_openhands_claude-opus-4-5/trajs/*.json", "20251127_openhands_claude-opus-4-5"),
]


def difficulty(d: str) -> str:
    return {"<15 min fix": "<15 min", "15 min - 1 hour": "15 min-1 h"}.get(d, ">=1 h")


def per_trajectory(loader, pattern, results) -> list[dict]:
    trajs = load_2024(ROOT / "data/processed/sweagent_gpt4_full_v4.jsonl") if loader == "2024" else [loader(p) for p in sorted(CUR.glob(pattern))]
    rows = []
    for t in trajs:
        iid = t.instance_id
        if iid not in META:
            continue
        rs = rereads(t)
        if not rs:
            continue
        m = META[iid]
        rows.append({
            "iid": iid, "views": len(rs), "nn": sum(r["nothing_new"] for r in rs),
            "exact": sum(r["nothing_new"] and r["same_range_as_before"] for r in rs),
            "zoom": sum(r["nothing_new"] and not r["same_range_as_before"] for r in rs),
            "steps": t.steps, "repo": m["repo"].split("/")[1], "difficulty": difficulty(m["difficulty"]),
            "fix_size": "1 file, <=10 lines" if m["gold_files"] == 1 and m["gold_changed_lines"] <= 10 else "larger",
            "resolved": "resolved" if iid in results else "unresolved",
        })
    steps = sorted(r["steps"] for r in rows)
    cut1, cut2 = steps[len(steps) // 3], steps[2 * len(steps) // 3]
    for r in rows:
        r["length"] = "short" if r["steps"] < cut1 else ("medium" if r["steps"] < cut2 else "long")
    return rows


def rate(rows, key="nn"):
    v = sum(r["views"] for r in rows)
    return 100 * sum(r[key] for r in rows) / v if v else float("nan")


def boot_ci(rows, fn, n=1000, seed=0):
    rng = random.Random(seed)
    vals = sorted(fn([rng.choice(rows) for _ in rows]) for _ in range(n))
    return vals[int(0.025 * n)], vals[int(0.975 * n)]


def mh_ratio(rows, field, a, b, key="nn"):
    num = den = 0.0
    for stratum in ("short", "medium", "long"):
        s = [r for r in rows if r["length"] == stratum]
        ea = sum(r[key] for r in s if r[field] == a); va = sum(r["views"] for r in s if r[field] == a)
        eb = sum(r[key] for r in s if r[field] == b); vb = sum(r["views"] for r in s if r[field] == b)
        tot = va + vb
        if tot:
            num += ea * vb / tot; den += eb * va / tot
    return num / den if den else float("nan")


COMPARISONS = [
    ("difficulty", ">=1 h", "<15 min"),
    ("fix_size", "larger", "1 file, <=10 lines"),
    ("resolved", "unresolved", "resolved"),
    ("length", "long", "short"),
]


def main() -> None:
    out_dir = ROOT / "results/current_harnesses"
    summary, lines = {}, []
    for name, loader, pattern, res_name in RUNS:
        rows = per_trajectory(loader, pattern, resolved_set(res_name))
        s = {"trajectories": len(rows), "overall": rate(rows), "groups": {}, "ratios": {}}
        for field in ("difficulty", "fix_size", "resolved", "length", "repo"):
            groups = defaultdict(list)
            for r in rows:
                groups[r[field]].append(r)
            s["groups"][field] = {g: {"n": len(v), "views": sum(r["views"] for r in v), "rate": rate(v),
                                      "zoom_rate": rate(v, "zoom"), "exact_rate": rate(v, "exact"),
                                      "ci": boot_ci(v, rate) if len(v) >= 10 else None}
                                  for g, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))}
        for field, a, b in COMPARISONS:
            strat = field != "length"
            fn = (lambda rs, f=field, a=a, b=b: mh_ratio(rs, f, a, b)) if strat else (lambda rs, f=field, a=a, b=b: rate([r for r in rs if r[f] == a]) / rate([r for r in rs if r[f] == b]))
            s["ratios"][f"{field}: {a} vs {b}"] = {"ratio": fn(rows), "ci": boot_ci(rows, fn, n=500), "length_adjusted": strat}
        summary[name] = s

    lines.append("Nothing-new rereads per 100 file views (95% CI, trajectory bootstrap).\n")
    for field in ("difficulty", "fix_size", "resolved", "length"):
        groups = sorted({g for s in summary.values() for g in s["groups"][field]})
        lines.append(f"\n**{field}**\n")
        lines.append("| Run | " + " | ".join(groups) + " |")
        lines.append("|---|" + "---:|" * len(groups))
        for name, s in summary.items():
            cells = []
            for g in groups:
                x = s["groups"][field].get(g)
                cells.append("–" if not x else f"{x['rate']:.1f} (n={x['n']})" + (f" [{x['ci'][0]:.1f}–{x['ci'][1]:.1f}]" if x["ci"] else ""))
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines.append("\n**Rate ratios** (difficulty/fix size/resolved: Mantel-Haenszel, stratified by trajectory length tertile)\n")
    comps = list(next(iter(summary.values()))["ratios"])
    lines.append("| Run | " + " | ".join(comps) + " |")
    lines.append("|---|" + "---:|" * len(comps))
    for name, s in summary.items():
        lines.append(f"| {name} | " + " | ".join(f"{s['ratios'][c]['ratio']:.2f} [{s['ratios'][c]['ci'][0]:.2f}–{s['ratios'][c]['ci'][1]:.2f}]" for c in comps) + " |")
    lines.append("\n**By repository** (rate, n trajectories)\n")
    repos = sorted({g for s in summary.values() for g in s["groups"]["repo"]}, key=lambda g: -sum(s["groups"]["repo"].get(g, {"n": 0})["n"] for s in summary.values()))
    lines.append("| Run | " + " | ".join(repos) + " |")
    lines.append("|---|" + "---:|" * len(repos))
    for name, s in summary.items():
        lines.append(f"| {name} | " + " | ".join(f"{s['groups']['repo'][g]['rate']:.1f} ({s['groups']['repo'][g]['n']})" if g in s["groups"]["repo"] else "–" for g in repos) + " |")
    text = "\n".join(lines)
    (out_dir / "by_problem_type.json").write_text(json.dumps(summary, indent=1))
    (out_dir / "by_problem_type.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
