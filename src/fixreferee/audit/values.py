"""Profile the real values in every monthly file.

Schema changes are only half of drift. This looks for changes in meaning: new codes, fields
that go missing, and months where the fare parts stop adding up to the total charged.
Every row is read; nothing is sampled. Money is summed as exact cents, because adding floats across
threads changes the last digits from run to run.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import duckdb

from fixreferee.audit.download import RAW

OUT = Path("results/phase0")
PARTS = [
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "congestion_surcharge",
    "airport_fee",
    "cbd_congestion_fee",
]
CODES = ["vendorid", "ratecodeid", "payment_type", "trip_type", "request_source"]
FEES = [
    "extra",
    "mta_tax",
    "improvement_surcharge",
    "congestion_surcharge",
    "airport_fee",
    "cbd_congestion_fee",
]


def reconciles(cols: list[str], leave_out: str = "") -> str:
    """SQL that is true when the fare parts add up to total_amount within half a cent."""
    parts = " + ".join(f"coalesce({c}, 0)" for c in PARTS if c in cols and c != leave_out)
    return f"abs({parts} - total_amount) < 0.005"


def profile(path: str) -> dict[str, Any]:
    name = Path(path).stem
    taxi, month = name.split("_")[0], name[-7:]
    con = duckdb.connect(config={"threads": 3, "memory_limit": "2GB"})
    # Lower-case names once, so a recased column cannot be mistaken for a missing one.
    raw = [r[0] for r in con.execute("describe select * from read_parquet(?)", [path]).fetchall()]
    names = ", ".join(f'"{c}" as {c.lower()}' for c in raw)
    con.execute(f"create view t as select {names} from read_parquet('{path}')")  # noqa: S608
    cols = [c.lower() for c in raw]
    p = "tpep" if taxi == "yellow" else "lpep"

    def one(sql: str) -> dict[str, Any]:
        cur = con.execute(sql)
        row = cur.fetchone()
        return dict(zip([d[0] for d in cur.description], row, strict=True)) if row else {}

    def counts(col: str, limit: int) -> dict[str, int]:
        q = f"select {col}, count(*) n from t group by 1 order by n desc, 1 limit {limit}"  # noqa: S608
        return {str(k): n for k, n in con.execute(q).fetchall()}

    out: dict[str, Any] = {"taxi": taxi, "month": month}
    recon = ", ".join(
        f"avg(({reconciles(cols, c)})::int) as without_{c}" for c in FEES if c in cols
    )
    out["totals"] = one(f"""
        select count(*) as trips, sum(total_amount::decimal(18, 2))::double as total_amount,
          avg((total_amount < 0)::int) as negative_total_share,
          avg((strftime({p}_pickup_datetime, '%Y-%m') <> '{month}')::int) as other_month_share,
          avg(({p}_dropoff_datetime < {p}_pickup_datetime)::int) as ends_before_start_share,
          avg((pulocationid in (264, 265))::int) as unknown_pickup_zone_share,
          count(*) - count(distinct hash(t)) as repeated_rows
        from t""")  # noqa: S608
    out["reconciles"] = one(f"select avg(({reconciles(cols)})::int) as all_parts, {recon} from t")  # noqa: S608
    out["reconciles_by_vendor"] = {
        str(v): r
        for v, r in con.execute(
            f"select vendorid, avg(({reconciles(cols)})::int) from t group by 1 order by 1"  # noqa: S608
        ).fetchall()
    }
    out["null_share"] = one(
        "select " + ", ".join(f"avg(({c} is null)::int) as {c}" for c in cols) + " from t"  # noqa: S608
    )
    sums = ", ".join(f"sum({c}::decimal(18, 2))::double as {c}" for c in PARTS if c in cols)
    out["sums"] = one(f"select {sums} from t")  # noqa: S608
    out["codes"] = {c: counts(c, 40) for c in CODES if c in cols}
    out["fee_values"] = {c: counts(c, 8) for c in FEES if c in cols}
    con.close()
    return out


def main() -> None:
    files = sorted(str(f.as_posix()) for f in RAW.glob("*_tripdata_*.parquet"))
    if len(sys.argv) > 1:
        files = files[:: int(sys.argv[1])]
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(profile, files))
    (OUT / "value_profile.json").write_text(json.dumps(rows, indent=1) + "\n")
    print(len(rows), "files profiled", sum(r["totals"]["trips"] for r in rows), "trips")


if __name__ == "__main__":
    main()
