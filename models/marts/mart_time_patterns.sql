-- Conversion and revenue by day of week x hour of day. All times UTC.
select
    day_of_week_num,
    day_of_week,
    session_hour_utc,
    count(*) as sessions,
    countif(orders > 0) as purchase_sessions,
    safe_divide(countif(orders > 0), count(*)) as session_conversion_rate,
    sum(revenue_usd) as revenue_usd
from {{ ref('int_session_attributes') }}
group by day_of_week_num, day_of_week, session_hour_utc
