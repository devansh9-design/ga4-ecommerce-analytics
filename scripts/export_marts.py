"""Export each dbt mart from BigQuery to data/marts/<mart>.parquet.

Reads use the free tabledata.list API (no query bytes). Identifier columns the dashboard does
not need are dropped to keep files small and avoid publishing per-user ids.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.schema import MART_SCHEMAS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "marts"
DROP_COLUMNS = {
    "mart_sessions": ["session_key"],
    "mart_orders": ["order_key", "session_key", "transaction_id"],
    "mart_rfm_customers": ["user_pseudo_id"],
}
MAX_FILE_BYTES = 15 * 2**20


def prepare(name: str, df: pd.DataFrame) -> pd.DataFrame:
    """Drop id columns, check the schema contract, and use compact dtypes."""
    df = df.drop(columns=[c for c in DROP_COLUMNS.get(name, []) if c in df.columns])
    expected = MART_SCHEMAS[name]
    missing = set(expected) - set(df.columns)
    if missing:
        raise ValueError(f"{name}: missing columns {sorted(missing)}")
    df = df[list(expected)].copy()
    for col in df.columns:
        if df[col].dtype == object and df[col].map(type).eq(str).all():
            if df[col].nunique() < 0.5 * max(len(df), 1):
                df[col] = df[col].astype("category")
        elif str(df[col].dtype) == "dbdate":
            df[col] = pd.to_datetime(df[col].astype(str))
        elif str(df[col].dtype) == "Int64" and not df[col].isna().any():
            df[col] = df[col].astype("int64")
        elif str(df[col].dtype) == "Float64":
            df[col] = df[col].astype("float64")
        elif str(df[col].dtype) == "boolean" and not df[col].isna().any():
            df[col] = df[col].astype(bool)
    return df


def write_parquet(df: pd.DataFrame, path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False, compression="zstd")
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ValueError(f"{path.name} is {size / 2**20:.1f} MB, above the size budget")
    return size


def main() -> None:
    from scripts.bq_utils import get_client, read_table

    client = get_client()
    manifest = {"exported_at_utc": datetime.now(UTC).isoformat(timespec="seconds"), "marts": {}}
    for name in MART_SCHEMAS:
        df = prepare(name, read_table(name, client))
        size = write_parquet(df, OUT_DIR / f"{name}.parquet")
        manifest["marts"][name] = {"rows": len(df), "bytes": size}
        print(f"{name:32s} {len(df):>9,} rows  {size / 1024:8.1f} KB")
    (OUT_DIR / "_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
