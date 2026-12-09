-- Headline KPIs over the whole window (sessionised events only).
select
    count(distinct user_pseudo_id) as users,
    count(*) as sessions,
    countif(is_engaged) as engaged_sessions,
    safe_divide(countif(is_engaged), count(*)) as engagement_rate,
    countif(orders > 0) as purchase_sessions,
    safe_divide(countif(orders > 0), count(*)) as session_conversion_rate,
    sum(orders) as orders,
    sum(revenue_usd) as revenue_usd,
    safe_divide(sum(revenue_usd), sum(orders)) as aov_usd,
    safe_divide(sum(revenue_usd), count(*)) as revenue_per_session_usd
from {{ ref('int_session_attributes') }}
