-- One row per session (user_pseudo_id + ga_session_id). Orders and revenue come from the
-- de-duplicated int_orders so every downstream mart agrees on them.
with events as (
    select * from {{ ref('int_events_sessionized') }}
),

session_orders as (
    select
        session_key,
        count(*) as orders,
        coalesce(sum(revenue_usd), 0) as revenue_usd
    from {{ ref('int_orders') }}
    group by session_key
),

sessions as (

    select
        session_key,
        any_value(user_pseudo_id) as user_pseudo_id,
        any_value(ga_session_id) as ga_session_id,
        min(event_ts) as session_start_ts,
        max(event_ts) as session_end_ts,
        min(ga_session_number) as ga_session_number,
        coalesce(logical_or(session_engaged_raw = '1'), false) as is_engaged,
        sum(coalesce(engagement_time_msec, 0)) as engagement_time_msec,
        -- Attributes can in principle vary within a session; take the first non-null value.
        array_agg(device_category ignore nulls order by event_ts limit 1)[safe_offset(0)]
            as device_category,
        array_agg(country ignore nulls order by event_ts limit 1)[safe_offset(0)] as country,
        array_agg(first_touch_source ignore nulls order by event_ts limit 1)[safe_offset(0)]
            as first_touch_source,
        array_agg(first_touch_medium ignore nulls order by event_ts limit 1)[safe_offset(0)]
            as first_touch_medium,
        array_agg(param_source ignore nulls order by event_ts limit 1)[safe_offset(0)]
            as session_param_source,
        array_agg(param_medium ignore nulls order by event_ts limit 1)[safe_offset(0)]
            as session_param_medium,
        array_agg(
            if(event_name = 'page_view', page_location, null) ignore nulls order by event_ts limit 1
        )[safe_offset(0)] as landing_page_location,
        count(*) as events,
        countif(event_name = 'session_start') as session_start_events,
        countif(event_name = 'page_view') as page_views,
        countif(event_name = 'purchase') as purchase_events
    from events
    group by session_key
)

select
    sessions.*,
    coalesce(session_orders.orders, 0) as orders,
    coalesce(session_orders.revenue_usd, 0) as revenue_usd
from sessions
left join session_orders on sessions.session_key = session_orders.session_key
