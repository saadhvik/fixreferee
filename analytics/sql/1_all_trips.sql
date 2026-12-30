-- View all_trips: every trip TLC published, once. Kept trips and the few set aside as unusable.
select month, source_row, vendorid, tpep_pickup_datetime, ratecodeid, payment_type,
  fare_amount, extra, mta_tax, tip_amount, tolls_amount, improvement_surcharge,
  congestion_surcharge, airport_fee, cbd_congestion_fee, request_source, total_amount,
  is_valid, false as set_aside
from yellow_clean
union all
select month, source_row, vendorid, tpep_pickup_datetime, ratecodeid, payment_type,
  fare_amount, extra, mta_tax, tip_amount, tolls_amount, improvement_surcharge,
  congestion_surcharge, airport_fee, cbd_congestion_fee, request_source, total_amount,
  false as is_valid, true as set_aside
from yellow_set_aside
