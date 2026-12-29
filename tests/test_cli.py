"""Tests for ai-trace CLI."""
import json
from pathlib import Path

import pytest

from ai_trace import Tracer
from ai_trace.cli import main


def _run(args: list, capsys):
    import sys
    old = sys.argv
    sys.argv = ["ai-trace"] + args
    try:
        main()
    except SystemExit:
        pass
    finally:
        sys.argv = old
    return capsys.readouterr()


def _make_trace(tmp_path, steps=3):
    tracer = Tracer("cli_agent", trace_dir=tmp_path, auto_save=True)
    for i in range(steps):
        with tracer.step(f"step_{i}", idx=i) as s:
            s.log(result=i * 10)
    return tracer


# ── list ──────────────────────────────────────────────────────────────────────

def test_list_empty(tmp_path, capsys):
    out, _ = _run(["--dir", str(tmp_path), "list"], capsys)
    assert "No trace" in out


def test_list_shows_files(tmp_path, capsys):
    _make_trace(tmp_path)
    out, _ = _run(["--dir", str(tmp_path), "list"], capsys)
    assert "cli_agent" in out


# ── view ──────────────────────────────────────────────────────────────────────

def test_view_jsonl(tmp_path, capsys):
    _make_trace(tmp_path)
    files = list(tmp_path.glob("*.jsonl"))
    out, _ = _run(["--dir", str(tmp_path), "view", str(files[0])], capsys)
    assert "step_0" in out
    assert "step_1" in out
    assert "step_2" in out


def test_view_json(tmp_path, capsys):
    tracer = Tracer("j_agent", trace_dir=tmp_path, auto_save=False)
    with tracer.step("alpha") as s:
        s.log(x=99)
    path = tracer.save()
    out, _ = _run(["--dir", str(tmp_path), "view", str(path)], capsys)
    assert "alpha" in out
    assert "99" in out


def test_diff_pairs_repeated_inputs_and_ignores_timestamps(tmp_path, capsys):
    before = tmp_path / "before.jsonl"
    after = tmp_path / "after.json"
    first = {"name": "route", "context": {"id": 1, "tag": "internal"},
             "logs": [{"result": "left", "_t": 1}], "duration_ms": 10}
    other = {"name": "route", "context": {"id": 2}, "outcome": "ok"}
    before.write_text("\n".join(map(json.dumps, [first, other, first, {"name": "cache"}])))
    after.write_text(json.dumps({"steps": [
        {"name": "prepare"},
        dict(first, context={"tag": "internal", "id": 1}, logs=[{"_t": 5, "result": "left"}]),
        dict(first, logs=[{"result": "right"}], duration_ms=13.5),
        dict(other, outcome="error"),
    ]}))

    out, err = _run(["diff", str(before), str(after)], capsys)
    assert not err
    assert 'missing #4 "cache"' in out
    assert 'extra #1 "prepare"' in out
    assert '#3 -> #3 "route": logs changed, 10.00 -> 13.50 ms (+3.50 ms)' in out
    assert '#2 -> #4 "route": outcome changed' in out
    assert out.count("route") == 2
    assert "internal" not in out
    assert "right" not in out


def test_diff_real_trace_and_snapshot_match(tmp_path, capsys):
    trace = _make_trace(tmp_path)
    snapshot = trace.save()
    source = next(tmp_path.glob("*.jsonl"))
    out, err = _run(["diff", str(source), str(snapshot)], capsys)
    assert not err
    assert "No differences" in out


def test_diff_only_timing_changes_and_missing_duration(tmp_path, capsys):
    before = tmp_path / "before.jsonl"
    after = tmp_path / "after.jsonl"
    before.write_text('{"name":"read","duration_ms":2}\n{"name":"save"}\n')
    after.write_text('{"name":"read","duration_ms":0}\n{"name":"save","duration_ms":1}\n')
    out, _ = _run(["diff", str(before), str(after)], capsys)
    assert '"read": 2.00 -> 0.00 ms (-2.00 ms)' in out
    assert '"save": duration unavailable' in out


def test_diff_rejects_malformed_input(tmp_path, capsys, monkeypatch):
    path = tmp_path / "bad.jsonl"
    path.write_text('{"name":"one"}\ninvalid\n')
    monkeypatch.setattr("sys.argv", ["ai-trace", "diff", str(path), str(path)])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert "bad.jsonl" in capsys.readouterr().err


# ── stats ─────────────────────────────────────────────────────────────────────

def test_stats(tmp_path, capsys):
    _make_trace(tmp_path, steps=5)
    out, _ = _run(["--dir", str(tmp_path), "stats"], capsys)
    assert "Steps" in out
    assert "5" in out


def test_stats_empty(tmp_path, capsys):
    out, _ = _run(["--dir", str(tmp_path), "stats"], capsys)
    assert "No trace" in out or "Sessions" in out
