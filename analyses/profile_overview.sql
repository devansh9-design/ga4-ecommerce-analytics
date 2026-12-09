-- Sessions, session-id coverage and the session-start gap.
with ev as (
    select
        countif(ga_session_id is null) as events_without_session_id,
        count(*) as events,
        count(distinct if(ga_session_id is null, user_pseudo_id, null))
            as users_with_unsessioned_events
    from {{ ref('stg_ga4__events') }}
),

s as (
    select
        count(*) as sessions,
        count(distinct user_pseudo_id) as sessionised_users,
        countif(session_start_events = 0) as sessions_without_session_start,
        countif(session_start_events > 1) as sessions_with_multiple_session_start,
        countif(ga_session_number is null) as sessions_without_session_number,
        countif(is_engaged) as engaged_sessions,
        countif(landing_page_location is null) as sessions_without_page_view,
        countif(orders > 0) as purchase_sessions,
        countif(orders > 0 and session_start_events = 0) as purchase_sessions_without_session_start
    from {{ ref('int_sessions') }}
),

f as (
    select countif(max_step_reached = 7) as closed_funnel_purchase_sessions
    from {{ ref('int_session_funnel') }}
)

select
    ev.*,
    s.*,
    f.*
from ev cross join s cross join f
