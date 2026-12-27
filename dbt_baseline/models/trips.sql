{{ config(materialized='view') }}
select *, filename || '#' || file_row_number as trip_id
from read_parquet('{{ env_var("FIX_OUTPUT") }}')
