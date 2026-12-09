-- Every cohort retains 100% of its users in week 0 by definition.
select
    cohort_week,
    retention_rate
from {{ ref('mart_cohort_retention') }}
where weeks_since_first_visit = 0 and abs(retention_rate - 1) > 1e-9
