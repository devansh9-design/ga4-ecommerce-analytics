-- Closed funnel at session level: entities reaching each step, in order.
with funnel as (
    select max_step_reached from {{ ref('int_session_funnel') }}
),

steps as (
    select * from {{ funnel_steps_table() }}
),

counts as (
    select
        steps.step_number,
        steps.step_name,
        countif(funnel.max_step_reached >= steps.step_number) as entities_reached,
        count(*) as entities_total
    from steps
    cross join funnel
    group by steps.step_number, steps.step_name
)

select
    'session' as funnel_level,
    step_number,
    step_name,
    entities_reached,
    entities_total,
    safe_divide(entities_reached, first_value(entities_reached) over w) as pct_of_step_1,
    safe_divide(entities_reached, lag(entities_reached) over w) as pct_of_previous_step,
    1 - safe_divide(entities_reached, lag(entities_reached) over w) as drop_off_from_previous
from counts
window w as (order by step_number)
