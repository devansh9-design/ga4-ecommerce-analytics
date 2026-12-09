"""Dashboard pages. Every number shown is computed from data/marts/*.parquet."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from app import theme as T
from app.data import Filters, funnel_counts, kpis, load, segment_table

ROOT = Path(__file__).resolve().parents[1]

SEGMENT_LABELS = {
    "device_category": "Device",
    "channel_group": "Channel group",
    "source_medium": "Source / medium",
    "country_group": "Country",
    "user_type": "New vs returning",
}


def _note_unfiltered(what: str = "This view") -> None:
    st.caption(f"{what} comes from a pre-aggregated mart and ignores the sidebar filters.")


def _fmt(v: float, fmt: str) -> str:
    """Python-format a value with a d3-style spec ('$' prefix allowed)."""
    if v != v:
        return ""
    return "$" + format(v, fmt[1:]) if fmt.startswith("$") else format(v, fmt)


def _bar(df, x, y, color_col=None, cmap=None, title="", fmt=".1%", orientation="h", height=360):
    fig = px.bar(
        df, x=x, y=y, orientation=orientation, title=title,
        color=color_col, color_discrete_map=cmap,
        text=df[x if orientation == "h" else y].map(lambda v: _fmt(v, fmt)),
    )
    fig.update_traces(textposition="outside", cliponaxis=False, marker_cornerradius=4)
    fig.update_layout(showlegend=False)
    if orientation == "h":
        fig.update_yaxes(categoryorder="total ascending", title=None)
        top = float(df[x].max()) if len(df) else 1.0
        # 18% headroom so the outside value labels are never clipped.
        fig.update_xaxes(tickformat=fmt, title=None, range=[0, top * 1.18])
    return T.style(fig, height)


# ----------------------------------------------------------------------------- Overview


def page_overview(f: Filters) -> None:
    st.header("Overview")
    s = f.apply(load("mart_sessions"))
    if s.empty:
        st.warning("No sessions match the filters.")
        return
    k = kpis(s)
    daily = (
        s.groupby("session_date")
        .agg(users=("user_fp", "nunique"), sessions=("has_purchase", "size"),
             conv=("has_purchase", "mean"), revenue=("revenue_usd", "sum"),
             orders=("orders", "sum"))
        .reset_index()
    )
    daily["aov"] = daily["revenue"] / daily["orders"].where(daily["orders"] > 0)
    c = st.columns(5)
    c[0].metric("Users", f"{k['users']:,}", chart_data=daily["users"], chart_type="area",
                border=True)
    c[1].metric("Sessions", f"{k['sessions']:,}", chart_data=daily["sessions"],
                chart_type="area", border=True)
    c[2].metric("Session conversion", T.pct(k["conversion"]), chart_data=daily["conv"],
                chart_type="line", border=True,
                help="Share of sessions with at least one purchase event.")
    c[3].metric("Revenue", T.usd(k["revenue"]), chart_data=daily["revenue"], chart_type="bar",
                border=True)
    c[4].metric("AOV", T.usd(k["aov"], 2), chart_data=daily["aov"].fillna(0),
                chart_type="line", border=True, help="Revenue ÷ orders (purchase events).")
    st.caption("Sparklines: daily values across the selected date range (UTC days).")

    left, right = st.columns(2)
    fig = px.line(daily, x="session_date", y="sessions", title="Sessions per day")
    fig.update_xaxes(title=None)
    fig.update_yaxes(title=None)
    left.plotly_chart(T.style(fig, 320), width="stretch")
    fig = px.bar(daily, x="session_date", y="revenue", title="Revenue per day (USD)")
    fig.update_traces(marker_color=T.SERIES[0])
    fig.update_xaxes(title=None)
    fig.update_yaxes(title=None, tickprefix="$")
    right.plotly_chart(T.style(fig, 320), width="stretch")

    st.subheader("Holiday season vs January")
    season = (
        s.groupby("season_period", observed=True)
        .agg(days=("session_date", "nunique"), sessions=("has_purchase", "size"),
             conversion=("has_purchase", "mean"), revenue=("revenue_usd", "sum"),
             orders=("orders", "sum"))
        .reset_index()
    )
    season["revenue_per_day"] = season["revenue"] / season["days"]
    season["sessions_per_day"] = season["sessions"] / season["days"]
    a, b = st.columns(2)
    a.plotly_chart(_bar(season, "revenue_per_day", "season_period", fmt="$,.0f",
                        title="Revenue per day by period"), width="stretch")
    b.plotly_chart(_bar(season, "conversion", "season_period", fmt=".2%",
                        title="Session conversion by period"), width="stretch")


# ----------------------------------------------------------------------------- Funnel


def page_funnel(f: Filters) -> None:
    st.header("Conversion funnel (closed)")
    st.caption("A session counts at a step only if it reached every earlier step first, in "
               "order. session_start → view_item → add_to_cart → begin_checkout → "
               "add_shipping_info → add_payment_info → purchase.")
    s = f.apply(load("mart_sessions"))
    steps = load("mart_funnel_session")
    ut = st.segmented_control("New vs returning", ["All", "New", "Returning"], default="All")
    if ut and ut != "All":
        s = s[s["user_type"].astype(str) == ut]
    if s.empty:
        st.warning("No sessions match the filters.")
        return
    fc = funnel_counts(s, steps)
    worst = fc.iloc[1:].sort_values("pct_of_previous").iloc[0]
    cont = fc.iloc[1:].copy()
    cont["transition"] = [f"{a} → {b}" for a, b in
                          zip(fc["step_name"].iloc[:-1], fc["step_name"].iloc[1:], strict=True)]
    cont["kind"] = (cont["step_name"] == worst["step_name"]).map(
        {True: "Biggest drop-off", False: "Other steps"})
    left, right = st.columns([1, 1])
    fig = px.bar(
        cont, x="pct_of_previous", y="transition", orientation="h", color="kind",
        color_discrete_map={"Biggest drop-off": T.SERIES[1], "Other steps": T.SERIES[0]},
        text=cont["pct_of_previous"].map(lambda v: f"{v:.1%}"),
        title="Share of sessions that continue to the next step",
        hover_data={"sessions": ":,", "kind": False},
    )
    fig.update_traces(textposition="outside", cliponaxis=False, marker_cornerradius=4)
    fig.update_yaxes(categoryorder="array", categoryarray=list(cont["transition"])[::-1],
                     title=None)
    fig.update_xaxes(tickformat=".0%", range=[0, 1.08], title=None)
    fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.08, x=0, title=None))
    left.plotly_chart(T.style(fig, 380), width="stretch")
    right.markdown("**Sessions reaching each step**")
    right.dataframe(
        fc.rename(columns={"step_name": "step", "pct_of_start": "% of start",
                           "pct_of_previous": "% of prev."})
        [["step", "sessions", "% of start", "% of prev."]],
        hide_index=True, width="stretch",
        column_config={
            "sessions": st.column_config.NumberColumn(format="localized"),
            "% of start": st.column_config.NumberColumn(format="percent"),
            "% of prev.": st.column_config.NumberColumn(format="percent"),
        })
    st.info(f"Biggest step drop-off in this selection: **{worst['step_name']}** keeps "
            f"{T.pct(worst['pct_of_previous'], 1)} of sessions from the previous step.")

    st.subheader("Step conversion by segment")
    dim = st.selectbox("Break down by", list(SEGMENT_LABELS), format_func=SEGMENT_LABELS.get,
                       key="funnel_dim")
    rows = []
    for val, grp in s.groupby(dim, observed=True):
        fcg = funnel_counts(grp, steps)
        for r in fcg.itertuples():
            rows.append({dim: str(val), "step": r.step_name, "step_number": r.step_number,
                         "sessions": r.sessions, "pct_of_previous": r.pct_of_previous})
    seg = pd.DataFrame(rows)
    sizes = seg[seg["step_number"] == 1].set_index(dim)["sessions"]
    keep = sizes[sizes >= 500].index
    seg = seg[seg[dim].isin(keep) & (seg["step_number"] > 1)]
    heat = seg.pivot(index=dim, columns="step", values="pct_of_previous")
    heat = heat[[c for c in fc["step_name"] if c in heat.columns]]
    heat = heat.loc[sizes.loc[keep].sort_values(ascending=False).index]
    fig = px.imshow(heat, text_auto=".1%", aspect="auto", color_continuous_scale=T.SEQ_BLUE,
                    title="Share of sessions that continue from the previous step")
    fig.update_layout(coloraxis_showscale=False)
    fig.update_xaxes(title=None, side="top")
    fig.update_yaxes(title=None)
    st.plotly_chart(T.style(fig, 120 + 36 * len(heat)), width="stretch")
    st.caption("Segments with fewer than 500 sessions are hidden. Rates are observational.")

    st.subheader("User-level funnel (whole window)")
    u = load("mart_funnel_user").sort_values("step_number")
    _note_unfiltered("The user-level funnel")
    fig = _bar(u, "pct_of_step_1", "step_name", fmt=".1%",
               title="Share of users reaching each step (in order, across sessions)")
    fig.update_yaxes(categoryorder="array", categoryarray=list(u["step_name"])[::-1])
    st.plotly_chart(fig, width="stretch")


# ----------------------------------------------------------------------------- Products


def page_products(_: Filters) -> None:
    st.header("Product performance")
    _note_unfiltered()
    items = load("mart_item_performance")
    cats = load("mart_category_performance")
    min_views = st.slider("Minimum view-sessions per item", 0, 2000, 100, step=50)
    it = items[items["view_sessions"] >= min_views].copy()
    it["label"] = it["flag_high_views_low_atc"].map(
        {True: "Many views, low add-to-cart", False: "Other items"})
    fig = px.scatter(
        it, x="view_sessions", y="add_to_cart_rate", color="label", log_x=True,
        color_discrete_map={"Many views, low add-to-cart": T.SERIES[1], "Other items": T.MUTED},
        hover_data={"item_name": True, "item_category": True, "item_revenue_usd": ":$,.0f",
                    "label": False},
        title="Views vs add-to-cart rate per item",
    )
    fig.update_traces(marker=dict(size=9, line=dict(width=1, color=T.SURFACE)))
    fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.16, x=0, title=None))
    fig.update_yaxes(tickformat=".0%", title="Add-to-cart rate (sessions)")
    fig.update_xaxes(title="Sessions that viewed the item (log scale)")
    st.plotly_chart(T.style(fig, 420), width="stretch")

    flagged = items[items["flag_high_views_low_atc"]].sort_values("view_sessions",
                                                                    ascending=False)
    st.subheader(f"Flagged items: many views, low add-to-cart ({len(flagged)})")
    st.caption("Flag = at least the minimum view-sessions set in dbt and an add-to-cart rate in "
               "the bottom quartile of those items.")
    show = ["item_name", "item_category", "view_sessions", "add_to_cart_rate",
            "cart_to_purchase_rate", "item_revenue_usd"]
    st.dataframe(flagged[show], hide_index=True, width="stretch",
                 column_config={
                     "add_to_cart_rate": st.column_config.NumberColumn(format="percent"),
                     "cart_to_purchase_rate": st.column_config.NumberColumn(format="percent"),
                     "item_revenue_usd": st.column_config.NumberColumn(format="dollar"),
                 })

    st.subheader("Categories")
    top = cats.sort_values("item_revenue_usd", ascending=False).head(15)
    a, b = st.columns(2)
    a.plotly_chart(_bar(top, "item_revenue_usd", "item_category", fmt="$,.0f",
                        title="Item revenue by category (top 15)", height=480),
                   width="stretch")
    b.plotly_chart(_bar(top, "add_to_cart_rate", "item_category", fmt=".1%",
                        title="Add-to-cart rate by category", height=480),
                   width="stretch")
    st.subheader("Top 25 items by revenue")
    st.dataframe(items.sort_values("item_revenue_usd", ascending=False).head(25)[
        ["item_name", "item_category", "view_sessions", "add_to_cart_rate",
         "cart_to_purchase_rate", "quantity_purchased", "item_revenue_usd"]],
        hide_index=True, width="stretch",
        column_config={
            "add_to_cart_rate": st.column_config.NumberColumn(format="percent"),
            "cart_to_purchase_rate": st.column_config.NumberColumn(format="percent"),
            "item_revenue_usd": st.column_config.NumberColumn(format="dollar"),
        })


# ----------------------------------------------------------------------------- Cohorts


def page_cohorts(_: Filters) -> None:
    st.header("Cohort retention")
    _note_unfiltered()
    st.caption("Cohort = week (Sunday start) of a user's first session, for users whose first "
               "observed session is their first ever (ga_session_number = 1). Retention = share "
               "of the cohort with a session N weeks later.")
    c = load("mart_cohort_retention")
    hide_partial = st.toggle("Hide the final partial week (1 day of data)", value=True)
    if hide_partial:
        c = c[~c["is_partial_week"]]
    heat = c.pivot(index="cohort_week", columns="weeks_since_first_visit",
                   values="retention_rate").sort_index()
    sizes = c.groupby("cohort_week")["cohort_size"].first()
    heat.index = [f"{d:%Y-%m-%d} (n={sizes[d]:,})" for d in heat.index]
    plot = heat.drop(columns=[0], errors="ignore")
    fig = px.imshow(plot, text_auto=".1%", aspect="auto", color_continuous_scale=T.SEQ_BLUE,
                    labels=dict(x="Weeks since first visit", y="Cohort week",
                                color="Retention"),
                    title="Weekly retention (week 0 = 100% by definition, not shown)")
    fig.update_layout(coloraxis_colorbar=dict(tickformat=".0%"))
    st.plotly_chart(T.style(fig, 520), width="stretch")

    rp = load("mart_repeat_purchase").iloc[0]
    a, b, c2 = st.columns(3)
    a.metric("Purchasers", f"{int(rp['purchasers']):,}", border=True)
    b.metric("Bought in 2+ sessions", f"{int(rp['repeat_purchasers']):,}", border=True)
    c2.metric("Repeat-purchase rate", T.pct(rp["repeat_purchase_rate"]), border=True)


# ----------------------------------------------------------------------------- Customers


def page_customers(_: Filters) -> None:
    st.header("Customers: RFM segments")
    _note_unfiltered()
    st.caption("Purchasers scored 1–5 on recency, frequency (distinct purchase sessions) and "
               "monetary value by percentile rank; ties share a score.")
    seg = load("mart_rfm_segments").sort_values("revenue_usd", ascending=False)
    cmap = T.color_map(seg["segment"])
    a, b = st.columns(2)
    a.plotly_chart(_bar(seg, "share_of_customers", "segment", "segment", cmap,
                        title="Share of purchasers"), width="stretch")
    b.plotly_chart(_bar(seg, "share_of_revenue", "segment", "segment", cmap,
                        title="Share of revenue"), width="stretch")
    st.dataframe(
        seg[["segment", "customers", "revenue_usd", "avg_recency_days", "avg_frequency",
             "avg_monetary_usd", "description", "action"]],
        hide_index=True, width="stretch",
        column_config={
            "revenue_usd": st.column_config.NumberColumn(format="dollar"),
            "avg_monetary_usd": st.column_config.NumberColumn(format="dollar"),
            "avg_recency_days": st.column_config.NumberColumn(format="%.1f"),
            "avg_frequency": st.column_config.NumberColumn(format="%.2f"),
        })
    cust = load("mart_rfm_customers")
    grid = cust.pivot_table(index="r_score", columns="f_score", values="monetary_usd",
                            aggfunc="size", fill_value=0).sort_index(ascending=False)
    fig = px.imshow(grid, text_auto=",d", color_continuous_scale=T.SEQ_BLUE,
                    labels=dict(x="Frequency score", y="Recency score", color="Purchasers"),
                    title="Purchasers by recency × frequency score")
    fig.update_layout(coloraxis_showscale=False)
    st.plotly_chart(T.style(fig, 380), width="stretch")


# ----------------------------------------------------------------------------- Channels


def page_channels(f: Filters) -> None:
    st.header("Channels and devices")
    st.caption("Channel = the user's first-touch source/medium (GA4 `traffic_source`). "
               "'Obfuscated' = `<Other>` / `(data deleted)` placeholders.")
    s = f.apply(load("mart_sessions"))
    if s.empty:
        st.warning("No sessions match the filters.")
        return
    dim = st.segmented_control("Dimension", ["channel_group", "source_medium",
                                             "device_category"],
                               format_func=SEGMENT_LABELS.get, default="channel_group")
    dim = dim or "channel_group"
    t = segment_table(s, dim)
    full = load("mart_sessions")[dim].unique()
    cmap = T.color_map(full) if dim != "source_medium" else None
    a, b = st.columns(2)
    a.plotly_chart(_bar(t, "conversion_rate", dim, dim if cmap else None, cmap, fmt=".2%",
                        title="Session conversion rate", height=420), width="stretch")
    b.plotly_chart(_bar(t, "revenue_per_session_usd", dim, dim if cmap else None, cmap,
                        fmt="$,.2f", title="Revenue per session", height=420),
                   width="stretch")
    st.dataframe(t, hide_index=True, width="stretch", column_config={
        "conversion_rate": st.column_config.NumberColumn(format="percent"),
        "aov_usd": st.column_config.NumberColumn(format="dollar"),
        "revenue_usd": st.column_config.NumberColumn(format="dollar"),
        "revenue_per_session_usd": st.column_config.NumberColumn(format="$%.2f"),
    })

    st.subheader("Time patterns (UTC)")
    tp = s.groupby(["day_of_week_num", "day_of_week", "session_hour_utc"], observed=True).agg(
        sessions=("has_purchase", "size"), conv=("has_purchase", "mean")).reset_index()
    metric = st.segmented_control("Show", ["Sessions", "Conversion"], default="Conversion")
    col = "conv" if metric != "Sessions" else "sessions"
    heat = tp.pivot(index=["day_of_week_num", "day_of_week"], columns="session_hour_utc",
                    values=col).sort_index()
    heat.index = heat.index.get_level_values(1)
    fig = px.imshow(heat, aspect="auto", color_continuous_scale=T.SEQ_BLUE,
                    labels=dict(x="Hour of day (UTC)", y=None, color=metric),
                    title=f"{metric} by day of week and hour (UTC)")
    if col == "conv":
        fig.update_layout(coloraxis_colorbar=dict(tickformat=".1%"))
    st.plotly_chart(T.style(fig, 360), width="stretch")


# ----------------------------------------------------------------------------- Stats


@st.cache_data(show_spinner="Running statistical tests on the marts…")
def _stats() -> dict:
    sys.path.insert(0, str(ROOT))
    from analysis.stats import run_all

    return run_all()


def _peq(p: float) -> str:
    """'= 0.050' or '< 1e-16', to follow a bare 'p'."""
    from analysis.stats import fmt_p

    f = fmt_p(p)
    return f if f.startswith("<") else f"= {f}"


def page_stats(_: Filters) -> None:
    st.header("Experiments and stats")
    st.warning("These are **observational** comparisons, not experiments: no one was randomly "
               "assigned to a device or channel. Differences are *associated with* a segment; "
               "other variables (traffic mix, intent, country, season) may explain them.")
    st.caption("Every test runs on the full window and ignores the sidebar filters.")
    r = _stats()
    from analysis.stats import sig

    def two_prop(title: str, x: dict) -> None:
        st.subheader(title)
        a, b = x["label_a"], x["label_b"]
        c = st.columns(4)
        c[0].metric(f"{a} conversion", T.pct(x["p1"]), border=True)
        c[1].metric(f"{b} conversion", T.pct(x["p2"]), border=True)
        c[2].metric("Difference", f"{x['diff'] * 100:+.2f} pp", border=True,
                    help=f"95% CI {x['ci_low'] * 100:+.2f} to {x['ci_high'] * 100:+.2f} pp")
        c[3].metric("Relative lift", f"{x['relative_lift']:+.1%}", border=True)
        st.write(
            f"{a.capitalize()} sessions converted at {T.pct(x['p1'])} vs {T.pct(x['p2'])} for {b} "
            f"(n = {x['n1']:,} vs {x['n2']:,}). The gap is {sig(x['p_value'])} "
            f"(two-proportion z-test, p {_peq(x['p_value'])}); the 95% CI for the difference is "
            f"{x['ci_low'] * 100:+.2f} to {x['ci_high'] * 100:+.2f} percentage points."
        )

    two_prop("Desktop vs mobile: session conversion", r["device"])
    two_prop("Returning vs new users: session conversion", r["user_type"])

    st.subheader("Conversion across channel groups")
    c = r["channel"]
    groups = pd.DataFrame(c["groups"]).sort_values("rate", ascending=False)
    st.plotly_chart(_bar(groups, "rate", "channel_group", "channel_group",
                         T.color_map(load("mart_sessions")["channel_group"].unique()),
                         fmt=".2%", title="Session conversion by channel group"),
                    width="stretch")
    n_sig = sum(p["significant_holm"] for p in c["pairwise"])
    st.write(f"Chi-square test: χ² = {c['chi2']:,.1f} (df = {c['dof']}), p "
             f"{_peq(c['p_value'])}, Cramér's V = {c['cramers_v']:.3f}. After Holm correction, "
             f"{n_sig} of {len(c['pairwise'])} channel pairs differ significantly.")

    st.subheader("Average order value: desktop vs mobile")
    bs, mw = r["aov_bootstrap"], r["aov_mann_whitney"]
    excl = "excludes" if bs["ci_low"] > 0 or bs["ci_high"] < 0 else "includes"
    st.write(f"Mean order value: desktop {T.usd(bs['mean_a'], 2)} vs mobile "
             f"{T.usd(bs['mean_b'], 2)}. Bootstrap 95% CI for the difference: "
             f"{T.usd(bs['ci_low'], 2)} to {T.usd(bs['ci_high'], 2)} (it {excl} zero). "
             f"Mann-Whitney p {_peq(mw['p_value'])} (medians {T.usd(mw['median_a'], 2)} vs "
             f"{T.usd(mw['median_b'], 2)}).")

    st.subheader("Does a comparison change once we control for another variable?")
    ex = r["simpson_example"]
    if r["simpson_reversal_found"]:
        st.write(f"Yes. **{ex['compare']}**: raw difference {ex['overall_diff'] * 100:+.3f} pp, "
                 f"but within {ex['stratify_by']} strata the pooled (Mantel-Haenszel) "
                 f"difference is {ex['adjusted_diff_mh'] * 100:+.3f} pp: the sign flips.")
    else:
        st.write(f"No sign reversal was found. The biggest change: **{ex['compare']}** goes "
                 f"from {ex['overall_diff'] * 100:+.3f} pp raw to "
                 f"{ex['adjusted_diff_mh'] * 100:+.3f} pp after stratifying by "
                 f"{ex['stratify_by']}.")
    st.dataframe(pd.DataFrame({"stratum": list(ex["strata_diffs"]),
                               "difference_pp": [v * 100 for v in ex["strata_diffs"].values()],
                               "sessions": list(ex["strata_sizes"].values())}),
                 hide_index=True, width="stretch")

    st.subheader("Opportunity sizing: checkout → purchase")
    # Same rule as the README: the segmentation whose worst segment has the largest upside.
    o = max(r["opportunity"].values(), key=lambda v: v["upside_worst_to_best_usd"])
    st.write(
        f"By {o['segment_type'].replace('_', ' ')}, checkout-to-purchase rate ranges from "
        f"{T.pct(o['rates'][o['worst_segment']])} "
        f"({o['worst_segment']}) to {T.pct(o['rates'][o['best_segment']])} "
        f"({o['best_segment']}), a gap of X = {o['x'] * 100:.2f} pp. "
        f"Extra revenue = checkout sessions × X × AOV. If only {o['worst_segment']} closed the "
        f"gap: {T.usd(o['upside_worst_to_best_usd'])}; if all {o['total_checkout_sessions']:,} "
        f"checkout sessions gained X: {T.usd(o['upside_all_usd'])} over the "
        f"{r['window_days']}-day window (AOV {T.usd(o['aov_usd'], 2)})."
    )
    st.caption("Full write-up with hypotheses, assumptions and effect sizes: reports/stats.md.")
