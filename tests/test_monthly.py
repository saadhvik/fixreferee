"""The monthly job: polite to TLC, unable to approve on an error, and in step with its Terraform."""

import json
import re
from datetime import date
from pathlib import Path

from fixreferee import arrivals
from fixreferee.monthly import CLEAN, MEMORY, judge

HANDLER = Path("infra/image/handler.py").read_text("utf-8")
MONTHLY_TF = Path("infra/2-app/monthly.tf").read_text("utf-8")


def test_athena_has_the_columns_the_job_writes() -> None:
    text = Path("infra/2-app/query.tf").read_text("utf-8")
    assert dict(re.findall(r'\["(\w+)", "(\w+)"\]', text)) == CLEAN


def test_a_refused_request_is_never_tried_again() -> None:
    assert HANDLER.count("urlopen(") == 1
    fetch = MONTHLY_TF.split("Fetch = {")[1].split("WhatHappened = {")[0]
    assert "Retry" not in fetch
    assert "maximum_retry_attempts = 0" in MONTHLY_TF


def test_no_step_can_delete_and_only_fetch_can_add_a_raw_file() -> None:
    assert "Delete" not in MONTHLY_TF
    assert '"s3:*"' not in MONTHLY_TF
    assert re.findall(r"write\s+= \[\"\$\{local.data\}/(\w+)/", MONTHLY_TF) == [
        "raw",
        "changes",
        "clean",
    ]


def test_the_container_holds_the_frozen_referee_and_nothing_secret() -> None:
    docker = Path("infra/image/Dockerfile").read_text("utf-8")
    assert "COPY referee/check_rows.py referee/judge.py" in docker
    assert Path("infra/image/Dockerfile.dockerignore").read_text("utf-8").startswith("*\n")


def test_a_referee_that_breaks_is_never_an_approval(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr("fixreferee.monthly.run_query", lambda *a: tmp_path / "missing.parquet")
    result = judge("", tmp_path, "none.parquet", tmp_path, Path("referee/judge.py"))
    assert result["verdict"] == "NEEDS_HUMAN"


def test_the_budget_comes_before_everything_else() -> None:
    first = Path("infra/1-first/main.tf").read_text("utf-8")
    assert first.count("depends_on") == 2
    assert first.index("aws_budgets_budget") < first.index("aws_ecr_repository")


def test_one_command_can_remove_everything() -> None:
    storage = Path("infra/2-app/storage.tf").read_text("utf-8")
    first = Path("infra/1-first/main.tf").read_text("utf-8")
    assert storage.count('resource "aws_s3_bucket" ') == storage.count("force_destroy = true") == 3
    assert "force_destroy = true" in first
    assert re.search(r"force_delete\s+= true", first)
    script = Path("infra/remove.ps1").read_text("utf-8")
    assert script.index('"2-app" $how') < script.index('"1-first" $how')


def test_a_saved_month_without_a_verdict_comes_before_tlc() -> None:
    fetch = HANDLER.split("def fetch(")[1].split("\ndef ")[0]
    assert fetch.index("without_verdict(files)") < fetch.index("compare(") < fetch.index("ask(")
    assert '"dynamodb:GetItem"' in MONTHLY_TF


def test_a_referee_that_could_not_finish_saves_no_verdict() -> None:
    judge_step = HANDLER.split("def judge_and_record(")[1]
    assert judge_step.index('"referee_error"') < judge_step.index("record(event")


def test_the_job_recovered_from_both_failures() -> None:
    for test in json.loads(Path("results/monthly/resume.json").read_text("utf-8"))["tests"]:
        assert test["first_run"][-1] == "Failed"
        assert not test["verdict_saved_after_first_run"]
        assert "yellow_tripdata_2026-10.parquet" not in test["asked_tlc_for_in_second_run"]
        assert test["verdict"]["verdict"] == "NEEDS_HUMAN"


def test_lambda_has_the_memory_limit_that_was_tested() -> None:
    found = json.loads(Path("results/monthly/memory.json").read_text("utf-8"))
    assert f'QUERY_MEMORY = "{MEMORY}"' in MONTHLY_TF
    assert found["new_limit"] == MEMORY
    assert all(m["same_verdict_as_before"] and m["free_share"] >= 0.15 for m in found["months"])


def test_missing_months_are_asked_for_in_order_and_not_too_soon() -> None:
    held = ["2026-06", "2026-07"]
    assert arrivals.missing(held, date(2026, 12, 14)) == ["2026-08", "2026-09", "2026-10"]
    assert arrivals.missing(held, date(2026, 12, 15))[-1] == "2026-11"
    assert not arrivals.is_late("2026-11", date(2027, 1, 4))
    assert arrivals.is_late("2026-10", date(2027, 1, 4))


def test_an_old_file_is_asked_about_once_a_month() -> None:
    held = ["2026-06", "2026-07"]
    first = arrivals.file_to_compare(held, {}, date(2026, 12, 7))
    assert first is not None
    assert arrivals.file_to_compare(held, {first: "2026-12-07"}, date(2026, 12, 28)) is None
    later = arrivals.file_to_compare(held, {first: "2026-12-07"}, date(2027, 1, 4))
    assert later is not None and later != first


def test_the_late_file_rules_worked_on_real_files() -> None:
    tests = json.loads(Path("results/monthly/catch_up.json").read_text("utf-8"))["tests"]
    killed, behind, replaced, refused, late = (t["runs"] for t in tests)

    def file(month: str) -> str:
        return f"yellow_tripdata_{month}.parquet"

    # The file was saved, its record was not. It is judged, then compared, and never fetched again.
    assert killed[0]["asked_tlc"] == [f"GET {file('2026-10')}"]
    assert killed[1]["steps"][-1] == "Failed"
    after = [x for run in killed[2:] for x in run["asked_tlc"]]
    assert f"GET {file('2026-10')}" not in after and f"HEAD {file('2026-10')}" in after
    assert not [s for run in killed[2:] for s in run["steps"] if "Tell" in s and s != "TellResult"]
    assert killed[2]["verdicts"] == {"2026-10": "NEEDS_HUMAN"}

    first, second = (run["asked_tlc"] for run in behind[:2])
    assert first == [f"GET {file('2026-08')}", f"GET {file('2026-09')}"]  # 2026-10 is not tried.
    assert [x for x in second if "GET" in x] == [
        f"GET {file(m)}" for m in ("2026-09", "2026-10", "2026-11")
    ]
    assert behind[1]["verdicts"]["2026-10"] == "NEEDS_HUMAN"
    assert "TellReplaced" in replaced[0]["steps"]
    assert refused[0]["steps"][-1] == "TellRefused"
    assert refused[0]["asked_tlc"] == [f"GET {file('2026-10')}", f"HEAD {file('2026-09')}"]
    assert late[0]["steps"][-1] == "TellLate"
