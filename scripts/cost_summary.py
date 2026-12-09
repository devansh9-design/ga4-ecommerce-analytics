"""Summarise logs/query_costs.csv: total executed bytes vs the 1 TB monthly free tier."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.bq_utils import COST_LOG  # noqa: E402

FREE_TIER_BYTES = 10**12


def summarise(path: Path = COST_LOG) -> dict:
    df = pd.read_csv(path)
    executed = df[df["kind"] == "executed"]
    dry = df[df["kind"] == "dry_run"]
    processed = int(pd.to_numeric(executed["bytes_processed"], errors="coerce").fillna(0).sum())
    billed = int(pd.to_numeric(executed["bytes_billed"], errors="coerce").fillna(0).sum())
    biggest = pd.to_numeric(dry["bytes_processed"], errors="coerce").max()
    return {
        "executed_queries": len(executed),
        "dry_runs": len(dry),
        "bytes_processed": processed,
        "bytes_billed": billed,
        "largest_single_dry_run_bytes": int(0 if pd.isna(biggest) else biggest),
        "share_of_free_tier": billed / FREE_TIER_BYTES,
    }


if __name__ == "__main__":
    s = summarise()
    gb = 1e9
    print(f"Executed queries: {s['executed_queries']} (dry runs: {s['dry_runs']})")
    print(f"Bytes processed: {s['bytes_processed'] / gb:.2f} GB")
    print(f"Bytes billed:    {s['bytes_billed'] / gb:.2f} GB")
    print(f"Largest single query (dry run): {s['largest_single_dry_run_bytes'] / gb:.2f} GB")
    print(f"Share of 1 TB free tier: {s['share_of_free_tier']:.2%}")
