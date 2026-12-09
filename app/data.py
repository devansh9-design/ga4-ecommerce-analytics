"""Load the exported Parquet marts (the dashboard's only data source) and apply filters."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
# GA4_MART_DIR lets tests point the app at synthetic fixtures; production uses data/marts.
def mart_dir() -> Path:
    return Path(os.environ.get("GA4_MART_DIR", ROOT / "data" / "marts"))


@st.cache_data(show_spinner=False)
def load(name: str) -> pd.DataFrame:
    path = mart_dir() / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(path)
    df = pd.read_parquet(path)
    for col in ("session_date", "order_date", "cohort_week", "activity_week", "last_order_date"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col])
    return df


def marts_available() -> bool:
    return (mart_dir() / "mart_sessions.parquet").exists()


@dataclass(frozen=True)
class Filters:
    start: date
    end: date
    devices: tuple[str, ...]
    channels: tuple[str, ...]
    countries: tuple[str, ...]

    def apply(self, df: pd.DataFrame, date_col: str = "session_date") -> pd.DataFrame:
        m = (df[date_col].dt.date >= self.start) & (df[date_col].dt.date <= self.end)
        if self.devices:
            m &= df["device_category"].astype(str).isin(self.devices)
        if self.channels:
            m &= df["channel_group"].astype(str).isin(self.channels)
        if self.countries:
            m &= df["country_group"].astype(str).isin(self.countries)
        return df[m]

    def is_default(self, min_d: date, max_d: date) -> bool:
        return (self.start, self.end) == (min_d, max_d) and not (
            self.devices or self.channels or self.countries
        )


def kpis(sessions: pd.DataFrame) -> dict:
    n = len(sessions)
    orders = sessions["orders"].sum()
    rev = sessions["revenue_usd"].sum()
    return {
        "users": sessions["user_fp"].nunique(),
        "sessions": n,
        "purchase_sessions": int(sessions["has_purchase"].sum()),
        "conversion": sessions["has_purchase"].mean() if n else float("nan"),
        "revenue": rev,
        "orders": int(orders),
        "aov": rev / orders if orders else float("nan"),
        "rev_per_session": rev / n if n else float("nan"),
    }


def segment_table(sessions: pd.DataFrame, dim: str) -> pd.DataFrame:
    g = sessions.groupby(dim, observed=True).agg(
        sessions=("has_purchase", "size"),
        users=("user_fp", "nunique"),
        purchase_sessions=("has_purchase", "sum"),
        orders=("orders", "sum"),
        revenue_usd=("revenue_usd", "sum"),
    )
    g["conversion_rate"] = g["purchase_sessions"] / g["sessions"]
    g["aov_usd"] = g["revenue_usd"] / g["orders"].where(g["orders"] > 0)
    g["revenue_per_session_usd"] = g["revenue_usd"] / g["sessions"]
    return g.reset_index().sort_values("sessions", ascending=False)


def funnel_counts(sessions: pd.DataFrame, steps: pd.DataFrame) -> pd.DataFrame:
    """Closed session funnel from max_step_reached (closed => reaching k implies k-1)."""
    out = steps[["step_number", "step_name"]].sort_values("step_number").copy()
    out["sessions"] = [int((sessions["max_step_reached"] >= k).sum()) for k in out["step_number"]]
    first = out["sessions"].iloc[0]
    out["pct_of_start"] = out["sessions"] / first if first else float("nan")
    out["pct_of_previous"] = out["sessions"] / out["sessions"].shift(1)
    return out
