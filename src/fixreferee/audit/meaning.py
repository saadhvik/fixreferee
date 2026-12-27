"""Find changes of meaning that no schema shows, by vendor.

Two questions, answered on every trip:
1. Which rule makes the fare parts add up to total_amount: all parts, or parts where `extra`
   already contains the surcharges?
2. On which day did each vendor start charging a new fee amount?
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import duckdb

from fixreferee.audit.download import RAW

OUT = Path("results/phase0")
BASE = ["fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge"]
SURCHARGES = ["congestion_surcharge", "airport_fee", "cbd_congestion_fee"]
# (label, taxi, month, column, new amount)
ROLLOUTS = [
    ("improvement surcharge to $1.00", "yellow", "2022-12", "improvement_surcharge", 1.0),
    ("improvement surcharge to $1.00", "green", "2022-12", "improvement_surcharge", 1.0),
    ("airport fee to $1.75", "yellow", "2023-04", "airport_fee", 1.75),
    ("congestion zone fee of $0.75", "yellow", "2025-01", "cbd_congestion_fee", 0.75),
    ("congestion zone fee of $0.75", "green", "2025-01", "cbd_congestion_fee", 0.75),
    ("airport fee to $2.00", "yellow", "2026-03", "airport_fee", 2.0),
]


def _connect(path: str) -> tuple[duckdb.DuckDBPyConnection, set[str]]:
    con = duckdb.connect(config={"threads": 3, "memory_limit": "2GB"})
    cols = con.execute("describe select * from read_parquet(?)", [path]).fetchall()
    return con, {r[0].lower() for r in cols}


def _sum(names: list[str], cols: set[str]) -> str:
    return " + ".join(f"coalesce({c}, 0)" for c in names if c in cols)


def by_vendor(path: str) -> list[dict[str, Any]]:
    taxi, month = Path(path).stem.split("_")[0], Path(path).stem[-7:]
    p = "tpep" if taxi == "yellow" else "lpep"
    con, cols = _connect(path)
    con.execute(f"""
        create temp table x as select vendorid as vendor,
          coalesce(payment_type, 0) = 0 as no_payment_code,
          round(total_amount - ({_sum(BASE + SURCHARGES, cols)}), 2) as gap,
          round(total_amount - ({_sum(BASE, cols)}), 2) as gap_if_extra_includes,
          round(total_amount - ({_sum(BASE[:-1], cols)}), 2) as gap_if_tax_includes_too,
          {p}_dropoff_datetime < {p}_pickup_datetime as backwards,
          {p}_dropoff_datetime = {p}_pickup_datetime as instant
        from read_parquet('{path}')""")  # noqa: S608
    cur = con.execute("""
        with gaps as (
          select vendor, no_payment_code, gap, count(*) as n from x
          where gap <> 0 group by vendor, no_payment_code, gap),
        ranked as (
          select *, row_number() over (
            partition by vendor, no_payment_code order by n desc, gap) as pos from gaps),
        top as (
          select vendor, no_payment_code, list([gap, n] order by pos) as common_gaps
          from ranked where pos <= 4 group by vendor, no_payment_code)
        select x.vendor, x.no_payment_code, count(*) as trips,
          avg((gap = 0)::int) as all_parts_add_up,
          avg((gap_if_extra_includes = 0)::int) as adds_up_if_extra_includes,
          avg((gap_if_tax_includes_too = 0)::int) as adds_up_if_tax_includes_too,
          sum(gap::decimal(18, 2))::double as net_gap_dollars,
          avg(backwards::int) as ends_before_start, avg(instant::int) as zero_duration,
          any_value(top.common_gaps) as common_gaps
        from x left join top on x.vendor = top.vendor
          and x.no_payment_code = top.no_payment_code
        group by x.vendor, x.no_payment_code order by 1, 2""")
    names = [d[0] for d in cur.description]
    return [
        {"taxi": taxi, "month": month, **dict(zip(names, r, strict=True))} for r in cur.fetchall()
    ]


def rollout(event: tuple[str, str, str, str, float]) -> dict[str, Any]:
    """First day each vendor's use of the new amount reached half of its highest daily share.

    Measuring against the vendor's own peak works for a changed fee and for a brand-new one,
    and ignores the few trips that cross midnight or are corrected later.
    """
    label, taxi, month, column, amount = event
    p = "tpep" if taxi == "yellow" else "lpep"
    path = f"{RAW.as_posix()}/{taxi}_tripdata_{month}.parquet"
    con, _ = _connect(path)
    rows = con.execute(f"""
        with d as (
          select vendorid as vendor, {p}_pickup_datetime::date as day,
            avg((coalesce({column}, 0) = {amount})::int) as share
          from read_parquet('{path}')
          where strftime({p}_pickup_datetime, '%Y-%m') = '{month}'
          group by 1, 2 having count(*) >= 100),
        peak as (select vendor, max(share) as top from d group by vendor)
        select d.vendor, min(d.day)::varchar from d join peak on d.vendor = peak.vendor
        where peak.top > 0.01 and d.share >= peak.top / 2
        group by 1 order by 1""").fetchall()  # noqa: S608
    return {
        "event": label,
        "taxi": taxi,
        "file": month,
        "column": column,
        "amount": amount,
        "first_day_by_vendor": {str(v): d for v, d in rows},
    }


def main() -> None:
    files = sorted(f.as_posix() for f in RAW.glob("*_tripdata_*.parquet"))
    with ProcessPoolExecutor(4) as pool:
        rows = [r for rs in pool.map(by_vendor, files) for r in rs]
        rolled = list(pool.map(rollout, ROLLOUTS))
    (OUT / "vendor_meaning.json").write_text(json.dumps(rows, indent=1) + "\n")
    (OUT / "fee_rollouts.json").write_text(json.dumps(rolled, indent=1) + "\n")
    for r in rolled:
        print(r["taxi"], r["event"], r["first_day_by_vendor"])


if __name__ == "__main__":
    main()
