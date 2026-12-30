-- Table fact_exposure: one row for each month and rule. "Exposed" means the whole charge of every
-- trip that uses the rule. It does not mean lost, wrong or missing. One trip can use several rules,
-- so never add rules together.
with month_totals as (
  select month, count(*) as month_trips,
    sum(cast(round(total_amount * 100) as bigint)) as month_cents,
    count(request_source) as trips_with_a_source,
    count(*) filter (where abs(abs(improvement_surcharge) - 1.00) < 0.005) as n1,
    sum(cast(round(total_amount * 100) as bigint)) filter (where abs(abs(improvement_surcharge) - 1.00) < 0.005) as c1,
    count(*) filter (where abs(abs(airport_fee) - 1.75) < 0.005) as n2,
    sum(cast(round(total_amount * 100) as bigint)) filter (where abs(abs(airport_fee) - 1.75) < 0.005) as c2,
    count(*) filter (where abs(abs(cbd_congestion_fee) - 0.75) < 0.005) as n3,
    sum(cast(round(total_amount * 100) as bigint)) filter (where abs(abs(cbd_congestion_fee) - 0.75) < 0.005) as c3,
    count(*) filter (where abs(abs(airport_fee) - 2.00) < 0.005) as n4,
    sum(cast(round(total_amount * 100) as bigint)) filter (where abs(abs(airport_fee) - 2.00) < 0.005) as c4,
    count(*) filter (where request_source = 'HV0005') as n5,
    sum(cast(round(total_amount * 100) as bigint)) filter (where request_source = 'HV0005') as c5
  from all_trips
  group by month
),
each_rule as (
  select t.month, r.rule_id, t.month_trips, t.month_cents,
    case
      when r.rule_id = 'source_hv0005' and t.trips_with_a_source = 0 then 'not recorded'
      when t.month < substr(r.start_date, 1, 7) then 'before it started'
      when t.month = substr(r.start_date, 1, 7) then 'started this month'
      when t.month = substr(r.replaced_on, 1, 7) then 'replaced this month'
      when t.month > substr(r.replaced_on, 1, 7) then 'after it was replaced'
      else 'full month' end as rule_status,
    case r.rule_order when 1 then n1 when 2 then n2 when 3 then n3 when 4 then n4 else n5 end as n,
    case r.rule_order when 1 then c1 when 2 then c2 when 3 then c3 when 4 then c4 else c5 end as c
  from month_totals t cross join dim_rule r
)
select month, rule_id, rule_status,
  case when rule_status <> 'not recorded' then n end as exposed_trips,
  case when rule_status <> 'not recorded' then cast(coalesce(c, 0) as decimal(18, 2)) / 100 end as exposed_charges,
  month_trips,
  cast(month_cents as decimal(18, 2)) / 100 as month_charges,
  case when rule_status <> 'not recorded'
    then round(cast(coalesce(c, 0) as double) / cast(month_cents as double), 6) end as share_of_month
from each_rule
