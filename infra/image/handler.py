"""The three Lambda steps. Step Functions runs them in order: fetch, detect, judge.

Each one has its own IAM role, so fetch can only add raw files, and judge cannot touch them.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
import urllib.error
import urllib.request
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

from fixreferee import arrivals, monthly

HOST = "https://d37ci6vzurychx.cloudfront.net/trip-data/"
HOME = Path("/opt/fixreferee")
COMPARISONS = ("compared", "replaced", "not_compared")
TMP = Path("/tmp/fixreferee")  # noqa: S108
BUCKET, TABLE = os.environ["BUCKET"], os.environ["TABLE"]
FIRST_MONTH = os.environ[
    "FIRST_MONTH"
]  # Files before this were uploaded by hand, not checked here.
s3 = boto3.client("s3")
table = boto3.resource("dynamodb").Table(TABLE)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def today() -> date:
    return datetime.now(UTC).date()


def raw_files() -> list[str]:
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix="raw/")
    keys = [o["Key"] for p in pages for o in p.get("Contents", [])]
    return sorted(k for k in keys if k.endswith(".parquet"))


def name_of(month: str) -> str:
    return f"yellow_tripdata_{month}.parquet"


def month_of(name: str) -> str:
    return name.removesuffix(".parquet")[-7:]


def without_verdict(held: list[str]) -> str | None:
    """The oldest month this job saved but never finished judging."""
    for key in held:
        month = month_of(key)
        if month >= FIRST_MONTH and "Item" not in table.get_item(
            Key={"month": month, "kind": "verdict"}, ConsistentRead=True
        ):
            return Path(key).name
    return None


def record(month: str, kind: str, body: dict[str, Any]) -> None:
    item = json.loads(json.dumps(body), parse_float=Decimal)
    table.put_item(Item={"month": month, "kind": kind, "recorded_at": now(), **item})


def fresh_folder() -> Path:
    """Lambda can reuse a machine, so start each run with nothing on disk."""
    shutil.rmtree(TMP, ignore_errors=True)
    (TMP / "data").mkdir(parents=True)
    return TMP


def ask(name: str, method: str) -> tuple[bytes, dict[str, Any]]:
    """The only place that contacts TLC. One request, one try."""
    request = urllib.request.Request(  # noqa: S310
        HOST + name, headers={"User-Agent": "fixreferee"}, method=method
    )
    with urllib.request.urlopen(request, timeout=300) as r:  # noqa: S310
        body, h = r.read(), r.headers
    size = int(h.get("Content-Length") or len(body))
    return body, {"last_modified": h.get("Last-Modified", ""), "etag": h.get("ETag", ""),
                  "bytes": size}  # fmt: skip


def saved_as(month: str) -> dict[str, Any] | None:
    """What TLC said about our copy when we saved it, or None if that was never written down."""
    known = json.loads((HOME / "source_manifest.json").read_text("utf-8"))["files"]
    for f in known:
        if f["file"] == name_of(month):
            return dict(f)
    found = table.get_item(Key={"month": month, "kind": "fetch"}, ConsistentRead=True)
    said = dict(found.get("Item", {}))
    # An old "not available" record says nothing about the file we hold now.
    return said if said.get("etag") or (said.get("last_modified") and said.get("bytes")) else None


def note(month: str, body: dict[str, Any]) -> None:
    """Record a comparison if possible. It is never a reason to stop a run."""
    try:
        record(month, "compared", body)
    except Exception as e:
        print(f"Could not record the comparison of {month}: {e}")


def compare(held: list[str], day: date) -> dict[str, Any] | None:
    """Once a calendar month: has TLC changed one file we hold? Nothing is downloaded."""
    chosen, asked_on = held[-1], {"asked_on": day.isoformat()}
    try:
        asked, saved = {}, {}
        for month in held[-arrivals.RECHECK_NEWEST :]:
            found = table.get_item(Key={"month": month, "kind": "compared"}, ConsistentRead=True)
            if "Item" in found:
                asked[month] = found["Item"]["asked_on"]
            if about := saved_as(month):
                saved[month] = about
            else:
                print(f"{month} can't be compared: TLC's details of our copy were not recorded")
        next_one = arrivals.file_to_compare(saved, asked, day)
        if next_one is None:
            return None
        chosen = next_one
        try:
            _, now_there = ask(name_of(chosen), "HEAD")
        except urllib.error.HTTPError as e:
            # We hold this file, so it was published. This is a refusal, or TLC removed it.
            note(chosen, {**asked_on, "result": "refused", "status": e.code})
            return {"did": "refused", "month": chosen, "status": e.code}
        same = arrivals.same_file(saved[chosen], now_there)
        was = {k: saved[chosen].get(k) for k in now_there}
        note(chosen, {**asked_on, "result": "same" if same else "replaced",
                      "saved": was, "now": now_there})  # fmt: skip
        return {"did": "compared" if same else "replaced", "month": chosen}
    except Exception as e:
        # Whatever went wrong, new months still have to load. I am told, and the run goes on.
        why = f"{type(e).__name__}: {e}"[:200]
        note(chosen, {**asked_on, "result": "failed", "why": why})
        return {"did": "not_compared", "month": chosen, "why": why}


def fetch(event: dict[str, Any], context: object) -> dict[str, Any]:
    """Do the next thing, with at most one request to TLC. `did` tells Step Functions what happened.

    It is called again after a pause, until nothing is missing or TLC refuses. The order of the
    rules is explained in arrivals.py."""
    files = raw_files()
    if not files:
        raise RuntimeError("Copy the earlier files into raw/ first. This never downloads history.")
    if waiting := without_verdict(files):
        return {"did": "found", "month": month_of(waiting), "file": waiting}
    held, day = sorted(month_of(f) for f in files), today()
    wanted = arrivals.missing([m for m in held if m >= FIRST_MONTH] or held[-1:], day)
    if not wanted:
        # One comparison a run, even if the last one couldn't be recorded.
        already = event.get("did") in COMPARISONS
        return (None if already else compare(held, day)) or {"did": "nothing"}
    month, name = wanted[0], name_of(wanted[0])
    try:
        body, about = ask(name, "GET")
    except urllib.error.HTTPError as e:
        # TLC's server answers 403 both for a month not published yet and for a refusal, so the two
        # look the same here. Either way: stop, and try again next week.
        record(month, "fetch", {"result": "not available", "status": e.code})
        late = arrivals.is_late(month, day)
        return {"did": "late" if late else "nothing", "month": month, "status": e.code}
    if body[:4] != b"PAR1" or body[-4:] != b"PAR1" or len(body) != about["bytes"]:
        raise RuntimeError(f"{name} is not a complete Parquet file")
    details = {"url": HOST + name, "sha256": hashlib.sha256(body).hexdigest(), **about}
    # Written before the file is saved, so a crash can't leave a file without TLC's details.
    record(month, "fetch", {"result": "saving", **details})
    try:
        s3.put_object(Bucket=BUCKET, Key=f"raw/{name}", Body=body, IfNoneMatch="*",
                      Metadata={"sha256": details["sha256"],
                                "last-modified": about["last_modified"]})  # fmt: skip
    except ClientError as e:
        if e.response["Error"]["Code"] != "PreconditionFailed":
            raise
    record(month, "fetch", {"result": "fetched", **details})
    return {"did": "found", "month": month, "file": name}


def bring(folder: Path, new_file: str, count: int) -> list[Path]:
    """The new file and the ones just before it."""
    held = [k for k in raw_files() if k <= f"raw/{new_file}"][-count:]
    paths = [folder / "data" / Path(k).name for k in held]
    for key, path in zip(held, paths, strict=True):
        s3.download_file(BUCKET, key, str(path))
    return paths


def detect(event: dict[str, Any], context: object) -> dict[str, Any]:
    paths = bring(fresh_folder(), event["file"], 2)
    changes = monthly.detect(paths[0], paths[1])
    body = {"month": event["month"], "compared_with": paths[0].name, "changes": changes}
    s3.put_object(Bucket=BUCKET, Key=f"changes/{event['month']}.json",
                  Body=json.dumps(body, indent=1).encode())  # fmt: skip
    record(event["month"], "changes", {"count": len(changes), "changes": changes[:100]})
    return {"count": len(changes)}


class Memory:
    """The most memory in use during a step. Lambda's own figure also counts copies of files that
    Linux drops when something needs the room, so it can look full when it is not."""

    def __enter__(self) -> Memory:
        self.used, self.free, self.total, self.done = 0, 10**9, 0, threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.done.set()
        self.thread.join()

    def watch(self) -> None:
        while not self.done.is_set():
            lines = Path("/proc/meminfo").read_text("utf-8").splitlines()
            now = {x.split(":")[0]: int(x.split()[1]) // 1024 for x in lines}
            self.total = now["MemTotal"]
            self.free = min(self.free, now["MemAvailable"])
            self.used = max(self.used, now["AnonPages"] + now["Shmem"])
            time.sleep(0.05)

    def found(self) -> dict[str, int]:
        return {"most_used_mb": self.used, "least_available_mb": self.free,
                "machine_mb": self.total}  # fmt: skip


def judge(event: dict[str, Any], context: object) -> dict[str, Any]:
    with Memory() as memory:
        return judge_and_record(event, memory)


def judge_and_record(event: dict[str, Any], memory: Memory) -> dict[str, Any]:
    folder, name = fresh_folder(), event["file"]
    bring(folder, name, 3)
    sql = (HOME / "query.sql").read_text("utf-8")
    result = monthly.judge(sql, folder / "data", name, folder, HOME / "judge.py")
    # A referee that could not finish has not judged the month. Saving that as a verdict would hide
    # the failure, so stop here: the run fails, I am told, and the next run tries this month again.
    for found in result["human"]:
        if found["check"] == "referee_error":
            raise RuntimeError(f"The referee could not finish {event['month']}: {found['why']}")
    trips = monthly.clean(folder / "fix.parquet", name, folder / "clean.parquet")
    s3.upload_file(str(folder / "clean.parquet"), BUCKET,
                   f"clean/month={event['month']}/trips.parquet")  # fmt: skip
    versions = {
        "query_sha256": hashlib.sha256(sql.encode()).hexdigest(),
        "referee_sha256": hashlib.sha256((HOME / "judge.py").read_bytes()).hexdigest(),
        "check_rows_sha256": hashlib.sha256((HOME / "check_rows.py").read_bytes()).hexdigest(),
    }
    body = {**result, "trips": trips, **versions, "memory": memory.found()}
    record(event["month"], "verdict", body)
    return {"verdict": result["verdict"], "trips": trips}
