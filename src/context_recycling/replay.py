from __future__ import annotations

import copy
import json
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

WINDOW = 100
OVERLAP = 2
FILE_HEADER = re.compile(r"^\[File: (?P<path>.+?) \((?P<total>\d+) lines total\)\]", re.MULTILINE)
NUMBERED_LINE = re.compile(r"^(?P<number>\d+):(?P<content>.*)$", re.MULTILINE)
CODE_BLOCK = re.compile(r"```[^\n]*\n(?P<body>.*?)```", re.DOTALL)
FILE_VIEW_VERBS = {"open", "goto", "scroll_down", "scroll_up"}
SHELL_READERS = {"cat", "head", "tail", "sed", "nl", "less", "more", "awk"}


@dataclass
class Message:
    role: str
    content: str
    is_demo: bool = False
    obs_step: int | None = None
    action_step: int | None = None

    def to_api(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass
class StepInfo:
    step: int
    action: str
    observation: str
    open_file: str | None
    working_dir: str | None
    view: tuple[str, int, int] | None
    total_lines: int | None
    lines: dict[int, str] = field(default_factory=dict)
    mutation: tuple[str, str] | None = None


@dataclass
class Trajectory:
    trajectory_id: str
    messages: list[Message]
    steps: list[StepInfo]
    assistant_index: dict[int, int]

    def step(self, number: int) -> StepInfo:
        return self.steps[number - 1]


def relative_path(path: str | None, working_dir: str | None) -> str | None:
    if not path or path == "n/a":
        return None
    path = path.strip().strip("'\"")
    if working_dir:
        root = working_dir.rstrip("/") + "/"
        if path.startswith(root):
            path = path[len(root):]
    while path.startswith("./"):
        path = path[2:]
    return path.lstrip("/")


def event_state(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw) if raw else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def split_text(action: str) -> list[str]:
    first = action.strip().splitlines()[0] if action.strip() else ""
    try:
        return shlex.split(first)
    except ValueError:
        return first.split()


def load_trajectory(path: str | Path) -> Trajectory:
    path = Path(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    messages: list[Message] = []
    assistant_index: dict[int, int] = {}
    user_seen = 0
    step = 0
    for raw in payload["history"]:
        message = Message(role=raw["role"], content=raw["content"], is_demo=bool(raw.get("is_demo")))
        if message.role == "assistant" and not message.is_demo:
            step += 1
            message.action_step = step
            assistant_index[step] = len(messages)
        elif message.role == "user" and not message.is_demo:
            message.obs_step = step
            user_seen += 1
        messages.append(message)

    steps: list[StepInfo] = []
    for number, raw in enumerate(payload["trajectory"], start=1):
        state = event_state(raw.get("state"))
        working_dir = state.get("working_dir")
        observation = str(raw.get("observation", ""))
        action = str(raw.get("action", "")).strip()
        header = FILE_HEADER.search(observation)
        lines = {int(m.group("number")): m.group("content") for m in NUMBERED_LINE.finditer(observation)}
        view = None
        total = None
        verb = (split_text(action) or [""])[0]
        if header:
            total = int(header.group("total"))
        if header and verb in FILE_VIEW_VERBS and lines:
            view = (relative_path(header.group("path"), working_dir), min(lines), max(lines))
        mutation = None
        if verb in {"edit", "create"}:
            failed = any(marker in observation for marker in (
                "Your changes have NOT been applied", "Your proposed edit has introduced",
            )) or observation.startswith(("Error:", "Usage:"))
            status = "failed" if failed else ("succeeded" if header else "unknown")
            target = relative_path(header.group("path"), working_dir) if header else relative_path(
                state.get("open_file"), working_dir
            )
            if verb == "create" and len(split_text(action)) > 1 and not header:
                target = relative_path(split_text(action)[1], working_dir)
            mutation = (target, status) if target else None
        steps.append(StepInfo(
            step=number,
            action=action,
            observation=observation,
            open_file=relative_path(state.get("open_file"), working_dir),
            working_dir=working_dir,
            view=view,
            total_lines=total,
            lines=lines if view else {},
            mutation=mutation,
        ))
    if len(steps) != len(assistant_index):
        raise ValueError(f"{path.name}: {len(steps)} steps but {len(assistant_index)} assistant turns")
    return Trajectory(path.stem, messages, steps, assistant_index)


def context_before(trajectory: Trajectory, step: int) -> list[Message]:
    return [copy.copy(m) for m in trajectory.messages[: trajectory.assistant_index[step]]]


def omitted(content: str) -> str:
    return f"Old output omitted ({len(content.splitlines())} lines)"


def last_n_observations(
    messages: list[Message],
    n: int = 5,
    *,
    keep_steps: set[int] | None = None,
    stub: Callable[[Message], str] | None = None,
) -> list[Message]:
    keep_steps = keep_steps or set()
    observation_positions = [
        i for i, m in enumerate(messages) if m.role == "user" and not m.is_demo
    ]
    keep = set(observation_positions[:1]) | set(observation_positions[-n:])
    out: list[Message] = []
    for i, message in enumerate(messages):
        message = copy.copy(message)
        if (
            message.role == "user"
            and not message.is_demo
            and i not in keep
            and message.obs_step not in keep_steps
        ):
            message.content = stub(message) if stub else omitted(message.content)
        out.append(message)
    return out


def visible_steps(messages: list[Message]) -> set[int]:
    return {
        m.obs_step
        for m in messages
        if m.role == "user" and not m.is_demo and m.obs_step and not m.content.startswith("Old output omitted")
    }


def append_to_last_user(messages: list[Message], note: str) -> list[Message]:
    out = [copy.copy(m) for m in messages]
    for message in reversed(out):
        if message.role == "user":
            message.content = message.content.rstrip() + "\n\n" + note
            return out
    raise ValueError("No user message to annotate")


def modifications_between(trajectory: Trajectory, target: str, start: int, end: int) -> list[int]:
    found = []
    for number in range(start + 1, end):
        mutation = trajectory.step(number).mutation
        if mutation and mutation[0] == target and mutation[1] != "failed":
            found.append(number)
    return found


def file_status_note(trajectory: Trajectory, target: str, prev_step: int, step: int) -> str:
    prev = trajectory.step(prev_step)
    span = f"lines {prev.view[1]}-{prev.view[2]}" if prev.view else "it"
    edits = modifications_between(trajectory, target, prev_step, step)
    if edits:
        return (
            f"[Harness note: {target} has been modified since you viewed {span} at step "
            f"{prev_step} (edits at step(s) {', '.join(map(str, edits))}).]"
        )
    return (
        f"[Harness note: {target} has not been modified since you viewed {span} at step "
        f"{prev_step}; that view is still accurate.]"
    )


def current_file_views(trajectory: Trajectory, step: int) -> dict[str, int]:
    latest: dict[str, int] = {}
    for number in range(1, step):
        info = trajectory.step(number)
        if info.mutation and info.mutation[1] != "failed":
            latest.pop(info.mutation[0], None)
        if info.view:
            latest[info.view[0]] = number
    return latest


def valid_file_views(trajectory: Trajectory, step: int) -> set[int]:
    views: list[StepInfo] = []
    for number in range(1, step):
        info = trajectory.step(number)
        if info.mutation and info.mutation[1] != "failed":
            views = [v for v in views if v.view[0] != info.mutation[0]]
        if info.view:
            views.append(info)
    keep = set()
    for i, info in enumerate(views):
        covered = any(
            later.view[0] == info.view[0] and later.view[1] <= info.view[1] and later.view[2] >= info.view[2]
            for later in views[i + 1:]
        )
        if not covered:
            keep.add(info.step)
    return keep


def file_memory_harness(
    trajectory: Trajectory, step: int, *, annotate: bool = False, all_regions: bool = False
) -> list[Message]:
    messages = context_before(trajectory, step)
    keep = valid_file_views(trajectory, step) if all_regions else set(current_file_views(trajectory, step).values())
    stub = annotated_stub(trajectory, step) if annotate else None
    return last_n_observations(messages, keep_steps=keep, stub=stub)


def annotated_stub(trajectory: Trajectory, step: int) -> Callable[[Message], str]:
    def stub(message: Message) -> str:
        base = omitted(message.content)
        if not message.obs_step:
            return base
        info = trajectory.step(message.obs_step)
        if not info.view:
            return base
        target, first, last = info.view
        edits = modifications_between(trajectory, target, info.step, step)
        status = (
            f"modified since (step {edits[-1]})" if edits else "unchanged since"
        )
        return f"{base}: view of {target} lines {first}-{last}; file {status}"

    return stub


def annotated_stub_harness(trajectory: Trajectory, step: int) -> list[Message]:
    return last_n_observations(context_before(trajectory, step), stub=annotated_stub(trajectory, step))


def render_view(observation: str, path_header: str, total: int, lines: dict[int, str]) -> str:
    first, last = min(lines), max(lines)
    body = [f"[File: {path_header} ({total} lines total)]"]
    if first > 1:
        body.append(f"({first - 1} more lines above)")
    body.extend(f"{n}:{lines[n]}" for n in range(first, last + 1) if n in lines)
    if last < total:
        body.append(f"({total - last} more lines below)")
    tail_start = observation.find("(Open file:")
    tail = observation[tail_start:] if tail_start >= 0 else ""
    return "\n".join(body) + ("\n\n" + tail if tail else "")


def build_condition(
    trajectory: Trajectory,
    prev_step: int,
    step: int,
    condition: str,
    *,
    expanded_lines: dict[int, str] | None = None,
) -> list[Message] | None:
    full = context_before(trajectory, step)
    prev = trajectory.step(prev_step)
    target = prev.view[0] if prev.view else None
    if condition == "baseline":
        return last_n_observations(full)
    if condition == "full_history":
        return [copy.copy(m) for m in full]
    if condition == "restore_prev":
        return last_n_observations(full, keep_steps={prev_step})
    if condition == "move_closer":
        note = (
            f"[Harness note: repeating your earlier output from step {prev_step} "
            f"(`{prev.action.splitlines()[0]}`) for reference]\n{prev.observation.rstrip()}"
        )
        return append_to_last_user(last_n_observations(full), note)
    if condition == "remove_detour":
        start = trajectory.assistant_index[prev_step + 1] if prev_step + 1 < step else len(full)
        trimmed = full[:start]
        return last_n_observations(trimmed)
    if condition == "status_note":
        return append_to_last_user(last_n_observations(full), file_status_note(trajectory, target, prev_step, step))
    if condition == "restore_status_note":
        return append_to_last_user(
            last_n_observations(full, keep_steps={prev_step}),
            file_status_note(trajectory, target, prev_step, step),
        )
    if condition == "view_size":
        if not expanded_lines or not prev.view:
            return None
        header = FILE_HEADER.search(prev.observation)
        rendered = render_view(prev.observation, header.group("path"), prev.total_lines or max(expanded_lines), expanded_lines)
        processed = last_n_observations(full, keep_steps={prev_step})
        for message in processed:
            if message.role == "user" and message.obs_step == prev_step:
                message.content = rendered
        return processed
    if condition == "harness_file_memory":
        return file_memory_harness(trajectory, step)
    if condition == "harness_annotated_stub":
        return annotated_stub_harness(trajectory, step)
    if condition == "harness_file_memory_annotated":
        return file_memory_harness(trajectory, step, annotate=True)
    if condition == "harness_valid_views":
        return file_memory_harness(trajectory, step, all_regions=True)
    if condition == "harness_valid_views_annotated":
        return file_memory_harness(trajectory, step, annotate=True, all_regions=True)
    raise ValueError(f"Unknown condition: {condition}")


def parse_action(response: str) -> str:
    blocks = CODE_BLOCK.findall(response or "")
    if blocks:
        return blocks[-1].strip()
    return ""


def constrain(center: int, total: int) -> int:
    half = WINDOW // 2
    center = max(center, half)
    return min(center, max(total - half, half)) if total else center


def predict_window(
    action: str,
    *,
    open_file: str | None,
    working_dir: str | None,
    current_window: tuple[int, int] | None,
    total_lines: Callable[[str], int | None],
) -> tuple[str, int, int] | None:
    parts = split_text(action)
    if not parts:
        return None
    verb = parts[0]
    if verb == "open" and len(parts) >= 2:
        path = relative_path(parts[1], working_dir)
        total = total_lines(path) or 0
        if len(parts) > 2 and parts[2].isdigit():
            center = int(parts[2]) + WINDOW // 2 - WINDOW // 6
        else:
            center = WINDOW // 2
        center = constrain(center, total)
    elif verb == "goto" and len(parts) >= 2 and parts[1].isdigit() and open_file:
        path = open_file
        total = total_lines(path) or 0
        center = constrain(int(parts[1]) + WINDOW // 2 - WINDOW // 6, total)
    elif verb in {"scroll_down", "scroll_up"} and open_file and current_window:
        path = open_file
        total = total_lines(path) or 0
        center = (current_window[0] + current_window[1]) // 2
        delta = WINDOW - OVERLAP
        center = constrain(center + delta if verb == "scroll_down" else center - delta, total)
    elif verb in SHELL_READERS:
        files = [p for p in parts[1:] if not p.startswith("-") and ("/" in p or "." in p)]
        if not files:
            return None
        path = relative_path(files[-1], working_dir)
        return (path, 1, 10**9)
    else:
        return None
    first = max(1, center - WINDOW // 2 + 1)
    last = center + WINDOW // 2
    if total:
        last = min(last, total)
    return (path, first, last)


def same_file(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    return a == b or a.endswith("/" + b) or b.endswith("/" + a)


@dataclass
class ActionOutcome:
    action: str
    verb: str
    is_file_view: bool
    rereads_target: bool
    exact_repeat: bool
    predicted_window: tuple[str, int, int] | None


def classify_next_action(
    trajectory: Trajectory,
    prev_step: int,
    step: int,
    action: str,
    *,
    min_overlap: int = 5,
) -> ActionOutcome:
    prev = trajectory.step(prev_step)
    current = trajectory.step(step)
    open_file = current.open_file
    window = None
    for number in range(step - 1, 0, -1):
        info = trajectory.step(number)
        if info.view and same_file(info.view[0], open_file):
            window = (info.view[1], info.view[2])
            break

    def total(path: str | None) -> int | None:
        for number in range(step - 1, 0, -1):
            info = trajectory.step(number)
            if info.view and same_file(info.view[0], path):
                return info.total_lines
        return None

    predicted = predict_window(
        action, open_file=open_file, working_dir=current.working_dir,
        current_window=window, total_lines=total,
    )
    verb = (split_text(action) or [""])[0]
    rereads = False
    if predicted and prev.view and same_file(predicted[0], prev.view[0]):
        overlap = min(predicted[2], prev.view[2]) - max(predicted[1], prev.view[1]) + 1
        rereads = overlap >= min_overlap
    normalize = lambda text: " ".join(text.split())
    return ActionOutcome(
        action=action,
        verb=verb,
        is_file_view=verb in FILE_VIEW_VERBS or verb in SHELL_READERS,
        rereads_target=rereads,
        exact_repeat=bool(action) and normalize(action) == normalize(current.action),
        predicted_window=predicted,
    )


PROBE_REASONS = ("not_available", "confirm_current", "need_unseen_lines", "navigation_habit", "no_reread_needed")


def probe_span(trajectory: Trajectory, prev_step: int, step: int, length: int = 20) -> tuple[int, int] | None:
    prev = trajectory.step(prev_step)
    cur = trajectory.step(step)
    if not prev.view or not prev.lines:
        return None
    first, last = prev.view[1], prev.view[2]
    if cur.view and same_file(cur.view[0], prev.view[0]):
        first, last = max(first, cur.view[1]), min(last, cur.view[2])
    if last < first:
        first, last = prev.view[1], prev.view[2]
    span = min(length, last - first + 1)
    start = first + (last - first + 1 - span) // 2
    return start, start + span - 1


def probe_prompt(target: str, span: tuple[int, int]) -> str:
    return (
        "[Harness recall probe: do NOT issue a command this turn.]\n"
        f"Without running any command, write out lines {span[0]}-{span[1]} of {target} exactly as "
        "they appeared the last time you viewed them, one per line in the form `N:<code>`. "
        "Write UNKNOWN for any line you cannot recall. Then answer in JSON on the final line, e.g. "
        '{"confidence": 0-100, "would_view_again": true/false, "reason": "<one of '
        + ", ".join(PROBE_REASONS)
        + '>"}'
    )


def score_recall(response: str, truth: dict[int, str], span: tuple[int, int]) -> dict[str, Any]:
    recalled: dict[int, str] = {}
    for match in re.finditer(r"^\s*(\d+):(.*)$", response or "", re.MULTILINE):
        recalled.setdefault(int(match.group(1)), match.group(2))
    numbers = [n for n in range(span[0], span[1] + 1) if n in truth]
    norm = lambda s: " ".join(s.split())
    exact = sum(1 for n in numbers if n in recalled and norm(recalled[n]) == norm(truth[n]))
    nonblank = [n for n in numbers if norm(truth[n])]
    exact_nonblank = sum(1 for n in nonblank if n in recalled and norm(recalled[n]) == norm(truth[n]))
    unknown = sum(1 for n in numbers if n in recalled and "UNKNOWN" in recalled[n])
    meta: dict[str, Any] = {}
    for line in reversed((response or "").strip().splitlines()):
        line = line.strip().strip("`")
        if line.startswith("{") and line.endswith("}"):
            try:
                meta = json.loads(line)
            except json.JSONDecodeError:
                pass
            break
    return {
        "lines": len(numbers),
        "exact": exact,
        "exact_rate": exact / len(numbers) if numbers else None,
        "exact_nonblank_rate": exact_nonblank / len(nonblank) if nonblank else None,
        "unknown": unknown,
        "confidence": meta.get("confidence"),
        "would_view_again": meta.get("would_view_again"),
        "reason": meta.get("reason"),
    }
