-- At each step, users reaching it can't exceed sessions reaching it.
select u.step_name
from {{ ref('mart_funnel_user') }} as u
inner join {{ ref('mart_funnel_session') }} as s on u.step_number = s.step_number
where u.entities_reached > s.entities_reached
