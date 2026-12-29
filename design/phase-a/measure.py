# ruff: noqa: S608, E501
"""Figures for the Phase A designs, from the trips in data/. For planning, not published results."""

import json
from pathlib import Path

from fixreferee.score import connect
from fixreferee.version2 import TABLES2, given

con = connect()
out = {"changes": {}}
for change in sorted(p.stem for p in Path(TABLES2).glob("C*.parquet")):
    rows = con.execute(
        f"""select k.source_file, count(*) filter (k.is_valid and not coalesce(g.is_valid, false)),
              sum(round(g.total_amount * 100)::bigint) filter (k.is_valid and not coalesce(g.is_valid, false))::bigint,
              sum(round(g.total_amount * 100)::bigint) filter (k.is_valid)::bigint
            from '{(TABLES2 / f"{change}.parquet").as_posix()}' k
            join '{given(change).as_posix()}' g
              on parse_filename(g.filename) = k.source_file and g.file_row_number = k.source_row
            where not k.left_out group by 1 order by 1"""
    ).fetchall()
    out["changes"][change] = [
        {"file": f, "missing_trips": n, "missing_cents": c or 0, "correct_cents": t}
        for f, n, c, t in rows
    ]
    print(change, out["changes"][change], flush=True)
raw = "data/raw/green_tripdata_2022-{}.parquet"
trip = con.execute(
    "select vendorid, ratecodeid, hour(lpep_pickup_datetime) h, isodow(lpep_pickup_datetime) d, extra, mta_tax, improvement_surcharge, congestion_surcharge, total_amount, fare_amount, tip_amount, tolls_amount"
    " from read_parquet('data/raw/green_tripdata_2023-01.parquet', file_row_number = true) where file_row_number = 3"
)
names = [x[0].lower() for x in trip.description]
t = dict(zip(names, trip.fetchone(), strict=True))
out["receipt"] = t
files = ", ".join(f"'{raw.format(m)}'" for m in ("06", "07", "08", "09", "10", "11"))
look = {}
for c in ("extra", "mta_tax", "improvement_surcharge", "congestion_surcharge"):
    look[c] = con.execute(
        f"""select v, n, sum(n) over () from (select {c} as v, count(*) n from read_parquet([{files}])
            where vendorid = {t["vendorid"]} and ratecodeid = {t["ratecodeid"]} and hour(lpep_pickup_datetime) = {t["h"]}
              and isodow(lpep_pickup_datetime) = {t["d"]} and payment_type in (1, 2) and total_amount > 0 group by 1)
            order by n desc limit 1"""
    ).fetchone()
out["lookup"] = look
print(t, look)
Path("design/phase-a/numbers.json").write_text(
    json.dumps(out, indent=1, default=float) + "\n", "utf-8", newline="\n"
)
