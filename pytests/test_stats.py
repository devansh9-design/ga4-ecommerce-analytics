import math

import numpy as np
import pandas as pd
import pytest
from statsmodels.stats.proportion import proportions_ztest

from analysis import stats as S


def test_two_proportion_matches_statsmodels():
    r = S.two_proportion_ztest(120, 4000, 80, 4000)
    z, p = proportions_ztest([120, 80], [4000, 4000])
    assert r["z"] == pytest.approx(z)
    assert r["p_value"] == pytest.approx(p)
    assert r["diff"] == pytest.approx(0.01)
    assert r["relative_lift"] == pytest.approx(0.5)


def test_two_proportion_ci_hand_computed():
    r = S.two_proportion_ztest(50, 100, 40, 100)
    se = math.sqrt(0.5 * 0.5 / 100 + 0.4 * 0.6 / 100)
    assert r["ci_low"] == pytest.approx(0.1 - 1.959964 * se, abs=1e-5)
    assert r["ci_high"] == pytest.approx(0.1 + 1.959964 * se, abs=1e-5)


def test_two_proportion_rejects_empty():
    with pytest.raises(ValueError):
        S.two_proportion_ztest(0, 0, 1, 10)


def test_chi_square_and_holm():
    df = pd.DataFrame({"g": ["a", "b", "c"], "x": [30, 60, 31], "n": [1000, 1000, 1000]})
    r = S.chi_square_with_holm(df, "g", "x", "n")
    assert r["dof"] == 2
    assert len(r["pairwise"]) == 3
    for p in r["pairwise"]:
        assert p["p_holm"] >= p["p_value"]
    ac = next(p for p in r["pairwise"] if {p["a"], p["b"]} == {"a", "c"})
    assert not ac["significant_holm"]
    ab = next(p for p in r["pairwise"] if {p["a"], p["b"]} == {"a", "b"})
    assert ab["significant_holm"]


def test_bootstrap_is_deterministic_and_covers_truth():
    rng = np.random.default_rng(0)
    a = rng.lognormal(4.0, 0.8, 400)
    b = rng.lognormal(3.8, 0.8, 400)
    r1 = S.bootstrap_diff_means(a, b, n_boot=2000)
    r2 = S.bootstrap_diff_means(a, b, n_boot=2000)
    assert r1 == r2
    assert r1["ci_low"] < r1["diff"] < r1["ci_high"]


def test_mann_whitney_effect_sign():
    r = S.mann_whitney(np.arange(10, 20), np.arange(0, 10))
    assert r["rank_biserial"] == pytest.approx(1.0)
    assert r["p_value"] < 0.001


def test_simpson_detects_kidney_stone_reversal(kidney_stones_sessions):
    r = S.simpson_check(kidney_stones_sessions, "treatment", "A", "B", "stone_size", "ok",
                        min_per_arm=50)
    assert r["overall_diff"] < 0  # B looks better overall...
    assert all(v > 0 for v in r["strata_diffs"].values())  # ...but A wins in every stratum
    assert r["full_reversal"] and r["sign_flip_after_adjustment"]


def test_simpson_no_false_positive():
    df = pd.DataFrame({
        "arm": ["a"] * 400 + ["b"] * 400,
        "strat": (["x"] * 200 + ["y"] * 200) * 2,
        "ok": ([1] * 40 + [0] * 160 + [1] * 40 + [0] * 160)
        + ([1] * 20 + [0] * 180 + [1] * 20 + [0] * 180),
    })
    r = S.simpson_check(df, "arm", "a", "b", "strat", "ok", min_per_arm=100)
    assert not r["full_reversal"] and not r["sign_flip_after_adjustment"]


def test_opportunity_sizing_formula(funnel_by_segment):
    r = S.opportunity_sizing(funnel_by_segment, "device_category", aov=50.0, min_checkout=100)
    assert "tablet" not in r["rates"]  # below the minimum checkout volume
    assert r["best_segment"] == "desktop" and r["worst_segment"] == "mobile"
    assert r["x"] == pytest.approx(0.5 - 0.3)
    assert r["upside_all_usd"] == pytest.approx(350 * 0.2 * 50)
    assert r["upside_worst_to_best_usd"] == pytest.approx(150 * 0.2 * 50)


def test_sample_size_matches_hand_formula():
    from scipy.stats import norm

    p1, p2 = 0.10, 0.11
    pbar = (p1 + p2) / 2
    num = (norm.ppf(0.975) * math.sqrt(2 * pbar * (1 - pbar))
           + norm.ppf(0.8) * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    r = S.sample_size_two_proportions(0.10, 0.10)
    assert r["n_per_arm"] == math.ceil(num / 0.01**2)
    assert 14_000 < r["n_per_arm"] < 15_500  # textbook ballpark for 10% -> 11%


def test_ab_design_picks_lowest_continuation_step():
    f = pd.DataFrame({"step_number": [1, 2, 3], "step_name": ["a", "b", "c"],
                      "entities_reached": [1000, 500, 50],
                      "pct_of_previous_step": [None, 0.5, 0.1]})
    r = S.ab_test_design(f, window_days=10)
    assert (r["from_step"], r["to_step"]) == ("b", "c")
    assert r["eligible_sessions_per_day"] == 50
