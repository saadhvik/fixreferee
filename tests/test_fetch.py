"""The monthly job's fetch step, with stand-ins for AWS and TLC. Nothing here touches either.

The file bodies are not data. They hold only the letters every Parquet file starts and ends with.
"""

import importlib.util
import io
import json
import re
import sys
import types
import urllib.error
from datetime import UTC, date, datetime
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

NOT_DATA = b"PAR1PAR1"
KNOWN = json.loads(Path("results/phase0/source_manifest.json").read_text("utf-8"))["files"]
OCTOBER, NOVEMBER, DECEMBER = "2026-10", "2026-11", "2026-12"


class ClientError(Exception):
    response = {"Error": {"Code": "PreconditionFailed"}}


class Job:
    """The real handler. `stop_at` crashes it at one write, as a killed Lambda would."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, held: list[str]) -> None:
        self.raw = {f"raw/yellow_tripdata_{m}.parquet" for m in held}
        self.records: dict[tuple[str, str], dict[str, Any]] = {
            (m, "verdict"): {"verdict": "APPROVE"} for m in held
        }
        self.asked: list[str] = []
        self.refuse: set[str] = set()
        self.break_line = False
        self.stop_at = ""
        boto3 = types.SimpleNamespace(
            client=lambda _: self, resource=lambda _: types.SimpleNamespace(Table=lambda _: self)
        )
        errors = types.SimpleNamespace(ClientError=ClientError)
        for name, module in (("boto3", boto3), ("botocore", types.ModuleType("botocore")),
                             ("botocore.exceptions", errors)):  # fmt: skip
            monkeypatch.setitem(sys.modules, name, module)
        for name, value in (("BUCKET", "x"), ("TABLE", "x"), ("FIRST_MONTH", OCTOBER)):
            monkeypatch.setenv(name, value)
        spec = importlib.util.spec_from_file_location("handler", "infra/image/handler.py")
        assert spec and spec.loader
        self.handler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.handler)
        self.handler.HOME = Path("results/phase0")  # The same list of files the container has.
        self.handler.raw_files = lambda: sorted(self.raw)
        self.handler.urllib.request = types.SimpleNamespace(
            Request=lambda url, headers, method: (method, url[-15:-8]), urlopen=self.tlc
        )

    def tlc(self, request: tuple[str, str], timeout: int) -> Any:
        self.asked.append(" ".join(request))
        if self.break_line:
            raise urllib.error.URLError("the line went dead")
        if request[1] in self.refuse:
            raise urllib.error.HTTPError(request[1], 403, "Forbidden", Message(), None)
        answer = io.BytesIO(b"" if request[0] == "HEAD" else NOT_DATA)
        headers = Message()
        known = [f["etag"] for f in KNOWN if f["file"] == f"yellow_tripdata_{request[1]}.parquet"]
        headers["ETag"] = known[0] if known else f"tag of {request[1]}"
        headers["Last-Modified"] = "a date"
        headers["Content-Length"] = str(len(NOT_DATA))
        answer.headers = headers  # type: ignore[attr-defined]
        return answer

    def put_object(self, Key: str, **_: Any) -> None:  # noqa: N803
        self.raw.add(Key)

    def put_item(self, Item: dict[str, Any]) -> None:  # noqa: N803
        if self.stop_at and self.stop_at in (Item.get("result"), Item["kind"]):
            raise KeyboardInterrupt("killed")
        self.records[Item["month"], Item["kind"]] = Item

    def get_item(self, Key: dict[str, str], **_: Any) -> dict[str, Any]:  # noqa: N803
        found = self.records.get((Key["month"], Key["kind"]))
        return {"Item": found} if found else {}

    def run(self, day: str) -> list[str]:
        """One weekly run: fetch, judge and pause, until the steps say stop."""
        self.handler.today = lambda: date.fromisoformat(day)
        event: dict[str, Any] = {}
        did = []
        for _ in range(12):
            event = self.handler.fetch(event, None)
            did.append(event["did"])
            if event["did"] == "found":
                self.records[event["month"], "verdict"] = {"verdict": "APPROVE"}
            elif event["did"] in ("nothing", "late", "refused"):
                return did
        raise AssertionError(f"it never stops: {did}")


@pytest.fixture
def job(monkeypatch: pytest.MonkeyPatch) -> Job:
    return Job(monkeypatch, [OCTOBER])


def crash_while_saving(job: Job) -> None:
    """Killed after November's file was saved, before the last write of its record."""
    job.stop_at = "fetched"
    with pytest.raises(KeyboardInterrupt):
        job.run("2027-01-04")
    job.stop_at = ""
    assert f"raw/yellow_tripdata_{NOVEMBER}.parquet" in job.raw


def later_runs(job: Job) -> list[list[str]]:
    job.refuse = set()
    return [job.run(d) for d in ("2027-01-11", "2027-01-18", "2027-02-08", "2027-03-08")]


def test_a_crash_before_the_record_does_not_stop_later_runs(job: Job) -> None:
    crash_while_saving(job)
    done = [did for run in later_runs(job) for did in run]
    assert "replaced" not in done and "not_compared" not in done
    assert "compared" in done
    assert job.asked.count(f"GET {NOVEMBER}") == 1  # Never downloaded twice.


def test_an_old_not_available_record_is_not_a_replaced_file(job: Job) -> None:
    job.refuse = {NOVEMBER}
    job.run("2026-12-28")
    assert job.records[NOVEMBER, "fetch"]["result"] == "not available"
    job.refuse = set()
    crash_while_saving(job)
    assert "replaced" not in [did for run in later_runs(job) for did in run]


def test_a_file_with_no_details_is_never_compared(job: Job) -> None:
    """The state the old code could leave: a judged file, and no record or an old one."""
    old: list[dict[str, Any]] = [{}, {"result": "not available", "status": 403}]
    for record in old:
        job.asked.clear()
        job.raw = {f"raw/yellow_tripdata_{NOVEMBER}.parquet"}
        job.records = {(NOVEMBER, "verdict"): {"verdict": "APPROVE"}}
        if record:
            job.records[NOVEMBER, "fetch"] = record
        assert job.handler.compare([NOVEMBER], date(2027, 1, 25)) is None
        assert job.asked == []


def test_a_replaced_file_is_still_noticed(job: Job) -> None:
    job.records[NOVEMBER, "fetch"] = {"result": "fetched", "etag": "the first tag"}
    found = job.handler.compare([NOVEMBER], date(2027, 1, 25))
    assert found == {"did": "replaced", "month": NOVEMBER}


def test_a_dead_line_or_a_lost_record_does_not_stop_the_comparison(job: Job) -> None:
    job.stop_at = ""
    job.handler.record = lambda *_: {}["the table is gone"]
    assert job.handler.compare([OCTOBER], date(2027, 1, 25))["did"] == "compared"
    job.break_line = True
    assert job.handler.compare([OCTOBER], date(2027, 1, 25))["did"] == "not_compared"
    # A refusal still ends the run, even if it can't be written down.
    job.break_line, job.refuse = False, {OCTOBER}
    assert job.handler.compare([OCTOBER], date(2027, 1, 25))["did"] == "refused"


def test_a_broken_comparison_does_not_block_a_new_month(job: Job) -> None:
    job.handler.saved_as = lambda month: {}["Item"]
    assert job.run("2027-01-04") == ["found", "not_compared", "nothing"]
    assert f"raw/yellow_tripdata_{NOVEMBER}.parquet" in job.raw
    assert job.run("2027-01-18")[0] == "found"  # December loads too.


def test_a_refused_comparison_does_not_block_a_new_month(job: Job) -> None:
    job.refuse = {OCTOBER}
    assert job.run("2027-01-04") == ["found", "refused"]
    assert job.asked == [f"GET {NOVEMBER}", f"HEAD {OCTOBER}"]  # The refusal ended the run.


def test_no_comparison_while_a_month_is_still_due(job: Job) -> None:
    job.refuse = {DECEMBER}
    assert job.run("2027-01-18") == ["found", "nothing"]
    assert job.asked == [f"GET {NOVEMBER}", f"GET {DECEMBER}"]


def test_one_comparison_a_run_even_if_it_cannot_be_recorded(job: Job) -> None:
    job.handler.note = lambda *_: None
    assert job.run("2026-11-02") == ["compared", "nothing"]  # Nothing is missing yet.
    assert job.asked == [f"HEAD {OCTOBER}"]


def test_nothing_is_asked_after_a_refusal(job: Job) -> None:
    job.refuse = {NOVEMBER}
    assert job.run("2027-01-18") == ["nothing"]
    assert job.asked == [f"GET {NOVEMBER}"]


def watcher() -> Any:
    spec = importlib.util.spec_from_file_location("watch", "infra/image/watch.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_watcher_speaks_up_after_one_missed_monday() -> None:
    say = watcher().say
    last = datetime(2027, 1, 4, 15, 20, tzinfo=UTC)
    noon = {d: say(last, datetime(2027, 1, d, 17, tzinfo=UTC)) for d in range(5, 20)}
    assert all(noon[d] is None for d in range(5, 12))  # Monday the 11th is not over yet.
    assert all("gone quiet" in noon[d][0] for d in range(12, 20))
    assert "4 January 2027, 8 days ago" in noon[12][1]
    assert "ALERT" in say(None, last)[0]


def test_the_monthly_email_is_sent_only_when_all_is_well() -> None:
    say = watcher().say
    first = datetime(2027, 2, 1, 17, tzinfo=UTC)
    assert say(datetime(2027, 1, 25, 15, 20, tzinfo=UTC), first)[0] == "FixReferee: still running"
    assert "ALERT" in say(datetime(2027, 1, 18, 15, 20, tzinfo=UTC), first)[0]


def test_the_watcher_says_so_when_it_cannot_look(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    fake = types.SimpleNamespace(
        list_executions=lambda **_: {}["denied"],
        publish=lambda **k: sent.append(k["Subject"]),
    )
    monkeypatch.setitem(sys.modules, "boto3", types.SimpleNamespace(client=lambda _: fake))
    monkeypatch.setenv("JOB", "x")
    monkeypatch.setenv("TOPIC", "x")
    watcher().watch({}, None)
    assert sent == ["FixReferee: ALERT, the watcher could not look"]


def test_the_watcher_can_only_look_and_send_an_email() -> None:
    allowed = Path("infra/2-app/watch.tf").read_text("utf-8")
    policy = allowed.split('data "aws_iam_policy_document" "watch" {')[1].split("\nresource")[0]
    actions = set(re.findall(r'"(\w+:\w+)"', policy))
    assert actions == {"states:ListExecutions", "sns:Publish",
                       "logs:CreateLogStream", "logs:PutLogEvents"}  # fmt: skip
