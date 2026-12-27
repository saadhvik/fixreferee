WITH raw AS (
  SELECT *
  FROM read_parquet(getvariable('files'), filename = true, file_row_number = true)
),
file_months AS (
  SELECT filename, mode(date_trunc('month', tpep_pickup_datetime)) AS source_month
  FROM raw
  GROUP BY filename
),
cleaned AS (
  SELECT r.*,
    f.source_month,
    r.passenger_count AS passenger_count_clean,
    r.ratecodeid AS rate_code_clean,
    r.extra AS extra_clean,
    CASE
      WHEN f.source_month IN (DATE '2022-12-01', DATE '2023-01-01')
        AND r.vendorid = 1
        AND coalesce(r.payment_type, 0) <> 0
        AND r.mta_tax = 0.80
      THEN 0.50
      ELSE r.mta_tax
    END AS mta_tax_clean,
    r.improvement_surcharge AS improvement_surcharge_clean,
    date_diff('second', r.tpep_pickup_datetime, r.tpep_dropoff_datetime) / 60.0 AS trip_minutes_clean,
    r.airport_fee AS airport_fee_clean
  FROM raw AS r
  JOIN file_months AS f ON r.filename = f.filename
),
parts AS (
  SELECT *,
    CASE WHEN coalesce(payment_type, 0) = 0 THEN NULL
      ELSE fare_amount + extra_clean + mta_tax_clean + tip_amount + tolls_amount
        + improvement_surcharge_clean
        + CASE WHEN vendorid = 1 THEN 0
            ELSE congestion_surcharge + airport_fee_clean END
    END AS fare_parts_clean
  FROM cleaned
)
SELECT * EXCLUDE (source_month),
  (
    coalesce(vendorid IN (1, 2, 6), true)
    AND coalesce(rate_code_clean IN (1, 2, 3, 4, 5, 6, 99), true)
    AND coalesce(abs(improvement_surcharge_clean) IN (0, 0.30), true)
      OR false
  ) AS is_valid
FROM parts
