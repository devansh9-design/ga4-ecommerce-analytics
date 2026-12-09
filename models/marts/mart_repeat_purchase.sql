-- Repeat purchasing: a purchaser "repeats" if they bought in 2+ distinct sessions.
with purchasers as (
    select
        user_pseudo_id,
        count(distinct session_key) as purchase_sessions
    from {{ ref('int_orders') }}
    group by user_pseudo_id
)

select
    count(*) as purchasers,
    countif(purchase_sessions >= 2) as repeat_purchasers,
    safe_divide(countif(purchase_sessions >= 2), count(*)) as repeat_purchase_rate,
    max(purchase_sessions) as max_purchase_sessions_per_user
from purchasers
