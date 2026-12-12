from __future__ import annotations

import ast
import json
import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

CAT_N_HEADER = re.compile(r"Here's the result of running `cat -n` on (?P<path>\S+?):?\n")
CAT_N_LINE = re.compile(r"^ *(\d+)\t(.*)$")
NL_LINE = re.compile(r"^ *(\d+)\t(.*)$")
EDITED = re.compile(r"The file (?P<path>\S+) has been edited")
CREATED = re.compile(r"File created successfully at: (?P<path>\S+)")
SED_SPEC = re.compile(r"^'?\"?(\d+)(?:,(\d+))?\s*p'?\"?$")
ROOT_PREFIXES = ("/testbed/", "/workspace/")


@dataclass
class View:
    step: int
    path: str
    lines: dict[int, str]
    source: str
    command: str = ""


@dataclass
class Edit:
    step: int
    path: str
    command: str = ""


@dataclass
class Trajectory:
    instance_id: str
    records: list = field(default_factory=list)
    steps: int = 0
    unparsed_reads: int = 0


def normalize(path: str, cwd: str = "/testbed") -> str:
    path = path.strip().strip("'\"")
    if not path.startswith("/"):
        path = os.path.join(cwd, path)
    path = os.path.normpath(path)
    for prefix in ROOT_PREFIXES:
        if path.startswith(prefix):
            rest = path[len(prefix):]
            if prefix == "/workspace/" and "/" in rest:
                rest = rest.split("/", 1)[1]
            return rest
    return path.lstrip("/")


def strip_cd(command: str) -> tuple[str, str]:
    cwd = "/testbed"
    command = command.strip()
    while True:
        m = re.match(r"^cd\s+(\S+)\s*(&&|;)\s*", command)
        if not m:
            return command, cwd
        cwd = os.path.normpath(os.path.join(cwd, m.group(1).strip("'\"")))
        command = command[m.end():]


def shell_tokens(segment: str) -> list[str] | None:
    try:
        tokens = shlex.split(segment)
    except ValueError:
        return None
    return [t for t in tokens if t not in ("2>&1", "2>/dev/null")]


def first_segment(tokens: list[str]) -> tuple[str, str, int, bool] | None:
    if not tokens:
        return None
    verb, args = tokens[0], tokens[1:]
    files = [a for a in args if not a.startswith("-")]
    if verb == "cat":
        if len(files) != 1 or any(a not in ("-n",) for a in args if a.startswith("-")):
            return None
        return "cat", files[0], 1, "-n" in args
    if verb == "nl":
        if len(files) != 1:
            return None
        return "nl", files[0], 1, True
    if verb == "sed":
        if len(args) != 3 or args[0] != "-n":
            return None
        m = SED_SPEC.match(args[1])
        if not m:
            return None
        return "sed", args[2], int(m.group(1)), False
    if verb == "head":
        rest = [a for a in args]
        if len(rest) == 2 and re.fullmatch(r"-\d+", rest[0]):
            return "head", rest[1], 1, False
        if len(rest) == 3 and rest[0] == "-n" and rest[1].isdigit():
            return "head", rest[2], 1, False
        if len(rest) == 1:
            return "head", rest[0], 1, False
        return None
    return None


def apply_filter(tokens: list[str], start: int) -> int | None:
    verb, args = tokens[0], tokens[1:]
    if verb == "head":
        return start
    if verb == "sed" and len(args) == 2 and args[0] == "-n":
        m = SED_SPEC.match(args[1])
        return start + int(m.group(1)) - 1 if m else None
    if verb == "tail" and len(args) == 2 and args[0] == "-n" and args[1].startswith("+") and args[1][1:].isdigit():
        return start + int(args[1][1:]) - 1
    return None


READ_VERBS = ("cat", "sed", "nl", "head", "tail", "awk")


def parse_bash_view(command: str, output: str) -> tuple[str, dict[int, str]] | None | str:
    body, cwd = strip_cd(command)
    if "\n" in body.strip() or "&&" in body or ";" in body or "||" in body or ">" in body:
        first = body.strip().split()[0] if body.strip() else ""
        return "unparsed" if first in READ_VERBS and ">" not in body and "<<" not in body else None
    segments = [s.strip() for s in body.split("|")]
    parsed = [shell_tokens(s) for s in segments]
    if any(p is None or not p for p in parsed):
        return None
    if parsed[0][0] not in READ_VERBS:
        return None
    producer = first_segment(parsed[0])
    if producer is None:
        return "unparsed"
    _, path, start, numbered = producer
    for filt in parsed[1:]:
        if filt[0] == "cat" and filt[1:] == ["-n"]:
            return "unparsed"
        new = apply_filter(filt, start)
        if new is None:
            return "unparsed"
        start = new
    text_lines = output.split("\n")
    if text_lines and text_lines[-1] == "":
        text_lines = text_lines[:-1]
    if not text_lines:
        return None
    lines: dict[int, str] = {}
    if numbered:
        for line in text_lines:
            m = NL_LINE.match(line)
            if m:
                lines[int(m.group(1))] = m.group(2)
            elif line.strip():
                return "unparsed"
    else:
        for offset, line in enumerate(text_lines):
            lines[start + offset] = line
    return normalize(path, cwd), lines


WRITE_GLOBAL = re.compile(r"\bgit\s+(checkout|stash|reset|apply|am|restore)\b|\bpatch\b")


def bash_edits(command: str) -> list[str]:
    if WRITE_GLOBAL.search(command):
        return ["*"]
    body, cwd = strip_cd(command)
    targets: set[str] = set()
    for m in re.finditer(r"\*\*\* (?:Update|Add|Delete) File: (\S+)|\*\*\* Move to: (\S+)", body):
        targets.add(m.group(1) or m.group(2))
    for m in re.finditer(r"(?<![0-9&])>>?\s*['\"]?([^\s'\";|&)]+)", body):
        if m.group(1) not in ("/dev/null", "&1", "&2"):
            targets.add(m.group(1))
    for m in re.finditer(r"\btee\s+(?:-a\s+)?([^\s;|&]+)", body):
        targets.add(m.group(1))
    if re.search(r"\bsed\b[^|;&]*\s-i", body) or re.search(r"\bperl\b[^|;&]*\s-[a-z]*i", body):
        for seg in re.split(r"&&|;|\|\|", body):
            if re.search(r"\b(sed|perl)\b.*\s-[a-z]*i", seg):
                toks = shell_tokens(seg) or seg.split()
                if toks:
                    targets.add(toks[-1])
    for m in re.finditer(r"\b(?:mv|cp|rm)\s+(.+?)(?:$|&&|;|\|)", body):
        targets.update(t for t in m.group(1).split() if not t.startswith("-"))
    if re.search(r"\bpython3?\b", body) and re.search(r"open\([^)]*['\"]w|write_text|\.write\(|shutil|os\.replace|os\.rename", body):
        for m in re.finditer(r"['\"]([\w./-]+\.\w+)['\"]", body):
            targets.add(m.group(1))
    return sorted({"*" if "*" in t else normalize(t, cwd) for t in targets})


def looks_like_read(command: str) -> bool:
    body, _ = strip_cd(command)
    first = body.strip().split()[0] if body.strip() else ""
    return first in READ_VERBS and ">" not in body


def parse_editor_observation(observation: str) -> tuple[str, str, dict[int, str]] | None:
    observation = observation.replace("\r\n", "\n")
    m = EDITED.search(observation)
    if m:
        return "edit", normalize(m.group("path")), {}
    m = CREATED.search(observation)
    if m:
        return "edit", normalize(m.group("path")), {}
    m = CAT_N_HEADER.search(observation)
    if m:
        lines = {}
        for line in observation[m.end():].split("\n"):
            lm = CAT_N_LINE.match(line)
            if lm:
                lines[int(lm.group(1))] = lm.group(2)
        if lines:
            return "view", normalize(m.group("path")), lines
    return None


def mini_output(content) -> tuple[str, bool]:
    text = content if isinstance(content, str) else (
        "".join(c.get("text", "") for c in content if isinstance(c, dict)) if isinstance(content, list) else str(content))
    text = text.replace("\r\n", "\n")
    truncated = "<warning>" in text[:400] or "<output_head>" in text
    m = re.search(r"<output>\n?(.*?)</output>", text, re.S)
    return (m.group(1) if m else text), truncated


def add_bash(traj: Trajectory, step: int, command: str, output: str, truncated: bool) -> None:
    for path in bash_edits(command):
        traj.records.append(Edit(step, path, command))
    if truncated:
        if looks_like_read(command):
            traj.unparsed_reads += 1
        return
    view = parse_bash_view(command, output)
    if view == "unparsed":
        traj.unparsed_reads += 1
    elif view:
        path, lines = view
        traj.records.append(View(step, path, lines, "bash", command))


def load_sweagent(path: Path) -> Trajectory:
    payload = json.loads(path.read_text())
    traj = Trajectory(path.stem)
    for step, item in enumerate(payload.get("trajectory", []), start=1):
        action = str(item.get("action", "")).strip()
        obs = str(item.get("observation", "")).replace("\r\n", "\n")
        traj.steps = step
        if action.startswith("str_replace_editor"):
            parsed = parse_editor_observation(obs)
            parts = action.split()
            if parsed and parsed[0] == "view" and len(parts) > 1 and parts[1] == "view":
                traj.records.append(View(step, parsed[1], parsed[2], "editor", action.splitlines()[0]))
            elif len(parts) > 2 and parts[1] in ("str_replace", "insert", "create", "undo_edit"):
                if parsed and parsed[0] == "edit" or parts[1] == "undo_edit":
                    traj.records.append(Edit(step, normalize(parts[2]), action.splitlines()[0]))
        elif action:
            truncated = "Observations should not exceeded" in obs or "<response clipped>" in obs
            add_bash(traj, step, action, obs, truncated)
    return traj


def load_mini(path: Path) -> Trajectory:
    payload = json.loads(path.read_text())
    traj = Trajectory(payload.get("instance_id") or path.name.split(".")[0])
    calls: dict[str, tuple[int, str]] = {}
    step = 0
    for msg in payload["messages"]:
        if msg.get("role") == "assistant" or (msg.get("role") is None and "output" in msg and isinstance(msg["output"], list)):
            step += 1
            tool_calls = msg.get("tool_calls") or []
            for tc in tool_calls:
                calls[tc["id"]] = (step, command_text(tc["function"]["arguments"]))
            for item in msg.get("output", []) if isinstance(msg.get("output"), list) else []:
                if item.get("type") == "function_call":
                    calls[item["call_id"]] = (step, command_text(item["arguments"]))
        elif msg.get("role") == "tool" and msg.get("tool_call_id") in calls:
            s, cmd = calls[msg["tool_call_id"]]
            out, truncated = mini_output(msg["content"])
            add_bash(traj, s, cmd, out, truncated)
        elif msg.get("type") == "function_call_output" and msg.get("call_id") in calls:
            s, cmd = calls[msg["call_id"]]
            out, truncated = mini_output(msg["output"])
            add_bash(traj, s, cmd, out, truncated)
    traj.steps = step
    return traj


def command_text(arguments: str) -> str:
    try:
        return str(json.loads(arguments).get("command", ""))
    except (json.JSONDecodeError, AttributeError):
        return ""


def load_openhands(path: Path) -> Trajectory:
    events = json.loads(path.read_text())
    traj = Trajectory(path.stem)
    step = 0
    for event in events:
        content = event.get("content")
        if event.get("role") != "assistant" or not isinstance(content, str):
            continue
        m = re.match(r"^\[(\w+)\] ", content)
        if not m:
            continue
        step += 1
        if m.group(1) == "terminal":
            traj.records.append(Edit(step, "*?", "terminal"))
            continue
        if m.group(1) != "file_editor":
            continue
        try:
            blocks = ast.literal_eval(content[m.end():])
            text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
        except (ValueError, SyntaxError):
            continue
        parsed = parse_editor_observation(text)
        if parsed and parsed[0] == "view":
            traj.records.append(View(step, parsed[1], parsed[2], "editor"))
        elif parsed:
            traj.records.append(Edit(step, parsed[1]))
    traj.steps = step
    return traj


def rereads(traj: Trajectory, *, terminal_edits_global: bool = False, min_overlap: int = 5) -> list[dict]:
    seen: dict[str, dict[int, tuple[str, int]]] = {}
    ranges: dict[str, list[tuple[int, int]]] = {}
    out = []
    for rec in traj.records:
        if isinstance(rec, Edit):
            if rec.path == "*" or (rec.path == "*?" and terminal_edits_global):
                seen.clear()
            elif rec.path != "*?":
                seen.pop(rec.path, None)
            if rec.path == "*" or (rec.path == "*?" and terminal_edits_global):
                ranges.clear()
            elif rec.path != "*?":
                ranges.pop(rec.path, None)
            continue
        prior = seen.setdefault(rec.path, {})
        repeated = {n: prior[n][1] for n, text in rec.lines.items() if n in prior and prior[n][0] == text}
        changed = sum(1 for n, text in rec.lines.items() if n in prior and prior[n][0] != text)
        span = (min(rec.lines), max(rec.lines)) if rec.lines else (0, 0)
        prior_ranges = ranges.setdefault(rec.path, [])
        out.append({
            "same_range_as_before": span in prior_ranges,
            "step": rec.step, "path": rec.path, "source": rec.source, "lines": len(rec.lines),
            "repeated_lines": len(repeated), "changed_lines": changed,
            "nothing_new": bool(rec.lines) and len(repeated) == len(rec.lines),
            "overlap_reread": len(repeated) >= min_overlap,
            "distance": (rec.step - max(repeated.values())) if repeated else None,
            "first_seen_distance": (rec.step - min(repeated.values())) if repeated else None,
        })
        for n, text in rec.lines.items():
            prior[n] = (text, rec.step)
        prior_ranges.append(span)
    return out
