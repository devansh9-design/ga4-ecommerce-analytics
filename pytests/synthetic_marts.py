"""SYNTHETIC marts for smoke-testing the app and stats code. Random numbers, not GA4 data.

Written only to a temporary directory by the tests; never to data/marts/.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from app.schema import MART_SCHEMAS

STEPS = ["session_start", "view_item", "add_to_cart", "begin_checkout", "add_shipping_info",
         "add_payment_info", "purchase"]


def build(out_dir: Path, n_sessions: int = 20_000, seed: int = 1) -> None:
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    dates = pd.date_range("2020-11-01", "2021-01-31")
    d = pd.to_datetime(rng.choice(dates, n_sessions))
    step = np.minimum(rng.geometric(0.45, n_sessions), 7)
    buy = step == 7
    orders = buy.astype(int)
    rev = np.where(buy, rng.lognormal(4, 0.7, n_sessions), 0.0)
    seasons = np.select(
        [d < "2020-11-27", d <= "2020-11-30", d < "2021-01-01"],
        ["1. November pre-BFCM (Nov 1-26)", "2. Black Friday-Cyber Monday (Nov 27-30)",
         "3. December"], "4. January")
    s = pd.DataFrame({
        "user_fp": rng.integers(0, n_sessions // 2, n_sessions),
        "session_date": d, "session_hour_utc": rng.integers(0, 24, n_sessions),
        "day_of_week": d.day_name(), "day_of_week_num": (d.day_of_week + 1) % 7 + 1,
        "season_period": seasons,
        "device_category": rng.choice(["desktop", "mobile", "tablet"], n_sessions,
                                      p=[.55, .42, .03]),
        "channel_group": rng.choice(["Direct", "Organic Search", "Referral", "Obfuscated",
                                     "Paid Search"], n_sessions),
        "source_medium": rng.choice(["google / organic", "(direct) / (none)",
                                     "<Other> / <Other>"], n_sessions),
        "country_group": rng.choice(["United States", "India", "Canada",
                                     "All other countries"], n_sessions),
        "user_type": rng.choice(["New", "Returning"], n_sessions, p=[.7, .3]),
        "is_engaged": rng.random(n_sessions) < .6,
        "engagement_time_sec": rng.exponential(60, n_sessions).round(1),
        "landing_page_path": rng.choice(["/", "/store", "/apparel"], n_sessions),
        "page_views": rng.integers(1, 10, n_sessions),
        "max_step_reached": step, "orders": orders, "has_purchase": buy, "revenue_usd": rev,
    })
    t: dict[str, pd.DataFrame] = {"mart_sessions": s}
    t["mart_kpi_summary"] = pd.DataFrame([{
        "users": s.user_fp.nunique(), "sessions": len(s), "engaged_sessions": s.is_engaged.sum(),
        "engagement_rate": s.is_engaged.mean(), "purchase_sessions": buy.sum(),
        "session_conversion_rate": buy.mean(), "orders": orders.sum(), "revenue_usd": rev.sum(),
        "aov_usd": rev.sum() / orders.sum(), "revenue_per_session_usd": rev.sum() / len(s)}])
    daily = s.groupby("session_date").agg(
        users=("user_fp", "nunique"), sessions=("orders", "size"),
        purchase_sessions=("has_purchase", "sum"), orders=("orders", "sum"),
        revenue_usd=("revenue_usd", "sum")).reset_index()
    daily["session_conversion_rate"] = daily.purchase_sessions / daily.sessions
    daily["aov_usd"] = daily.revenue_usd / daily.orders
    t["mart_daily_kpis"] = daily

    def funnel(level, counts):
        f = pd.DataFrame({"funnel_level": level, "step_number": range(1, 8), "step_name": STEPS,
                          "entities_reached": counts, "entities_total": counts[0] + 10})
        f["pct_of_step_1"] = f.entities_reached / counts[0]
        f["pct_of_previous_step"] = f.entities_reached / f.entities_reached.shift(1)
        f["drop_off_from_previous"] = 1 - f.pct_of_previous_step
        return f

    sess_counts = [int((step >= k).sum()) for k in range(1, 8)]
    t["mart_funnel_session"] = funnel("session", sess_counts)
    t["mart_funnel_user"] = funnel("user", [max(c // 2, 1) for c in sess_counts])
    rows = []
    for dim in ["device_category", "channel_group", "country_group", "user_type"]:
        for val, g in s.groupby(dim):
            prev = None
            for k, name in enumerate(STEPS, 1):
                n = int((g.max_step_reached >= k).sum())
                rows.append({"segment_type": dim, "segment_value": val, "step_number": k,
                             "step_name": name, "sessions_reached": n,
                             "pct_of_step_1": n / len(g),
                             "pct_of_previous_step": None if prev is None else n / prev})
                prev = n
    t["mart_funnel_by_segment"] = pd.DataFrame(rows)
    o = s[buy]
    t["mart_orders"] = pd.DataFrame({
        "order_date": o.session_date, "is_placeholder_transaction_id": False,
        "revenue_usd": o.revenue_usd, "total_item_quantity": 2,
        **{c: o[c] for c in ["device_category", "channel_group", "country_group", "user_type",
                             "season_period"]}})
    cd = s.groupby("channel_group").agg(sessions=("orders", "size")).reset_index()
    t["mart_channel_device"] = pd.DataFrame({
        "dimension": "channel_group", "segment": cd.channel_group, "sessions": cd.sessions,
        "users": cd.sessions // 2, "engagement_rate": .6, "purchase_sessions": cd.sessions // 20,
        "session_conversion_rate": .05, "orders": cd.sessions // 20, "revenue_usd": 1000.0,
        "aov_usd": 50.0, "revenue_per_session_usd": 2.0})
    t["mart_time_patterns"] = pd.DataFrame(
        [{"day_of_week_num": dw, "day_of_week": "Sunday", "session_hour_utc": h, "sessions": 10,
          "purchase_sessions": 1, "session_conversion_rate": .1, "revenue_usd": 50.0}
         for dw in range(1, 8) for h in range(24)])
    t["mart_season"] = pd.DataFrame({
        "season_period": sorted(set(seasons)), "days": 20, "sessions": 100,
        "sessions_per_day": 5.0, "purchase_sessions": 5, "session_conversion_rate": .05,
        "orders": 5, "revenue_usd": 500.0, "revenue_per_day_usd": 25.0, "aov_usd": 100.0})
    t["mart_landing_pages"] = pd.DataFrame({
        "landing_page_path": ["/", "/store"], "sessions": [100, 50], "engagement_rate": .5,
        "avg_engagement_time_sec": 30.0, "session_conversion_rate": .02, "revenue_usd": 10.0,
        "page_rank": [1, 2]})
    n_items = 200
    views = rng.integers(10, 3000, n_items)
    atc = (views * rng.uniform(.02, .3, n_items)).astype(int)
    t["mart_item_performance"] = pd.DataFrame({
        "item_key": [f"SYN{i} | Synthetic item {i}" for i in range(n_items)],
        "item_id": [f"SYN{i}" for i in range(n_items)],
        "item_name": [f"Synthetic item {i}" for i in range(n_items)],
        "item_category": rng.choice(["Apparel", "Bags", "Drinkware", "(not set)"], n_items),
        "view_sessions": views, "add_to_cart_sessions": atc, "purchase_sessions": atc // 3,
        "quantity_purchased": atc // 2, "item_revenue_usd": atc * 10.0,
        "add_to_cart_rate": atc / views, "cart_to_purchase_rate": 1 / 3,
        "is_placeholder_item": False,
        "flag_high_views_low_atc": (views >= 100) & (atc / views < .08),
        "flag_rate_above_one": False})
    t["mart_category_performance"] = pd.DataFrame({
        "item_category": ["Apparel", "Bags", "Drinkware", "(not set)"],
        "is_placeholder_category": [False, False, False, True], "distinct_items": 50,
        "view_sessions": 1000, "add_to_cart_sessions": 100, "purchase_sessions": 30,
        "add_to_cart_rate": .1, "cart_to_purchase_rate": .3, "quantity_purchased": 40,
        "item_revenue_usd": [5000.0, 3000.0, 2000.0, 100.0]})
    weeks = pd.date_range("2020-11-01", "2021-01-31", freq="7D")
    t["mart_cohort_retention"] = pd.DataFrame([
        {"cohort_week": w, "weeks_since_first_visit": k,
         "activity_week": w + pd.Timedelta(weeks=k), "cohort_size": 1000,
         "active_users": 1000 if k == 0 else int(1000 * 0.1 / k),
         "retention_rate": 1.0 if k == 0 else 0.1 / k,
         "is_partial_week": w + pd.Timedelta(weeks=k) == weeks[-1]}
        for i, w in enumerate(weeks) for k in range(len(weeks) - i)])
    t["mart_repeat_purchase"] = pd.DataFrame([{
        "purchasers": 900, "repeat_purchasers": 60, "repeat_purchase_rate": 60 / 900,
        "max_purchase_sessions_per_user": 4}])
    segs = ["Champions", "Loyal Customers", "New Customers", "Hibernating", "At Risk"]
    rf = pd.DataFrame({"last_order_date": rng.choice(dates, 900),
                       "frequency": rng.integers(1, 3, 900),
                       "monetary_usd": rng.lognormal(4, .7, 900),
                       "recency_days": rng.integers(1, 92, 900),
                       "r_score": rng.integers(1, 6, 900), "f_score": rng.integers(1, 6, 900),
                       "m_score": rng.integers(1, 6, 900), "segment": rng.choice(segs, 900)})
    rf["rfm_code"] = rf.r_score.astype(str) + rf.f_score.astype(str) + rf.m_score.astype(str)
    t["mart_rfm_customers"] = rf
    g = rf.groupby("segment").agg(customers=("frequency", "size"),
                                  revenue_usd=("monetary_usd", "sum"),
                                  avg_recency_days=("recency_days", "mean"),
                                  avg_frequency=("frequency", "mean"),
                                  avg_monetary_usd=("monetary_usd", "mean")).reset_index()
    g["share_of_customers"] = g.customers / g.customers.sum()
    g["share_of_revenue"] = g.revenue_usd / g.revenue_usd.sum()
    g["description"], g["action"] = "synthetic", "synthetic"
    t["mart_rfm_segments"] = g
    t["mart_event_names"] = pd.DataFrame({
        "event_name": ["page_view", "purchase"], "events": [1000, 10], "users": [500, 9],
        "share_of_events": [1000 / 1010, 10 / 1010], "events_without_session_id": [5, 0]})
    t["mart_data_quality"] = pd.DataFrame([{
        "field": "geo.country", "scope": "all events", "total_rows": 100, "null_rows": 0,
        "other_placeholder_rows": 0, "data_deleted_rows": 0, "not_set_rows": 5,
        "empty_string_rows": 0, "unusable_rows": 5, "unusable_share": .05}])
    for name, cols in MART_SCHEMAS.items():
        t[name][cols].to_parquet(out_dir / f"{name}.parquet", index=False)
