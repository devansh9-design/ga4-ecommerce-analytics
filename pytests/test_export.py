import pandas as pd
import pytest

from app.schema import MART_SCHEMAS
from scripts import export_marts as E


def _fake(name: str) -> pd.DataFrame:
    cols = MART_SCHEMAS[name] + E.DROP_COLUMNS.get(name, [])
    return pd.DataFrame({c: ["a", "b"] for c in cols})


def test_prepare_drops_id_columns_and_orders_schema():
    df = E.prepare("mart_sessions", _fake("mart_sessions"))
    assert "session_key" not in df.columns
    assert list(df.columns) == MART_SCHEMAS["mart_sessions"]


def test_prepare_rejects_missing_columns():
    df = _fake("mart_funnel_session").drop(columns=["entities_reached"])
    with pytest.raises(ValueError, match="entities_reached"):
        E.prepare("mart_funnel_session", df)


def test_write_parquet_roundtrip(tmp_path):
    df = E.prepare("mart_season", _fake("mart_season"))
    size = E.write_parquet(df, tmp_path / "x.parquet")
    assert size > 0
    back = pd.read_parquet(tmp_path / "x.parquet")
    assert list(back.columns) == MART_SCHEMAS["mart_season"]


def test_write_parquet_enforces_size_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "MAX_FILE_BYTES", 10)
    with pytest.raises(ValueError, match="size budget"):
        E.write_parquet(pd.DataFrame({"a": range(100)}), tmp_path / "big.parquet")
