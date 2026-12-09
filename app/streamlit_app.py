"""GA4 Merchandise Store analytics dashboard. Reads only data/marts/*.parquet."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import theme as T  # noqa: E402
from app import views as V  # noqa: E402
from app.data import Filters, load, marts_available  # noqa: E402

st.set_page_config(page_title="GA4 Merch Store Analytics", page_icon="📊", layout="wide")


def sidebar_filters() -> Filters:
    s = load("mart_sessions")
    lo, hi = s["session_date"].min().date(), s["session_date"].max().date()
    with st.sidebar:
        st.markdown("### Filters")
        rng = st.date_input("Date range (UTC)", (lo, hi), min_value=lo, max_value=hi)
        start, end = (rng if isinstance(rng, tuple) and len(rng) == 2 else (lo, hi))
        opts = lambda c: sorted(s[c].astype(str).unique())  # noqa: E731
        devices = st.multiselect("Device", opts("device_category"), placeholder="All devices")
        channels = st.multiselect("Channel group", opts("channel_group"),
                                  placeholder="All channels")
        countries = st.multiselect("Country", opts("country_group"),
                                   placeholder="All countries")
        st.caption("Filters apply to views built on the session and order marts; other views "
                   "say when they ignore them.")
        st.divider()
        st.caption(T.DATA_LABEL)
        st.caption("Public, obfuscated sample: placeholder values are kept and labelled. "
                   "All findings are observational.")
    return Filters(start, end, tuple(devices), tuple(channels), tuple(countries))


def main() -> None:
    if not marts_available():
        st.error("No data found in data/marts/. Run `python tasks.py models export` first.")
        st.stop()
    f = sidebar_filters()
    pages = [
        # The default page is always served at "/", so it takes no url_path.
        st.Page(lambda: V.page_overview(f), title="Overview", icon="📈", default=True),
        st.Page(lambda: V.page_funnel(f), title="Funnel", icon="🔻", url_path="funnel"),
        st.Page(lambda: V.page_products(f), title="Products", icon="🛍️", url_path="products"),
        st.Page(lambda: V.page_cohorts(f), title="Cohorts", icon="🗓️", url_path="cohorts"),
        st.Page(lambda: V.page_customers(f), title="Customers (RFM)", icon="👥",
                url_path="customers"),
        st.Page(lambda: V.page_channels(f), title="Channels and devices", icon="📡",
                url_path="channels"),
        st.Page(lambda: V.page_stats(f), title="Experiments and stats", icon="🧪",
                url_path="stats"),
    ]
    nav = st.navigation(pages)
    st.markdown(f"<div style='color:{T.TEXT_2};font-size:0.85rem;margin-bottom:-0.5rem'>"
                f"{T.DATA_LABEL} · Google Merchandise Store</div>", unsafe_allow_html=True)
    nav.run()


main()
