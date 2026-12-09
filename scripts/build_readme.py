"""Fill the AUTO blocks in README.md with numbers computed from the repo's outputs.

Sources: data/marts/*.parquet, reports/stats_results.json, reports/data_profile.json and
logs/query_costs.csv. No number in these blocks is typed by hand; re-run after any rebuild.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.cost_summary import summarise  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MARTS = ROOT / "data" / "marts"
README = ROOT / "README.md"


def pct(x: float, d: int = 1) -> str:
    return f"{x * 100:.{d}f}%"


def pp(x: float, d: int = 2) -> str:
    return f"{x * 100:+.{d}f} pp"


def usd(x: float, d: int = 0) -> str:
    return f"${x:,.{d}f}"


def fmt_p_inline(p: float) -> str:
    """'< 1e-16' or '= 0.050' style, so it reads after a bare 'p'."""
    from analysis.stats import fmt_p

    f = fmt_p(p)
    return f if f.startswith("<") else f"= {f}"


def m(name: str) -> pd.DataFrame:
    return pd.read_parquet(MARTS / f"{name}.parquet")


def link(text: str, target: str) -> str:
    return f"[{text}]({target})"


def dashboard_url() -> str | None:
    p = ROOT / "docs" / "dashboard_url.txt"
    return p.read_text(encoding="utf-8").strip() if p.exists() else None


def page(slug: str) -> str:
    url = dashboard_url()
    return f"{url.rstrip('/')}/{slug}" if url else "#live-dashboard"


def findings(st: dict) -> tuple[list[str], dict]:
    ctx: dict = {}
    f_s = m("mart_funnel_session").sort_values("step_number")
    steps = f_s.iloc[1:]
    worst = steps.loc[steps["pct_of_previous_step"].idxmin()]
    prev = f_s.loc[f_s["step_number"] == worst["step_number"] - 1, "step_name"].iloc[0]
    end = f_s.iloc[-1]
    f_u = m("mart_funnel_user").sort_values("step_number").iloc[-1]
    out = [
        f"**The biggest leak is {prev} → {worst['step_name']}:** only "
        f"{pct(worst['pct_of_previous_step'])} of sessions that reach `{prev}` go on to "
        f"`{worst['step_name']}` in the closed funnel. Overall {pct(end['pct_of_step_1'], 2)} of "
        f"sessions with a `session_start` complete all seven steps in order "
        f"({int(end['entities_reached']):,} of {int(f_s.iloc[0]['entities_reached']):,}); at "
        f"user level it is {pct(f_u['pct_of_step_1'], 2)}. More users "
        f"({int(f_u['entities_reached']):,}) than sessions ({int(end['entities_reached']):,}) "
        "complete the funnel in order, because buying often spans visits. "
        + link("Funnel chart", page("funnel")) + " · "
        + link("query", "models/marts/mart_funnel_session.sql")
    ]
    ctx["worst_step"] = (prev, worst["step_name"], worst["pct_of_previous_step"])

    u = st["user_type"]
    ou = st["opportunity"]["user_type"]
    out.append(
        f"**Returning users convert {u['p1'] / u['p2']:.1f}× as often as new users** "
        f"({pct(u['p1'], 2)} vs {pct(u['p2'], 2)} of sessions; 95% CI for the gap "
        f"{pp(u['ci_low'])} to {pp(u['ci_high'])}, p {fmt_p_inline(u['p_value'])}). The gap "
        f"persists at checkout: {pct(ou['rates'].get('Returning', float('nan')))} of returning "
        f"vs {pct(ou['rates'].get('New', float('nan')))} of new checkout sessions end in a "
        "purchase. Part of this is intent, but it also points at first-time checkout friction. "
        + link("Test", "reports/stats.md#1b-returning-vs-new-users") + " · "
        + link("Funnel by segment", page("funnel"))
    )
    d, bs = st["device"], st["aov_bootstrap"]
    small = abs(d["relative_lift"]) < st["practical_rel_diff"]
    lead = ("Device is not a meaningful lever" if small
            else "Device is associated with conversion")
    aov_txt = ("and average order value is the same within noise"
               if bs["ci_low"] <= 0 <= bs["ci_high"] else "and average order value differs")
    out.append(
        f"**{lead}:** desktop {pct(d['p1'], 2)} vs mobile {pct(d['p2'], 2)} session conversion "
        f"(relative {d['relative_lift']:+.1%}, p {fmt_p_inline(d['p_value'])}, 95% CI "
        f"{pp(d['ci_low'])} to {pp(d['ci_high'])}), {aov_txt} (desktop − mobile "
        f"{usd(bs['diff'], 2)}, bootstrap CI {usd(bs['ci_low'], 2)} to {usd(bs['ci_high'], 2)}). "
        "Stratifying by channel, country, user type or season does not change this. "
        + link("Tests", "reports/stats.md#1a-desktop-vs-mobile") + " · "
        + link("Channels and devices", page("channels"))
    )
    groups = sorted(st["channel"]["groups"], key=lambda g: -g["rate"])
    best_c, worst_c = groups[0], groups[-1]
    total = sum(g["sessions"] for g in groups)
    obf = next((g for g in groups if g["channel_group"] == "Obfuscated"), None)
    obf_txt = (f" {pct(obf['sessions'] / total)} of sessions come from obfuscated sources, so "
               "channel results describe only part of the traffic." if obf else "")
    out.append(
        f"**{best_c['channel_group']} converts best, {worst_c['channel_group']} worst:** "
        f"{pct(best_c['rate'], 2)} vs {pct(worst_c['rate'], 2)} of sessions (χ² p "
        f"{fmt_p_inline(st['channel']['p_value'])}; Cramér's V = "
        f"{st['channel']['cramers_v']:.3f}, a small effect overall).{obf_txt} "
        + link("Test", "reports/stats.md#2-conversion-across-channels-chi-square-then-"
               "holm-corrected-pairwise-tests")
        + " · " + link("query", "models/marts/mart_channel_device.sql")
    )
    items = m("mart_item_performance")
    flagged = items[items["flag_high_views_low_atc"]]
    eligible = items[items["view_sessions"] >= items.loc[flagged.index, "view_sessions"].min()] \
        if len(flagged) else items
    median_atc = float(eligible["add_to_cart_rate"].median()) if len(eligible) else float("nan")
    gap_atc = float(((median_atc - flagged["add_to_cart_rate"]).clip(lower=0)
                     * flagged["view_sessions"]).sum())
    ctx.update(flagged=len(flagged), median_atc=median_atc, gap_atc=gap_atc,
               flagged_views=int(flagged["view_sessions"].sum()))
    out.append(
        f"**{len(flagged)} items get many views but few add-to-carts**: together "
        f"{int(flagged['view_sessions'].sum()):,} viewing sessions, with add-to-cart rates in "
        f"the bottom quartile (median for comparable items: {pct(median_atc)}). "
        + link("Products", page("products")) + " · "
        + link("query", "models/marts/mart_item_performance.sql")
    )
    season = m("mart_season").set_index("season_period")
    jan = season.loc[[i for i in season.index if "January" in i][0]]
    dec = season.loc[[i for i in season.index if "December" in i][0]]
    bf = season.loc[[i for i in season.index if "Black Friday" in i][0]]
    out.append(
        f"**Holiday demand:** revenue per day was {usd(bf['revenue_per_day_usd'])} over Black "
        f"Friday–Cyber Monday and {usd(dec['revenue_per_day_usd'])} in December vs "
        f"{usd(jan['revenue_per_day_usd'])} in January "
        f"({dec['revenue_per_day_usd'] / jan['revenue_per_day_usd']:.1f}× for December). "
        + link("query", "models/marts/mart_season.sql")
    )
    coh = m("mart_cohort_retention")
    full = coh[(coh["weeks_since_first_visit"] == 1) & ~coh["is_partial_week"]]
    w1 = float((full["active_users"].sum()) / full["cohort_size"].sum())
    rp = m("mart_repeat_purchase").iloc[0]
    rfm = m("mart_rfm_segments").set_index("segment")
    champs = rfm.loc["Champions"] if "Champions" in rfm.index else None
    ctx.update(w1=w1, repeat=float(rp["repeat_purchase_rate"]))
    champ_txt = (
        f" Champions are {pct(champs['share_of_customers'])} of purchasers but "
        f"{pct(champs['share_of_revenue'])} of revenue." if champs is not None else ""
    )
    out.append(
        f"**Retention is thin:** on average {pct(w1)} of a weekly cohort returns the following "
        f"week, and {pct(rp['repeat_purchase_rate'])} of purchasers "
        f"({int(rp['repeat_purchasers']):,} of {int(rp['purchasers']):,}) bought in more than "
        f"one session.{champ_txt} "
        + link("Cohorts", page("cohorts")) + " · " + link("RFM", page("customers"))
    )
    return out, ctx


HINTS = {
    "user_type": "e.g. guest checkout, fewer account and form steps for first-time buyers",
    "channel_group": "e.g. landing-to-checkout continuity for that traffic",
    "device_category": "e.g. that device's checkout UX",
    "country_group": "e.g. local payment methods, shipping cost shown earlier",
}


def recommendations(st: dict, ctx: dict) -> list[str]:
    # Checkout: the segment type whose worst segment has the largest conservative upside.
    o = max(st["opportunity"].values(), key=lambda v: v["upside_worst_to_best_usd"])
    ab = st["ab_design"]
    rfm = m("mart_rfm_segments").set_index("segment")
    young = [s for s in ("New Customers", "Potential Loyalists") if s in rfm.index]
    n_young = int(rfm.loc[young, "customers"].sum()) if young else 0
    aov = st["kpi"]["aov_usd"]
    share = 0.10  # scenario parameter, stated in the text
    seg = o["segment_type"].replace("_", " ")
    return [
        f"**Make checkout easier for {o['worst_segment']} ({seg})** (finding 2). Checkout→"
        f"purchase is {pct(o['rates'][o['worst_segment']])} for {o['worst_segment']} vs "
        f"{pct(o['rates'][o['best_segment']])} for {o['best_segment']} (X = {pp(o['x'])}), "
        "the largest worst-to-best upside of any segmentation tested. Closing it for "
        f"{o['worst_segment']} alone "
        f"≈ {usd(o['upside_worst_to_best_usd'])} over the {st['window_days']}-day window; if all "
        f"{o['total_checkout_sessions']:,} checkout sessions gained X, up to "
        f"{usd(o['upside_all_usd'])} (formula and assumptions: "
        "[stats §5](reports/stats.md#5-opportunity-sizing-checkout--purchase)). "
        f"Test {HINTS.get(o['segment_type'], 'a simpler checkout')}.",
        f"**A/B test the product page, where the funnel leaks most** (findings 1 and 5). Only "
        f"{pct(ab['baseline_rate'])} of sessions go from `{ab['from_step']}` to "
        f"`{ab['to_step']}`. Start with the {ctx['flagged']} high-view, low-add-to-cart items "
        "(price display, imagery, size/stock messaging): bringing them to the comparable-item "
        f"median add-to-cart rate ({pct(ctx['median_atc'])}) would add about "
        f"{ctx['gap_atc']:,.0f} more item add-to-carts (item–session pairs). "
        "A site-wide test needs "
        f"{ab['n_per_arm']:,} sessions per arm to detect a {ab['mde_rel']:.0%} relative lift "
        f"(about {ab['days_needed_50_50']} days at observed traffic; "
        "[design](docs/INTERVIEW-NOTES.md#ab-test-design)).",
        f"**Build a second-purchase programme** (finding 7: {pct(ctx['repeat'])} repeat rate). "
        f"Target the {n_young:,} purchasers in {' and '.join(young) or 'recent segments'} with "
        f"post-purchase recommendations. Scenario: if {share:.0%} of them placed one more order "
        f"at the current AOV ({usd(aov, 2)}), that is {usd(n_young * share * aov)}.",
    ]


def stats_block(st: dict) -> list[str]:
    d, u, c = st["device"], st["user_type"], st["channel"]
    bs, mw = st["aov_bootstrap"], st["aov_mann_whitney"]
    ex = st["simpson_example"]
    simpson = (
        f"Simpson's paradox found: {ex['compare']} flips from {pp(ex['overall_diff'], 3)} to "
        f"{pp(ex['adjusted_diff_mh'], 3)} within {ex['stratify_by']} strata."
        if st["simpson_reversal_found"] else
        f"No Simpson's-paradox reversal found; the largest adjustment was {ex['compare']} by "
        f"{ex['stratify_by']} ({pp(ex['overall_diff'], 3)} raw → "
        f"{pp(ex['adjusted_diff_mh'], 3)} adjusted)."
    )
    return [
        "| Question | Test | Result |",
        "|---|---|---|",
        f"| Desktop vs mobile conversion | Two-proportion z | {pp(d['diff'])} "
        f"(CI {pp(d['ci_low'])} to {pp(d['ci_high'])}), p {fmt_p_inline(d['p_value'])} |",
        f"| Returning vs new conversion | Two-proportion z | {pp(u['diff'])} "
        f"(CI {pp(u['ci_low'])} to {pp(u['ci_high'])}), p {fmt_p_inline(u['p_value'])} |",
        f"| Conversion across channels | χ² + Holm pairwise | χ² = {c['chi2']:,.0f}, "
        f"p {fmt_p_inline(c['p_value'])}, V = {c['cramers_v']:.3f}; "
        f"{sum(p['significant_holm'] for p in c['pairwise'])}/{len(c['pairwise'])} pairs "
        "significant |",
        f"| AOV desktop vs mobile | Bootstrap CI + Mann-Whitney | diff {usd(bs['diff'], 2)} "
        f"(CI {usd(bs['ci_low'], 2)} to {usd(bs['ci_high'], 2)}); "
        f"MW p {fmt_p_inline(mw['p_value'])} |",
        "",
        simpson + " Full write-up: [reports/stats.md](reports/stats.md).",
    ]


def limitations_block(profile: dict | None) -> list[str]:
    dq = m("mart_data_quality").set_index("field")
    ev = m("mart_event_names")
    no_sess = ev["events_without_session_id"].sum() / ev["events"].sum()
    days = m("mart_daily_kpis")["session_date"].nunique()
    max_weeks = int(m("mart_cohort_retention")["weeks_since_first_visit"].max())

    def share(field: str) -> str:
        return pct(dq.loc[field, "unusable_share"]) if field in dq.index else "n/a"

    lines = [
        f"- **Obfuscated data.** Placeholder or NULL share: traffic source "
        f"{share('traffic_source.source')}, medium {share('traffic_source.medium')}, campaign "
        f"{share('traffic_source.name')}, country {share('geo.country')}, device "
        f"{share('device.category')}, item name {share('items.item_name')}, item category "
        f"{share('items.item_category')}, transaction id {share('ecommerce.transaction_id')}. "
        "Google warns internal consistency is limited. Full table: "
        "[reports/data_profile.md](reports/data_profile.md).",
        f"- **Unsessioned events.** {pct(no_sess, 2)} of events have no `ga_session_id` and are "
        "left out of session-based analysis.",
        f"- **Short window.** {days} days (Nov 2020–Jan 2021), dominated by the holiday season; "
        f"the oldest cohort is observed for {max_weeks} weeks after its first week, recent "
        "cohorts for far fewer.",
        "- **Observational.** No result here shows causation; segments differ in many ways at "
        "once. Session-level tests treat sessions as independent although users repeat.",
        "- **Channel = first touch.** GA4's `traffic_source` is the user's first acquisition "
        "source, not the source of each session.",
    ]
    if profile is not None:
        lines.append(
            "- **Validation.** Event, user and day counts in staging "
            + ("match" if profile.get("validation_passed") else "DO NOT match")
            + " Google's documented sample query."
        )
    return lines


def kpi_line() -> list[str]:
    k = m("mart_kpi_summary").iloc[0]
    return [
        f"{int(k['users']):,} users · {int(k['sessions']):,} sessions · "
        f"{pct(k['session_conversion_rate'], 2)} session conversion · "
        f"{usd(k['revenue_usd'])} revenue · {usd(k['aov_usd'], 2)} AOV"
    ]


def cost_block() -> list[str]:
    s = summarise()
    return [
        f"All BigQuery work for this project processed **{s['bytes_processed'] / 1e9:.2f} GB** "
        f"(billed {s['bytes_billed'] / 1e9:.2f} GB, {s['share_of_free_tier']:.2%} of the 1 TB "
        f"monthly free tier) across {s['executed_queries']} queries, each dry-run first; the "
        f"largest single query was {s['largest_single_dry_run_bytes'] / 1e9:.2f} GB. Log: "
        "[logs/query_costs.csv](logs/query_costs.csv)."
    ]


def replace_block(text: str, name: str, lines: list[str]) -> str:
    pattern = re.compile(rf"(<!-- AUTO:{name} -->\n).*?(\n<!-- /AUTO:{name} -->)", re.S)
    if not pattern.search(text):
        raise ValueError(f"README is missing the AUTO:{name} block")
    return pattern.sub(lambda mt: mt.group(1) + "\n".join(lines) + mt.group(2), text)


def main() -> None:
    st = json.loads((ROOT / "reports" / "stats_results.json").read_text(encoding="utf-8"))
    prof_path = ROOT / "reports" / "data_profile.json"
    profile = json.loads(prof_path.read_text(encoding="utf-8")) if prof_path.exists() else None
    f, ctx = findings(st)
    text = README.read_text(encoding="utf-8")
    text = replace_block(text, "kpis", kpi_line())
    text = replace_block(text, "findings", [f"{i}. {x}" for i, x in enumerate(f, 1)])
    text = replace_block(text, "recommendations",
                         [f"{i}. {x}" for i, x in enumerate(recommendations(st, ctx), 1)])
    text = replace_block(text, "stats", stats_block(st))
    text = replace_block(text, "limitations", limitations_block(profile))
    text = replace_block(text, "costs", cost_block())
    README.write_text(text, encoding="utf-8")
    print("README.md AUTO blocks updated.")


if __name__ == "__main__":
    main()
