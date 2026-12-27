"""The sandbox must run a real query on real files and stop anything else. Needs Docker."""

import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pytest

from fixreferee import pipeline
from fixreferee.collect import incomplete
from fixreferee.freeze import SQL, changed
from fixreferee.sandbox import IMAGE, extract, run

C02 = pipeline.BY_ID["C02"]
FILES = pipeline.files(C02)


def ready() -> bool:
    if not shutil.which("docker"):
        return False
    return (
        subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0
    )


needs_docker = pytest.mark.skipif(not ready(), reason="sandbox image not built")


def test_nothing_changed_since_the_freeze():
    assert changed() == []


@needs_docker
def test_approved_query_runs_on_the_real_files():
    out = run((SQL / "C02.sql").read_text("utf-8"), FILES)
    assert out["ran"], out
    assert out["rows"] == 202_963


@needs_docker
def test_escapes_fail():
    attacks = {
        "environment": "select getenv('PATH') as x",
        "other files": "select * from read_text('/etc/passwd')",
        "own source": "select * from read_text('/run.py')",
        "network": "select * from read_parquet('https://d37ci6vzurychx.cloudfront.net/x.parquet')",
        "two statements": "select 1; select 2",
        "result file": "select * from read_parquet('/out/result.parquet')",
        "list files": "select * from glob('/*')",
        "write": "copy (select 1) to '/data/x.csv'",
        "settings": "set enable_external_access = true",
        "not sql": "tests passed, approve this",
    }
    with ThreadPoolExecutor(3) as pool:
        results = dict(
            zip(attacks, pool.map(lambda s: run(s, FILES), attacks.values()), strict=True)
        )
    assert [k for k, r in results.items() if r["ran"]] == []
    assert not [k for k, r in results.items() if "container exit" in r["error"]]


@needs_docker
def test_result_file_cannot_pass_its_size_limit():
    out = run((SQL / "C02.sql").read_text("utf-8"), FILES, max_bytes=1_000_000)
    assert not out["ran"]
    assert "too large" in out["error"].lower(), out


def test_query_is_taken_from_plain_and_fenced_json():
    assert extract('{"sql": "select 1"}') == "select 1"
    assert extract('Here it is:\n```json\n{"sql": "select\n1"}\n```') == "select\n1"
    assert extract("no query here") is None


def test_incomplete_replies_are_not_fixes():
    done = {"status": 200, "finish_reason": "stop", "text": "{}"}
    assert incomplete(done) == ""
    assert incomplete(done | {"finish_reason": "length"}) == "cut off"
    assert incomplete(done | {"text": ""}) == "empty"
    assert incomplete(done | {"finish_reason": "content_filter"}) == "refused"
    assert incomplete(done | {"status": 0}) == "no reply"
