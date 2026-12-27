-- Fails when the output does not have one row for every source row.
select 1 from (select count(*) as n from {{ ref('trips') }}) where n <> {{ env_var('SOURCE_ROWS') }}
