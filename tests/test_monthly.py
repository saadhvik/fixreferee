"""The monthly job: polite to TLC, unable to approve on an error, and in step with its Terraform."""

import re
from pathlib import Path

from fixreferee.monthly import CLEAN, judge

HANDLER = Path("infra/image/handler.py").read_text("utf-8")
MONTHLY_TF = Path("infra/2-app/monthly.tf").read_text("utf-8")


def test_athena_has_the_columns_the_job_writes() -> None:
    text = Path("infra/2-app/query.tf").read_text("utf-8")
    assert dict(re.findall(r'\["(\w+)", "(\w+)"\]', text)) == CLEAN


def test_tlc_is_asked_once_and_never_again_in_a_run() -> None:
    assert HANDLER.count("urlopen(") == 1
    fetch = MONTHLY_TF.split("Fetch = {")[1].split("IsThereANewFile = {")[0]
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
    assert "COPY referee/judge.py" in docker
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
