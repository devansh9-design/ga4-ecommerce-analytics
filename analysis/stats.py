"""Statistical comparisons on the exported marts. Writes reports/stats.md and stats_results.json.

All comparisons are observational: segments differ in many ways at once (traffic mix, intent,
country, season), so a difference is "associated with" a segment, never caused by it.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests

ROOT = Path(__file__).resolve().parents[1]
MARTS: Path | None = None  # override in tests; otherwise resolved at call time


def mart_dir() -> Path:
    return MARTS or Path(os.environ.get("GA4_MART_DIR", ROOT / "data" / "marts"))
REPORTS = ROOT / "reports"
ALPHA = 0.05
# Practical-significance threshold used throughout: a relative difference of at least 10%.
PRACTICAL_REL_DIFF = 0.10
SEED = 42


# --------------------------------------------------------------------------- tests


def two_proportion_ztest(x1: int, n1: int, x2: int, n2: int, alpha: float = ALPHA) -> dict:
    """Two-sided z-test for p1 - p2 (pooled SE for the test, unpooled SE for the CI)."""
    if min(n1, n2) <= 0:
        raise ValueError("sample sizes must be positive")
    p1, p2 = x1 / n1, x2 / n2
    pooled = (x1 + x2) / (n1 + n2)
    se_pooled = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    z = (p1 - p2) / se_pooled if se_pooled > 0 else 0.0
    p_value = 2 * stats.norm.sf(abs(z))
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    zc = stats.norm.ppf(1 - alpha / 2)
    diff = p1 - p2
    return {
        "x1": x1, "n1": n1, "x2": x2, "n2": n2,
        "p1": p1, "p2": p2, "diff": diff,
        "ci_low": diff - zc * se, "ci_high": diff + zc * se,
        "relative_lift": diff / p2 if p2 > 0 else float("nan"),
        "z": z, "p_value": p_value,
        "cohens_h": 2 * math.asin(math.sqrt(p1)) - 2 * math.asin(math.sqrt(p2)),
        "min_expected_count": min(n1 * pooled, n2 * pooled, n1 * (1 - pooled), n2 * (1 - pooled)),
    }


def chi_square_with_holm(df: pd.DataFrame, group: str, successes: str, trials: str) -> dict:
    """Chi-square test of independence across groups, then Holm-corrected pairwise z-tests."""
    failures = df[trials] - df[successes]
    table = np.column_stack([df[successes].to_numpy(), failures.to_numpy()])
    chi2, p, dof, expected = stats.chi2_contingency(table, correction=False)
    n = table.sum()
    cramers_v = math.sqrt(chi2 / (n * (min(table.shape) - 1)))
    rows = df.reset_index(drop=True)
    pairs = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            r = two_proportion_ztest(
                int(rows.loc[i, successes]), int(rows.loc[i, trials]),
                int(rows.loc[j, successes]), int(rows.loc[j, trials]),
            )
            pairs.append({"a": rows.loc[i, group], "b": rows.loc[j, group], **r})
    if pairs:
        reject, p_adj, _, _ = multipletests([p["p_value"] for p in pairs], alpha=ALPHA,
                                            method="holm")
        for pr, rj, pa in zip(pairs, reject, p_adj, strict=True):
            pr["p_holm"] = float(pa)
            pr["significant_holm"] = bool(rj)
    return {
        "chi2": float(chi2), "dof": int(dof), "p_value": float(p), "cramers_v": cramers_v,
        "n": int(n), "min_expected_count": float(expected.min()), "pairwise": pairs,
    }


def bootstrap_diff_means(
    a: np.ndarray, b: np.ndarray, n_boot: int = 10_000, alpha: float = ALPHA, seed: int = SEED
) -> dict:
    """Percentile bootstrap CI for mean(a) - mean(b), resampling each group independently."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot)
    chunk = 500
    for start in range(0, n_boot, chunk):
        k = min(chunk, n_boot - start)
        ma = a[rng.integers(0, len(a), (k, len(a)))].mean(axis=1)
        mb = b[rng.integers(0, len(b), (k, len(b)))].mean(axis=1)
        diffs[start:start + k] = ma - mb
    lo, hi = np.quantile(diffs, [alpha / 2, 1 - alpha / 2])
    return {
        "mean_a": float(a.mean()), "mean_b": float(b.mean()),
        "diff": float(a.mean() - b.mean()), "ci_low": float(lo), "ci_high": float(hi),
        "n_a": len(a), "n_b": len(b), "n_boot": n_boot, "seed": seed,
    }


def mann_whitney(a: np.ndarray, b: np.ndarray) -> dict:
    """Two-sided Mann-Whitney U with rank-biserial correlation as the effect size."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
    return {
        "u": float(u), "p_value": float(p),
        "rank_biserial": float(2 * u / (len(a) * len(b)) - 1),
        "median_a": float(np.median(a)), "median_b": float(np.median(b)),
        "n_a": len(a), "n_b": len(b),
    }


def mantel_haenszel_risk_difference(strata: pd.DataFrame) -> float:
    """MH-weighted risk difference. Columns: x1, n1, x0, n0 (one row per stratum)."""
    w = strata["n1"] * strata["n0"] / (strata["n1"] + strata["n0"])
    rd = strata["x1"] / strata["n1"] - strata["x0"] / strata["n0"]
    return float((w * rd).sum() / w.sum())


def simpson_check(
    df: pd.DataFrame, compare_col: str, a: str, b: str, stratify_col: str, outcome: str,
    min_per_arm: int = 200,
) -> dict:
    """Compare conversion of a vs b overall and within strata of another variable."""
    sub = df[df[compare_col].isin([a, b])]
    g = sub.groupby([stratify_col, compare_col], observed=True)[outcome].agg(["sum", "count"])
    g = g.unstack(compare_col)
    strata = pd.DataFrame({
        "x1": g[("sum", a)], "n1": g[("count", a)], "x0": g[("sum", b)], "n0": g[("count", b)],
    }).dropna()
    strata = strata[(strata["n1"] >= min_per_arm) & (strata["n0"] >= min_per_arm)]
    kept = sub[sub[stratify_col].isin(strata.index)]
    xa = kept.loc[kept[compare_col] == a, outcome]
    xb = kept.loc[kept[compare_col] == b, outcome]
    overall = float(xa.mean() - xb.mean()) if len(xa) and len(xb) else float("nan")
    adjusted = mantel_haenszel_risk_difference(strata) if len(strata) else float("nan")
    per = (strata["x1"] / strata["n1"] - strata["x0"] / strata["n0"]).to_dict()
    signs = {np.sign(v) for v in per.values() if v != 0}
    reversal = (
        len(strata) >= 2 and len(signs) == 1 and np.sign(overall) != 0
        and signs.pop() != np.sign(overall)
    )
    return {
        "compare": f"{compare_col}: {a} vs {b}", "stratify_by": stratify_col,
        "overall_diff": overall, "adjusted_diff_mh": adjusted,
        "strata_diffs": {str(k): float(v) for k, v in per.items()},
        "strata_sizes": {str(k): int(r.n1 + r.n0) for k, r in strata.iterrows()},
        "share_of_gap_explained": (
            1 - adjusted / overall if overall and not math.isnan(overall) else float("nan")
        ),
        "full_reversal": bool(reversal),
        "sign_flip_after_adjustment": bool(np.sign(adjusted) != np.sign(overall)),
    }


def opportunity_sizing(
    funnel_seg: pd.DataFrame, segment_type: str, aov: float, min_checkout: int = 100
) -> dict:
    """Revenue added if checkout->purchase conversion rose by the best-worst segment gap."""
    seg = funnel_seg[funnel_seg["segment_type"] == segment_type]
    piv = seg.pivot_table(index="segment_value", columns="step_name", values="sessions_reached",
                          observed=True)
    piv = piv[piv["begin_checkout"] >= min_checkout]
    rate = piv["purchase"] / piv["begin_checkout"]
    best, worst = rate.idxmax(), rate.idxmin()
    x_pp = float(rate[best] - rate[worst])
    total_checkout = int(piv["begin_checkout"].sum())
    worst_checkout = int(piv.loc[worst, "begin_checkout"])
    return {
        "segment_type": segment_type, "min_checkout_sessions": min_checkout,
        "rates": {str(k): float(v) for k, v in rate.items()},
        "checkout_sessions": {str(k): int(v) for k, v in piv["begin_checkout"].items()},
        "best_segment": str(best), "worst_segment": str(worst), "x": x_pp,
        "aov_usd": aov, "total_checkout_sessions": total_checkout,
        "worst_checkout_sessions": worst_checkout,
        "upside_all_usd": total_checkout * x_pp * aov,
        "upside_worst_to_best_usd": worst_checkout * x_pp * aov,
        "extra_orders_all": total_checkout * x_pp,
        "extra_orders_worst_to_best": worst_checkout * x_pp,
    }


def sample_size_two_proportions(
    p1: float, mde_rel: float, alpha: float = ALPHA, power: float = 0.8
) -> dict:
    """Per-arm n for a two-sided two-proportion test to detect p1 -> p1*(1+mde_rel).

    n = (z_{1-a/2} * sqrt(2 * pbar * (1 - pbar)) + z_{1-b} * sqrt(p1(1-p1) + p2(1-p2)))^2
        / (p2 - p1)^2
    """
    p2 = p1 * (1 + mde_rel)
    if not 0 < p1 < 1 or not 0 < p2 < 1:
        raise ValueError("rates must be in (0, 1)")
    pbar = (p1 + p2) / 2
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    num = (za * math.sqrt(2 * pbar * (1 - pbar))
           + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    return {"p1": p1, "p2": p2, "mde_rel": mde_rel, "alpha": alpha, "power": power,
            "n_per_arm": math.ceil(num / (p2 - p1) ** 2)}


def ab_test_design(funnel: pd.DataFrame, window_days: int, mde_rel: float = 0.10) -> dict:
    """Size an A/B test on the step with the lowest step-to-step continuation rate."""
    f = funnel.sort_values("step_number").reset_index(drop=True)
    cand = f.iloc[1:]
    i = cand["pct_of_previous_step"].idxmin()
    prev, step = f.loc[i - 1], f.loc[i]
    ss = sample_size_two_proportions(float(step["pct_of_previous_step"]), mde_rel)
    daily = float(prev["entities_reached"]) / window_days
    return {
        "from_step": str(prev["step_name"]), "to_step": str(step["step_name"]),
        "baseline_rate": float(step["pct_of_previous_step"]),
        "eligible_sessions_per_day": daily,
        "days_needed_50_50": math.ceil(2 * ss["n_per_arm"] / daily) if daily else None,
        **ss,
    }


# --------------------------------------------------------------------------- reporting


def practical(rel: float) -> str:
    if math.isnan(rel):
        return "not assessable"
    return "practically meaningful" if abs(rel) >= PRACTICAL_REL_DIFF else "small in practice"


def pct(x: float, d: int = 2) -> str:
    return f"{x * 100:.{d}f}%"


def pp(x: float, d: int = 2) -> str:
    return f"{x * 100:+.{d}f} pp"


def fmt_p(p: float) -> str:
    """Readable p-value: never prints 0, keeps precision near alpha."""
    if p < 1e-16:
        return "< 1e-16"
    if p < 0.001:
        return f"{p:.1e}"
    return f"{p:.3f}"


def sig(p: float) -> str:
    if p < ALPHA:
        return ("statistically significant, but only just" if p > 0.01
                else "statistically significant")
    return "not statistically significant"


def load(name: str) -> pd.DataFrame:
    return pd.read_parquet(mart_dir() / f"{name}.parquet")


def compare_segments(sessions: pd.DataFrame, col: str, a: str, b: str) -> dict:
    s = sessions[sessions[col].isin([a, b])]
    g = s.groupby(col, observed=True)["has_purchase"].agg(["sum", "count"])
    res = two_proportion_ztest(int(g.loc[a, "sum"]), int(g.loc[a, "count"]),
                               int(g.loc[b, "sum"]), int(g.loc[b, "count"]))
    return {"label_a": a, "label_b": b, **res}


def run_all() -> dict:
    sessions = load("mart_sessions")
    orders = load("mart_orders")
    funnel_seg = load("mart_funnel_by_segment")
    kpi = load("mart_kpi_summary").iloc[0]
    sessions["has_purchase"] = sessions["has_purchase"].astype(int)

    out: dict = {"alpha": ALPHA, "practical_rel_diff": PRACTICAL_REL_DIFF}
    out["device"] = compare_segments(sessions, "device_category", "desktop", "mobile")
    out["user_type"] = compare_segments(sessions, "user_type", "Returning", "New")

    ch = sessions.groupby("channel_group", observed=True)["has_purchase"].agg(["sum", "count"])
    ch = ch.reset_index().rename(columns={"sum": "purchases", "count": "sessions"})
    # Chi-square assumption: expected count >= 5 in every cell. Drop tiny groups, and say so.
    overall_rate = ch["purchases"].sum() / ch["sessions"].sum()
    keep = ch["sessions"] * overall_rate >= 5
    out["channel_dropped_groups"] = ch.loc[~keep, "channel_group"].astype(str).tolist()
    out["channel"] = chi_square_with_holm(ch[keep], "channel_group", "purchases", "sessions")
    out["channel"]["groups"] = ch[keep].assign(
        rate=lambda d: d["purchases"] / d["sessions"]
    ).astype({"channel_group": str}).to_dict(orient="records")

    valid = orders[orders["revenue_usd"].notna() & (orders["revenue_usd"] > 0)]
    a = valid.loc[valid["device_category"] == "desktop", "revenue_usd"].to_numpy()
    b = valid.loc[valid["device_category"] == "mobile", "revenue_usd"].to_numpy()
    out["aov_orders_excluded"] = int(len(orders) - len(valid))
    out["aov_bootstrap"] = bootstrap_diff_means(a, b)
    out["aov_mann_whitney"] = mann_whitney(a, b)
    out["aov_skew"] = {"desktop": float(stats.skew(a)), "mobile": float(stats.skew(b))}

    checks = []
    for compare_col, x, y in [("device_category", "desktop", "mobile"),
                              ("user_type", "Returning", "New")]:
        for strat in ["channel_group", "country_group", "device_category", "user_type",
                      "season_period"]:
            if strat != compare_col:
                checks.append(simpson_check(sessions, compare_col, x, y, strat, "has_purchase"))
    out["simpson_checks"] = checks
    reversals = [c for c in checks if c["full_reversal"] or c["sign_flip_after_adjustment"]]
    biggest = max(checks, key=lambda c: abs(c["overall_diff"] - c["adjusted_diff_mh"]))
    out["simpson_example"] = reversals[0] if reversals else biggest
    out["simpson_reversal_found"] = bool(reversals)

    aov_overall = float(kpi["aov_usd"])
    out["opportunity"] = {
        st: opportunity_sizing(funnel_seg, st, aov_overall)
        for st in ["device_category", "channel_group", "country_group", "user_type"]
    }
    out["window_days"] = int(sessions["session_date"].nunique())
    out["ab_design"] = ab_test_design(load("mart_funnel_session"), out["window_days"])
    out["kpi"] = {k: (v.item() if hasattr(v, "item") else v) for k, v in kpi.to_dict().items()}
    return out


def two_prop_section(title: str, r: dict, h1_desc: str) -> list[str]:
    a, b = r["label_a"], r["label_b"]
    direction = "higher" if r["diff"] > 0 else "lower"
    return [
        f"### {title}",
        "",
        f"- **H0:** session conversion rate is the same for {a} and {b} sessions. "
        f"**H1:** {h1_desc} (two-sided).",
        "- **Test:** two-proportion z-test; 95% CI for the difference uses the unpooled SE.",
        "- **Assumptions:** sessions are independent Bernoulli trials (approximately: one user "
        "can "
        f"have many sessions, so the CI is somewhat too narrow); large samples (smallest expected "
        f"cell = {r['min_expected_count']:,.0f}, well above 5).",
        f"- **Samples:** {a} {r['n1']:,} sessions ({r['x1']:,} with a purchase); "
        f"{b} {r['n2']:,} sessions ({r['x2']:,} with a purchase).",
        f"- **Result:** {a} {pct(r['p1'])} vs {b} {pct(r['p2'])}; difference "
        f"{pp(r['diff'])} (95% CI {pp(r['ci_low'])} to {pp(r['ci_high'])}); relative lift "
        f"{r['relative_lift']:+.1%}; z = {r['z']:.2f}, p = {fmt_p(r['p_value'])}; Cohen's h = "
        f"{r['cohens_h']:.3f}.",
        f"- **Plain English:** {a} sessions converted {direction} than {b} sessions "
        f"({sig(r['p_value'])}); the relative gap is {practical(r['relative_lift'])} "
        f"(threshold: {PRACTICAL_REL_DIFF:.0%} relative). This is an association, not an effect "
        f"of the {a}/{b} split itself.",
        "",
    ]


def render_markdown(r: dict) -> str:
    L = [
        "# Statistics report",
        "",
        "_Generated by `analysis/stats.py` from `data/marts/*.parquet`. Do not edit by hand._",
        "",
        "**All results are observational.** Sessions were not randomly assigned to devices, "
        "channels or user types, so every difference below is an *association*. Segments differ "
        "in traffic mix, intent, geography and timing at the same time (confounding), and "
        "aggregated comparisons can even reverse once another variable is held fixed (Simpson's "
        "paradox; see section 4). Conversion = share of sessions with at least one `purchase` "
        f"event. Significance level α = {ALPHA}. Practical-significance threshold: a relative "
        f"difference of at least {PRACTICAL_REL_DIFF:.0%}.",
        "",
        "## 1. Session conversion: two-proportion z-tests",
        "",
    ]
    L += two_prop_section("1a. Desktop vs mobile", r["device"],
                          "desktop and mobile conversion rates differ")
    L += two_prop_section("1b. Returning vs new users", r["user_type"],
                          "returning and new conversion rates differ")

    c = r["channel"]
    L += [
        "## 2. Conversion across channels: chi-square, then Holm-corrected pairwise tests",
        "",
        "- **H0:** conversion is independent of channel group. **H1:** at least one channel "
        "differs.",
        f"- **Assumptions:** independent sessions (approximate, as above); expected count ≥ 5 in "
        f"every cell (smallest = {c['min_expected_count']:,.1f}). Groups too small for that were "
        f"dropped: {', '.join(r['channel_dropped_groups']) or 'none'}.",
        f"- **Result:** χ² = {c['chi2']:,.1f}, df = {c['dof']}, p = {fmt_p(c['p_value'])}, "
        f"n = {c['n']:,} sessions; Cramér's V = {c['cramers_v']:.3f} (effect size; below 0.1 is "
        "conventionally small).",
        "",
        "| Channel group | Sessions | Purchase sessions | Conversion |",
        "|---|---:|---:|---:|",
    ]
    for g in sorted(c["groups"], key=lambda g: -g["rate"]):
        L.append(f"| {g['channel_group']} | {g['sessions']:,} | {g['purchases']:,} | "
                 f"{pct(g['rate'])} |")
    L += [
        "",
        "Pairwise two-proportion tests, Holm-adjusted for "
        f"{len(c['pairwise'])} comparisons:",
        "",
        "| A | B | Rate A | Rate B | Diff | Relative | p (Holm) | Significant |",
        "|---|---|---:|---:|---:|---:|---:|:-:|",
    ]
    for p in sorted(c["pairwise"], key=lambda p: p["p_holm"]):
        L.append(
            f"| {p['a']} | {p['b']} | {pct(p['p1'])} | {pct(p['p2'])} | {pp(p['diff'])} | "
            f"{p['relative_lift']:+.1%} | {fmt_p(p['p_holm'])} | "
            f"{'yes' if p['significant_holm'] else 'no'} |"
        )
    n_sig = sum(p["significant_holm"] for p in c["pairwise"])
    L += [
        "",
        f"**Plain English:** conversion {'does' if c['p_value'] < ALPHA else 'does not'} vary "
        f"across channel groups beyond chance; {n_sig} of {len(c['pairwise'])} pairs remain "
        "significant after Holm correction. Channels differ in user intent and in how much of "
        "their traffic was obfuscated, so these are associations.",
        "",
    ]

    bs, mw, sk = r["aov_bootstrap"], r["aov_mann_whitney"], r["aov_skew"]
    L += [
        "## 3. Average order value: desktop vs mobile",
        "",
        "- **Why two tests:** order values are right-skewed (skewness desktop "
        f"{sk['desktop']:.1f}, mobile {sk['mobile']:.1f}), so a t-test's normality assumption is "
        "shaky. The bootstrap gives a CI for the difference in **means** (what AOV is) without "
        "assuming normality; Mann-Whitney tests whether one group's order values tend to be "
        "larger (a **distribution/rank** comparison, not a test of means).",
        f"- **Data:** orders with revenue > 0 ({r['aov_orders_excluded']:,} orders with NULL or "
        f"zero revenue excluded). Desktop n = {bs['n_a']:,}, mobile n = {bs['n_b']:,}.",
        "- **H0 (bootstrap):** mean order value is equal. **H0 (Mann-Whitney):** a random "
        "desktop order is equally likely to be larger or smaller than a random mobile order.",
        f"- **Bootstrap ({bs['n_boot']:,} resamples, seed {bs['seed']}):** mean desktop "
        f"${bs['mean_a']:,.2f} vs mobile ${bs['mean_b']:,.2f}; difference "
        f"${bs['diff']:+,.2f} (95% CI ${bs['ci_low']:+,.2f} to ${bs['ci_high']:+,.2f}).",
        f"- **Mann-Whitney:** U = {mw['u']:,.0f}, p = {fmt_p(mw['p_value'])}; medians "
        f"${mw['median_a']:,.2f} vs ${mw['median_b']:,.2f}; rank-biserial r = "
        f"{mw['rank_biserial']:+.3f}.",
        f"- **Plain English:** the CI for the mean difference "
        f"{'excludes' if bs['ci_low'] > 0 or bs['ci_high'] < 0 else 'includes'} zero, so the "
        f"data {'do' if bs['ci_low'] > 0 or bs['ci_high'] < 0 else 'do not'} show a clear AOV "
        f"gap between desktop and mobile; Mann-Whitney is {sig(mw['p_value'])}.",
        "",
    ]

    ex = r["simpson_example"]
    L += [
        "## 4. Confounding and Simpson's paradox",
        "",
        "Each comparison in section 1 was repeated within strata of other variables (strata "
        "with ≥ 200 sessions in each arm), and the stratum differences were pooled with "
        "Mantel-Haenszel weights. If the pooled (adjusted) difference has the opposite sign to "
        "the raw one, that is Simpson's paradox.",
        "",
        "| Comparison | Stratified by | Raw diff | MH-adjusted diff | Sign flip | All strata "
        "reverse |",
        "|---|---|---:|---:|:-:|:-:|",
    ]
    for s in r["simpson_checks"]:
        L.append(
            f"| {s['compare']} | {s['stratify_by']} | {pp(s['overall_diff'], 3)} | "
            f"{pp(s['adjusted_diff_mh'], 3)} | {'yes' if s['sign_flip_after_adjustment'] else 'no'}"
            f" | {'yes' if s['full_reversal'] else 'no'} |"
        )
    L += [""]
    if r["simpson_reversal_found"]:
        L += [
            f"**Example found in the data:** {ex['compare']} has a raw difference of "
            f"{pp(ex['overall_diff'], 3)}, but within {ex['stratify_by']} strata the pooled "
            f"difference is {pp(ex['adjusted_diff_mh'], 3)}. The direction changes once "
            f"{ex['stratify_by']} is held fixed. Per-stratum differences:",
        ]
    else:
        change = abs(ex["overall_diff"] - ex["adjusted_diff_mh"]) / abs(ex["overall_diff"])
        verdict = (
            "Even this largest adjustment moves the gap by only "
            f"{change:.1%} of its size, so the mix of these variables is not what drives the "
            "raw differences (confounders that were not measured still could)."
            if change < 0.05 else
            f"Adjusting changes the gap by {change:.1%} of its size, so part of the raw gap is "
            "associated with the mix of that variable."
        )
        L += [
            "**No sign reversal was found in this data**, so no Simpson's-paradox example is "
            "claimed. The comparison whose gap changed most after adjustment is "
            f"{ex['compare']} stratified by {ex['stratify_by']}: raw "
            f"{pp(ex['overall_diff'], 3)} vs adjusted {pp(ex['adjusted_diff_mh'], 3)}. "
            f"{verdict} Per-stratum differences:",
        ]
    L += [""]
    for k, v in ex["strata_diffs"].items():
        L.append(f"- {k}: {pp(v, 3)} (n = {ex['strata_sizes'][k]:,})")
    L += [""]

    L += [
        "## 5. Opportunity sizing: checkout → purchase",
        "",
        "Checkout-to-purchase rate = sessions reaching `purchase` ÷ sessions reaching "
        "`begin_checkout` in the closed session funnel. Segments with fewer than "
        "100 checkout sessions are excluded.",
        "",
        "**Formula:** extra revenue = checkout sessions × X × AOV, where X = best segment's "
        "rate − worst segment's rate (in proportion points) and AOV = overall revenue ÷ orders "
        f"(${r['kpi']['aov_usd']:,.2f}).",
        "",
        "| Segment type | Best (rate) | Worst (rate) | X | Upside if all checkout sessions gain X "
        "| Upside if only the worst segment closes the gap |",
        "|---|---|---|---:|---:|---:|",
    ]
    for _st, o in r["opportunity"].items():
        L.append(
            f"| {o['segment_type']} | {o['best_segment']} ({pct(o['rates'][o['best_segment']])})"
            f" | {o['worst_segment']} ({pct(o['rates'][o['worst_segment']])}) | {pp(o['x'])} | "
            f"${o['upside_all_usd']:,.0f} ({o['extra_orders_all']:,.0f} orders) | "
            f"${o['upside_worst_to_best_usd']:,.0f} ({o['extra_orders_worst_to_best']:,.0f} "
            "orders) |"
        )
    L += [
        "",
        "**Assumptions:** (1) AOV of the extra orders equals the current overall AOV; (2) "
        "checkout volume does not change; (3) the best-worst gap is achievable, although it is "
        "observational and partly reflects who is in each segment rather than the checkout "
        f"itself; (4) the period is the {r['window_days']}-day sample window only, not "
        "annualised. The 'all "
        "sessions' column is an upper bound; the 'worst segment' column is the conservative "
        "case.",
        "",
    ]
    return "\n".join(L)


def main() -> None:
    if not (mart_dir() / "mart_sessions.parquet").exists():
        sys.exit("data/marts/*.parquet not found: run `python tasks.py export` first.")
    results = run_all()
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "stats_results.json").write_text(
        json.dumps(results, indent=2, default=float), encoding="utf-8"
    )
    (REPORTS / "stats.md").write_text(render_markdown(results), encoding="utf-8")
    print("Wrote reports/stats.md and reports/stats_results.json")


if __name__ == "__main__":
    main()
