-- View trip_reports: the same trips under three versions of the query, one row for each.
select t.*, s.scenario, r.rule_id as missed_rule_id,
  case s.scenario
    when 'never updated' then t.v0
    when 'up to date' then t.v7
    else case r.rule_id
      when 'surcharge_100' then t.no_surcharge_100
      when 'airport_175' then t.no_airport_175
      when 'congestion_075' then t.no_congestion_075
      when 'airport_200' then t.no_airport_200
      when 'source_hv0005' then t.no_source_hv0005 end
  end as is_reported
from trip_answers t
cross join (values ('never updated'), ('newest rule missed'), ('up to date')) as s (scenario)
left join newest_rule r on r.month = t.month and s.scenario = 'newest rule missed'
where s.scenario <> 'newest rule missed' or r.rule_id is not null
