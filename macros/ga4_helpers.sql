{#- Extract one event_params value by key. -#}
{% macro event_param_int(key) -%}
    (select ep.value.int_value from unnest(event_params) as ep where ep.key = '{{ key }}')
{%- endmacro %}

{% macro event_param_str(key) -%}
    (select ep.value.string_value from unnest(event_params) as ep where ep.key = '{{ key }}')
{%- endmacro %}

{#- session_engaged arrives as string '1' in some exports and int 1 in others; accept both. -#}
{% macro event_param_str_or_int(key) -%}
    (
        select coalesce(ep.value.string_value, cast(ep.value.int_value as string))
        from unnest(event_params) as ep
        where ep.key = '{{ key }}'
    )
{%- endmacro %}

{#- TRUE when a value is NULL or one of the dataset's placeholder strings. -#}
{% macro is_placeholder(col) -%}
    ({{ col }} is null or {{ col }} in (
        {%- for v in var('placeholder_values') -%}
            '{{ v }}'{{ "," if not loop.last }}
        {%- endfor -%}
    ))
{%- endmacro %}

{#- Map first-touch source/medium to a channel group. Obfuscated values get their own bucket. -#}
{% macro channel_group(source, medium) -%}
    case
        when {{ source }} in ('<Other>', '(data deleted)')
            or {{ medium }} in ('<Other>', '(data deleted)') then 'Obfuscated'
        when {{ source }} is null and {{ medium }} is null then 'Unknown (NULL)'
        when {{ source }} = '(direct)' and {{ medium }} in ('(none)', '(not set)') then 'Direct'
        when {{ medium }} = 'organic' then 'Organic Search'
        when {{ medium }} in ('cpc', 'ppc', 'paidsearch') then 'Paid Search'
        when {{ medium }} = 'referral' then 'Referral'
        when {{ medium }} in ('email', 'e-mail') then 'Email'
        when {{ medium }} in ('cpm', 'display', 'banner') then 'Display'
        else 'Other'
    end
{%- endmacro %}

{#-
  Closed funnel: an entity reaches step k only if it reached step k-1 and has a
  step-k event at or after the timestamp at which it reached step k-1.
  Returns one row per entity with the timestamp each step was reached (NULL if not).
-#}
{% macro closed_funnel(events_relation, entity_col) -%}
{%- set steps = var('funnel_steps') -%}
with funnel_events as (
    select
        {{ entity_col }} as entity_id,
        event_name,
        event_ts
    from {{ events_relation }}
    where event_name in (
        {%- for s in steps -%}'{{ s }}'{{ "," if not loop.last }}{%- endfor -%}
    )
),

step_1 as (
    select entity_id, min(event_ts) as reached_ts
    from funnel_events
    where event_name = '{{ steps[0] }}'
    group by entity_id
),
{% for i in range(1, steps | length) %}
step_{{ i + 1 }} as (
    select prev.entity_id, min(fe.event_ts) as reached_ts
    from step_{{ i }} as prev
    inner join funnel_events as fe
        on fe.entity_id = prev.entity_id
        and fe.event_name = '{{ steps[i] }}'
        and fe.event_ts >= prev.reached_ts
    group by prev.entity_id
),
{% endfor %}
entities as (
    select distinct {{ entity_col }} as entity_id from {{ events_relation }}
)

select
    entities.entity_id,
    {% for s in steps -%}
    step_{{ loop.index }}.reached_ts as {{ s }}_ts,
    {% endfor -%}
    (
        {% for s in steps -%}
        if(step_{{ loop.index }}.reached_ts is not null, 1, 0){{ " +" if not loop.last }}
        {% endfor -%}
    ) as max_step_reached
from entities
{% for s in steps -%}
left join step_{{ loop.index }} on entities.entity_id = step_{{ loop.index }}.entity_id
{% endfor %}
{%- endmacro %}

{#- The funnel steps as a small inline table: (step_number, step_name). -#}
{% macro funnel_steps_table() -%}
    unnest([
        {%- for s in var('funnel_steps') %}
        struct({{ loop.index }} as step_number, '{{ s }}' as step_name){{ "," if not loop.last }}
        {%- endfor %}
    ])
{%- endmacro %}

{#- 1-5 score from percent_rank: ties always get the same score (unlike NTILE). -#}
{% macro quintile_score(expr, direction='asc') -%}
    least(5, 1 + cast(floor(percent_rank() over (order by {{ expr }} {{ direction }}) * 5) as int64))
{%- endmacro %}

{#- Placeholder / NULL profile of one column, as one row. -#}
{% macro profile_field(relation, field, label, scope_label, where='true') -%}
    select
        '{{ label }}' as field,
        '{{ scope_label }}' as scope,
        count(*) as total_rows,
        countif({{ field }} is null) as null_rows,
        countif(cast({{ field }} as string) = '<Other>') as other_placeholder_rows,
        countif(cast({{ field }} as string) = '(data deleted)') as data_deleted_rows,
        countif(cast({{ field }} as string) = '(not set)') as not_set_rows,
        countif(cast({{ field }} as string) = '') as empty_string_rows
    from {{ relation }}
    where {{ where }}
{%- endmacro %}

{#- Key that identifies one real order. A purchase tag that fired twice produces two purchase
    events with the same session + transaction_id (or, for placeholder ids, the same session +
    timestamp); both map to one key. Different users sharing an id stay separate orders. -#}
{% macro order_dedup_key(session_key, transaction_id, event_ts) -%}
    if(
        {{ is_placeholder(transaction_id) }},
        concat({{ session_key }}, '|ts|', cast({{ event_ts }} as string)),
        concat({{ session_key }}, '|tx|', {{ transaction_id }})
    )
{%- endmacro %}
