# Interview notes

How the analysis works and why it was built this way. Numbers are deliberately **not** repeated
here: they live in generated files ([README](../README.md), [stats report](../reports/stats.md),
[data profile](../reports/data_profile.md)) so they can't go stale.

---

## 1. How a session is defined

GA4 has no session table. A session is identified by the `ga_session_id` event parameter, which
is only unique **per user**, so the key is:

```sql
concat(user_pseudo_id, '-', cast(ga_session_id as string)) as session_key
```

- **Start / end:** min and max `event_timestamp` within the key (UTC).
- **Engaged:** any event in the session has `session_engaged = '1'` (the param is a string in some
  exports and an int in others; the macro reads both).
- **Engagement time:** sum of `engagement_time_msec` across the session's events.
- **Landing page:** `page_location` of the first `page_view` (path only, query string removed).
- **Device / country / source:** first non-null value in the session (they can, rarely, change
  mid-session).
- **New vs returning:** `ga_session_number = 1` → New. Using "first seen in the window" instead
  would wrongly label anyone who visited before 1 Nov as new (left-censoring).
- **Events with no `ga_session_id`** can't be placed in a session. They stay in staging and in
  event counts, are excluded from session, funnel, cohort and RFM models, and their share is
  measured in `mart_data_quality` and reported under Limitations.

## 2. Why the funnel is closed, and counted at session and user level

**Closed** = a session counts at step *k* only if it reached step *k−1* first and then has a
step-*k* event at or after that time. An **open** funnel counts anyone who fired the event,
which lets people who landed straight on checkout (bookmarks, back button, obfuscation glitches)
inflate later steps. You can end up with more `begin_checkout` than `add_to_cart`, which makes
drop-off rates meaningless. The closed funnel is monotonic by construction, and a custom dbt
test (`non_increasing`) enforces it.

Implementation (`closed_funnel` in `macros/ga4_helpers.sql`): step 1 is `min(ts)` of `session_start`; each next
step is `min(ts)` of that event **joined on `ts >= previous step's ts`**. `max_step_reached`
then makes filtering in the dashboard trivial: reaching step *k* ⇔ `max_step_reached >= k`.

**Session vs user level:**
- *Session level* answers "how well does one visit convert?" That's the right unit for UX and
  checkout problems, and it's what an A/B test on the site would randomise on.
- *User level* answers "do people eventually buy?" Many users browse in one session and buy in
  another, so user-level conversion is higher. A session-only view can make the store look worse
  than it is for considered purchases.
- Comparing the two shows how much buying is multi-session. A singular test checks that the user
  funnel never exceeds the session funnel at any step.

## 3. How placeholders were handled

Google documents placeholder values (`<Other>`, `NULL`, `''`) and limited internal consistency;
the data also contains `(data deleted)` and `(not set)`. The principle: **measure, label, keep**.

| Where | Handling |
|---|---|
| All key fields | `mart_data_quality` counts NULL / `<Other>` / `(data deleted)` / `(not set)` / `''` per field, reported in the data profile and README |
| Traffic source | `<Other>`/`(data deleted)` → channel group **Obfuscated**; NULL → **Unknown (NULL)**. Kept, so shares sum to 100% and the reader sees how much is unknowable |
| Country | placeholders/NULL → **Unknown / placeholder**; top 10 real countries by sessions; rest → **All other countries** (not "Other", to avoid confusion with `<Other>`) |
| Items | kept as their own rows with `is_placeholder_item` / `is_placeholder_category` flags; add-to-cart rates above 1 (possible with obfuscation) are flagged, and the dbt test is a *warning*, not a silent cap |
| Purchases | Some orders were logged twice (same session, `transaction_id` and revenue, usually the same second). `int_orders` keeps one order per session + `transaction_id` (session + timestamp for placeholder ids); item rows and session revenue use the same rule. The same id under different users is kept, since that is an obfuscation collision, not a duplicate. The data profile shows events vs orders and revenue before and after. AOV tests exclude zero-revenue orders and say how many |

## 4. Why each statistical test

| Question | Test | Why this one |
|---|---|---|
| Desktop vs mobile conversion; new vs returning | Two-proportion z-test + 95% CI (unpooled SE) | Binary outcome, two independent groups, very large n, so the normal approximation is excellent. Report the CI and relative lift, not just p: with n in the tens of thousands, tiny gaps are "significant" |
| Conversion across many channels | χ² test of independence, then pairwise z-tests with **Holm** correction | χ² answers "is there any difference?" in one test; pairwise tests find *which* differ. Holm controls the family-wise error like Bonferroni but is uniformly more powerful. Groups with expected counts < 5 are dropped (χ² assumption) |
| AOV desktop vs mobile | **Bootstrap** CI for the difference in means + **Mann-Whitney U** | Order values are heavily right-skewed. AOV is a *mean*, so the bootstrap gives a CI for exactly that without assuming normality. Mann-Whitney compares distributions/ranks (it is **not** a test of means or medians) and is robust to outliers. Reporting both shows if a few big orders drive the mean |
| Effect sizes | Cohen's h, Cramér's V, rank-biserial r | Separate "is it real?" from "does it matter?" |

Known caveat: sessions are treated as independent, but one user can have many sessions, so SEs
are a bit optimistic. Fixes: cluster-robust SEs by user, or aggregate to user level.

## 5. Simpson's paradox and confounding

Every comparison here is **observational**: nobody was randomly assigned a device or channel.
Mobile users differ from desktop users in channel mix, country, time of day and intent. Any of
those (a confounder) can create, hide or reverse a raw difference.

**Simpson's paradox**: a trend in aggregated data reverses within every subgroup, because group
sizes differ across a third variable. Classic example (kidney stones, used as a unit test in
`pytests/test_stats.py`): treatment A wins for small *and* large stones, yet B wins overall,
because A got most of the hard cases.

What `analysis/stats.py` does: for each comparison it stratifies by channel, country, device/user
type and season, computes the per-stratum difference, pools them with **Mantel-Haenszel**
weights, and reports whether the sign flips. The report states plainly whether a reversal was
found in this data. If none was, it doesn't invent one and shows the biggest *change* instead.
How to say it, for a gap that does shrink: "Segment A is associated with higher conversion;
part of that gap goes away once we hold channel fixed, so the channel mix explains some of it."
In this dataset the adjustments barely moved any gap, and the report says exactly that.

## 6. A/B test design for the biggest drop-off <a id="ab-test-design"></a>

The step with the lowest continuation rate and the exact sample size are computed from the data
in [reports/stats.md §6](../reports/stats.md#6-ab-test-sizing-for-the-biggest-drop-off).

- **Hypothesis:** simplifying that step (e.g. for checkout: guest checkout, fewer form fields,
  showing shipping cost earlier) increases the share of sessions that continue to the next step.
  H0: no difference; H1: two-sided difference.
- **Unit of randomisation:** user (`user_pseudo_id` / cookie), so returning sessions see a
  consistent experience; analyse at session level with user-clustered SEs, or at user level.
- **Primary metric:** step continuation rate (e.g. `begin_checkout → purchase` per session that
  begins checkout).
- **Secondary:** overall session conversion, revenue per session, AOV.
- **Guardrails:** AOV and revenue per visitor (no "conversion up, basket down"), refund rate,
  page load time and error rate, support contacts. Plus a **sample-ratio-mismatch** check (χ² on
  arm sizes).
- **Sample size** (two proportions, two-sided α = 0.05, power 0.8, MDE = 10% relative):

  n per arm = (z₁₋α/₂ · √(2p̄(1−p̄)) + z₁₋β · √(p₁(1−p₁) + p₂(1−p₂)))² / (p₂ − p₁)²

  with p₁ = baseline, p₂ = p₁ × 1.10, p̄ = (p₁+p₂)/2. Duration = 2n ÷ daily eligible sessions,
  rounded up to whole weeks to cover day-of-week effects. Avoid launching during the holiday
  peak (traffic and intent aren't typical), and don't peek: fix the duration up front or use a
  sequential method.

## 7. Likely interview questions (11)

**1. Why not just count `purchase` events / `view_item` events for the funnel?**
That's an open funnel. Users can enter mid-funnel, so step counts aren't nested and drop-off
rates can go negative. A closed funnel requires order and gives honest drop-offs.

**2. Write the session key and count sessions per day.**
```sql
select
    date(timestamp_micros(event_timestamp)) as day,
    count(distinct concat(user_pseudo_id, '-', cast(
        (select value.int_value from unnest(event_params) where key = 'ga_session_id')
    as string))) as sessions
from `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
where _table_suffix between '20201101' and '20210131'
group by day
```

**3. What does `UNNEST` do, and what's the difference between `cross join unnest` and `left join unnest`?**
It turns an array into rows. `CROSS JOIN UNNEST(items)` drops events with an empty items array;
`LEFT JOIN UNNEST(items) ON TRUE` keeps them with NULL item columns. For event params, use a
correlated subquery `(select value.string_value from unnest(event_params) where key = 'x')` to
pull one key without multiplying rows.

**4. Write a weekly cohort retention query.**
```sql
with first_week as (
    select user_pseudo_id, date_trunc(min(date(session_start_ts)), week(sunday)) as cohort_week
    from sessions group by 1
), activity as (
    select distinct user_pseudo_id, date_trunc(date(session_start_ts), week(sunday)) as wk
    from sessions
)
select
    f.cohort_week,
    date_diff(a.wk, f.cohort_week, week(sunday)) as week_n,
    count(distinct a.user_pseudo_id)
        / any_value(count(distinct f.user_pseudo_id)) over (partition by f.cohort_week) as retention
from first_week f join activity a using (user_pseudo_id)
group by 1, 2
```
(In the project, cohort sizes are joined from a separate CTE, which is clearer than the window
trick.)

**5. When would you use `ROW_NUMBER`, `RANK` and `DENSE_RANK`? Where did you use window functions?**
`ROW_NUMBER` gives unique positions (dedup, "first event per session"); `RANK` leaves gaps after
ties; `DENSE_RANK` doesn't. In this project: `row_number` for the top-N country/source lists and
order keys, `lag`/`first_value` for funnel step-over-step rates, `percent_rank` for RFM scores,
and `sum() over ()` for segment shares.

**6. Why `percent_rank` instead of `NTILE(5)` for RFM?**
Most purchasers have frequency = 1. `NTILE` splits tied values across buckets arbitrarily, so
two identical customers can get different scores, and the scores can change between runs.
`percent_rank` gives ties the same score, deterministically.

**7. How did you keep BigQuery costs at zero?**
Only one model reads the public table: it selects needed columns and filters `_TABLE_SUFFIX`.
Everything downstream reads the small, partitioned/clustered staging table. Every query is
dry-run and logged; anything > 20 GB is refused; dbt has `maximum_bytes_billed`. Exports use
`tabledata.list`, which is free.

**8. What went wrong while building this, and how did you catch it?**
(a) The staging table came out empty: in the BigQuery sandbox every partition expires 60 days
after its *partition date*, so partitioning 2020-21 events by date deleted them on write, and
`not_null` tests pass on an empty table. Fix: cluster instead of partition, plus a test that
staging row count equals the source's (`count(*)` reads 0 bytes). (b) Revenue was inflated by
duplicate purchase events; found by profiling repeated `transaction_id`s, fixed by de-duplicating
orders. (c) A test I wrote assumed users ≤ sessions at every funnel step; it failed because
buying spans visits, which became a finding instead of a bug.

**9. Returning users convert far better than new ones. Should we shift budget to retargeting?**
Not on this evidence alone. It's an association: returning users have already shown intent, so
part of the gap is who they are, not what we did. The actionable piece is the checkout gap
(new users finish checkout much less often), which suggests first-time-buyer friction we can
A/B test, e.g. guest checkout. Cross-device journeys also break session-level attribution.

**10. p is tiny but the lift is small. What do you report?**
The effect size and CI first. With very large n almost everything is "significant"; the
decision depends on whether the gap is worth acting on (practical significance, opportunity
sizing), not on p.

**11. How would you make the pipeline production-ready outside the sandbox?**
Incremental models on `event_date` partitions (with billing, DML is available), source freshness
tests, scheduled runs (Airflow / dbt Cloud / Cloud Composer), session-scoped source/medium
instead of first-touch, a proper order table keyed on `transaction_id`, and alerting on test
failures.
