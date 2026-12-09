select
    event_name,
    count(*) as events,
    count(distinct user_pseudo_id) as users,
    safe_divide(count(*), sum(count(*)) over ()) as share_of_events,
    countif(ga_session_id is null) as events_without_session_id
from {{ ref('stg_ga4__events') }}
group by event_name
