-- Table fact_month_vendor: one row for each month and vendor. Money is summed in whole cents.
select month, vendorid as vendor_id,
  count(*) as trips,
  count(*) filter (where is_valid) as valid_trips,
  count(*) filter (where not is_valid and not set_aside) as invalid_trips,
  count(*) filter (where set_aside) as set_aside_trips,
  count(*) filter (where total_amount < 0) as refund_trips,
  count(*) filter (where coalesce(payment_type, 0) = 0) as no_payment_code_trips,
  cast(sum(cast(round(total_amount * 100) as bigint)) as decimal(18, 2)) / 100 as total_charges,
  cast(coalesce(sum(cast(round(total_amount * 100) as bigint)) filter (where is_valid), 0) as decimal(18, 2)) / 100 as valid_charges,
  cast(coalesce(sum(cast(round(total_amount * 100) as bigint)) filter (where total_amount < 0), 0) as decimal(18, 2)) / 100 as refund_charges,
  cast(coalesce(sum(cast(round(total_amount * 100) as bigint)) filter (where coalesce(payment_type, 0) = 0), 0) as decimal(18, 2)) / 100 as no_payment_code_charges,
  cast(sum(cast(round(fare_amount * 100) as bigint)) as decimal(18, 2)) / 100 as fare,
  cast(sum(cast(round(extra * 100) as bigint)) as decimal(18, 2)) / 100 as extra,
  cast(sum(cast(round(mta_tax * 100) as bigint)) as decimal(18, 2)) / 100 as mta_tax,
  cast(sum(cast(round(tip_amount * 100) as bigint)) as decimal(18, 2)) / 100 as card_tips,
  cast(sum(cast(round(tolls_amount * 100) as bigint)) as decimal(18, 2)) / 100 as tolls,
  cast(sum(cast(round(improvement_surcharge * 100) as bigint)) as decimal(18, 2)) / 100 as improvement_surcharge,
  cast(sum(cast(round(congestion_surcharge * 100) as bigint)) as decimal(18, 2)) / 100 as state_congestion_surcharge,
  cast(sum(cast(round(airport_fee * 100) as bigint)) as decimal(18, 2)) / 100 as airport_fee,
  cast(sum(cast(round(cbd_congestion_fee * 100) as bigint)) as decimal(18, 2)) / 100 as congestion_zone_fee
from all_trips
group by month, vendorid
