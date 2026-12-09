-- Product performance per item (UNNEST(items) happens in stg_ga4__event_items).
-- Rates are session-based: of sessions that viewed the item, how many added it to cart, etc.
with item_events as (
    select
        concat(coalesce(item_id, '(null)'), ' | ', coalesce(item_name, '(null)')) as item_key,
        *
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
),

items as (
    select
        item_key,
        any_value(item_id) as item_id,
        any_value(item_name) as item_name,
        approx_top_count(coalesce(item_category, '(null)'), 1)[offset(0)].value as item_category,
        count(distinct if(event_name = 'view_item', session_key, null)) as view_sessions,
        count(distinct if(event_name = 'add_to_cart', session_key, null)) as add_to_cart_sessions,
        count(distinct if(event_name = 'purchase', session_key, null)) as purchase_sessions,
        coalesce(sum(if(event_name = 'purchase', quantity, null)), 0) as quantity_purchased,
        coalesce(sum(if(event_name = 'purchase', item_revenue_in_usd, null)), 0) as item_revenue_usd
    from item_events
    group by item_key
),

rated as (
    select
        *,
        safe_divide(add_to_cart_sessions, view_sessions) as add_to_cart_rate,
        safe_divide(purchase_sessions, add_to_cart_sessions) as cart_to_purchase_rate
    from items
),

thresholds as (
    -- Bottom-quartile add-to-cart rate among items with enough views to judge.
    select approx_quantiles(add_to_cart_rate, 4)[offset(1)] as atc_rate_p25
    from rated
    where view_sessions >= {{ var('min_item_view_sessions') }}
)

select
    rated.*,
    {{ is_placeholder('rated.item_name') }} or {{ is_placeholder('rated.item_id') }}
        as is_placeholder_item,
    rated.view_sessions >= {{ var('min_item_view_sessions') }}
    and rated.add_to_cart_rate <= thresholds.atc_rate_p25 as flag_high_views_low_atc,
    -- Obfuscation can put items in add_to_cart events that never had view_item; rate > 1 then.
    rated.add_to_cart_rate > 1 as flag_rate_above_one
from rated
cross join thresholds
