-- One output row per source row. Source columns are kept as they are.
with raw as (
  select * from read_parquet(getvariable('files'), filename = true, file_row_number = true, union_by_name = true)
),
cleaned as (
  select *,
    cast(passenger_count as bigint) as passenger_count_clean,
    cast(ratecodeid as bigint) as rate_code_clean,
    case when vendorid = 7 then null else extra end as extra_clean,
    mta_tax as mta_tax_clean,
    improvement_surcharge as improvement_surcharge_clean,
    case when vendorid = 7 then null else date_diff('second', tpep_pickup_datetime, tpep_dropoff_datetime) / 60.0 end as trip_minutes_clean,
    airport_fee as airport_fee_clean,
    cbd_congestion_fee as cbd_congestion_fee_clean,
    request_source as request_source_clean
  from raw
),
parts as (
  -- Vendor 1 already includes the state surcharge and airport fee in extra.
  -- Trips with no payment code are not checked.
  select *,
    case when coalesce(payment_type, 0) = 0 then null
      else fare_amount + extra_clean + mta_tax_clean + tip_amount + tolls_amount
        + improvement_surcharge_clean
        + case when vendorid = 1 then 0
            else congestion_surcharge + airport_fee_clean + coalesce(cbd_congestion_fee_clean, 0) end
    end as fare_parts_clean
  from cleaned
)
select *,
  (
    coalesce(vendorid in (1, 2, 6, 7), true)
    and coalesce(rate_code_clean in (1, 2, 3, 4, 5, 6, 99), true)
    and coalesce(abs(improvement_surcharge_clean) in (0, case when tpep_pickup_datetime >= timestamp '2022-12-19' then 1.0 else 0.3 end), true)
    and coalesce(abs(total_amount - fare_parts_clean) < 0.005, true)
    and coalesce(vendorid = 7 or abs(airport_fee_clean) in (0, 1.25, 1.75, 2), true)
    and coalesce(request_source_clean in ('CC', 'A', 'HV0003', 'HV0005') or request_source_clean like 'EH____', true)
  ) as is_valid
from parts
