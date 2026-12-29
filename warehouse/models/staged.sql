{{ config(materialized='view') }}
-- The published file with our column names and types, and the reasons a row can't be used.
with published as (
  select *, file_row_number as source_row from read_parquet('{{ var("raw_file") }}', file_row_number = true)
),
typed as (
  select
    '{{ var("month") }}' as month, source_row,
    date '{{ var("month") }}-01' as month_start, date '{{ var("month") }}-01' + interval 1 month as month_end,
    {% for c in var("columns") %}
    {% if c.published %}try_cast("{{ c.published }}" as {{ c.type }}){% else %}null::{{ c.type }}{% endif %} as {{ c.name }},
    {% endfor %}
    list_filter([
      {% for c in var("columns") if c.published and c.published_type | lower != c.type %}
      case when "{{ c.published }}" is not null
        and try_cast(try_cast("{{ c.published }}" as {{ c.type }}) as {{ c.published_type }}) is distinct from "{{ c.published }}"
        then 'unreadable {{ c.name }}' end,
      {% endfor %}
      null], lambda x: x is not null) as unreadable
  from published
)
select * exclude (month_start, month_end, unreadable),
  list_concat(unreadable, list_filter([
    {% for q in var("quarantine") %}case when {{ q.when }} then '{{ q.name }}' end,
    {% endfor %}null], lambda x: x is not null)) as reasons
from typed
