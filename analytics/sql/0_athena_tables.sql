-- Athena only, and not run yet. It points Athena at copies of the reporting layer in S3. Replace
-- BUCKET first. Run each statement on its own, then save files 1 to 5 as views, in order.
create external table yellow_clean (
  source_row bigint, vendorid bigint, tpep_pickup_datetime timestamp, ratecodeid bigint,
  payment_type bigint, fare_amount double, extra double, mta_tax double, tip_amount double,
  tolls_amount double, improvement_surcharge double, congestion_surcharge double, airport_fee double,
  cbd_congestion_fee double, request_source string, total_amount double, is_valid boolean)
partitioned by (month string) stored as parquet location 's3://BUCKET/analytics/clean/';

create external table yellow_set_aside (
  source_row bigint, vendorid bigint, tpep_pickup_datetime timestamp, ratecodeid bigint,
  payment_type bigint, fare_amount double, extra double, mta_tax double, tip_amount double,
  tolls_amount double, improvement_surcharge double, congestion_surcharge double, airport_fee double,
  cbd_congestion_fee double, request_source string, total_amount double)
partitioned by (month string) stored as parquet location 's3://BUCKET/analytics/quarantine/';

-- One row for each trip in a month with an approved answer.
create external table approved_answers (
  month string, source_row bigint, is_valid boolean, left_out boolean)
stored as parquet location 's3://BUCKET/analytics/approved_answers/';

msck repair table yellow_clean;
msck repair table yellow_set_aside;
