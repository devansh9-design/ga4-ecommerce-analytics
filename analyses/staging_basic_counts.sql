select
    count(*) as event_count,
    count(distinct user_pseudo_id) as user_count,
    count(distinct event_date) as day_count,
    min(event_date) as first_day,
    max(event_date) as last_day
from {{ ref('stg_ga4__events') }}
