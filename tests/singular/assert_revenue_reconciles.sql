-- Revenue in the session mart must equal revenue across orders (to the cent).
with s as (select sum(revenue_usd) as rev from {{ ref('mart_sessions') }}),

o as (select coalesce(sum(revenue_usd), 0) as rev from {{ ref('mart_orders') }})

select
    s.rev as session_revenue,
    o.rev as order_revenue
from s cross join o
where abs(s.rev - o.rev) > 0.01
