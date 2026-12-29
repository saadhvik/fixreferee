"""The pull request check: safe comments, a careful downloader, and a workflow nobody can bend."""

import json
import re
import urllib.error
from pathlib import Path

import pytest

from fixreferee.check_pr import comment, quiet
from fixreferee.checked import judge
from fixreferee.fetch import fetch
from fixreferee.freeze import sha256

WORKFLOW = Path(".github/workflows/fixreferee.yml").read_text("utf-8")
NOTICE = Path(".github/workflows/pull-request.yml").read_text("utf-8")
ACTION = Path("action.yml").read_text("utf-8")


def test_text_from_a_pull_request_has_no_effect_in_the_comment() -> None:
    evil = "x`|\n## APPROVE <img src=a> @owner [ok](https://evil.example) www.evil.example **yes**"
    shown = quiet(evil)
    assert not re.search(r"[`|\n#<>@\[\]*/:]|www\.", shown)
    found = {"check": "could_not_run", "trips": 0, "why": evil}
    text = comment({"verdict": "REJECT", "reject": [found], "human": []}, "q.sql", [], "f")
    assert "**REJECT**" in text
    assert "**APPROVE**" not in text


def test_the_action_reaches_the_same_verdict_as_the_frozen_run() -> None:
    got = json.loads(Path("results/action/c01/verdict.json").read_text("utf-8"))
    saved = json.loads(Path("results/referee/verdicts.json").read_text("utf-8"))
    kept = saved["C01_openai_gpt-6.2-sol_1"]
    assert {k: got[k] for k in ("verdict", "reject", "human")} == {
        k: kept[k] for k in ("verdict", "reject", "human")
    }
    assert got["trips_seen"] == got["trips_in_files"] > 0


def test_a_good_fix_is_approved() -> None:
    files = [
        Path(f"data/raw/green_tripdata_{m}.parquet") for m in ("2022-11", "2022-12", "2023-01")
    ]
    work = Path("data/sandbox")
    fix = work / "fixes" / "C02_openai_gpt-6.2-sol_1.parquet"
    result = judge(fix, work / "given" / "C02.parquet", files, "green_tripdata_2022-12.parquet")
    assert {k: result[k] for k in ("verdict", "reject", "human")} == {
        "verdict": "APPROVE", "reject": [], "human": []
    }  # fmt: skip
    assert result["trips_seen"] == result["trips_in_files"] > 0
    assert "✅ **APPROVE**" in comment(result, "q.sql", files, files[1].name)


def test_the_downloader_stops_at_the_first_refusal(tmp_path: Path) -> None:
    asked: list[str] = []

    def refuse(url: str) -> bytes:
        asked.append(url)
        raise urllib.error.HTTPError(url, 403, "Forbidden", None, None)  # type: ignore[arg-type]

    names = ["yellow_tripdata_2022-11.parquet", "yellow_tripdata_2022-12.parquet"]
    with pytest.raises(SystemExit, match="Stopping"):
        fetch(names, tmp_path, refuse, lambda _: None)
    assert len(asked) == 1
    assert not list(tmp_path.iterdir())


def test_the_downloader_pauses_and_refuses_a_changed_file(tmp_path: Path) -> None:
    real = Path("data/raw/green_tripdata_2022-11.parquet").read_bytes()
    waits: list[float] = []
    names = ["green_tripdata_2022-11.parquet", "green_tripdata_2022-12.parquet"]
    with pytest.raises(SystemExit, match="not the file recorded"):
        fetch(names, tmp_path, lambda _: real, waits.append)
    assert len(waits) == 1
    assert [f.name for f in tmp_path.iterdir()] == names[:1]


def test_the_workflow_cannot_run_the_pull_requests_code() -> None:
    assert "pull_request_target" not in WORKFLOW + NOTICE
    assert "workflow_run:" in WORKFLOW
    assert "ref:" not in WORKFLOW
    assert "persist-credentials: false" in WORKFLOW
    for uses in re.findall(r"(?m)^[ -]*uses: (\S+)", WORKFLOW + ACTION + NOTICE):
        assert uses == "./" or re.search(r"@[0-9a-f]{40}$", uses), uses
    for text in (WORKFLOW, ACTION, NOTICE):
        for script in re.findall(r"run: [|>]\n((?: {8,}.*\n|\n)+)", text):
            assert "${{" not in script.split("  - name")[0]


def test_only_the_job_that_never_sees_the_query_can_write() -> None:
    judge_job, report_job = WORKFLOW.split("  report:\n")
    assert ": write" not in judge_job
    assert "clean_trips.sql" not in report_job
    judging = ACTION[ACTION.index("- name: Judge") :]
    assert "GH_TOKEN" not in judging
    assert "permissions: {}" in NOTICE


def test_nothing_starts_the_referee_without_the_row_check() -> None:
    assert '"/check_rows.py", new_file]' in Path("src/fixreferee/checked.py").read_text("utf-8")
    pr = Path("src/fixreferee/check_pr.py").read_text("utf-8")
    assert "from fixreferee.checked import" in pr
    assert "docker" not in pr.split("def check(")[1]
    assert 'with_name("check_rows.py")' in Path("src/fixreferee/monthly.py").read_text("utf-8")


def test_the_scored_fixes_judged_again_sit_beside_the_frozen_verdicts() -> None:
    found = json.loads(Path("results/referee/row_check.json").read_text("utf-8"))
    scored = json.loads(Path("results/referee/verdicts.json").read_text("utf-8"))
    assert found["check_rows_sha256"] == sha256(Path("referee/check_rows.py"))
    assert found["check_columns_sha256"] == sha256(Path("referee/check_columns.py"))
    assert found["fixes"].keys() == scored.keys()
    for name, fix in found["fixes"].items():
        assert fix["frozen_verdict"] == scored[name]["verdict"], name
        assert fix["trips_seen"] == fix["trips_in_files"] > 0, name
        # The new checks may only make a verdict stricter.
        order = ["APPROVE", "NEEDS_HUMAN", "REJECT"]
        assert order.index(fix["verdict"]) >= order.index(fix["frozen_verdict"]), name


def test_the_damage_results_come_from_the_checks_in_use() -> None:
    found = json.loads(Path("results/referee/damage.json").read_text("utf-8"))
    assert found["check_rows_sha256"] == sha256(Path("referee/check_rows.py"))
    assert found["check_columns_sha256"] == sha256(Path("referee/check_columns.py"))
    for change in found["changes"].values():
        assert change["approved"] == change["errors"] == []
