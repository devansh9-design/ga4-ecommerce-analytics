-- First observed session per user. Only users whose first observed session is their first ever
-- (ga_session_number = 1) get a cohort, so users who first visited before Nov 1 are not
-- mislabelled as new. Weeks start on Sunday: 2020-11-01 is a Sunday, so 13 full weeks fit.
with sessions as (
    select
        user_pseudo_id,
        session_start_ts,
        ga_session_number
    from {{ ref('int_sessions') }}
),

first_session as (
    select
        user_pseudo_id,
        min(session_start_ts) as first_session_ts,
        array_agg(ga_session_number order by session_start_ts limit 1)[safe_offset(0)]
            as first_session_number
    from sessions
    group by user_pseudo_id
)

select
    user_pseudo_id,
    first_session_ts,
    first_session_number,
    first_session_number = 1 as is_new_in_window,
    date_trunc(date(first_session_ts), week(sunday)) as cohort_week  -- noqa: LT01
from first_session
