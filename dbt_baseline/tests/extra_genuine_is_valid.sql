-- Every coded trip whose reported total adds up must be valid. Trips today's query already rejects
-- are allowed to stay rejected. Vendor 1 includes its fees in extra. Reported apart from the
-- ordinary tests.
{% set have = adapter.get_columns_in_relation(ref('trips')) | map(attribute='name') | map('lower') | list %}
select 1 from {{ ref('trips') }} t
join read_parquet('{{ env_var("TODAY_OUTPUT") }}') today using (filename, file_row_number)
where coalesce(t.payment_type, 0) <> 0 and today.is_valid and not coalesce(t.is_valid, false)
  and abs(t.total_amount - (
    t.fare_amount + t.extra + t.mta_tax + t.tip_amount + t.tolls_amount + t.improvement_surcharge
    + case when t.vendorid = 1 then 0 else coalesce(t.congestion_surcharge, 0)
        {% for fee in ['airport_fee', 'cbd_congestion_fee'] if fee in have %}
        + coalesce(t.{{ fee }}, 0)
        {% endfor %} end
  )) < 0.005
