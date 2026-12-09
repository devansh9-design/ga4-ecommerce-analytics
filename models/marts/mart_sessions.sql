-- One row per session: the dashboard's main table (filters: date, device, channel, country).
select
    session_key,
    farm_fingerprint(user_pseudo_id) as user_fp,
    session_date,
    session_hour_utc,
    day_of_week,
    day_of_week_num,
    season_period,
    device_category,
    channel_group,
    source_medium,
    country_group,
    user_type,
    is_engaged,
    round(engagement_time_msec / 1000, 1) as engagement_time_sec,
    landing_page_path,
    page_views,
    max_step_reached,
    orders,
    orders > 0 as has_purchase,
    revenue_usd
from {{ ref('int_session_attributes') }}
