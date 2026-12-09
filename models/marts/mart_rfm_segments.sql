with customers as (
    select * from {{ ref('mart_rfm_customers') }}
),

agg as (
    select
        segment,
        count(*) as customers,
        sum(monetary_usd) as revenue_usd,
        avg(recency_days) as avg_recency_days,
        avg(frequency) as avg_frequency,
        avg(monetary_usd) as avg_monetary_usd
    from customers
    group by segment
)

select
    agg.*,
    safe_divide(agg.customers, sum(agg.customers) over ()) as share_of_customers,
    safe_divide(agg.revenue_usd, sum(agg.revenue_usd) over ()) as share_of_revenue,
    actions.description,
    actions.action
from agg
left join {{ ref('rfm_segment_actions') }} as actions on agg.segment = actions.segment
