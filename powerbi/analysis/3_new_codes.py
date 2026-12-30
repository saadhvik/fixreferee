"""Step 3. Daily counts of every vendor, fee amount and booking code, to test a "new code or amount" check.

Run from the project folder:  python powerbi/analysis/3_new_codes.py
"""

import sys
from pathlib import Path

import duckdb

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "powerbi/analysis/work/codes")
OUT.mkdir(parents=True, exist_ok=True)
con = duckdb.connect()
con.execute("set memory_limit='2GB'")
con.execute("set preserve_insertion_order=false")
COLS = {
    "vendor": "cast(vendorid as varchar)",
    "improvement_surcharge": "cast(round(abs(improvement_surcharge),2) as varchar)",
    "airport_fee": "cast(round(abs(airport_fee),2) as varchar)",
    "congestion_zone_fee": "cast(round(abs(cbd_congestion_fee),2) as varchar)",
    "booking_code": "case when request_source like 'EH____' then 'EH' else request_source end",
}
for m in sorted(p.name[6:] for p in Path("data/platform/yellow/clean").glob("month=*")):
    f = OUT / f"{m}.csv"
    if f.exists():
        continue
    files = [
        str(p)
        for d in ("clean", "quarantine")
        for p in Path(f"data/platform/yellow/{d}/month={m}").glob("*.parquet")
    ]
    q = " union all ".join(
        f"select cast(tpep_pickup_datetime as date) as day, '{c}' as field, {e} as value, count(*) as trips from t where {e} is not null and strftime(tpep_pickup_datetime,'%Y-%m')='{m}' group by all"
        for c, e in COLS.items()
    )
    con.execute(
        f"copy (with t as (select vendorid, improvement_surcharge, airport_fee, cbd_congestion_fee, request_source, tpep_pickup_datetime from read_parquet({files}, union_by_name=true)) {q}) to '{f}.part' (header)"
    )
    Path(f"{f}.part").rename(f)
print(len(list(OUT.glob("*.csv"))))
