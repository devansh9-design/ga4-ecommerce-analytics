-- Holiday season (BFCM, December) vs the rest of November and January.
select
    season_period,
    count(distinct session_date) as days,
    count(*) as sessions,
    safe_divide(count(*), count(distinct session_date)) as sessions_per_day,
    countif(orders > 0) as purchase_sessions,
    safe_divide(countif(orders > 0), count(*)) as session_conversion_rate,
    sum(orders) as orders,
    sum(revenue_usd) as revenue_usd,
    safe_divide(sum(revenue_usd), count(distinct session_date)) as revenue_per_day_usd,
    safe_divide(sum(revenue_usd), nullif(sum(orders), 0)) as aov_usd
from {{ ref('int_session_attributes') }}
group by season_period
