-- One row per order (purchase event) with the session's segments; used for AOV statistics.
select
    o.order_key,
    o.session_key,
    o.order_date,
    o.transaction_id,
    o.is_placeholder_transaction_id,
    o.revenue_usd,
    o.total_item_quantity,
    s.device_category,
    s.channel_group,
    s.country_group,
    s.user_type,
    s.season_period
from {{ ref('int_orders') }} as o
inner join {{ ref('int_session_attributes') }} as s on o.session_key = s.session_key
