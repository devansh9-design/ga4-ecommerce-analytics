-- Weekly acquisition cohorts (week of first visit, Sunday start) x weeks since first visit.
with cohorts as (
    select
        user_pseudo_id,
        cohort_week
    from {{ ref('int_user_cohorts') }}
    where is_new_in_window
),

activity as (
    select distinct
        user_pseudo_id,
        date_trunc(date(session_start_ts), week(sunday)) as activity_week  -- noqa: LT01
    from {{ ref('int_sessions') }}
),

sizes as (
    select
        cohort_week,
        count(*) as cohort_size
    from cohorts
    group by cohort_week
),

retained as (
    select
        c.cohort_week,
        a.activity_week,
        date_diff(a.activity_week, c.cohort_week, week(sunday)) as weeks_since_first_visit,  -- noqa: LT01, LT05
        count(distinct a.user_pseudo_id) as active_users
    from cohorts as c
    inner join activity as a
        on c.user_pseudo_id = a.user_pseudo_id
            and c.cohort_week <= a.activity_week
    group by c.cohort_week, a.activity_week, weeks_since_first_visit
)

select
    r.cohort_week,
    r.weeks_since_first_visit,
    r.activity_week,
    s.cohort_size,
    r.active_users,
    safe_divide(r.active_users, s.cohort_size) as retention_rate,
    -- The final week (starting 2021-01-31) has a single day of data.
    date_add(r.activity_week, interval 6 day) > date '{{ var("end_date") }}' as is_partial_week
from retained as r
inner join sizes as s on r.cohort_week = s.cohort_week
