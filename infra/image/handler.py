"""The three Lambda steps. Step Functions runs them in order: fetch, detect, judge.

Each one has its own IAM role, so fetch can only add raw files, and judge cannot touch them.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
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


def record(month: str, kind: str, body: dict[str, Any]) -> None:
    item = json.loads(json.dumps(body), parse_float=Decimal)
    table.put_item(Item={"month": month, "kind": kind, "recorded_at": now(), **item})


def fresh_folder() -> Path:
    """Lambda can reuse a machine, so start each run with nothing on disk."""
    shutil.rmtree(TMP, ignore_errors=True)
    (TMP / "data").mkdir(parents=True)
    return TMP


def fetch(event: dict[str, Any], context: object) -> dict[str, Any]:
    """Ask TLC for one file: the month after the newest one held. Never ask twice in a run."""
    held = raw_files()
    if not held:
        raise RuntimeError("Copy the earlier files into raw/ first. This never downloads history.")
    name = name_after(held[-1])
    month = name.removesuffix(".parquet")[-7:]
    request = urllib.request.Request(HOST + name, headers={"User-Agent": "fixreferee"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=300) as r:  # noqa: S310
            body, modified = r.read(), r.headers.get("Last-Modified", "")
    except urllib.error.HTTPError as e:
        # TLC's server answers 403 both for a month not published yet and for a refusal, so the two
        # look the same here. Either way: stop, and try again next month.
        record(month, "fetch", {"result": "not available", "status": e.code})
        return {"new": False, "month": month, "status": e.code}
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
    return {"new": True, "month": month, "file": name}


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


def judge(event: dict[str, Any], context: object) -> dict[str, Any]:
    folder, name = fresh_folder(), event["file"]
    bring(folder, name, 3)
    sql = (HOME / "query.sql").read_text("utf-8")
    result = monthly.judge(sql, folder / "data", name, folder, HOME / "judge.py")
    trips = monthly.clean(folder / "fix.parquet", name, folder / "clean.parquet")
    s3.upload_file(str(folder / "clean.parquet"), BUCKET,
                   f"clean/month={event['month']}/trips.parquet")  # fmt: skip
    versions = {
        "query_sha256": hashlib.sha256(sql.encode()).hexdigest(),
        "referee_sha256": hashlib.sha256((HOME / "judge.py").read_bytes()).hexdigest(),
    }
    record(event["month"], "verdict", {**result, "trips": trips, **versions})
    return {"verdict": result["verdict"], "trips": trips}
