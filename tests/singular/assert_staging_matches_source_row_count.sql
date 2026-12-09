-- Staging must hold every source event in the window. Guards against silently empty tables
-- (e.g. sandbox partition expiry). count(*) on the source reads no columns: 0 bytes.
with src as (
    select count(*) as n
    from {{ source('ga4', 'events') }}
    where _table_suffix between '{{ var("start_suffix") }}' and '{{ var("end_suffix") }}'
),

stg as (
    select count(*) as n from {{ ref('stg_ga4__events') }}
)

select
    src.n as source_rows,
    stg.n as staging_rows
from src cross join stg
where src.n != stg.n or stg.n = 0
