-- Share of NULL and placeholder values in key fields. Measured, not hidden.
{% set ev = ref('stg_ga4__events') %}
{% set it = ref('stg_ga4__event_items') %}
with profiled as (
    {{ profile_field(ev, 'first_touch_source', 'traffic_source.source', 'all events') }}
    union all
    {{ profile_field(ev, 'first_touch_medium', 'traffic_source.medium', 'all events') }}
    union all
    {{ profile_field(ev, 'first_touch_campaign', 'traffic_source.name', 'all events') }}
    union all
    {{ profile_field(ev, 'param_source', 'event_params.source', 'page_view events',
        "event_name = 'page_view'") }}
    union all
    {{ profile_field(ev, 'device_category', 'device.category', 'all events') }}
    union all
    {{ profile_field(ev, 'country', 'geo.country', 'all events') }}
    union all
    {{ profile_field(ev, 'ga_session_id', 'event_params.ga_session_id', 'all events') }}
    union all
    {{ profile_field(ev, 'ga_session_number', 'event_params.ga_session_number', 'all events') }}
    union all
    {{ profile_field(ev, 'page_location', 'event_params.page_location', 'page_view events',
        "event_name = 'page_view'") }}
    union all
    {{ profile_field(ev, 'transaction_id', 'ecommerce.transaction_id', 'purchase events',
        "event_name = 'purchase'") }}
    union all
    {{ profile_field(ev, 'purchase_revenue_in_usd', 'ecommerce.purchase_revenue_in_usd',
        'purchase events', "event_name = 'purchase'") }}
    union all
    {{ profile_field(it, 'item_id', 'items.item_id', 'item rows (ecommerce events)') }}
    union all
    {{ profile_field(it, 'item_name', 'items.item_name', 'item rows (ecommerce events)') }}
    union all
    {{ profile_field(it, 'item_category', 'items.item_category', 'item rows (ecommerce events)') }}
    union all
    {{ profile_field(it, 'item_revenue_in_usd', 'items.item_revenue_in_usd',
        'item rows (purchase events)', "event_name = 'purchase'") }}
)

select
    *,
    null_rows + other_placeholder_rows + data_deleted_rows + not_set_rows + empty_string_rows
        as unusable_rows,
    safe_divide(
        null_rows + other_placeholder_rows + data_deleted_rows + not_set_rows + empty_string_rows,
        total_rows
    ) as unusable_share
from profiled
