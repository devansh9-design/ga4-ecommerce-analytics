{#- Fails for any row whose value is larger than the previous row's (ordered by order_by),
    within each partition. Used for "funnel steps never increase". -#}
{% test non_increasing(model, column_name, order_by, partition_by=none) %}
with ordered as (
    select
        {{ column_name }} as val,
        lag({{ column_name }}) over (
            {% if partition_by %}partition by {{ partition_by }}{% endif %}
            order by {{ order_by }}
        ) as prev_val
    from {{ model }}
)

select * from ordered where prev_val is not null and val > prev_val
{% endtest %}
