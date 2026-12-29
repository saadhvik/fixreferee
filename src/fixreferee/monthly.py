"""What happens each month to a new TLC file: find what changed, then judge the query in use.

`detect` compares the new file with the one before it. It says what moved, never why: a person
decides that. `judge` runs today's query over the new file and the two before it, then calls the
frozen referee without changing it. REJECT means the query no longer handles the data.

Only a query from this repository runs here. A pull request's query never does.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any

import duckdb

JUMP = 0.15  # A share must move by 15 percentage points to be listed.
MEMORY = "1700MB"  # DuckDB uses the disk for the rest.
MIN_TRIPS = 500  # Smaller groups swing too much from month to month to mean anything.
CODES = ["ratecodeid", "payment_type", "request_source"]
FEES = ["extra", "mta_tax", "improvement_surcharge", "congestion_surcharge", "airport_fee",
        "cbd_congestion_fee"]  # fmt: skip
TESTS = {
    "ends before it starts": "tpep_dropoff_datetime < tpep_pickup_datetime",
    "starts and ends at the same moment": "tpep_dropoff_datetime = tpep_pickup_datetime",
    "total is negative": "total_amount < 0",
}
# Columns kept for Athena, with one type each, because TLC has changed names and types over time.
CLEAN = {
    "vendorid": "bigint", "tpep_pickup_datetime": "timestamp", "tpep_dropoff_datetime": "timestamp",
    "payment_type": "bigint", "rate_code_clean": "bigint", "trip_distance": "double",
    "pulocationid": "bigint", "dolocationid": "bigint", "fare_amount": "double",
    "tip_amount": "double", "tolls_amount": "double", "total_amount": "double",
    "fare_parts_clean": "double", "trip_minutes_clean": "double", "is_valid": "boolean",
    "file_row_number": "bigint",
}  # fmt: skip


def connect(work: Path | None = None) -> duckdb.DuckDBPyConnection:
    memory = os.environ.get("QUERY_MEMORY", MEMORY)
    con = duckdb.connect(config={"threads": 3, "memory_limit": memory})
    con.execute("set preserve_insertion_order = false")
    if work:
        con.execute(f"set temp_directory = '{(work / 'spill').as_posix()}'")
    return con


def schema(con: duckdb.DuckDBPyConnection, path: Path) -> dict[str, tuple[str, str]]:
    rows = con.execute("describe select * from read_parquet(?)", [path.as_posix()]).fetchall()
    return {r[0].lower(): (r[0], r[1]) for r in rows}


Shares = dict[tuple[int, bool], dict[str, float]]


def shares(con: duckdb.DuckDBPyConnection, path: Path, both: list[str]) -> tuple[Shares, Any]:
    """For each vendor, with and without a payment code: how common each value is."""
    con.execute(
        "create or replace temp table g as select vendorid, "  # noqa: S608
        "coalesce(payment_type, 0) <> 0 as coded, tpep_pickup_datetime, tpep_dropoff_datetime, "
        f"total_amount, {', '.join(c for c in both if c != 'payment_type')}, payment_type "
        f"from read_parquet('{path.as_posix()}')"  # noqa: S608
    )
    trips = {(v, c): n for v, c, n in con.execute(
        "select vendorid, coded, count(*) from g group by all").fetchall()}  # fmt: skip
    out: Shares = {k: {} for k in trips}
    tests = [f"count(*) filter ({sql})" for sql in TESTS.values()]
    for v, c, *found in con.execute(
        f"select vendorid, coded, {', '.join(tests)} from g group by all"  # noqa: S608
    ).fetchall():
        out[v, c] |= {name: n / trips[v, c] for name, n in zip(TESTS, found, strict=True)}
    for col in both:
        value = f"round(abs({col}), 2)" if col in FEES else col
        counts = con.execute(
            f"select vendorid, coded, {value}::varchar, count(*) from g group by all"  # noqa: S608
        ).fetchall()
        paid: dict[tuple[int, bool], int] = {}
        for v, c, x, n in counts:
            if x not in (None, "0.0"):
                paid[v, c] = paid.get((v, c), 0) + n
        for v, c, x, n in counts:
            name = f"{col} is missing" if x is None else f"{col} = {x.removesuffix('.0')}"
            out[v, c][name] = n / trips[v, c]
            # Few trips pay some fees, so a new amount shows only among the trips that pay.
            if col in FEES and x not in (None, "0.0") and paid[v, c] >= MIN_TRIPS:
                amount = f"{col} is {float(x):.2f}, among trips that pay it"
                out[v, c][amount] = n / paid[v, c]
    return out, trips


def detect(before: Path, after: Path) -> list[dict[str, Any]]:
    con = connect()
    a, b = schema(con, before), schema(con, after)
    found: list[dict[str, Any]] = []
    for c in sorted(a.keys() | b.keys()):
        if c not in a:
            found.append({"kind": "column added", "what": b[c][0]})
        elif c not in b:
            found.append({"kind": "column removed", "what": a[c][0]})
        else:
            if a[c][0] != b[c][0]:
                found.append({"kind": "column renamed", "what": f"{a[c][0]} to {b[c][0]}"})
            if a[c][1] != b[c][1]:
                found.append({"kind": "type changed", "what": f"{b[c][0]}: {a[c][1]} to {b[c][1]}"})
    both = [c for c in [*CODES, *FEES] if c in a and c in b]
    (old, old_trips), (new, new_trips) = shares(con, before, both), shares(con, after, both)
    for key in sorted(old_trips.keys() | new_trips.keys(), key=str):
        was, now = old_trips.get(key, 0), new_trips.get(key, 0)
        who = {"vendor": key[0], "has_payment_code": key[1]}
        if min(was, now) < MIN_TRIPS:
            if max(was, now) >= MIN_TRIPS:
                kind = "vendor group appeared" if now > was else "vendor group stopped"
                found.append({"kind": kind, **who, "what": "trips", "before": was, "after": now})
            continue
        for name in sorted(old[key].keys() | new[key].keys()):
            x, y = old[key].get(name, 0.0), new[key].get(name, 0.0)
            fresh = name.split(" = ")[0] in CODES and x == 0 and y * now >= MIN_TRIPS
            if abs(y - x) >= JUMP or fresh:
                kind = "new code" if fresh else "share moved"
                found.append({"kind": kind, **who, "what": name,
                              "before": round(x, 4), "after": round(y, 4)})  # fmt: skip
    return found


def run_query(sql: str, folder: Path, work: Path) -> Path:
    files = [f.as_posix() for f in sorted(folder.glob("*.parquet"))]
    out = work / "fix.parquet"
    with connect(work) as con:  # Closed before the referee starts, so its memory is given back.
        con.execute("set variable files = $1::varchar[]", [files])
        con.execute(f"copy ({sql.strip().rstrip(';')}) to '{out.as_posix()}' (format parquet)")
    return out


def judge(sql: str, folder: Path, new_file: str, work: Path, referee: Path) -> dict[str, Any]:
    """Judge the query in use against itself: does it still handle the newest file?"""
    out = run_query(sql, folder, work).as_posix()
    spec = importlib.util.spec_from_file_location("referee_judge", referee)
    assert spec and spec.loader  # noqa: S101
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    os.environ["REFEREE_DB"] = (work / "case.duckdb").as_posix()
    os.environ.setdefault("QUERY_MEMORY", MEMORY)
    try:
        case = module.Case(folder.as_posix(), out, out, new_file)
        result = dict(case.decide())
        # The referee pairs trips by file name. If the names do not match, as on Windows, it looks
        # at nothing and finds nothing wrong. So a verdict counts only if it saw every trip.
        if not result["reject"]:
            saw = case.one("select count(*) from t")[0]
            trips = case.one(f"select count(*) from read_parquet('{out}')")[0]  # noqa: S608
            if saw != trips:
                raise RuntimeError(f"The referee looked at {saw} of {trips} trips")
        return result
    except Exception as e:  # A check that could not finish is never an approval.
        why = f"{type(e).__name__}: {e}"[:600]
        found = [{"check": "referee_error", "trips": 0, "why": why}]
        return {"verdict": "NEEDS_HUMAN", "reject": [], "human": found}


def clean(result: Path, new_file: str, out: Path) -> int:
    """The new month's trips with the query's answer, in fixed columns for Athena."""
    con = connect(out.parent)
    picked = ", ".join(f"{c}::{t} as {c}" for c, t in CLEAN.items())
    con.execute(
        f"copy (select {picked} from read_parquet('{result.as_posix()}') "  # noqa: S608
        f"where parse_filename(filename) = '{new_file}') to '{out.as_posix()}' "
        "(format parquet, compression zstd)"
    )
    row = con.execute(f"select count(*) from read_parquet('{out.as_posix()}')").fetchone()  # noqa: S608
    return int(row[0]) if row else 0
