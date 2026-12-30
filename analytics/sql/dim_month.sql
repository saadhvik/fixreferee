-- Table dim_month: one row for each month TLC has published since January 2022.
with months as (select distinct month from all_trips),
answered as (select distinct month from approved_answers)
select m.month,
  cast(m.month || '-01' as date) as month_start,
  year(cast(m.month || '-01' as date)) as year,
  quarter(cast(m.month || '-01' as date)) as quarter,
  month(cast(m.month || '-01' as date)) as month_number,
  date_diff('day', cast(m.month || '-01' as date),
    cast(cast(m.month || '-01' as date) + interval '1' month as date)) as days_in_month,
  a.month is not null as has_approved_answer,
  l.rule_id as newest_rule_id
from months m
left join answered a on a.month = m.month
left join newest_rule l on l.month = m.month
