-- One row per purchase event that belongs to a session.
with purchases as (
    select
        session_key,
        user_pseudo_id,
        event_ts,
        transaction_id,
        purchase_revenue_in_usd,
        total_item_quantity,
        row_number() over (
            partition by user_pseudo_id, event_ts, transaction_id
            order by purchase_revenue_in_usd
        ) as dup_rank
    from {{ ref('int_events_sessionized') }}
    where event_name = 'purchase'
)

select
    to_hex(md5(concat(
        user_pseudo_id, '|', cast(event_ts as string), '|',
        coalesce(transaction_id, ''), '|', cast(dup_rank as string)
    ))) as order_key,
    session_key,
    user_pseudo_id,
    event_ts as order_ts,
    date(event_ts) as order_date,
    transaction_id,
    {{ is_placeholder('transaction_id') }} as is_placeholder_transaction_id,
    purchase_revenue_in_usd as revenue_usd,
    total_item_quantity
from purchases
