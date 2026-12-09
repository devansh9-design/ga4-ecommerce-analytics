"""Render every dashboard page against SYNTHETIC marts and fail on any exception."""

import os
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from pytests.synthetic_marts import build

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["overview", "funnel", "products", "cohorts", "customers", "channels", "stats"]


@pytest.fixture(scope="module")
def mart_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("synthetic_marts")
    build(d)
    os.environ["GA4_MART_DIR"] = str(d)
    yield d
    os.environ.pop("GA4_MART_DIR", None)


def _render(page_name: str, root: str) -> None:
    import sys
    from datetime import date

    sys.path.insert(0, root)
    from app import views
    from app.data import Filters

    f = Filters(date(2020, 11, 1), date(2021, 1, 31), (), (), ())
    getattr(views, f"page_{page_name}")(f)


def test_main_app_renders(mart_dir):
    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception


@pytest.mark.parametrize("page", PAGES)
def test_page_renders(mart_dir, page):
    at = AppTest.from_function(_render, args=(page, str(ROOT)), default_timeout=120)
    at.run()
    assert not at.exception, at.exception


def test_stats_pipeline_on_synthetic(mart_dir, monkeypatch):
    from analysis import stats as S

    monkeypatch.setattr(S, "MARTS", mart_dir)
    r = S.run_all()
    md = S.render_markdown(r)
    assert "Statistics report" in md and "observational" in md
    assert set(r["opportunity"]) == {"device_category", "channel_group", "country_group",
                                     "user_type"}


def test_build_readme_fills_every_block(mart_dir, tmp_path, monkeypatch):
    import json
    import shutil

    from analysis import stats as S
    from scripts import build_readme as B

    monkeypatch.setattr(S, "MARTS", mart_dir)
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "stats_results.json").write_text(
        json.dumps(S.run_all(), default=float), encoding="utf-8")
    shutil.copy(ROOT / "README.md", tmp_path / "README.md")
    monkeypatch.setattr(B, "ROOT", tmp_path)
    monkeypatch.setattr(B, "MARTS", mart_dir)
    monkeypatch.setattr(B, "README", tmp_path / "README.md")
    monkeypatch.setattr(B, "summarise", lambda: {
        "bytes_processed": 1, "bytes_billed": 1, "share_of_free_tier": 0.0,
        "executed_queries": 1, "largest_single_dry_run_bytes": 1})
    B.main()
    text = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "_Pending" not in text
    assert "biggest leak" in text
