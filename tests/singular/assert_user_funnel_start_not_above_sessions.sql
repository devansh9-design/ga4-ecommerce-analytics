-- Every user who reached session_start has at least one such session, so step-1 users can
-- never exceed step-1 sessions. (Later steps CAN: the user funnel lets steps span sessions,
-- e.g. add to cart in one visit and pay in another.)
select
    u.entities_reached as users_at_start,
    s.entities_reached as sessions_at_start
from {{ ref('mart_funnel_user') }} as u
inner join {{ ref('mart_funnel_session') }} as s on u.step_number = s.step_number
where u.step_number = 1 and u.entities_reached > s.entities_reached
