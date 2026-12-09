from pathlib import Path

import pandas as pd
import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def kidney_stones_sessions() -> pd.DataFrame:
    """Expand the classic kidney-stone counts into one row per 'session'."""
    agg = pd.read_csv(FIXTURES / "simpson_kidney_stones.csv")
    rows = []
    for r in agg.itertuples():
        rows += [{"stone_size": r.stone_size, "treatment": r.treatment, "ok": 1}] * r.successes
        rows += [{"stone_size": r.stone_size, "treatment": r.treatment, "ok": 0}] * (
            r.trials - r.successes
        )
    return pd.DataFrame(rows)


@pytest.fixture
def funnel_by_segment() -> pd.DataFrame:
    return pd.read_csv(FIXTURES / "funnel_by_segment.csv")
