-- How trustworthy are purchase events? Duplicates, placeholder ids, missing revenue.
with p as (
    select
        transaction_id,
        purchase_revenue_in_usd,
        ga_session_id
    from {{ ref('stg_ga4__events') }}
    where event_name = 'purchase'
),

per_tx as (
    select
        transaction_id,
        count(*) as n
    from p
    where not {{ is_placeholder('transaction_id') }}
    group by transaction_id
)

select
    (select count(*) from p) as purchase_events,
    (select countif(ga_session_id is null) from p) as purchase_events_without_session_id,
    (select countif({{ is_placeholder('transaction_id') }}) from p)
        as purchase_events_placeholder_transaction_id,
    (select count(*) from per_tx) as distinct_real_transaction_ids,
    (select countif(n > 1) from per_tx) as transaction_ids_seen_more_than_once,
    (select countif(purchase_revenue_in_usd is null) from p) as purchase_events_null_revenue,
    (select countif(purchase_revenue_in_usd = 0) from p) as purchase_events_zero_revenue,
    (select sum(purchase_revenue_in_usd) from p) as revenue_usd_all_purchase_events,
    (select count(*) from {{ ref('int_orders') }}) as orders_after_dedup,
    (select sum(revenue_usd) from {{ ref('int_orders') }}) as revenue_usd_after_dedup
