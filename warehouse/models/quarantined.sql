{{ config(materialized='external', location=var("work") ~ '/quarantined.parquet', options={"compression": "zstd"}) }}
-- Rows that can't be used, kept as they are, with every reason.
select * from {{ ref('staged') }} where len(reasons) > 0
