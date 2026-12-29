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
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

from fixreferee import monthly

HOST = "https://d37ci6vzurychx.cloudfront.net/trip-data/"
HOME = Path("/opt/fixreferee")
TMP = Path("/tmp/fixreferee")  # noqa: S108
BUCKET, TABLE = os.environ["BUCKET"], os.environ["TABLE"]
FIRST_MONTH = os.environ[
    "FIRST_MONTH"
]  # Files before this were uploaded by hand, not checked here.
s3 = boto3.client("s3")
table = boto3.resource("dynamodb").Table(TABLE)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def raw_files() -> list[str]:
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix="raw/")
    keys = [o["Key"] for p in pages for o in p.get("Contents", [])]
    return sorted(k for k in keys if k.endswith(".parquet"))


def name_after(name: str) -> str:
    year, month = (int(x) for x in name.removesuffix(".parquet")[-7:].split("-"))
    year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return f"yellow_tripdata_{year}-{month:02d}.parquet"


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


def fetch(event: dict[str, Any], context: object) -> dict[str, Any]:
    """A saved month with no verdict comes first, and TLC is not asked. Otherwise ask TLC for one
    file: the month after the newest one held. Never ask twice in a run."""
    held = raw_files()
    if not held:
        raise RuntimeError("Copy the earlier files into raw/ first. This never downloads history.")
    if waiting := without_verdict(held):
        return {"new": True, "from_tlc": False, "month": month_of(waiting), "file": waiting}
    name = name_after(held[-1])
    month = month_of(name)
    request = urllib.request.Request(HOST + name, headers={"User-Agent": "fixreferee"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=300) as r:  # noqa: S310
            body, modified = r.read(), r.headers.get("Last-Modified", "")
    except urllib.error.HTTPError as e:
        # TLC's server answers 403 both for a month not published yet and for a refusal, so the two
        # look the same here. Either way: stop, and try again next month.
        record(month, "fetch", {"result": "not available", "status": e.code})
        return {"new": False, "from_tlc": True, "month": month, "status": e.code}
    if body[:4] != b"PAR1" or body[-4:] != b"PAR1":
        raise RuntimeError(f"{name} is not a complete Parquet file")
    digest = hashlib.sha256(body).hexdigest()
    try:
        s3.put_object(Bucket=BUCKET, Key=f"raw/{name}", Body=body, IfNoneMatch="*",
                      Metadata={"sha256": digest, "last-modified": modified})  # fmt: skip
    except ClientError as e:
        if e.response["Error"]["Code"] != "PreconditionFailed":
            raise
    record(month, "fetch", {"result": "fetched", "url": HOST + name, "sha256": digest,
                            "bytes": len(body), "last_modified": modified})  # fmt: skip
    return {"new": True, "from_tlc": True, "month": month, "file": name}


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
