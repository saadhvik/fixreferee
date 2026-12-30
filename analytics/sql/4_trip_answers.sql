-- View trip_answers: what each version of the query says about each trip that has an approved answer.
-- v0 has never been updated since 2022. Each version after it learns one more change, in date order.
-- v7 is today's query. The "no_" columns are today's query with one rule missing.
with parts as (
  select t.*, a.is_valid as is_correct, a.left_out as is_undecided,
    cast(round(t.total_amount * 100) as bigint) as cents,
    coalesce(t.vendorid = 7, false) as v7_trip,
    t.fare_amount + t.extra + t.mta_tax + t.tip_amount + t.tolls_amount + t.improvement_surcharge
      + case when t.vendorid = 1 then 0 else t.congestion_surcharge + t.airport_fee end as added
  from all_trips t
  join approved_answers a on a.month = t.month and a.source_row = t.source_row
),
checks as (
  select month, source_row, vendorid, cents, is_correct, is_undecided, is_valid, set_aside,
    coalesce(ratecodeid in (1, 2, 3, 4, 5, 6, 99), true) as rate_ok,
    coalesce(vendorid in (1, 2, 6), true) as vendor_old,
    coalesce(vendorid in (1, 2, 6, 7), true) as vendor_new,
    coalesce(abs(improvement_surcharge) in (0, 0.3), true) as surcharge_old,
    coalesce(abs(improvement_surcharge) in (0, case when tpep_pickup_datetime >= timestamp '2022-12-19 00:00:00' then 1.0 else 0.3 end), true) as surcharge_new,
    coalesce(abs(airport_fee) in (0, 1.25), true) as airport_125,
    coalesce(abs(airport_fee) in (0, 1.25, 1.75), true) as airport_to_175,
    v7_trip or coalesce(abs(airport_fee) in (0, 1.25, 2), true) as airport_no_175,
    v7_trip or coalesce(abs(airport_fee) in (0, 1.25, 1.75), true) as airport_no_200,
    v7_trip or coalesce(abs(airport_fee) in (0, 1.25, 1.75, 2), true) as airport_new,
    coalesce(payment_type, 0) = 0 or coalesce(abs(total_amount - added) < 0.005, true) as adds_up_old,
    v7_trip or coalesce(payment_type, 0) = 0 or coalesce(abs(total_amount - added) < 0.005, true) as adds_up_vendor_7,
    v7_trip or coalesce(payment_type, 0) = 0 or coalesce(abs(total_amount - (added
      + case when vendorid = 1 then 0 else coalesce(cbd_congestion_fee, 0) end)) < 0.005, true) as adds_up_new,
    coalesce(request_source in ('CC', 'A', 'HV0003') or request_source like 'EH____', true) as source_old,
    coalesce(request_source in ('CC', 'A', 'HV0003', 'HV0005') or request_source like 'EH____', true) as source_new
  from parts
)
select month, source_row, vendorid, cents, is_correct, is_undecided, is_valid, set_aside,
  rate_ok and vendor_old and surcharge_old and airport_125 and adds_up_old as v0,
  rate_ok and vendor_old and surcharge_new and airport_125 and adds_up_old as v1,
  rate_ok and vendor_old and surcharge_new and airport_to_175 and adds_up_old as v2,
  rate_ok and vendor_new and surcharge_new and airport_no_200 and adds_up_vendor_7 as v3,
  rate_ok and vendor_new and surcharge_new and airport_no_200 and adds_up_new as v4,
  rate_ok and vendor_new and surcharge_new and airport_new and adds_up_new as v5,
  rate_ok and vendor_new and surcharge_new and airport_new and adds_up_new and source_old as v6,
  rate_ok and vendor_new and surcharge_new and airport_new and adds_up_new and source_new as v7,
  rate_ok and vendor_new and surcharge_old and airport_new and adds_up_new and source_new as no_surcharge_100,
  rate_ok and vendor_new and surcharge_new and airport_no_175 and adds_up_new and source_new as no_airport_175,
  rate_ok and vendor_new and surcharge_new and airport_new and adds_up_vendor_7 and source_new as no_congestion_075,
  rate_ok and vendor_new and surcharge_new and airport_no_200 and adds_up_new and source_new as no_airport_200,
  rate_ok and vendor_new and surcharge_new and airport_new and adds_up_new and source_old as no_source_hv0005,
  -- The separate checks, for fact_what_if.
  rate_ok and vendor_new as other_checks_ok, surcharge_old, surcharge_new, airport_new,
  airport_no_175, airport_no_200, adds_up_vendor_7 as adds_up_no_075, adds_up_new, source_old,
  source_new
from checks
