-- One row per order. Duplicate purchase events (the same order logged twice) are removed:
-- see order_dedup_key. reports/data_profile.md quantifies how many were dropped.
with purchases as (
    select
        session_key,
        user_pseudo_id,
        event_ts,
        transaction_id,
        purchase_revenue_in_usd,
        total_item_quantity,
        {{ order_dedup_key('session_key', 'transaction_id', 'event_ts') }} as order_key_raw
    from {{ ref('int_events_sessionized') }}
    where event_name = 'purchase'
),

deduped as (
    select *
    from purchases
    qualify row_number() over (
            partition by order_key_raw
            order by event_ts asc, purchase_revenue_in_usd desc
        ) = 1
)

select
    to_hex(md5(order_key_raw)) as order_key,
    session_key,
    user_pseudo_id,
    event_ts as order_ts,
    date(event_ts) as order_date,
    transaction_id,
    {{ is_placeholder('transaction_id') }} as is_placeholder_transaction_id,
    purchase_revenue_in_usd as revenue_usd,
    total_item_quantity
from deduped
