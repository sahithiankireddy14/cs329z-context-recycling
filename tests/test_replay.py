import json

from context_recycling.replay import (
    build_condition,
    classify_next_action,
    current_file_views,
    valid_file_views,
    file_status_note,
    last_n_observations,
    context_before,
    load_trajectory,
    parse_action,
    predict_window,
    probe_span,
    score_recall,
    visible_steps,
)

STATE = json.dumps({"open_file": "/repo/a.py", "working_dir": "/repo"})


def view(first, last, total=300, path="/repo/a.py"):
    body = "\n".join(f"{n}:line {n}" for n in range(first, last + 1))
    return f"[File: {path} ({total} lines total)]\n{body}\n(Open file: {path})\n(Current directory: /repo)\nbash-$"


def write_traj(tmp_path, steps):
    history = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "demo", "is_demo": True},
        {"role": "user", "content": "issue text"},
    ]
    trajectory = []
    for action, observation in steps:
        history.append({"role": "assistant", "content": f"thinking\n```\n{action}\n```", "action": action})
        history.append({"role": "user", "content": observation})
        trajectory.append({"action": action, "observation": observation, "state": STATE, "thought": "t", "response": "r"})
    path = tmp_path / "repo__repo-1.traj"
    path.write_text(json.dumps({"history": history, "trajectory": trajectory, "info": {}}))
    return load_trajectory(path)


def long_traj(tmp_path):
    steps = [("open a.py", view(1, 100))]
    steps += [(f"ls {i}", f"out {i}") for i in range(6)]
    steps += [("open a.py", view(1, 100)), ("edit 5:5\nx\nend_of_edit", view(1, 100) + "\nFile updated."), ("goto 5", view(1, 100))]
    return write_traj(tmp_path, steps)


def test_last_five_collapses_older_observations(tmp_path):
    traj = long_traj(tmp_path)
    messages = last_n_observations(context_before(traj, 8))
    assert messages[2].content == "issue text"
    assert 1 not in visible_steps(messages)
    assert visible_steps(messages) == {3, 4, 5, 6, 7}
    assert messages[4].content.startswith("Old output omitted (")


def test_restore_and_detour_conditions(tmp_path):
    traj = long_traj(tmp_path)
    assert 1 not in visible_steps(build_condition(traj, 1, 8, "baseline"))
    assert 1 in visible_steps(build_condition(traj, 1, 8, "restore_prev"))
    detour = build_condition(traj, 1, 8, "remove_detour")
    assert [m.action_step for m in detour if m.role == "assistant"] == [1]
    closer = build_condition(traj, 1, 8, "move_closer")
    assert "repeating your earlier output from step 1" in closer[-1].content


def test_status_note_is_truthful(tmp_path):
    traj = long_traj(tmp_path)
    assert "has not been modified" in file_status_note(traj, "a.py", 1, 8)
    assert "has been modified" in file_status_note(traj, "a.py", 8, 10)


def test_file_memory_keeps_latest_valid_view(tmp_path):
    traj = long_traj(tmp_path)
    assert current_file_views(traj, 8) == {"a.py": 1}
    assert current_file_views(traj, 10) == {}
    messages = build_condition(traj, 1, 8, "harness_file_memory")
    assert 1 in visible_steps(messages)


def test_predict_window_matches_swe_agent_offsets():
    total = lambda path: 500
    assert predict_window("open a.py", open_file=None, working_dir="/repo", current_window=None, total_lines=total) == ("a.py", 1, 100)
    assert predict_window("goto 200", open_file="a.py", working_dir="/repo", current_window=None, total_lines=total) == ("a.py", 185, 284)
    assert predict_window("scroll_down", open_file="a.py", working_dir="/repo", current_window=(1, 100), total_lines=total) == ("a.py", 99, 198)


def test_classify_next_action(tmp_path):
    traj = long_traj(tmp_path)
    assert classify_next_action(traj, 1, 8, "open a.py").rereads_target
    assert classify_next_action(traj, 1, 8, "goto 50").rereads_target
    assert not classify_next_action(traj, 1, 8, "goto 250").rereads_target
    assert not classify_next_action(traj, 1, 8, "search_file foo").rereads_target
    assert parse_action("discussion\n```\ngoto 50\n```") == "goto 50"


def test_probe_scoring(tmp_path):
    traj = long_traj(tmp_path)
    span = probe_span(traj, 1, 8)
    assert span == (41, 60)
    truth = traj.step(1).lines
    perfect = "\n".join(f"{n}:line {n}" for n in range(41, 61)) + '\n{"confidence": 90, "would_view_again": false, "reason": "no_reread_needed"}'
    scored = score_recall(perfect, truth, span)
    assert scored["exact_rate"] == 1.0 and scored["confidence"] == 90
    assert score_recall("41:UNKNOWN", truth, span)["exact_rate"] == 0.0


def test_valid_views_keep_other_regions_until_edit(tmp_path):
    steps = [("open a.py", view(1, 100)), ("goto 200", view(185, 284)), ("ls", "x"), ("ls", "y"),
             ("ls", "z"), ("ls", "w"), ("ls", "v"), ("goto 1", view(1, 100)),
             ("edit 5:5\nx\nend_of_edit", view(1, 100) + "\nFile updated."), ("goto 200", view(185, 284))]
    traj = write_traj(tmp_path, steps)
    assert valid_file_views(traj, 8) == {1, 2}
    assert current_file_views(traj, 8) == {"a.py": 2}
    assert 1 in visible_steps(build_condition(traj, 1, 8, "harness_valid_views"))
    assert 1 not in visible_steps(build_condition(traj, 1, 8, "harness_file_memory"))
    assert valid_file_views(traj, 10) == set()
