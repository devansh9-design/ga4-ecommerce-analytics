{{ config(materialized='view') }}

-- Events that carry a ga_session_id, with the session key attached.
-- Events with no ga_session_id cannot be assigned to a session; they are excluded here and
-- their share is measured in mart_data_quality and reports/data_profile.md.
select
    concat(user_pseudo_id, '-', cast(ga_session_id as string)) as session_key,
    *
from {{ ref('stg_ga4__events') }}
where ga_session_id is not null
