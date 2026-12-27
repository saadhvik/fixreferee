import ast
import json
from pathlib import Path

import pytest

from fixreferee import freeze_referee, judge_all, version2

ANSWERS = ("reference", "version2", "score", "label", "review", "attempts", "changes")


def test_the_referee_imports_nothing_from_this_project() -> None:
    tree = ast.parse(Path("referee/judge.py").read_text("utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert names <= {"__future__", "glob", "json", "os", "re", "sys", "typing", "duckdb"}


def test_no_change_id_date_or_amount_is_written_into_the_referee() -> None:
    text = Path("referee/judge.py").read_text("utf-8")
    for clue in (
        "C0",
        "C1",
        "2022",
        "2023",
        "2025",
        "2026",
        "1.75",
        "1.25",
        "0.75",
        "1.0,",
        "request",
        "HV0",
    ):
        assert clue not in text


def test_only_data_and_outputs_are_mounted(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    class Done:
        stdout = json.dumps({"verdict": "APPROVE", "reject": [], "human": []})

    def fake(command: list[str], **_: object) -> Done:
        seen.extend(command)
        return Done()

    monkeypatch.setattr(judge_all.subprocess, "run", fake)
    judge_all.judge("C01", Path("data/sandbox/fixes/C01_x_1.parquet"))
    mounts = [x for x in seen if x.startswith("type=bind")]
    targets = [m.split("target=")[1] for m in mounts]
    assert all(m.endswith(",readonly") for m in mounts)
    assert all(t.startswith(("/data/", "/in/", "/judge.py")) for t in targets)
    sources = [m.split("source=")[1].split(",target")[0].replace("\\", "/") for m in mounts]
    inside = [s.split("/fixreferee/", 1)[1] for s in sources]
    assert not any(a in s for s in inside for a in ANSWERS)
    assert "type=volume,target=/work" in seen  # Empty scratch space, removed with the container.
    assert "none" in seen and "--read-only" in seen


def test_a_fix_that_cannot_run_is_never_approved(tmp_path: Path) -> None:
    note = tmp_path / "C01_x_1.json"
    for error, expected in (
        ("BinderException: no such column", "REJECT"),
        ("OutOfMemoryException: failed", "NEEDS_HUMAN"),
        ("stopped after 300 seconds", "NEEDS_HUMAN"),
    ):
        note.write_text(json.dumps({"ran": False, "error": error}), "utf-8")
        assert judge_all.verdict(note)["verdict"] == expected


def test_reference_version_2_and_the_referee_have_not_changed_since_their_freeze() -> None:
    assert version2.changed() == []
    assert freeze_referee.changed() == []
