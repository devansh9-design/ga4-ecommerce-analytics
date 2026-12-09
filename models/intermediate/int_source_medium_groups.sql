-- Top N first-touch source/medium pairs by sessions. Placeholder pairs stay visible on purpose.
with by_sm as (
    select
        concat(
            coalesce(first_touch_source, '(null)'), ' / ', coalesce(first_touch_medium, '(null)')
        ) as source_medium,
        count(*) as sessions
    from {{ ref('int_sessions') }}
    group by source_medium
),

ranked as (
    select
        source_medium,
        sessions,
        row_number() over (order by sessions desc, source_medium asc) as source_medium_rank
    from by_sm
)

select
    source_medium,
    sessions,
    source_medium_rank,
    if(
        source_medium_rank <= {{ var('top_n_source_mediums') }},
        source_medium,
        'All other source/medium'
    ) as source_medium_group
from ranked
