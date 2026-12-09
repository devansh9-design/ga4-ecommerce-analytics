select
    session_date,
    count(distinct user_pseudo_id) as users,
    count(*) as sessions,
    countif(orders > 0) as purchase_sessions,
    safe_divide(countif(orders > 0), count(*)) as session_conversion_rate,
    sum(orders) as orders,
    sum(revenue_usd) as revenue_usd,
    safe_divide(sum(revenue_usd), nullif(sum(orders), 0)) as aov_usd
from {{ ref('int_session_attributes') }}
group by session_date
