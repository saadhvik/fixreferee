"""Try the monthly steps on real files already on this computer. Contacts neither AWS nor TLC.

`backtest` compares every yellow file with the one before it and asks which known changes the
detector lists. The thresholds were not tuned on this, but the changes were already known when the
detector was written, so it is a check, not a test. `rehearse` runs detect and judge in the real
container with Lambda's limits. `history` runs the same query over the earlier 2026 months, so
Athena can show a trend, and leaves out any month the query does not get right.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from fixreferee.monthly import clean, detect, judge

RAW = Path("data/raw")
OUT = Path("results/monthly")
IMAGE = "fixreferee-monthly"
MEMORY_MB, CPUS = 3008, 1.7  # Lambda gives about 1.7 processors at this memory size.
# What must be listed, in the month the change began, to count as found.
WANTED = {
    "C01": "improvement_surcharge = 1",
    "C03": "RatecodeID: DOUBLE to BIGINT",
    "C04": "airport_fee to Airport_fee",
    "C05": "airport_fee is 1.75, among trips that pay it",
    "C06": "vendor 7",
    "C07": "cbd_congestion_fee",
    "C09": "airport_fee is 2.00, among trips that pay it",
    "C10": "request_source",
    "C11": "ratecodeid = 99",
    "C12": "request_source = HV0005",
}

QUERY = Path("results/reference/sql/C12.sql")
REFEREE = Path("referee/judge.py")
CLEAN_DIR = Path("data/clean")
# request_source began in this file. The query names that column, so an earlier month is read
# together with this file, which leaves the column empty for the earlier trips.
FIRST_WITH_SOURCE = "2026-06"
# The approved answers for each month. January 2026 was in no test case, so it has none.
APPROVED = {"2026-02": "C09", "2026-03": "C09", "2026-04": "C09", "2026-05": "C10",
            "2026-06": "C10", "2026-07": "C12", "2026-08": "C12", "2026-09": "C12"}  # fmt: skip


def save(name: str, body: dict[str, Any]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(body, indent=1) + "\n", "utf-8", newline="\n")


def backtest() -> None:
    files = sorted(RAW.glob("yellow_tripdata_*.parquet"))
    with ThreadPoolExecutor(3) as pool:
        found = list(pool.map(detect, files, files[1:]))
    months = {f.stem[-7:]: r for f, r in zip(files[1:], found, strict=True)}
    known = {c["id"]: c for c in json.loads(Path("results/phase0/real_changes.json").read_text())}
    changes = []
    for id_, want in WANTED.items():
        month = known[id_]["month"]
        seen = [f"vendor {x['vendor']}" if want == "vendor 7" and "vendor" in x else x["what"]
                for x in months[month]]  # fmt: skip
        changes.append({"id": id_, "month": month, "looked_for": want, "found": want in seen})
    save("backtest.json", {
        "months": len(months),
        "months_with_nothing_listed": sum(not r for r in months.values()),
        "known_changes": len(changes),
        "known_changes_found": sum(c["found"] for c in changes),
        "changes": changes,
        "listed": {m: r for m, r in months.items() if r},
    })  # fmt: skip


def rehearse() -> None:
    newest = max(RAW.glob("yellow_tripdata_*.parquet")).name
    here = Path.cwd().as_posix()
    volume = "fixreferee-rehearsal"
    command = ["docker", "run", "--rm", "--network", "none", "--read-only",
               "--memory", f"{MEMORY_MB}m", "--memory-swap", f"{MEMORY_MB}m", "--cpus", str(CPUS),
               "--volume", f"{volume}:/tmp",
               "--mount", f"type=bind,source={here}/data/raw,target=/bucket/raw,readonly",
               "--mount", f"type=bind,source={here}/infra/image/rehearse.py,"
                          "target=/var/task/rehearse.py,readonly",
               "--env", "BUCKET=x", "--env", "TABLE=x", "--env", "AWS_DEFAULT_REGION=us-east-1",
               "--env", "QUERY_MEMORY=2000MB", "--entrypoint", "python", IMAGE,
               "/var/task/rehearse.py", newest]  # fmt: skip
    try:
        done = subprocess.run(command, capture_output=True, text=True, check=True, timeout=600)  # noqa: S603
    finally:
        subprocess.run(["docker", "volume", "rm", "-f", volume], capture_output=True)  # noqa: S603, S607
    size = subprocess.run(  # noqa: S603
        ["docker", "image", "inspect", IMAGE, "--format", "{{.Size}}"],  # noqa: S607
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    limits = {"memory_mb": MEMORY_MB, "cpus": CPUS, "image_bytes": int(size.stdout)}
    save("rehearsal.json", {"limits": limits, **json.loads(done.stdout)})


def one_month(month: str) -> dict[str, Any]:
    """One month: the query's answer, the referee's verdict and the match with approved answers."""
    names = sorted(p.name for p in RAW.glob("yellow_tripdata_*.parquet"))
    new = f"yellow_tripdata_{month}.parquet"
    at = names.index(new)
    window = set(names[at - 2 : at + 1])
    if month < FIRST_WITH_SOURCE:
        window.add(f"yellow_tripdata_{FIRST_WITH_SOURCE}.parquet")
    work = Path(tempfile.mkdtemp(dir=CLEAN_DIR))
    try:
        (work / "data").mkdir()
        for n in window:
            os.link(RAW / n, work / "data" / n)
        result = judge(QUERY.read_text("utf-8"), work / "data", new, work, REFEREE)
        out = CLEAN_DIR / f"{month}.parquet"
        trips = clean(work / "fix.parquet", new, out)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    con = duckdb.connect()

    def one(sql: str) -> list[Any]:
        row = con.execute(sql).fetchone()
        assert row is not None  # noqa: S101
        return list(row)

    mine = f"read_parquet('{out.as_posix()}')"
    invalid, money, genuine = one(
        "select count(*) filter (not is_valid), "  # noqa: S608
        "round(coalesce(sum(total_amount) filter (not is_valid), 0), 2), count(*) filter (not "
        f"is_valid and abs(total_amount - fare_parts_clean) < 0.005) from {mine}"
    )
    source = one(f"select count(*) from read_parquet('{(RAW / new).as_posix()}')")[0]  # noqa: S608
    body = {"trips": trips, "trips_in_tlc_file": source, "marked_invalid": invalid,
            "net_total_marked_invalid": money, "marked_invalid_but_total_adds_up": genuine,
            **result, "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}  # fmt: skip
    if case := APPROVED.get(month):
        theirs = f"read_parquet('data/reference/{case}.parquet')"
        paired, differ = one(
            "select count(*), count(*) filter (not left_out and (m.is_valid is distinct from "  # noqa: S608
            "r.is_valid or coalesce(abs(m.fare_parts_clean - r.fare_parts_clean) >= 0.005, "
            "(m.fare_parts_clean is null) <> (r.fare_parts_clean is null)))) "
            f"from {mine} m join {theirs} r on m.file_row_number = r.source_row "
            f"where r.source_file like '%{new}'"
        )
        body["approved_answers"] = {"case": case, "trips_compared": paired, "different": differ}
    why = []
    if trips != source:
        why.append("it does not return every trip in TLC's file")
    if result["reject"]:
        why.append("the referee rejects it: " + "; ".join(r["why"] for r in result["reject"]))
    if any(r["check"] == "referee_error" for r in result["human"]):
        why.append("the referee could not finish")
    if case and (body["approved_answers"]["different"] or paired != trips):
        why.append(f"it differs from the approved {case} answers")
    return {"month": month, "used": not why, "why_left_out": why, **body}


def history() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    months = [f"2026-{m:02d}" for m in range(1, 10)]
    # One at a time, each in a fresh process, because a month can need 2 GB of memory.
    with ProcessPoolExecutor(1, max_tasks_per_child=1) as pool:
        found = list(pool.map(one_month, months))
    save("history.json", {
        "query": QUERY.as_posix(),
        "query_sha256": hashlib.sha256(QUERY.read_bytes()).hexdigest(),
        "referee_sha256": hashlib.sha256(REFEREE.read_bytes()).hexdigest(),
        "months": found,
    })  # fmt: skip


TOTALS = (
    "count(*) as trips, count(*) filter (where not is_valid) as marked_invalid, "
    "round(sum(total_amount), 2) as total_usd, round(sum(total_amount) filter "
    "(where not is_valid), 2) as marked_invalid_usd, "
    "count(*) filter (where vendorid = 6 and not is_valid) as vendor_6_marked_invalid"
)


def aws(*args: str) -> Any:
    """Read from AWS with the command line tool, signed in through the environment."""
    done = subprocess.run(  # noqa: S603
        [os.environ["AWS_CLI"], *args, "--output", "json", "--region", "us-east-1"],
        capture_output=True, text=True, check=True, timeout=120,
    )  # fmt: skip
    return json.loads(done.stdout)


def first_run(execution: str, query_id: str) -> None:
    """Compare the first run in AWS with this computer: the file, the verdict and the totals."""
    month = "2026-10"
    run = aws("stepfunctions", "describe-execution", "--execution-arn", execution)
    key = {"month": {"S": month}}
    records = {}
    for kind in ("fetch", "changes", "verdict"):
        item = aws("dynamodb", "get-item", "--table-name", "fixreferee-records",
                   "--key", json.dumps({**key, "kind": {"S": kind}}))["Item"]  # fmt: skip
        records[kind] = plain(item)
    rehearsal = json.loads((OUT / "rehearsal.json").read_text("utf-8"))
    was = {r["kind"]: r for r in rehearsal["records"]}
    same = ("verdict", "reject", "human", "trips", "query_sha256", "referee_sha256")
    raw = RAW / f"yellow_tripdata_{month}.parquet"
    query = aws("athena", "get-query-execution", "--query-execution-id", query_id)
    rows = aws("athena", "get-query-results", "--query-execution-id", query_id)
    head, values = [[c["VarCharValue"] for c in r["Data"]] for r in rows["ResultSet"]["Rows"]]
    athena = dict(zip(head, (float(v) for v in values), strict=True))
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    one_month(month)
    con = duckdb.connect()
    row = con.execute(f"select {TOTALS} from '{(CLEAN_DIR / month).as_posix()}.parquet'").fetchone()  # noqa: S608
    assert row is not None  # noqa: S101
    local = dict(zip(head, (float(v) for v in row), strict=True))
    memory = {}
    for step in ("fetch", "detect", "judge"):
        group = f"/aws/lambda/fixreferee-{step}"
        events = aws("logs", "filter-log-events", "--log-group-name", group,
                     "--filter-pattern", "REPORT")["events"]  # fmt: skip
        words = events[0]["message"].split()
        memory[step] = {
            "billed_seconds": int(words[words.index("Billed") + 2]) / 1000,
            "memory_mb": int(words[words.index("Size:") + 1]),
            "most_memory_used_mb": int(words[words.index("Used:") + 1]),
        }
    save("first_run.json", {
        "month": month,
        "status": run["status"],
        "started": run["startDate"],
        "finished": run["stopDate"],
        "records": records,
        "steps": memory,
        "file_matches_mine": records["fetch"]["sha256"]
        == hashlib.sha256(raw.read_bytes()).hexdigest(),
        "verdict_matches_rehearsal": all(records["verdict"][k] == was["verdict"][k] for k in same)
        and records["changes"]["changes"] == was["changes"]["changes"],
        "athena": {
            "query": query["QueryExecution"]["Query"],
            "bytes_read": query["QueryExecution"]["Statistics"]["DataScannedInBytes"],
            "answer": athena,
            "this_computer": local,
            "matches": athena == local,
        },
    })  # fmt: skip


TREND = (
    "select month, count(*) as trips, count(*) filter (where not is_valid) as marked_invalid, "
    "round(sum(total_amount) filter (where not is_valid), 2) as marked_invalid_usd "
    "from clean_trips where month between '2026-01' and '2026-10' group by month order by month"
)


def live(site: str) -> None:
    """What is running in AWS now, and whether every month in Athena matches this computer."""
    query = aws("athena", "start-query-execution", "--work-group", "fixreferee",
                "--query-execution-context", "Database=fixreferee",
                "--query-string", TREND)["QueryExecutionId"]  # fmt: skip
    for _ in range(30):
        ran = aws("athena", "get-query-execution", "--query-execution-id", query)["QueryExecution"]
        if ran["Status"]["State"] not in ("QUEUED", "RUNNING"):
            break
        time.sleep(1)
    rows = aws("athena", "get-query-results", "--query-execution-id", query)["ResultSet"]["Rows"]
    trend = [[c["VarCharValue"] for c in r["Data"]] for r in rows[1:]]
    found = {m: [int(n), int(bad), float(usd)] for m, n, bad, usd in trend}
    past = json.loads((OUT / "history.json").read_text("utf-8"))["months"]
    october = json.loads((OUT / "first_run.json").read_text("utf-8"))["athena"]["this_computer"]
    mine = {m["month"]: [m["trips"], m["marked_invalid"], m["net_total_marked_invalid"]]
            for m in past if m["used"]}  # fmt: skip
    mine["2026-10"] = [october[k] for k in ("trips", "marked_invalid", "marked_invalid_usd")]
    account = aws("sts", "get-caller-identity")["Account"]
    budget = aws("budgets", "describe-budget", "--account-id", account,
                 "--budget-name", "fixreferee-monthly")["Budget"]  # fmt: skip
    save("live.json", {
        "checked": datetime.now(UTC).isoformat(timespec="seconds"),
        "site": site,
        "schedule": aws("scheduler", "get-schedule", "--name", "fixreferee-monthly")["State"],
        "athena": {
            "query": TREND,
            "bytes_read": ran["Statistics"]["DataScannedInBytes"],
            "columns": ["trips", "marked_invalid", "net_total_marked_invalid"],
            "months": found,
            "matches_this_computer": found == mine,
        },
        "aws_reports": {
            "spent_usd": float(budget["CalculatedSpend"]["ActualSpend"]["Amount"]),
            "updated": budget["LastUpdatedTime"],
        },
    })  # fmt: skip


def plain(value: Any) -> Any:
    """DynamoDB wraps each value in its type. Take the wrapping off."""
    if isinstance(value, dict) and len(value) == 1:
        kind, inner = next(iter(value.items()))
        if kind in ("S", "BOOL"):
            return inner
        if kind == "N":
            return float(inner) if "." in inner else int(inner)
        if kind == "L":
            return [plain(v) for v in inner]
        if kind == "M":
            return {k: plain(v) for k, v in inner.items()}
    return {k: plain(v) for k, v in value.items()}


if __name__ == "__main__":
    steps: dict[str, Callable[..., None]] = {
        "backtest": backtest,
        "rehearse": rehearse,
        "history": history,
        "first_run": first_run,
        "live": live,
    }
    steps[sys.argv[1]](*sys.argv[2:])
