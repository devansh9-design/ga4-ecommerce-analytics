-- Sample query from Google's dataset docs
-- (developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset), with the
-- _TABLE_SUFFIX filter added; the filter covers the whole published range, so it returns the
-- same result as the docs' unfiltered query. Compared against staging_basic_counts.
select
    count(*) as event_count,
    count(distinct user_pseudo_id) as user_count,
    count(distinct event_date) as day_count
from {{ source('ga4', 'events') }}
where _table_suffix between '{{ var("start_suffix") }}' and '{{ var("end_suffix") }}'
