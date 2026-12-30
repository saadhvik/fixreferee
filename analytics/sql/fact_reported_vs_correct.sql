-- Table fact_reported_vs_correct: one row for each month with an approved answer and each version of
-- the query. Reported, correct and gap count only the trips the answer settles.
select month, scenario, missed_rule_id,
  count(*) as trips_in_file,
  cast(sum(cents) as decimal(18, 2)) / 100 as charges_in_file,
  count(*) filter (where is_undecided) as undecided_trips,
  cast(coalesce(sum(cents) filter (where is_undecided), 0) as decimal(18, 2)) / 100 as undecided_charges,
  count(*) filter (where not is_undecided and not is_correct) as not_valid_trips,
  cast(coalesce(sum(cents) filter (where not is_undecided and not is_correct), 0) as decimal(18, 2)) / 100 as not_valid_charges,
  count(*) filter (where not is_undecided and is_correct) as correct_trips,
  cast(coalesce(sum(cents) filter (where not is_undecided and is_correct), 0) as decimal(18, 2)) / 100 as correct_charges,
  count(*) filter (where not is_undecided and is_reported) as reported_trips,
  cast(coalesce(sum(cents) filter (where not is_undecided and is_reported), 0) as decimal(18, 2)) / 100 as reported_charges,
  count(*) filter (where not is_undecided and is_correct and not is_reported) as missing_trips,
  cast(coalesce(sum(cents) filter (where not is_undecided and is_correct and not is_reported), 0) as decimal(18, 2)) / 100 as missing_charges,
  count(*) filter (where not is_undecided and is_reported and not is_correct) as wrongly_counted_trips,
  cast(coalesce(sum(cents) filter (where not is_undecided and is_reported and not is_correct), 0) as decimal(18, 2)) / 100 as wrongly_counted_charges
from trip_reports
group by month, scenario, missed_rule_id
