import json
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

import log_metrics

HEADER = "---\nharness: {h}\nstarted: 2026-10-04T14:00:00+00:00\n---\n"


def _local(day: str, hm: str) -> datetime:
    return datetime.fromisoformat(f"{day}T{hm}:00").astimezone()


def _iso(day: str, hm: str) -> str:
    return (
        _local(day, hm).astimezone(log_metrics.UTC).isoformat().replace("+00:00", "Z")
    )


def test_heading_accepts_en_dash_and_hyphen_and_rejects_no_window():
    # Arrange
    en_dash = "## Pre-flight — claude-code (2026-10-04 14:02–14:09)\n"
    hyphen = "## Pre-flight — claude-code (2026-10-04 14:02-14:09)\n"
    no_window = "## Pre-flight — claude-code\n"

    # Act
    a = log_metrics.parse_stages(en_dash)
    b = log_metrics.parse_stages(hyphen)
    none = log_metrics.parse_stages(no_window)

    # Assert
    assert len(a) == len(b) == 1
    assert none == []


def test_midnight_rollover_is_twenty_minutes():
    # Arrange
    heading = "## X — opencode (2026-10-04 23:50–00:10)\n"

    # Act
    (stage,) = log_metrics.parse_stages(heading)

    # Assert
    assert stage.minutes == 20
    assert stage.end.day == 5


def test_window_includes_whole_closing_minute():
    # Arrange
    heading = "## X — opencode (2026-10-04 14:00–14:09)\n"

    # Act
    (stage,) = log_metrics.parse_stages(heading)

    # Assert
    assert stage.start <= _local("2026-10-04", "14:09").replace(second=45) <= stage.end


def test_project_dir_encoder():
    # Arrange
    cwd = "/a/.b_c"

    # Act
    encoded = log_metrics.encode_project_dir(cwd)

    # Assert
    assert encoded == "-a--b-c"


def _record(mid: str, ts: str, inp: int, out: int) -> str:
    usage = {
        "input_tokens": inp,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
        "output_tokens": out,
    }
    return json.dumps(
        {"type": "assistant", "timestamp": ts, "message": {"id": mid, "usage": usage}}
    )


def test_claude_dedupes_message_id_excludes_outside_and_includes_subagent(
    tmp_path: Path,
):
    # Arrange
    inside = _iso("2026-10-04", "14:05")
    outside = _iso("2026-10-04", "15:30")
    main = tmp_path / "s1.jsonl"
    main.write_text(
        "\n".join(
            [
                _record("m1", inside, 10, 5),
                _record("m1", inside, 10, 5),
                _record("m1", inside, 10, 5),
                _record("m2", outside, 100, 100),
            ]
        )
    )
    sub = tmp_path / "s1" / "subagents"
    sub.mkdir(parents=True)
    (sub / "agent-a.jsonl").write_text(_record("m3", inside, 7, 3))
    (stage,) = log_metrics.parse_stages("## X — claude-code (2026-10-04 14:00–14:10)\n")

    # Act
    total, out, _ = log_metrics.claude_usage([main, *sub.glob("*.jsonl")], stage)

    # Assert
    assert (total, out) == (15 + 10, 5 + 3)


def _opencode_db(
    path: Path, rows: list[tuple[str, str, str | None, int, dict]]
) -> None:
    c = sqlite3.connect(path)
    c.execute(
        "create table session (id text, directory text, parent_id text, time_created int, time_updated int)"
    )
    c.execute(
        "create table message (id text, session_id text, time_created int, data text)"
    )
    sess = {"top": ("/repo", None), "child": ("/repo", "top")}

    def ms(day: str, hm: str) -> int:
        return int(_local(day, hm).timestamp() * 1000)

    for sid, (d, p) in sess.items():
        c.execute(
            "insert into session values (?,?,?,?,?)",
            (sid, d, p, ms("2026-10-04", "13:00"), ms("2026-10-04", "16:00")),
        )
    for mid, sid, _x, t, tok in rows:
        data = json.dumps(
            {
                "role": "assistant",
                "cost": tok["cost"],
                "time": {"created": t},
                "tokens": {
                    "input": tok["i"],
                    "output": tok["o"],
                    "reasoning": 0,
                    "cache": {"read": 0, "write": 0},
                },
            }
        )
        c.execute("insert into message values (?,?,?,?)", (mid, sid, t, data))
    c.commit()
    c.close()


def test_opencode_includes_child_excludes_outside(tmp_path: Path):
    # Arrange
    def ms(hm: str) -> int:
        return int(_local("2026-10-04", hm).timestamp() * 1000)

    db = tmp_path / "o.db"
    _opencode_db(
        db,
        [
            ("a", "top", None, ms("14:05"), {"i": 10, "o": 5, "cost": 0.5}),
            ("b", "child", None, ms("14:06"), {"i": 4, "o": 1, "cost": 0.25}),
            ("c", "top", None, ms("15:30"), {"i": 99, "o": 99, "cost": 9.0}),
        ],
    )
    (stage,) = log_metrics.parse_stages("## X — opencode (2026-10-04 14:00–14:10)\n")

    # Act
    total, out, cost = log_metrics.opencode_usage(db, "/repo", stage, None)

    # Assert
    assert (total, out, cost) == (20, 6, 0.75)


def test_existing_metrics_row_kept_and_repeated_stage_gets_own_row(tmp_path: Path):
    # Arrange
    log = tmp_path / "l.md"
    log.write_text(
        HEADER.format(h="claude-code") + "## A — claude-code (2026-10-04 14:00–14:05)\n"
        "\n## Metrics\n\n| Stage | Minutes | Tokens (all) | Output tokens | Cost |\n|---|---|---|---|---|\n"
        "| A — claude-code (2026-10-04 14:00–14:05) | 5 | 1 | 1 | n/a |\n"
        "\n## A — claude-code (2026-10-05 10:00–10:05)\n"
    )

    # Act
    rows = log_metrics.existing_rows(log.read_text())
    pending = log_metrics.pending_stages(log.read_text())

    # Assert
    assert len(rows) == 1
    assert len(pending) == 1
    assert pending[0].heading.endswith("2026-10-05 10:00–10:05)")


def test_a_stage_repeated_under_one_heading_name_writes_a_row_for_each(
    tmp_path: Path,
):
    # Arrange
    log = tmp_path / "l.md"
    log.write_text(
        HEADER.format(h="copilot")
        + "## Pre-flight — copilot (2026-10-04 14:00–14:05)\n"
        "## Pre-flight — copilot (2026-10-05 10:00–10:05)\n"
    )

    # Act
    log_metrics.main([str(log)])

    # Assert
    assert log.read_text().count("n/a | n/a | n/a") == 2


def test_missing_header_exits_zero(tmp_path: Path, capsys):
    # Arrange
    log = tmp_path / "l.md"
    log.write_text("# no header\n")

    # Act
    exit_code = log_metrics.main([str(log)])

    # Assert
    assert exit_code == 0
    assert "metrics skipped" in capsys.readouterr().out


def test_records_without_message_id_are_all_counted(tmp_path: Path):
    # Arrange
    ts = _iso("2026-10-04", "14:05")
    usage = {"input_tokens": 3, "output_tokens": 1}
    rec = json.dumps(
        {"type": "assistant", "timestamp": ts, "message": {"usage": usage}}
    )
    f = tmp_path / "s.jsonl"
    f.write_text(rec + "\n" + rec)
    (stage,) = log_metrics.parse_stages("## X — claude-code (2026-10-04 14:00–14:10)\n")

    # Act
    total, _, _ = log_metrics.claude_usage([f], stage)

    # Assert
    assert total == 8


def test_metrics_heading_at_end_without_newline_is_replaced_once():
    # Arrange
    text = "## A — copilot (2026-10-04 14:00–14:05)\n\n## Metrics"

    # Act
    stripped = log_metrics.METRICS_RE.sub("", text)

    # Assert
    assert stripped.count("## Metrics") == 0


def test_stage_from_another_harness_is_not_read_from_this_harness_records(
    tmp_path: Path,
):
    # Arrange
    log = tmp_path / "l.md"
    log.write_text(
        HEADER.format(h="opencode") + "## A — copilot (2026-10-04 14:00–14:05)\n"
    )

    # Act
    exit_code = log_metrics.main([str(log)])

    # Assert
    assert exit_code == 0
    assert "| 5 | n/a | n/a | n/a |" in log.read_text()


def test_rerun_does_not_repeat_session_line(tmp_path: Path):
    # Arrange
    log = tmp_path / "l.md"
    text = HEADER.format(h="opencode") + "## A — copilot (2026-10-04 14:00–14:05)\n"
    log.write_text(text)
    log_metrics.write_metrics(log, text, ["| row |"], "s1")

    # Act
    log_metrics.write_metrics(log, log.read_text(), ["| row2 |"], "s1")

    # Assert
    assert log.read_text().count("Session: s1") == 1


def test_antigravity_header_and_stage_write_na_usage_row(tmp_path: Path):
    """An antigravity run log is accepted as a known harness and writes n/a token columns."""
    # Arrange
    log = tmp_path / "l.md"
    log.write_text(
        HEADER.format(h="antigravity")
        + "## Pre-flight — antigravity (2026-10-04 14:00–14:05)\n"
    )

    # Act
    exit_code = log_metrics.main([str(log)])

    # Assert
    assert exit_code == 0
    assert (
        "| Pre-flight — antigravity (2026-10-04 14:00–14:05) | 5 | n/a | n/a | n/a |"
        in log.read_text()
    )


def test_an_unreadable_stage_gets_na_and_the_other_stages_keep_numbers(
    tmp_path: Path, monkeypatch, capsys
):
    """A missing Claude transcript must not wipe the OpenCode stage's numbers."""

    # Arrange
    def ms(hm: str) -> int:
        return int(_local("2026-10-04", hm).timestamp() * 1000)

    db = tmp_path / "o.db"
    _opencode_db(db, [("a", "top", None, ms("14:05"), {"i": 10, "o": 5, "cost": 0.5})])
    monkeypatch.setattr(log_metrics, "OPENCODE_DB", db)
    monkeypatch.setattr(log_metrics, "CLAUDE_PROJECTS", tmp_path / "no-transcripts")
    log = tmp_path / "l.md"
    log.write_text(
        HEADER.format(h="opencode")
        + "## A — claude-code (2026-10-04 14:00–14:10)\n"
        + "## B — opencode (2026-10-04 14:00–14:10)\n"
    )

    # Act
    exit_code = log_metrics.main([str(log), "--session", "top"])

    # Assert
    text = log.read_text()
    assert exit_code == 0
    assert "| A — claude-code (2026-10-04 14:00–14:10) | 10 | n/a | n/a | n/a |" in text
    assert "| B — opencode (2026-10-04 14:00–14:10) | 10 | 15 | 5 | 0.5000 |" in text
    assert "metrics n/a for A — claude-code" in capsys.readouterr().out


def test_claude_stages_get_na_rows_when_no_transcript_is_found(
    tmp_path: Path, monkeypatch, capsys
):
    """Without --session the transcript is searched for; not finding one must not skip the run."""
    # Arrange
    empty = tmp_path / "projects"
    empty.mkdir()
    monkeypatch.setattr(log_metrics, "CLAUDE_PROJECTS", empty)
    log = tmp_path / "l.md"
    log.write_text(
        HEADER.format(h="claude-code")
        + "## A — claude-code (2026-10-04 14:00–14:10)\n"
        + "## B — claude-code (2026-10-04 14:10–14:20)\n"
    )

    # Act
    exit_code = log_metrics.main([str(log)])

    # Assert
    text = log.read_text()
    out = capsys.readouterr().out
    assert exit_code == 0
    assert "| A — claude-code (2026-10-04 14:00–14:10) | 10 | n/a | n/a | n/a |" in text
    assert "| B — claude-code (2026-10-04 14:10–14:20) | 10 | n/a | n/a | n/a |" in text
    assert out.count("LookupError") == 2


def test_a_failed_claude_row_is_retried_and_replaced_in_place(
    tmp_path: Path, monkeypatch
):
    """An n/a row from an unreadable transcript must not stop a later run filling it in."""
    # Arrange
    heading = "A — claude-code (2026-10-04 14:00–14:10)"
    projects = tmp_path / "projects"
    transcripts = projects / log_metrics.encode_project_dir(str(Path.cwd()))
    transcripts.mkdir(parents=True)
    (transcripts / "s1.jsonl").write_text(
        _record("m1", _iso("2026-10-04", "14:05"), 10, 5)
    )
    monkeypatch.setattr(log_metrics, "CLAUDE_PROJECTS", projects)
    log = tmp_path / "l.md"
    log.write_text(
        HEADER.format(h="claude-code")
        + f"## {heading}\n"
        + "## C — copilot (2026-10-04 14:10–14:20)\n"
        + "\n## Metrics\n\n"
        + log_metrics.TABLE_HEAD
        + f"| {heading} | 10 | n/a | n/a | n/a |\n"
        + "| C — copilot (2026-10-04 14:10–14:20) | 10 | n/a | n/a | n/a |\n"
    )

    # Act
    log_metrics.main([str(log), "--session", "s1"])

    # Assert
    text = log.read_text()
    assert f"| {heading} | 10 | 15 | 5 | n/a |" in text
    assert text.count(f"| {heading} |") == 1
    assert "| C — copilot (2026-10-04 14:10–14:20) | 10 | n/a | n/a | n/a |" in text


def test_a_claude_window_with_no_messages_is_unreadable_not_zero(tmp_path: Path):
    """Records with nothing in the stage's window belong to another session; zero would be a lie."""
    # Arrange
    transcript = tmp_path / "s2.jsonl"
    transcript.write_text(_record("m1", _iso("2026-10-05", "09:00"), 10, 5))
    (stage,) = log_metrics.parse_stages("## X — claude-code (2026-10-04 14:00–14:10)\n")

    # Act + Assert
    with pytest.raises(LookupError, match="no assistant message in the window"):
        log_metrics.claude_usage([transcript], stage)


def test_an_opencode_window_with_no_messages_is_unreadable_not_zero(tmp_path: Path):
    """A --session that names the wrong OpenCode session must give n/a, not zero tokens."""
    # Arrange
    outside = int(_local("2026-10-04", "15:30").timestamp() * 1000)
    db = tmp_path / "o.db"
    _opencode_db(db, [("a", "top", None, outside, {"i": 10, "o": 5, "cost": 0.5})])
    (stage,) = log_metrics.parse_stages("## X — opencode (2026-10-04 14:00–14:10)\n")

    # Act + Assert
    with pytest.raises(LookupError, match="no assistant message in the window"):
        log_metrics.opencode_usage(db, "/repo", stage, "top")


def test_a_retry_from_a_later_session_keeps_the_na_row_and_stays_retryable(
    tmp_path: Path, monkeypatch
):
    """A retry that reads a later session's transcript once turned n/a into a final 0."""
    # Arrange
    heading = "A — claude-code (2026-10-04 14:00–14:10)"
    na_row = f"| {heading} | 10 | n/a | n/a | n/a |"
    projects = tmp_path / "projects"
    transcripts = projects / log_metrics.encode_project_dir(str(Path.cwd()))
    transcripts.mkdir(parents=True)
    (transcripts / "s2.jsonl").write_text(
        _record("m2", _iso("2026-10-05", "09:00"), 99, 9)
    )
    monkeypatch.setattr(log_metrics, "CLAUDE_PROJECTS", projects)
    log = tmp_path / "l.md"
    log.write_text(
        HEADER.format(h="claude-code")
        + f"## {heading}\n"
        + "\n## Metrics\n\n"
        + log_metrics.TABLE_HEAD
        + na_row
        + "\n"
    )

    # Act
    log_metrics.main([str(log), "--session", "s2"])

    # Assert
    text = log.read_text()
    assert na_row in text
    assert text.count(f"| {heading} |") == 1
    assert [s.heading for s in log_metrics.pending_stages(text)] == [heading]
