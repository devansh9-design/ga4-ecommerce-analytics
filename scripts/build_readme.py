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
        f"user level it is {pct(f_u['pct_of_step_1'], 2)}. "
        + link("Funnel chart", page("funnel")) + " · "
        + link("query", "models/marts/mart_funnel_session.sql")
    ]
    ctx["worst_step"] = (prev, worst["step_name"], worst["pct_of_previous_step"])

    d = st["device"]
    out.append(
        f"**Desktop sessions convert at {pct(d['p1'], 2)} vs {pct(d['p2'], 2)} on mobile** "
        f"({pp(d['diff'])}, 95% CI {pp(d['ci_low'])} to {pp(d['ci_high'])}, relative "
        f"{d['relative_lift']:+.0%}, p = {d['p_value']:.1g}; n = {d['n1']:,} / {d['n2']:,}). "
        + link("Test", "reports/stats.md#1a-desktop-vs-mobile") + " · "
        + link("Channels and devices", page("channels"))
    )
    u = st["user_type"]
    out.append(
        f"**Returning-user sessions convert at {pct(u['p1'], 2)} vs {pct(u['p2'], 2)} for new "
        f"users** (relative {u['relative_lift']:+.0%}, p = {u['p_value']:.1g}), an association "
        "that partly reflects intent: people who come back are further along. "
        + link("Test", "reports/stats.md#1b-returning-vs-new-users")
    )
    groups = sorted(st["channel"]["groups"], key=lambda g: -g["rate"])
    best_c, worst_c = groups[0], groups[-1]
    out.append(
        f"**Channel matters:** session conversion ranges from {pct(best_c['rate'], 2)} "
        f"({best_c['channel_group']}) to {pct(worst_c['rate'], 2)} ({worst_c['channel_group']}); "
        f"χ² p = {st['channel']['p_value']:.1g}, Cramér's V = {st['channel']['cramers_v']:.3f} "
        "(statistically clear, small in effect size). "
        + link("Test", "reports/stats.md") + " · "
        + link("query", "models/marts/mart_channel_device.sql")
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


def recommendations(st: dict, ctx: dict) -> list[str]:
    o = st["opportunity"]["device_category"]
    oc = st["opportunity"]["channel_group"]
    rfm = m("mart_rfm_segments").set_index("segment")
    young = [s for s in ("New Customers", "Potential Loyalists") if s in rfm.index]
    n_young = int(rfm.loc[young, "customers"].sum()) if young else 0
    aov = st["kpi"]["aov_usd"]
    share = 0.10  # scenario parameter, stated in the text
    return [
        f"**Fix checkout on {o['worst_segment']}** (finding: device conversion gap). Checkout→"
        f"purchase is {pct(o['rates'][o['worst_segment']])} on {o['worst_segment']} vs "
        f"{pct(o['rates'][o['best_segment']])} on {o['best_segment']} (X = {pp(o['x'])}). "
        f"Closing that gap on {o['worst_segment']} alone is worth about "
        f"{usd(o['upside_worst_to_best_usd'])} over the {st['window_days']}-day window; lifting "
        f"all checkout sessions by X would add up to {usd(o['upside_all_usd'])}. Across channel "
        f"groups the same gap is {pp(oc['x'])}. Validate with an A/B test "
        "([design](docs/INTERVIEW-NOTES.md#ab-test-design)).",
        f"**Rework the {ctx['flagged']} high-view, low-add-to-cart product pages** (finding: "
        "product leak). Test price display, imagery, size/stock messaging. If their add-to-cart "
        f"rate reached the comparable-item median ({pct(ctx['median_atc'])}), that would be about "
        f"{ctx['gap_atc']:,.0f} more add-to-cart sessions over the window.",
        f"**Build a second-purchase programme** (finding: {pct(ctx['repeat'])} repeat rate). "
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
        f"(CI {pp(d['ci_low'])} to {pp(d['ci_high'])}), p = {d['p_value']:.1g} |",
        f"| Returning vs new conversion | Two-proportion z | {pp(u['diff'])} "
        f"(CI {pp(u['ci_low'])} to {pp(u['ci_high'])}), p = {u['p_value']:.1g} |",
        f"| Conversion across channels | χ² + Holm pairwise | χ² = {c['chi2']:,.0f}, "
        f"p = {c['p_value']:.1g}, V = {c['cramers_v']:.3f}; "
        f"{sum(p['significant_holm'] for p in c['pairwise'])}/{len(c['pairwise'])} pairs "
        "significant |",
        f"| AOV desktop vs mobile | Bootstrap CI + Mann-Whitney | diff {usd(bs['diff'], 2)} "
        f"(CI {usd(bs['ci_low'], 2)} to {usd(bs['ci_high'], 2)}); MW p = {mw['p_value']:.2g} |",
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
        f"the oldest cohort is observed for {max_weeks} weeks after its first and recent "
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
