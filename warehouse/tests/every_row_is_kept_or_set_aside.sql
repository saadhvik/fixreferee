-- Rows and every kind of money must match the published file exactly. One row back means a failure.
{% set money = var("total").adds.keys() | list + [var("total").column] %}
with kept as (
  select sum(n) as n{% for c in money %}, sum({{ c }}) as {{ c }}{% endfor %} from (
    select count(*) as n{% for c in money %}, coalesce(sum(round({{ c }} * 100)::bigint), 0) as {{ c }}{% endfor %} from {{ ref('clean') }}
    union all
    select count(*) as n{% for c in money %}, coalesce(sum(round({{ c }} * 100)::bigint), 0) as {{ c }}{% endfor %} from {{ ref('quarantined') }}
  )
),
published as (
  select count(*) as n
  {% for c in var("columns") if c.name in money %}, {% if c.published %}coalesce(sum(round("{{ c.published }}" * 100)::bigint), 0){% else %}0{% endif %} as {{ c.name }}{% endfor %}
  from read_parquet('{{ var("raw_file") }}')
)
select * from kept, published
where kept.n <> published.n{% for c in money %} or kept.{{ c }} <> published.{{ c }}{% endfor %}
