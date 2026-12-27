"""Build the approved reference output for each testable change, and list the exceptions.

Every table keeps the original column beside the cleaned one, with the source file and row number.
Trips that break an approved rule are listed in results/reference/exceptions.parquet and are left
out of the scores.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import duckdb

from fixreferee import pipeline
from fixreferee.audit.changes import BASE, CODED, Change

OUT = Path("results/reference")
TABLES = Path("data/reference")
PAIRS = {
    "C01": ["improvement_surcharge"],
    "C02": ["mta_tax"],
    "C03": ["passenger_count", "ratecodeid:rate_code"],
    "C04": ["airport_fee"],
    "C05": ["airport_fee"],
    "C06": ["extra", ":trip_minutes"],
    "C07": ["cbd_congestion_fee"],
    "C08": ["cbd_congestion_fee"],
    "C09": ["airport_fee"],
    "C10": ["request_source"],
    "C11": ["ratecodeid:rate_code"],
    "C12": ["request_source"],
}


def connect(files: list[str]) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(config={"threads": 3, "memory_limit": "2500MB"})
    con.execute("set preserve_insertion_order = false")
    con.execute("set enable_progress_bar = false")
    con.execute("set variable files = $1::varchar[]", [files])
    return con


def exceptions_sql(c: Change, files: list[str], con: duckdb.DuckDBPyConnection) -> str:
    """Trips in the rule's scope that break it. Files without the column are not in scope."""
    parts = []
    for f in files:
        cols = {
            r[0].lower()
            for r in con.execute("describe select * from read_parquet(?)", [f]).fetchall()
        }
        check, scope = c.rule_check, c.rule_scope or "true"
        if c.id == "C02":  # Same release as C01, so trips that break C01 are left out here too.
            c01 = pipeline.BY_ID["C01"].rule_check.replace("tpep", "lpep")
            check, scope = f"(not ({scope}) or ({check})) and ({c01})", "true"
        text = check + scope
        if any(x in text and x not in cols for x in ("cbd_congestion_fee", "request_source")):
            continue
        parts.append(
            f"select '{c.id}' as change_id, parse_filename(filename) as source_file, "  # noqa: S608
            f"file_row_number as source_row, vendorid, total_amount < 0 as is_refund "
            f"from read_parquet('{f}', filename = true, file_row_number = true) "
            f"where ({scope}) and not coalesce(({check}), false)"
        )
    return " union all ".join(parts)


def build(change_id: str) -> dict[str, Any]:
    c = pipeline.BY_ID[change_id]
    files = pipeline.files(c)
    con = connect(files)
    con.execute(f"create table bad as {exceptions_sql(c, files, con)}")
    con.execute(f"copy bad to '{(TABLES / f'{c.id}_exceptions.parquet').as_posix()}'")
    query = pipeline.render(c.taxi, pipeline.after(c.id))
    cols = []
    for p in PAIRS[c.id]:
        original, _, clean = p.partition(":")
        if original:
            cols.append(original)
        cols.append(f"{clean or original}_clean")
    con.execute(
        f"copy (select parse_filename(filename) as source_file, file_row_number as source_row, "
        f"{', '.join('q.' + x for x in cols)}, fare_parts_clean, is_valid, "
        f"b.source_row is not null as left_out from ({query}) q left join bad b "
        f"on b.source_file = parse_filename(filename) and b.source_row = file_row_number) "
        f"to '{(TABLES / f'{c.id}.parquet').as_posix()}' (compression zstd)"
    )
    source = con.execute(
        "select count(*), count(distinct filename) from read_parquet($1, filename = true, "
        "union_by_name = true)",
        [files],
    ).fetchone()
    made = con.execute(
        f"select count(*), count(distinct (source_file, source_row)), "  # noqa: S608
        f"count(*) filter (left_out) from '{(TABLES / f'{c.id}.parquet').as_posix()}'"
    ).fetchone()
    assert source and made
    refunds = con.execute("select count(*) from bad where is_refund").fetchone()
    assert refunds
    return {
        "change": c.id,
        "files": [Path(f).name for f in files],
        "source_rows": source[0],
        "reference_rows": made[0],
        "distinct_rows": made[1],
        "left_out": made[2],
        "left_out_refunds": refunds[0],
    }


def surcharge_counted_once() -> dict[str, int]:
    """C02: does the total hold the $1.00 once where vendor 1 also put it in the tax column?"""
    parts = "fare_amount + extra + tip_amount + tolls_amount + 0.5"
    row = duckdb.execute(
        f"select count(*), count(*) filter (abs(total_amount - ({parts} + 1)) < 0.005), "  # noqa: S608
        f"count(*) filter (abs(total_amount - ({parts} + 2)) < 0.005) "
        f"from read_parquet('data/raw/green_tripdata_*.parquet', union_by_name = true) "
        f"where vendorid = 1 and mta_tax = 1.5 and {CODED}"
    ).fetchone()
    assert row
    return {"trips": row[0], "counted_once": row[1], "counted_twice": row[2]}


def january_refunds() -> dict[str, Any]:
    """C07: what are the vendor 2 trips whose total is $0.75 away from their parts?"""
    src = "'data/raw/yellow_tripdata_2025-01.parquet'"
    parts = f"{BASE} + congestion_surcharge + airport_fee + cbd_congestion_fee"
    key = "tpep_pickup_datetime, tpep_dropoff_datetime, pulocationid, dolocationid"
    row = duckdb.execute(
        f"""with n as (select * from {src} where vendorid = 2 and {CODED}
              and round(total_amount - ({parts}), 2) = -0.75),
            p as (select {key}, max(cbd_congestion_fee) as fee from {src}
              where vendorid = 2 and total_amount > 0 group by all)
        select count(*), count(*) filter (total_amount < 0),
          count(*) filter (cbd_congestion_fee = 0), count(p.fee), count(*) filter (p.fee = 0.75),
          count(*) filter (tpep_pickup_datetime < '2025-01-05'),
          count(*) filter (tpep_pickup_datetime < '2025-01-05'
                           and tpep_dropoff_datetime >= '2025-01-05'),
          max(tpep_pickup_datetime)::varchar
        from n left join p using ({key})"""  # noqa: S608
    ).fetchone()
    early = duckdb.execute(
        f"select count(*), count(*) filter (tpep_dropoff_datetime >= '2025-01-05') from {src} "  # noqa: S608
        "where vendorid = 2 and cbd_congestion_fee = 0.75 and tpep_pickup_datetime < '2025-01-05'"
    ).fetchone()
    assert row and early
    names = ["trips", "refunds", "fee_column_is_zero", "original_trip_found", "original_paid_fee",
             "picked_up_4_jan", "picked_up_4_jan_ended_5_jan", "last_pickup"]  # fmt: skip
    return dict(zip(names, row, strict=True)) | {
        "charged_trips_picked_up_4_jan": early[0],
        "charged_trips_picked_up_4_jan_ended_5_jan": early[1],
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    TABLES.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        once = pool.submit(surcharge_counted_once)
        refunds = pool.submit(january_refunds)
        rows = list(pool.map(build, pipeline.ORDER))
        summary = {"changes": rows, "c02": once.result(), "c07": refunds.result()}
    duckdb.execute(
        f"copy (select * from read_parquet('{TABLES.as_posix()}/*_exceptions.parquet') "
        f"order by all) to '{OUT.as_posix()}/exceptions.parquet' (compression zstd)"
    )
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    for r in rows:
        print(r)
    print(summary["c02"], summary["c07"], sep="\n")


if __name__ == "__main__":
    main()
