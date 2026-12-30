"""Step 2. Two monthly tables that need trip detail.

groups.csv   one row per month, vendor and kind of trip (metered, or app-booked by who sent it), with negative-fare trips
exposed.csv  for each rule and month, where the charges on trips that used the rule would go if the query missed it
Run from the project folder:  python powerbi/analysis/2_groups.py
"""

import sys
from pathlib import Path

import duckdb

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "powerbi/analysis/work/groups")
OUT.mkdir(parents=True, exist_ok=True)
CHECKS = (
    Path(__file__)
    .with_name("1_daily.py")
    .read_text()
    .split('SQL = """')[1]
    .split("select '{m}' as month")[0]
)
GROUPS = (
    CHECKS
    + """, z as (select *, case when not uncoded and vendorid=1 and ratecodeid=99 and coalesce(improvement_surcharge,0)=0 then 'Metered, code 99'
    when not uncoded then 'Metered' when request_source='HV0003' then 'Uber'
    when request_source='HV0005' then 'Lyft' when request_source is null then 'App, sender not recorded' else 'Other app' end as kind from k)
select '{m}' as month, vendorid as vendor_id, kind, count(*) as trips, sum(cents) as cents,
  sum(trip_distance) filter (where trip_distance between 0 and 100) as miles,
  sum(cents) filter (where trip_distance between 0 and 100) as miles_cents,
  count(*) filter (where fare_amount<0) as negative_fare_trips,
  coalesce(sum(cents) filter (where fare_amount<0),0) as negative_fare_cents
from z group by all order by all"""
)
RULES = {
    "surcharge_100": (
        "abs(improvement_surcharge)=1",
        "base_ok and sur_old and air_new and add_new and src_new",
    ),
    "airport_175": (
        "abs(airport_fee)=1.75",
        "base_ok and sur_new and air_no175 and add_new and src_new",
    ),
    "congestion_075": (
        "abs(cbd_congestion_fee)=0.75",
        "base_ok and sur_new and air_new and add_no075 and src_new",
    ),
    "airport_200": (
        "abs(airport_fee)=2",
        "base_ok and sur_new and air_no200 and add_new and src_new",
    ),
    "source_hv0005": (
        "request_source='HV0005'",
        "base_ok and sur_new and air_new and add_new and src_old",
    ),
}
EXPOSED = CHECKS + " union all ".join(
    f"""select '{{m}}' as month, '{r}' as rule_id,
  case when (base_ok and sur_new and air_new and add_new and src_new) and not ({ok}) then 'Would be lost'
       when not (base_ok and sur_new and air_new and add_new and src_new) then 'Rejected anyway'
       when uncoded then 'App-booked: no total to check' when vendorid=1 then 'Fee sits inside another column' else 'Other' end as outcome,
  count(*) as trips, sum(cents) as cents from k where {used} group by all"""
    for r, (used, ok) in RULES.items()
)
con = duckdb.connect()
con.execute("set memory_limit='2GB'")
con.execute("set preserve_insertion_order=false")
for m in sorted(p.name[6:] for p in Path("data/platform/yellow/clean").glob("month=*")):
    files = [
        str(p)
        for d in ("clean", "quarantine")
        for p in Path(f"data/platform/yellow/{d}/month={m}").glob("*.parquet")
    ]
    for name, q in (("groups", GROUPS), ("exposed", EXPOSED)):
        f = OUT / f"{name}_{m}.csv"
        if f.exists():
            continue
        con.execute("copy (" + q.format(files=files, m=m) + f") to '{f}.part' (header)")
        Path(f"{f}.part").rename(f)
print("done", len(list(OUT.glob("*.csv"))))
