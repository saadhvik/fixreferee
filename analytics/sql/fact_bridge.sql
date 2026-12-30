-- Table fact_bridge: the steps from the reported figure to the correct one, for each month, version
-- of the query, vendor and step. Each settled trip is in one step at most: the last rule it needed.
-- Step 8 holds trips that neither this version nor today's query counts. It isn't everything today's
-- query leaves out: that also has trips this version accepts. fact_what_if gives that total.
-- Fixing the rules in another order would move trips between steps, but never change the two ends.
with placed as (
  select month, scenario, vendorid, cents,
    case
      when is_reported and is_correct then 0
      when is_reported then 9
      when not v7 then 8
      when scenario = 'newest rule missed' then case missed_rule_id
        when 'surcharge_100' then 1 when 'airport_175' then 2 when 'congestion_075' then 4
        when 'airport_200' then 5 else 7 end
      when not v6 then 7
      when not v5 then 6
      when not v4 then 5
      when not v3 then 4
      when not v2 then 3
      when not v1 then 2
      else 1 end as step
  from trip_reports
  where not is_undecided and (is_correct or is_reported) and scenario <> 'up to date'
),
summed as (
  select month, scenario, vendorid, step, count(*) as trips, sum(cents) as cents
  from placed group by month, scenario, vendorid, step
),
steps as (
  -- The reported figure is everything the query counts, including trips counted by mistake.
  select month, scenario, vendorid, 0 as step, sum(trips) as trips, sum(cents) as cents
  from summed where step in (0, 9) group by month, scenario, vendorid
  union all
  select month, scenario, vendorid, step, trips, cents from summed where step between 1 and 8
  union all
  select month, scenario, vendorid, 9, -trips, -cents from summed where step = 9
  union all
  select month, scenario, vendorid, 10, sum(trips), sum(cents)
  from summed where step <> 9 group by month, scenario, vendorid
)
select s.month, s.scenario, s.vendorid as vendor_id, s.step as step_order, n.step_name, n.kind,
  n.rule_id, s.trips, cast(s.cents as decimal(18, 2)) / 100 as charges
from steps s
join (values
  (0, 'Reported by the out-of-date query', 'start', cast(null as varchar)),
  (1, '$1.00 improvement surcharge', 'step', 'surcharge_100'),
  (2, '$1.75 airport fee', 'step', 'airport_175'),
  (3, 'Vendor 7 began reporting', 'step', cast(null as varchar)),
  (4, '$0.75 congestion-zone fee', 'step', 'congestion_075'),
  (5, '$2.00 airport fee', 'step', 'airport_200'),
  (6, 'Request source check added', 'step', cast(null as varchar)),
  (7, 'Request source HV0005 (Lyft)', 'step', 'source_hv0005'),
  (8, 'Left out by both queries', 'step', cast(null as varchar)),
  (9, 'Counted by mistake', 'step', cast(null as varchar)),
  (10, 'Correct figure', 'end', cast(null as varchar))
) as n (step, step_name, kind, rule_id) on n.step = s.step
