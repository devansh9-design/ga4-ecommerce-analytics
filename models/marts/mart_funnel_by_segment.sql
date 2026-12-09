-- Session-level closed funnel broken down by device, channel, country and new vs returning.
with sessions as (
    select * from {{ ref('int_session_attributes') }}
),

segmented as (
    {% set dims = ['device_category', 'channel_group', 'country_group', 'user_type'] %}
    {% for d in dims %}
        select
            '{{ d }}' as segment_type,
            {{ d }} as segment_value,
            max_step_reached
        from sessions
        {{ "union all" if not loop.last }}
    {% endfor %}
),

counts as (
    select
        segmented.segment_type,
        segmented.segment_value,
        steps.step_number,
        steps.step_name,
        countif(segmented.max_step_reached >= steps.step_number) as sessions_reached
    from segmented
    cross join {{ funnel_steps_table() }} as steps
    group by 1, 2, 3, 4
)

select
    segment_type,
    segment_value,
    step_number,
    step_name,
    sessions_reached,
    safe_divide(sessions_reached, first_value(sessions_reached) over w) as pct_of_step_1,
    safe_divide(sessions_reached, lag(sessions_reached) over w) as pct_of_previous_step
from counts
window w as (partition by segment_type, segment_value order by step_number)
