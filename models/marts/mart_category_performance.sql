with item_events as (
    select
        coalesce(item_category, '(null)') as item_category,
        * except (item_category)
    from {{ ref('stg_ga4__event_items') }}
    where session_key is not null
    -- Drop item rows that belong to a duplicated purchase event (same rule as int_orders).
    qualify
        event_name != 'purchase'
        or row_number() over (
            partition by
                {{ order_dedup_key('session_key', 'transaction_id', 'event_ts') }}, item_position
            order by event_ts
        ) = 1
)

select
    item_category,
    {{ is_placeholder('item_category') }} or item_category = '(null)' as is_placeholder_category,
    count(distinct item_id) as distinct_items,
    count(distinct if(event_name = 'view_item', session_key, null)) as view_sessions,
    count(distinct if(event_name = 'add_to_cart', session_key, null)) as add_to_cart_sessions,
    count(distinct if(event_name = 'purchase', session_key, null)) as purchase_sessions,
    safe_divide(
        count(distinct if(event_name = 'add_to_cart', session_key, null)),
        count(distinct if(event_name = 'view_item', session_key, null))
    ) as add_to_cart_rate,
    safe_divide(
        count(distinct if(event_name = 'purchase', session_key, null)),
        count(distinct if(event_name = 'add_to_cart', session_key, null))
    ) as cart_to_purchase_rate,
    coalesce(sum(if(event_name = 'purchase', quantity, null)), 0) as quantity_purchased,
    coalesce(sum(if(event_name = 'purchase', item_revenue_in_usd, null)), 0) as item_revenue_usd
from item_events
group by item_category
