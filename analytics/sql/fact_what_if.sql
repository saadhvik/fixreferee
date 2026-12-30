-- Table fact_what_if: today's query with any of the five rules switched off. One row for each month
-- with an approved answer and each combination of the rules that had started by that month.
-- Every trip is tested against every combination. No gaps are added together.
with started as (
  select
    max(case when rule_id = 'surcharge_100' then substr(start_date, 1, 7) end) as surcharge_100,
    max(case when rule_id = 'airport_175' then substr(start_date, 1, 7) end) as airport_175,
    max(case when rule_id = 'congestion_075' then substr(start_date, 1, 7) end) as congestion_075,
    max(case when rule_id = 'airport_200' then substr(start_date, 1, 7) end) as airport_200,
    max(case when rule_id = 'source_hv0005' then substr(start_date, 1, 7) end) as source_hv0005
  from dim_rule
),
alike as (
  -- Trips that give the same answer to every check are counted together. This only saves time.
  select month, is_correct, other_checks_ok, surcharge_old, surcharge_new, airport_new,
    airport_no_175, airport_no_200, adds_up_no_075, adds_up_new, source_old, source_new,
    count(*) as trips, sum(cents) as cents
  from trip_answers
  where not is_undecided
  group by month, is_correct, other_checks_ok, surcharge_old, surcharge_new, airport_new,
    airport_no_175, airport_no_200, adds_up_no_075, adds_up_new, source_old, source_new
),
tested as (
  select a.month, a.is_correct, a.trips, a.cents,
    r1.is_off as surcharge_100_off, r2.is_off as airport_175_off, r3.is_off as congestion_075_off,
    r4.is_off as airport_200_off, r5.is_off as source_hv0005_off,
    a.other_checks_ok and a.airport_new
      and case when r1.is_off then a.surcharge_old else a.surcharge_new end
      and (not r2.is_off or a.airport_no_175)
      and case when r3.is_off then a.adds_up_no_075 else a.adds_up_new end
      and (not r4.is_off or a.airport_no_200)
      and case when r5.is_off then a.source_old else a.source_new end as is_reported
  from alike a
  cross join started s
  cross join (values (false), (true)) as r1 (is_off)
  cross join (values (false), (true)) as r2 (is_off)
  cross join (values (false), (true)) as r3 (is_off)
  cross join (values (false), (true)) as r4 (is_off)
  cross join (values (false), (true)) as r5 (is_off)
  where (not r1.is_off or s.surcharge_100 <= a.month)
    and (not r2.is_off or s.airport_175 <= a.month)
    and (not r3.is_off or s.congestion_075 <= a.month)
    and (not r4.is_off or s.airport_200 <= a.month)
    and (not r5.is_off or s.source_hv0005 <= a.month)
)
select month,
  case when surcharge_100_off or airport_175_off or congestion_075_off or airport_200_off
      or source_hv0005_off
    then substr(concat(
      case when surcharge_100_off then ',surcharge_100' else '' end,
      case when airport_175_off then ',airport_175' else '' end,
      case when congestion_075_off then ',congestion_075' else '' end,
      case when airport_200_off then ',airport_200' else '' end,
      case when source_hv0005_off then ',source_hv0005' else '' end), 2)
    else 'none' end as rules_off,
  surcharge_100_off, airport_175_off, congestion_075_off, airport_200_off, source_hv0005_off,
  cast(coalesce(sum(trips) filter (where is_correct), 0) as bigint) as correct_trips,
  cast(coalesce(sum(cents) filter (where is_correct), 0) as decimal(18, 2)) / 100 as correct_charges,
  cast(coalesce(sum(trips) filter (where is_reported), 0) as bigint) as reported_trips,
  cast(coalesce(sum(cents) filter (where is_reported), 0) as decimal(18, 2)) / 100 as reported_charges,
  cast(coalesce(sum(trips) filter (where is_correct and not is_reported), 0) as bigint) as missing_trips,
  cast(coalesce(sum(cents) filter (where is_correct and not is_reported), 0) as decimal(18, 2)) / 100 as missing_charges,
  cast(coalesce(sum(trips) filter (where is_reported and not is_correct), 0) as bigint) as wrongly_counted_trips,
  cast(coalesce(sum(cents) filter (where is_reported and not is_correct), 0) as decimal(18, 2)) / 100 as wrongly_counted_charges
from tested
group by month, surcharge_100_off, airport_175_off, congestion_075_off, airport_200_off,
  source_hv0005_off
