-- Session-level dimensions used by every mart, so all marts segment identically.
with sessions as (
    select * from {{ ref('int_sessions') }}
),

funnel as (
    select
        entity_id as session_key,
        max_step_reached
    from {{ ref('int_session_funnel') }}
)

select
    s.session_key,
    s.user_pseudo_id,
    s.session_start_ts,
    date(s.session_start_ts) as session_date,
    extract(hour from s.session_start_ts) as session_hour_utc,
    format_date('%A', date(s.session_start_ts)) as day_of_week,
    extract(dayofweek from s.session_start_ts) as day_of_week_num,
    case
        when date(s.session_start_ts) between '2020-11-27' and '2020-11-30'
            then '2. Black Friday-Cyber Monday (Nov 27-30)'
        when date(s.session_start_ts) < '2020-11-27' then '1. November pre-BFCM (Nov 1-26)'
        when date(s.session_start_ts) < '2021-01-01' then '3. December'
        else '4. January'
    end as season_period,
    coalesce(s.device_category, 'Unknown (NULL)') as device_category,
    {{ channel_group('s.first_touch_source', 's.first_touch_medium') }} as channel_group,
    coalesce(smg.source_medium_group, 'All other source/medium') as source_medium,
    case
        when {{ is_placeholder('s.country') }} then 'Unknown / placeholder'
        else coalesce(cg.country_group, 'All other countries')
    end as country_group,
    case
        when s.ga_session_number = 1 then 'New'
        when s.ga_session_number > 1 then 'Returning'
        else 'Unknown'
    end as user_type,
    s.ga_session_number,
    s.is_engaged,
    s.engagement_time_msec,
    regexp_extract(s.landing_page_location, r'^https?://[^/]+(/[^?#]*)') as landing_page_path,
    s.events,
    s.page_views,
    s.session_start_events,
    f.max_step_reached,
    s.orders,
    s.revenue_usd
from sessions as s
left join funnel as f on s.session_key = f.session_key
left join {{ ref('int_country_groups') }} as cg on s.country = cg.country
left join {{ ref('int_source_medium_groups') }} as smg
    on concat(
            coalesce(s.first_touch_source, '(null)'),
            ' / ',
            coalesce(s.first_touch_medium, '(null)')
        ) = smg.source_medium
