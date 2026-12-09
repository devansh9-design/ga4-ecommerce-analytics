-- Top N countries by sessions (placeholders excluded from the ranking); the rest are grouped.
with by_country as (
    select
        country,
        count(*) as sessions
    from {{ ref('int_sessions') }}
    where not {{ is_placeholder('country') }}
    group by country
),

ranked as (
    select
        country,
        sessions,
        row_number() over (order by sessions desc, country asc) as country_rank
    from by_country
)

select
    country,
    sessions,
    country_rank,
    if(country_rank <= {{ var('top_n_countries') }}, country, 'All other countries')
        as country_group
from ranked
