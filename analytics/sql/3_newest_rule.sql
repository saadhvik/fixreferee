-- View newest_rule: the last of the five rules to start in or before each month.
select m.month, max_by(r.rule_id, r.start_date) as rule_id
from (select distinct month from all_trips) m
join dim_rule r on substr(r.start_date, 1, 7) <= m.month
group by m.month
