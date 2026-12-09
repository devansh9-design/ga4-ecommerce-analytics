-- One row per item inside an ecommerce event (UNNEST(items)), read from staging, not the source.
select
    ev.event_date,
    ev.event_ts,
    ev.event_name,
    ev.user_pseudo_id,
    ev.ga_session_id,
    if(
        ev.ga_session_id is null,
        null,
        concat(ev.user_pseudo_id, '-', cast(ev.ga_session_id as string))
    ) as session_key,
    ev.transaction_id,
    it.item_id,
    it.item_name,
    it.item_category,
    it.price_in_usd,
    it.quantity,
    it.item_revenue_in_usd,
    item_position
from {{ ref('stg_ga4__events') }} as ev
cross join unnest(ev.items) as it with offset as item_position
where ev.event_name in ('view_item', 'add_to_cart', 'begin_checkout', 'purchase')
