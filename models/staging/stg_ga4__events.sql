{{
    config(
        cluster_by=['event_name', 'user_pseudo_id']
    )
}}

-- Not partitioned on purpose: in the BigQuery sandbox every partition expires 60 days after
-- its partition date, so 2020-21 partitions would be deleted the moment they were written.

-- The only model that reads the public events table. Selects just the columns the project
-- needs (never SELECT *) and filters _TABLE_SUFFIX to the analysis window.
select
    parse_date('%Y%m%d', event_date) as event_date,
    timestamp_micros(event_timestamp) as event_ts,
    event_name,
    user_pseudo_id,
    timestamp_micros(user_first_touch_timestamp) as user_first_touch_ts,
    {{ event_param_int('ga_session_id') }} as ga_session_id,
    {{ event_param_int('ga_session_number') }} as ga_session_number,
    {{ event_param_str_or_int('session_engaged') }} as session_engaged_raw,
    {{ event_param_int('engagement_time_msec') }} as engagement_time_msec,
    {{ event_param_str('page_location') }} as page_location,
    {{ event_param_str('source') }} as param_source,
    {{ event_param_str('medium') }} as param_medium,
    device.category as device_category,
    geo.country,
    traffic_source.source as first_touch_source,
    traffic_source.medium as first_touch_medium,
    traffic_source.name as first_touch_campaign,
    ecommerce.transaction_id,
    ecommerce.purchase_revenue_in_usd,
    ecommerce.total_item_quantity,
    array(
        select as struct
            it.item_id,
            it.item_name,
            it.item_category,
            it.price_in_usd,
            it.quantity,
            it.item_revenue_in_usd
        from unnest(items) as it
    ) as items
from {{ source('ga4', 'events') }}
where _table_suffix between '{{ var("start_suffix") }}' and '{{ var("end_suffix") }}'
