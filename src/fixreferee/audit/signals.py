"""Find sudden month-to-month changes for each vendor, on every trip.

A signal is the share of a vendor's trips where something is true, such as "airport fee is
missing" or "rate code is 99". A jump of JUMP or more between neighbouring months is listed.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import duckdb

from fixreferee.audit.download import RAW

OUT = Path("results/phase0")
JUMP = 0.15
MIN_TRIPS = 500
CODES = {
    "ratecodeid": [1, 2, 3, 4, 5, 6, 99],
    "payment_type": [0, 1, 2, 3, 4],
    "trip_type": [1, 2],
    "passenger_count": [0, 1],
}
AMOUNTS = ["fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount",
           "improvement_surcharge", "congestion_surcharge", "airport_fee",
           "cbd_congestion_fee", "ehail_fee", "trip_distance"]  # fmt: skip


def signals(path: str) -> list[dict[str, Any]]:
    taxi, month = Path(path).stem.split("_")[0], Path(path).stem[-7:]
    p = "tpep" if taxi == "yellow" else "lpep"
    con = duckdb.connect(config={"threads": 3, "memory_limit": "2GB"})
    cols = [
        r[0].lower()
        for r in con.execute("describe select * from read_parquet(?)", [path]).fetchall()
    ]
    tests = {f"{c} missing": f"{c} is null" for c in cols}
    tests |= {f"{c} zero": f"coalesce({c}, 1) = 0" for c in AMOUNTS if c in cols}
    tests |= {f"{c} = {v}": f"coalesce({c}, -1) = {v}"
              for c, vs in CODES.items() if c in cols for v in vs}  # fmt: skip
    tests["drop-off = pickup"] = f"{p}_dropoff_datetime = {p}_pickup_datetime"
    tests["drop-off before pickup"] = f"{p}_dropoff_datetime < {p}_pickup_datetime"
    tests["total negative"] = "total_amount < 0"
    exprs = ", ".join(f'avg(({sql})::int) as "{name}"' for name, sql in tests.items())
    cur = con.execute(f"""
        select vendorid as vendor, coalesce(payment_type, 0) = 0 as no_payment_code,
          count(*) as trips, {exprs}
        from read_parquet('{path}') group by 1, 2 order by 1, 2""")  # noqa: S608
    names = [d[0] for d in cur.description]
    return [
        {"taxi": taxi, "month": month, **dict(zip(names, r, strict=True))} for r in cur.fetchall()
    ]


def main() -> None:
    files = sorted(f.as_posix() for f in RAW.glob("*_tripdata_*.parquet"))
    with ProcessPoolExecutor(4) as pool:
        rows = [r for rs in pool.map(signals, files) for r in rs]
    jumps = []
    last: dict[tuple[Any, ...], dict[str, Any]] = {}
    for r in rows:
        key = (r["taxi"], r["vendor"], r["no_payment_code"])
        prev = last.get(key)
        last[key] = r
        if prev is None or min(prev["trips"], r["trips"]) < MIN_TRIPS:
            continue
        for name in r:
            if name in ("taxi", "month", "vendor", "no_payment_code", "trips"):
                continue
            before = prev.get(name)
            if before is not None and abs(r[name] - before) >= JUMP:
                jumps.append({"taxi": r["taxi"], "vendor": r["vendor"],
                              "no_payment_code": r["no_payment_code"], "month": r["month"],
                              "previous_month": prev["month"], "signal": name,
                              "before": round(before, 4), "after": round(r[name], 4)})  # fmt: skip
    (OUT / "vendor_signals.json").write_text(json.dumps(rows) + "\n")
    (OUT / "vendor_jumps.json").write_text(json.dumps(jumps, indent=1) + "\n")
    for j in jumps:
        flag = "no-code" if j["no_payment_code"] else "coded"
        print(
            j["taxi"],
            j["month"],
            f"v{j['vendor']}",
            flag,
            j["signal"],
            j["before"],
            "->",
            j["after"],
        )


if __name__ == "__main__":
    main()
