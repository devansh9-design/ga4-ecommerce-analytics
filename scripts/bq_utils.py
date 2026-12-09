"""BigQuery helpers with a cost guard.

Every query is dry-run first; the estimated bytes are appended to logs/query_costs.csv and the
query is refused if it would process more than MAX_BYTES (20 GB). Executed queries are run with
maximum_bytes_billed set to the same cap and their actual bytes are logged too.
"""

from __future__ import annotations

import csv
import os
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COST_LOG = ROOT / "logs" / "query_costs.csv"
MAX_BYTES = 20 * 10**9  # 20 GB: stop and ask the owner above this
LOG_FIELDS = ["timestamp_utc", "label", "kind", "bytes_processed", "bytes_billed", "cache_hit"]


class CostLimitExceeded(RuntimeError):
    """Raised when a dry run estimates more than MAX_BYTES."""


def project_id() -> str:
    pid = os.environ.get("GCP_PROJECT_ID")
    if not pid:
        raise SystemExit("Set GCP_PROJECT_ID to your BigQuery sandbox project id.")
    return pid


def dataset_id() -> str:
    return os.environ.get("DBT_DATASET", "ga4_analytics")


def get_client():
    from google.cloud import bigquery

    return bigquery.Client(project=project_id(), location="US")


def log_cost(
    label: str,
    kind: str,
    bytes_processed: int | None,
    bytes_billed: int | None = None,
    cache_hit: bool | None = None,
    path: Path = COST_LOG,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(
            {
                "timestamp_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                "label": label,
                "kind": kind,
                "bytes_processed": bytes_processed if bytes_processed is not None else "",
                "bytes_billed": bytes_billed if bytes_billed is not None else "",
                "cache_hit": "" if cache_hit is None else cache_hit,
            }
        )


def check_cost(estimated_bytes: int, label: str, limit: int = MAX_BYTES) -> None:
    if estimated_bytes > limit:
        raise CostLimitExceeded(
            f"{label}: dry run estimates {estimated_bytes / 1e9:.2f} GB, above the "
            f"{limit / 1e9:.0f} GB limit. Stopping: ask the project owner before running it."
        )


def dry_run(sql: str, label: str, client=None) -> int:
    from google.cloud import bigquery

    client = client or get_client()
    cfg = bigquery.QueryJobConfig(dry_run=True, use_query_cache=False)
    job = client.query(sql, job_config=cfg)
    est = int(job.total_bytes_processed or 0)
    log_cost(label, "dry_run", est)
    check_cost(est, label)
    return est


def run_query(sql: str, label: str, client=None):
    """Dry-run, log, enforce the cap, then execute and return a DataFrame."""
    from google.cloud import bigquery

    client = client or get_client()
    dry_run(sql, label, client)
    cfg = bigquery.QueryJobConfig(maximum_bytes_billed=MAX_BYTES)
    job = client.query(sql, job_config=cfg)
    df = job.to_dataframe()
    log_cost(label, "executed", job.total_bytes_processed, job.total_bytes_billed, job.cache_hit)
    return df


def read_table(table: str, client=None, columns: list[str] | None = None):
    """Read a whole (small) table via the free tabledata.list API: no query bytes."""
    client = client or get_client()
    ref = f"{project_id()}.{dataset_id()}.{table}"
    tbl = client.get_table(ref)
    fields = [f for f in tbl.schema if columns is None or f.name in columns]
    df = client.list_rows(tbl, selected_fields=fields).to_dataframe()
    log_cost(f"read_table:{table}", "table_read", 0, 0)
    return df
