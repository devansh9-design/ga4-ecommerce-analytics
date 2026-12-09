from pathlib import Path

import pandas as pd
import pytest

from app.schema import MART_SCHEMAS

ROOT = Path(__file__).resolve().parents[1]
MART_DIR = ROOT / "data" / "marts"


def test_every_mart_model_has_a_schema_contract():
    models = {p.stem for p in (ROOT / "models" / "marts").glob("mart_*.sql")}
    assert models == set(MART_SCHEMAS)


@pytest.mark.parametrize("name", sorted(MART_SCHEMAS))
def test_exported_parquet_matches_contract(name):
    path = MART_DIR / f"{name}.parquet"
    if not path.exists():
        pytest.skip(f"{path.name} not exported yet")
    df = pd.read_parquet(path)
    assert list(df.columns) == MART_SCHEMAS[name]
    assert len(df) > 0


def test_funnel_parquet_never_increases():
    path = MART_DIR / "mart_funnel_session.parquet"
    if not path.exists():
        pytest.skip("funnel not exported yet")
    df = pd.read_parquet(path).sort_values("step_number")
    assert df["entities_reached"].is_monotonic_decreasing
