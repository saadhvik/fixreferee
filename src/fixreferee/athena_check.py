"""Run the analytics SQL in Athena on all 58 months, and compare every table with the CSV files.

Steps, one at a time: `upload`, `run`, `remove`. The copy goes in the Athena results bucket, because
that bucket is private, keeps no old versions and deletes everything after 7 days by itself.
Everything it makes is in its own database, so removing that touches nothing the live job uses.
Writes `results/analytics/athena_check.json`.
"""

from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
import time
import tomllib
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from fixreferee.tables import DICTIONARY as WORDS
from fixreferee.tables import LAYER, MONTHLY, ONCE, OUT, VIEWS, answers, connect, rows, sql
from fixreferee.version2 import TABLES2

RECORD = OUT / "athena_check.json"
DATABASE, GROUP, FOLDER = "fixreferee_check", "fixreferee", "analytics"
MOST_USD = 1.0
# Athena stops any query that reads over 5 GB. fact_bridge reads its input four times, so the same
# SQL runs once for each of these spans. A month missing from the spans would fail the comparison.
WHOLE = (("0000-00", "9999-99"),)
SPANS = {
    "fact_bridge": (("0000-00", "2023-12"), ("2024-01", "2025-12"), ("2026-01", "9999-99")),
}
SMALLEST_BYTES = 10_000_000  # Athena charges for at least 10 MB a query.


def aws(*args: str, text: str | None = None) -> str:
    command = ["aws", *args, "--profile", "fixreferee-admin", "--region", "us-east-1"]
    done = subprocess.run(command, capture_output=True, text=True, input=text, encoding="utf-8")  # noqa: S603
    if done.returncode:
        raise SystemExit(f"aws {' '.join(args[:3])}: {done.stderr.strip()[-600:]}")
    return done.stdout


def bucket() -> str:
    names = json.loads(aws("s3api", "list-buckets", "--query", "Buckets[].Name"))
    return next(str(n) for n in names if n.startswith("fixreferee-athena-"))


def price(name: str) -> float:
    prices = json.loads(Path("results/cost/aws_prices.json").read_text("utf-8"))
    return float(prices[name]["usd"])


def upload() -> None:
    to = f"s3://{bucket()}/{FOLDER}"
    con = connect()
    parts = []
    for month, changes in answers().items():
        parts.append(
            f"""select '{month}' as month, source_row, is_valid, left_out
            from '{(TABLES2 / f"{changes[0]}.parquet").as_posix()}'
            where source_file = 'yellow_tripdata_{month}.parquet'"""
        )
    made = Path(".tmp/approved_answers.parquet")
    made.parent.mkdir(exist_ok=True)
    con.execute(f"copy ({' union all '.join(parts)}) to '{made.as_posix()}' (compression zstd)")
    for path, key in (
        (LAYER / "clean", "clean"),
        (LAYER / "quarantine", "quarantine"),
    ):
        aws("s3", "cp", str(path), f"{to}/{key}/", "--recursive", "--only-show-errors")
    aws("s3", "cp", str(made), f"{to}/approved_answers/part.parquet", "--only-show-errors")
    made.unlink()
    listed = json.loads(aws("s3api", "list-objects-v2", "--bucket", bucket(), "--prefix",
                            f"{FOLDER}/", "--query", "Contents[].[Key,Size]"))  # fmt: skip
    sizes = {k.split("/", 1)[1]: n for k, n in listed}
    for key in ("clean", "quarantine"):
        for p in (LAYER / key).rglob("*.parquet"):
            name = f"{key}/{p.relative_to(LAYER / key).as_posix()}"
            if sizes.get(name) != p.stat().st_size:
                raise SystemExit(f"{name} did not arrive whole")
    print(len(sizes), "files,", f"{sum(sizes.values()):,} bytes")


def query(text: str) -> tuple[str, int]:
    """Run one statement. Returns its id and the bytes it read."""
    ask = {"QueryString": text, "WorkGroup": GROUP, "QueryExecutionContext": {"Database": DATABASE}}
    path = Path(f".tmp/ask-{uuid.uuid4()}.json")
    path.write_text(json.dumps(ask), "utf-8")
    try:
        got = aws(
            "athena", "start-query-execution", "--cli-input-json", f"file://{path.as_posix()}"
        )
    finally:
        path.unlink()
    id_ = json.loads(got)["QueryExecutionId"]
    while True:
        got = aws("athena", "get-query-execution", "--query-execution-id", id_)
        q = json.loads(got)["QueryExecution"]
        if q["Status"]["State"] == "SUCCEEDED":
            return id_, int(q["Statistics"].get("DataScannedInBytes", 0))
        if q["Status"]["State"] in ("FAILED", "CANCELLED"):
            raise SystemExit(f"{q['Status'].get('StateChangeReason')}\n{text[:300]}")
        time.sleep(1)


def bytes_billed(q: dict[str, Any]) -> int:
    n = int(q["Statistics"].get("DataScannedInBytes", 0))
    return max(n, SMALLEST_BYTES) if n else 0


def every_query() -> list[dict[str, Any]]:
    """Every query run in this check's database, failed attempts too, from Athena's own log."""
    ids = json.loads(aws("athena", "list-query-executions", "--work-group", GROUP,
                         "--query", "QueryExecutionIds"))  # fmt: skip
    found = []
    for i in range(0, len(ids), 50):
        got = aws("athena", "batch-get-query-execution", "--query-execution-ids", *ids[i : i + 50])
        found += json.loads(got)["QueryExecutions"]
    return [q for q in found if q["QueryExecutionContext"].get("Database") == DATABASE]


def same(a: str, b: str) -> bool:
    if a == b:
        return True
    try:
        return Decimal(a) == Decimal(b)
    except ArithmeticError:
        return False


def compare(name: str, theirs: list[dict[str, str]], key: list[str]) -> dict[str, int]:
    ours = {tuple(r[k] for k in key): r for r in rows(name)}
    got = {tuple(r[k] for k in key): r for r in theirs}
    if list(theirs[0]) != list(rows(name)[0]):
        raise SystemExit(f"{name}: the columns differ")
    wrong = [
        (k, c, ours[k][c], got[k][c])
        for k in ours.keys() & got.keys()
        for c in ours[k]
        if not same(ours[k][c], got[k][c])
    ]
    for w in wrong[:5]:
        print(name, *w)
    return {
        "rows": len(theirs),
        "values_compared": sum(len(r) for r in theirs),
        "rows_missing_or_extra": len(ours.keys() ^ got.keys()) + len(theirs) - len(got),
        "values_that_differ": len(wrong),
    }


def run() -> None:
    start = time.time()
    home = bucket()
    read = [bytes_billed(q) for q in every_query()]  # Earlier attempts count towards the limit.

    def go(text: str) -> str:
        id_, n = query(text)
        read.append(max(n, SMALLEST_BYTES) if n else 0)
        if sum(read) / 1e12 * price("athena_tb") > MOST_USD / 2:
            raise SystemExit("Stopped: the queries are costing more than expected")
        return id_

    if DATABASE in json.loads(aws("glue", "get-databases", "--query", "DatabaseList[].Name")):
        aws("glue", "delete-database", "--name", DATABASE)
    had_default = "default" in json.loads(
        aws("glue", "get-databases", "--query", "DatabaseList[].Name")
    )
    aws("glue", "create-database", "--database-input", json.dumps({"Name": DATABASE}))
    setup = re.sub(r"--.*", "", sql("0_athena_tables")).replace("BUCKET", home)
    for text in filter(str.strip, setup.split(";")):
        go(text.strip())
    for file in VIEWS:
        go(f"create view {file[2:]} as\n{sql(file)}")
    if not had_default:  # Athena makes an empty one the first time it creates a table.
        aws("glue", "delete-database", "--name", "default")
    keys = {n: d["key"] for n, d in tomllib.loads(WORDS.read_text("utf-8")).items()}
    names = {**{n: n for n in MONTHLY}, **ONCE}
    with ThreadPoolExecutor(4) as pool:
        jobs = [(name, span) for name in names for span in SPANS.get(name, WHOLE)]
        texts = [
            f"select * from (\n{sql(names[name])}\n) where month between '{a}' and '{b}'"
            if name in SPANS
            else sql(names[name])
            for name, (a, b) in jobs
        ]
        ids = list(zip(jobs, pool.map(go, texts), strict=True))
    tables = {}
    got: dict[str, list[dict[str, str]]] = {name: [] for name in names}
    for (name, _), id_ in ids:
        text = aws("s3", "cp", f"s3://{home}/{id_}.csv", "-")
        got[name] += csv.DictReader(io.StringIO(text))
    for name, theirs in got.items():
        tables[name] = compare(name, theirs, keys[name])
        print(name, tables[name], flush=True)
    log = every_query()
    read = [bytes_billed(q) for q in log]
    copied = json.loads(aws("s3api", "list-objects-v2", "--bucket", home, "--prefix",
                            f"{FOLDER}/", "--query", "Contents[].Size"))  # fmt: skip
    usd = {
        "athena": sum(read) / 1e12 * price("athena_tb"),
        "storage_for_a_whole_day": sum(copied) / 1e9 * price("s3_gb_month") / 30,
        # Large files go up in 8 MB parts, and each part is a request.
        "uploads": sum(1 + n // 8_000_000 for n in copied) * price("s3_write"),
    }
    RECORD.write_text(
        json.dumps(
            {
                "run": datetime.now(UTC).isoformat(timespec="seconds"),
                "months": len(rows("dim_month")),
                "bytes_copied": sum(copied),
                "bytes_read_by_athena": sum(read),
                "seconds": round(time.time() - start),
                "tables": tables,
                "all_match": all(
                    not t["values_that_differ"] and not t["rows_missing_or_extra"]
                    for t in tables.values()
                ),
                "usd": {k: round(v, 4) for k, v in usd.items()},
                "usd_total": round(sum(usd.values()), 4),
                "queries_including_failed_attempts": len(log),
                "query_ids": [q["QueryExecutionId"] for q in log],
                "removed": False,
            },
            indent=1,
        )
        + "\n",
        "utf-8",
        newline="\n",
    )
    print(RECORD.read_text("utf-8"))


def left(home: str) -> dict[str, Any]:
    found = aws("s3api", "list-objects-v2", "--bucket", home, "--prefix", f"{FOLDER}/",
                "--query", "length(Contents || `[]`)")  # fmt: skip
    names = json.loads(aws("glue", "get-databases", "--query", "DatabaseList[].Name"))
    return {"files": json.loads(found), "database": DATABASE in names}


def remove() -> None:
    """Delete the copy, the tables, and nothing else."""
    home = bucket()
    aws("s3", "rm", f"s3://{home}/{FOLDER}/", "--recursive", "--only-show-errors")
    names = json.loads(aws("glue", "get-databases", "--query", "DatabaseList[].Name"))
    if DATABASE in names:
        aws("glue", "delete-database", "--name", DATABASE)
    now = left(home)
    print(now)
    if now["files"] or now["database"]:
        raise SystemExit("Something is left")
    if RECORD.exists():
        record = json.loads(RECORD.read_text("utf-8"))
        # The answers Athena saved for these queries, named after them.
        ends = (".csv", ".csv.metadata", ".txt", ".txt.metadata")
        keys = [{"Key": f"{id_}{end}"} for id_ in record["query_ids"] for end in ends]
        path = Path(".tmp/delete.json")
        path.write_text(json.dumps({"Objects": keys, "Quiet": True}), "utf-8")
        aws("s3api", "delete-objects", "--bucket", home, "--delete", f"file://{path.as_posix()}")
        path.unlink()
        record["removed"] = True
        RECORD.write_text(json.dumps(record, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    {"upload": upload, "run": run, "remove": remove}[sys.argv[1]]()
