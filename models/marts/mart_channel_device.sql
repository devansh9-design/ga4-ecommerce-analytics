-- Channel and device economics.
with sessions as (
    select * from {{ ref('int_session_attributes') }}
),

segmented as (
    select
        'channel_group' as dimension,
        channel_group as segment,
        *
    from sessions
    union all
    select
        'source_medium' as dimension,
        source_medium as segment,
        *
    from sessions
    union all
    select
        'device_category' as dimension,
        device_category as segment,
        *
    from sessions
    union all
    select
        'channel_x_device' as dimension,
        concat(channel_group, ' | ', device_category) as segment,
        *
    from sessions
)

select
    dimension,
    segment,
    count(*) as sessions,
    count(distinct user_pseudo_id) as users,
    safe_divide(countif(is_engaged), count(*)) as engagement_rate,
    countif(orders > 0) as purchase_sessions,
    safe_divide(countif(orders > 0), count(*)) as session_conversion_rate,
    sum(orders) as orders,
    sum(revenue_usd) as revenue_usd,
    safe_divide(sum(revenue_usd), nullif(sum(orders), 0)) as aov_usd,
    safe_divide(sum(revenue_usd), count(*)) as revenue_per_session_usd
from segmented
group by dimension, segment
