"""Column contract for every exported mart. Shared by the exporter, the app and the tests."""

MART_SCHEMAS: dict[str, list[str]] = {
    "mart_kpi_summary": [
        "users", "sessions", "engaged_sessions", "engagement_rate", "purchase_sessions",
        "session_conversion_rate", "orders", "revenue_usd", "aov_usd", "revenue_per_session_usd",
    ],
    "mart_daily_kpis": [
        "session_date", "users", "sessions", "purchase_sessions", "session_conversion_rate",
        "orders", "revenue_usd", "aov_usd",
    ],
    "mart_sessions": [
        "user_fp", "session_date", "session_hour_utc", "day_of_week", "day_of_week_num",
        "season_period", "device_category", "channel_group", "source_medium", "country_group",
        "user_type", "is_engaged", "engagement_time_sec", "landing_page_path", "page_views",
        "max_step_reached", "orders", "has_purchase", "revenue_usd",
    ],
    "mart_funnel_session": [
        "funnel_level", "step_number", "step_name", "entities_reached", "entities_total",
        "pct_of_step_1", "pct_of_previous_step", "drop_off_from_previous",
    ],
    "mart_funnel_user": [
        "funnel_level", "step_number", "step_name", "entities_reached", "entities_total",
        "pct_of_step_1", "pct_of_previous_step", "drop_off_from_previous",
    ],
    "mart_funnel_by_segment": [
        "segment_type", "segment_value", "step_number", "step_name", "sessions_reached",
        "pct_of_step_1", "pct_of_previous_step",
    ],
    "mart_orders": [
        "order_date", "is_placeholder_transaction_id", "revenue_usd", "total_item_quantity",
        "device_category", "channel_group", "country_group", "user_type", "season_period",
    ],
    "mart_channel_device": [
        "dimension", "segment", "sessions", "users", "engagement_rate", "purchase_sessions",
        "session_conversion_rate", "orders", "revenue_usd", "aov_usd", "revenue_per_session_usd",
    ],
    "mart_time_patterns": [
        "day_of_week_num", "day_of_week", "session_hour_utc", "sessions", "purchase_sessions",
        "session_conversion_rate", "revenue_usd",
    ],
    "mart_season": [
        "season_period", "days", "sessions", "sessions_per_day", "purchase_sessions",
        "session_conversion_rate", "orders", "revenue_usd", "revenue_per_day_usd", "aov_usd",
    ],
    "mart_landing_pages": [
        "landing_page_path", "sessions", "engagement_rate", "avg_engagement_time_sec",
        "session_conversion_rate", "revenue_usd", "page_rank",
    ],
    "mart_item_performance": [
        "item_key", "item_id", "item_name", "item_category", "view_sessions",
        "add_to_cart_sessions", "purchase_sessions", "quantity_purchased", "item_revenue_usd",
        "add_to_cart_rate", "cart_to_purchase_rate", "is_placeholder_item",
        "flag_high_views_low_atc", "flag_rate_above_one",
    ],
    "mart_category_performance": [
        "item_category", "is_placeholder_category", "distinct_items", "view_sessions",
        "add_to_cart_sessions", "purchase_sessions", "add_to_cart_rate", "cart_to_purchase_rate",
        "quantity_purchased", "item_revenue_usd",
    ],
    "mart_cohort_retention": [
        "cohort_week", "weeks_since_first_visit", "activity_week", "cohort_size", "active_users",
        "retention_rate", "is_partial_week",
    ],
    "mart_repeat_purchase": [
        "purchasers", "repeat_purchasers", "repeat_purchase_rate",
        "max_purchase_sessions_per_user",
    ],
    "mart_rfm_customers": [
        "last_order_date", "frequency", "monetary_usd", "recency_days", "r_score", "f_score",
        "m_score", "rfm_code", "segment",
    ],
    "mart_rfm_segments": [
        "segment", "customers", "revenue_usd", "avg_recency_days", "avg_frequency",
        "avg_monetary_usd", "share_of_customers", "share_of_revenue", "description", "action",
    ],
    "mart_event_names": [
        "event_name", "events", "users", "share_of_events", "events_without_session_id",
    ],
    "mart_data_quality": [
        "field", "scope", "total_rows", "null_rows", "other_placeholder_rows",
        "data_deleted_rows", "not_set_rows", "empty_string_rows", "unusable_rows",
        "unusable_share",
    ],
}
