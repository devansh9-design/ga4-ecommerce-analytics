import csv

import pytest

from scripts import bq_utils as B


def test_check_cost_blocks_over_20gb():
    B.check_cost(19 * 10**9, "ok")
    with pytest.raises(B.CostLimitExceeded):
        B.check_cost(20 * 10**9 + 1, "too big")


def test_log_cost_writes_header_once(tmp_path):
    path = tmp_path / "costs.csv"
    B.log_cost("q1", "dry_run", 100, path=path)
    B.log_cost("q1", "executed", 100, 10485760, False, path=path)
    rows = list(csv.DictReader(path.open()))
    assert [r["kind"] for r in rows] == ["dry_run", "executed"]
    assert rows[1]["bytes_billed"] == "10485760"
