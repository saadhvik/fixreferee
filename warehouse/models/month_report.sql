{{ config(materialized='external', location=var("work") ~ '/report.parquet') }}
-- One row for each group in the settings file. Money is in whole cents, so sums are exact.
select month,
  {% for name, sql in var("report").by.items() %}{{ sql }} as {{ name }}, {% endfor %}
  count(*) as trips,
  count(*) filter (is_valid) as valid_trips,
  {% for c in var("total").adds %}sum(round({{ c }} * 100)::bigint)::bigint as {{ c }}_cents,
  {% endfor %}
  sum(round({{ var("total").column }} * 100)::bigint)::bigint as total_cents,
  sum(round({{ var("total").column }} * 100)::bigint) filter (is_valid)::bigint as valid_total_cents
from {{ ref('clean') }}
group by all
