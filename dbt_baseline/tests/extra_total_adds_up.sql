-- A stronger test that a careful team might add. Reported apart from the ordinary tests.
select 1 from {{ ref('trips') }}
where is_valid and abs(total_amount - fare_parts_clean) >= 0.005
