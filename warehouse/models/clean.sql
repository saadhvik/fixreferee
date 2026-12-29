{{ config(materialized='external', location=var("work") ~ '/clean.parquet', options={"compression": "zstd"}) }}
-- Every usable row, marked valid or invalid, with the checks it failed.
with added as (
  select * exclude (reasons),
    case when {{ var("total").not_checked_when }} then null
      else {{ var("total").adds.values() | map('string') | join(' + ') }} end as charges_added
  from {{ ref('staged') }}
  where len(reasons) = 0
),
matched as (
  select *, abs({{ var("total").column }} - charges_added) < {{ var("total").tolerance }} as charges_match from added
),
checked as (
  select * exclude (charges_match), list_filter([
    {% for c in var("checks") %}case when not coalesce({{ c.pass }}, true) then '{{ c.name }}' end,
    {% endfor %}null], lambda x: x is not null) as failed_checks
  from matched
)
select *, len(failed_checks) = 0 as is_valid from checked
