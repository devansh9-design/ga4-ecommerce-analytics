-- RFM per purchaser. Scores 1-5 from percent_rank, so tied values share a score.
-- Frequency = distinct sessions with a purchase (robust to duplicated purchase events).
with purchasers as (
    select
        user_pseudo_id,
        max(order_date) as last_order_date,
        count(distinct session_key) as frequency,
        coalesce(sum(revenue_usd), 0) as monetary_usd
    from {{ ref('int_orders') }}
    group by user_pseudo_id
),

with_recency as (
    select
        *,
        date_diff(
            date_add(date '{{ var("end_date") }}', interval 1 day), last_order_date, day
        ) as recency_days
    from purchasers
),

scored as (
    select
        *,
        {{ quintile_score('recency_days', 'desc') }} as r_score,
        {{ quintile_score('frequency') }} as f_score,
        {{ quintile_score('monetary_usd') }} as m_score
    from with_recency
)

select
    *,
    concat(cast(r_score as string), cast(f_score as string), cast(m_score as string)) as rfm_code,
    case
        when r_score >= 4 and f_score >= 4 then 'Champions'
        when r_score >= 3 and f_score >= 3 then 'Loyal Customers'
        when r_score = 5 and f_score <= 2 then 'New Customers'
        when r_score = 4 and f_score <= 2 then 'Potential Loyalists'
        when r_score = 3 and f_score <= 2 then 'About to Sleep'
        when r_score <= 2 and f_score >= 4 then "Can't Lose Them"
        when r_score <= 2 and f_score = 3 then 'At Risk'
        else 'Hibernating'
    end as segment
from scored
