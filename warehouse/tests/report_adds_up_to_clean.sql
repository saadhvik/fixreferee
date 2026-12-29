-- The report must hold the same trips and the same money as the clean table.
with r as (select sum(trips) as n, sum(valid_trips) as v, sum(total_cents) as c from {{ ref('month_report') }}),
t as (
  select count(*) as n, count(*) filter (is_valid) as v, sum(round({{ var("total").column }} * 100)::bigint) as c
  from {{ ref('clean') }}
)
select * from r, t where (r.n, r.v, r.c) is distinct from (t.n, t.v, t.c)
