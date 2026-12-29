# ruff: noqa
"""Planning look at the lookup baseline. 2024-02 and 2024-03 are now seen, so they can never be test months."""

import duckdb, time

c = duckdb.connect()
c.execute("set memory_limit='600MB'; set threads=2")


def show(t, q):
    s = time.time()
    r = c.execute(q)
    n = [d[0] for d in r.description]
    print("\n##", t)
    for x in r.fetchall():
        print("  ", dict(zip(n, x)))
    print("  ", round(time.time() - s, 1), "s", flush=True)


R = "data/raw/"
F = "extra+mta_tax+improvement_surcharge+fare_amount+tip_amount+tolls_amount"
g = f"read_parquet(['{R}green_tripdata_2023-01.parquet','{R}green_tripdata_2023-02.parquet'],union_by_name=true)"
show(
    "C02 vendor 1 doubled tax: does the reported total add up?",
    f"select count(*) n, count(*) filter(abs(total_amount-({F}+coalesce(congestion_surcharge,0)))<0.005) adds_reported, count(*) filter(abs(total_amount-({F}+coalesce(congestion_surcharge,0)-1))<0.005) adds_less_1 from {g} where vendorid=1 and mta_tax=1.5 and coalesce(payment_type,0)<>0",
)
y = f"read_parquet(['{R}yellow_tripdata_2022-10.parquet','{R}yellow_tripdata_2022-11.parquet','{R}yellow_tripdata_2022-12.parquet'],union_by_name=true)"
show(
    "vendor 1 tax 0.80",
    f"select vendorid,count(*) n, count(*) filter(coalesce(payment_type,0)<>0) coded, count(*) filter(abs(total_amount-({F}))<0.005) adds_v1, count(*) filter(abs(total_amount-({F}-0.3))<0.005) adds_with_050 from {y} where mta_tax=0.8 group by 1",
)
show(
    "vendor 7 2024-12",
    f"select count(*) n, count(*) filter(abs(total_amount-({F}+coalesce(congestion_surcharge,0)+coalesce(airport_fee,0)))<0.005) adds from '{R}yellow_tripdata_2024-12.parquet' where vendorid=7",
)
# development months only: 2024-02 to build the lookup, 2024-03 to compare
tr = f"'{R}yellow_tripdata_2024-02.parquet'"
te = f"'{R}yellow_tripdata_2024-03.parquet'"
k = "vendorid, coalesce(ratecodeid,99) rc, hour(tpep_pickup_datetime) h, isodow(tpep_pickup_datetime) d"
cols = ["extra", "mta_tax", "improvement_surcharge", "congestion_surcharge", "airport_fee"]
for t in cols:
    show(
        "lookup " + t,
        f"""with a as (select {k}, mode(abs({t})) m from {tr} where payment_type in(1,2) and total_amount>0 group by all),
     b as (select {k}, abs({t}) v, pulocationid p, dolocationid q from {te} where payment_type in(1,2) and total_amount>0)
     select b.vendorid, count(*) n, round(100*avg((v=m)::int),2) lookup_pct, round(100*avg((v=(select mode(abs({t})) from {tr}))::int),2) constant_pct from b left join a using(vendorid,rc,h,d) group by 1 order by 1""",
    )
show(
    "airport fee by pickup zone",
    f"select vendorid, round(100*avg((airport_fee>0)::int),2) paid, pulocationid in (132,138) ap, count(*) n from {te} where payment_type in(1,2) and total_amount>0 group by all order by 1,3",
)
show(
    "zone lookup congestion",
    f"""with a as (select vendorid,pulocationid,dolocationid,mode(congestion_surcharge) m from {tr} where payment_type in(1,2) and total_amount>0 group by all)
 select b.vendorid,round(100*avg((abs(b.congestion_surcharge)=m)::int),2) pct from {te} b left join a using(vendorid,pulocationid,dolocationid) where payment_type in(1,2) and total_amount>0 group by 1 order by 1""",
)
