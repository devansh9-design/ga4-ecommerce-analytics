"""Task runner (works on Windows without make). Usage: python tasks.py <task> [<task> ...]

  setup     install dev dependencies
  profile   run profiling analyses -> reports/data_profile.md   (needs BigQuery)
  models    dry-run-gated dbt build, node by node               (needs BigQuery)
  export    export marts -> data/marts/*.parquet                 (needs BigQuery)
  stats     statistics -> reports/stats.md                       (offline, reads Parquet)
  readme    fill README numbers from marts + stats               (offline)
  costs     summarise logs/query_costs.csv
  lint      ruff + sqlfluff
  test      pytest
  app       run the Streamlit dashboard locally
  all       models profile export stats readme costs
"""

from __future__ import annotations

import subprocess
import sys

PY = sys.executable
TASKS: dict[str, list[list[str]]] = {
    "setup": [[PY, "-m", "pip", "install", "-r", "requirements-dev.txt"]],
    "models": [[PY, "scripts/run_models.py"]],
    "profile": [[PY, "scripts/profile_data.py"]],
    "export": [[PY, "scripts/export_marts.py"]],
    "stats": [[PY, "analysis/stats.py"]],
    "readme": [[PY, "scripts/build_readme.py"]],
    "costs": [[PY, "scripts/cost_summary.py"]],
    "lint": [[PY, "-m", "ruff", "check", "."],
             [PY, "-m", "sqlfluff", "lint", "models", "analyses", "tests"]],
    "test": [[PY, "-m", "pytest", "-q"]],
    "app": [[PY, "-m", "streamlit", "run", "app/streamlit_app.py"]],
}
TASKS["all"] = [c for t in ("models", "profile", "export", "stats", "readme", "costs")
                for c in TASKS[t]]


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in TASKS:
        print(__doc__)
        return 1
    for task in argv:
        for cmd in TASKS[task]:
            print(f"$ {' '.join(cmd)}", flush=True)
            if subprocess.call(cmd) != 0:
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
