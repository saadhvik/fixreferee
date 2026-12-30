"""Step 1. One row per file month, pickup day, vendor and payment-code flag, from every published yellow trip.

Same checks as analytics/sql/4_trip_answers.sql. Each "r_" column is the net charges (in cents) that a version of
the query rejects, and each "g_" column is the same with refunds counted as positive, so they cannot cancel charges out: r_now is today's query, the others are today's query with one rule missing.
Run from the project folder:  python powerbi/analysis/1_daily.py
"""

import os
import sys
from pathlib import Path

import duckdb

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "powerbi/analysis/work/daily")
OUT.mkdir(parents=True, exist_ok=True)
SQL = """
with t as (
  select * from read_parquet({files}, union_by_name=true, hive_partitioning=true)
),
p as (
  select *, cast(round(total_amount*100) as bigint) cents, coalesce(vendorid=7,false) v7,
    coalesce(payment_type,0)=0 as uncoded,
    fare_amount+extra+mta_tax+tip_amount+tolls_amount+improvement_surcharge
      + case when vendorid=1 then 0 else congestion_surcharge+airport_fee end as added
  from t
),
k as (
  select *,
    coalesce(ratecodeid in (1,2,3,4,5,6,99),true) and coalesce(vendorid in (1,2,6,7),true) as base_ok,
    coalesce(abs(improvement_surcharge) in (0,0.3),true) as sur_old,
    coalesce(abs(improvement_surcharge) in (0, case when tpep_pickup_datetime >= timestamp '2022-12-19' then 1.0 else 0.3 end),true) as sur_new,
    v7 or coalesce(abs(airport_fee) in (0,1.25,2),true) as air_no175,
    v7 or coalesce(abs(airport_fee) in (0,1.25,1.75),true) as air_no200,
    v7 or coalesce(abs(airport_fee) in (0,1.25,1.75,2),true) as air_new,
    v7 or uncoded or coalesce(abs(total_amount-added)<0.005,true) as add_no075,
    v7 or uncoded or coalesce(abs(total_amount-(added+case when vendorid=1 then 0 else coalesce(cbd_congestion_fee,0) end))<0.005,true) as add_new,
    coalesce(request_source in ('CC','A','HV0003') or request_source like 'EH____',true) as src_old,
    coalesce(request_source in ('CC','A','HV0003','HV0005') or request_source like 'EH____',true) as src_new
  from p
)
select '{m}' as month, cast(tpep_pickup_datetime as date) as day, vendorid as vendor_id, uncoded,
  count(*) as trips, sum(cents) as cents, sum(abs(cents)) as gross,
  sum(trip_distance) filter (where trip_distance between 0 and 100) as miles,
  count(*) filter (where trip_distance between 0 and 100) as miles_trips,
  sum(date_diff('second',tpep_pickup_datetime,tpep_dropoff_datetime)/60.0) filter (where date_diff('second',tpep_pickup_datetime,tpep_dropoff_datetime) between 0 and 14400) as minutes,
  count(*) filter (where date_diff('second',tpep_pickup_datetime,tpep_dropoff_datetime) between 0 and 14400) as minutes_trips,
  sum(cast(round(fare_amount*100) as bigint)) as fare, sum(cast(round(extra*100) as bigint)) as extra,
  sum(cast(round(mta_tax*100) as bigint)) as mta_tax, sum(cast(round(tip_amount*100) as bigint)) as tips,
  sum(cast(round(tolls_amount*100) as bigint)) as tolls, sum(cast(round(improvement_surcharge*100) as bigint)) as surcharge,
  sum(cast(round(congestion_surcharge*100) as bigint)) as state_fee, sum(cast(round(airport_fee*100) as bigint)) as airport,
  sum(cast(round(cbd_congestion_fee*100) as bigint)) as zone_fee,
  coalesce(sum(cents) filter (where not (base_ok and sur_new and air_new and add_new and src_new)),0) as r_now,
  coalesce(sum(abs(cents)) filter (where not (base_ok and sur_new and air_new and add_new and src_new)),0) as g_now,
  coalesce(sum(cents) filter (where not (base_ok and sur_old and air_new and add_new and src_new)),0) as r_surcharge_100,
  coalesce(sum(abs(cents)) filter (where not (base_ok and sur_old and air_new and add_new and src_new)),0) as g_surcharge_100,
  coalesce(sum(cents) filter (where not (base_ok and sur_new and air_no175 and add_new and src_new)),0) as r_airport_175,
  coalesce(sum(abs(cents)) filter (where not (base_ok and sur_new and air_no175 and add_new and src_new)),0) as g_airport_175,
  coalesce(sum(cents) filter (where not (base_ok and sur_new and air_new and add_no075 and src_new)),0) as r_congestion_075,
  coalesce(sum(abs(cents)) filter (where not (base_ok and sur_new and air_new and add_no075 and src_new)),0) as g_congestion_075,
  coalesce(sum(cents) filter (where not (base_ok and sur_new and air_no200 and add_new and src_new)),0) as r_airport_200,
  coalesce(sum(abs(cents)) filter (where not (base_ok and sur_new and air_no200 and add_new and src_new)),0) as g_airport_200,
  coalesce(sum(cents) filter (where not (base_ok and sur_new and air_new and add_new and src_old)),0) as r_source_hv0005,
  coalesce(sum(abs(cents)) filter (where not (base_ok and sur_new and air_new and add_new and src_old)),0) as g_source_hv0005
from k group by all
"""
months = sorted(p.name[6:] for p in Path("data/platform/yellow/clean").glob("month=*"))
con = duckdb.connect()
con.execute("set memory_limit='2GB'")
con.execute("set preserve_insertion_order=false")
con.execute(f"set temp_directory='{os.environ.get('TMPDIR', '/tmp')}'")
for m in months:
    f = OUT / f"{m}.csv"
    if f.exists():
        continue
    files = [
        str(p)
        for d in ("clean", "quarantine")
        for p in Path(f"data/platform/yellow/{d}/month={m}").glob("*.parquet")
    ]
    tmp = f.with_suffix(".part")
    con.execute("copy (" + SQL.format(files=files, m=m) + f" order by all) to '{tmp}' (header)")
    tmp.rename(f)
    print(m, flush=True)
