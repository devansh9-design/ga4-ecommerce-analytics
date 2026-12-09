-- Landing pages (first page_view path of the session): engagement and conversion.
with pages as (
    select
        coalesce(landing_page_path, '(no page_view in session)') as landing_page_path,
        count(*) as sessions,
        safe_divide(countif(is_engaged), count(*)) as engagement_rate,
        avg(engagement_time_msec) / 1000 as avg_engagement_time_sec,
        safe_divide(countif(orders > 0), count(*)) as session_conversion_rate,
        sum(revenue_usd) as revenue_usd
    from {{ ref('int_session_attributes') }}
    group by 1
)

select
    *,
    row_number() over (order by sessions desc, landing_page_path asc) as page_rank
from pages
qualify page_rank <= 50
