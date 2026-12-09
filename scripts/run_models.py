"""Build the dbt project node by node, dry-running every query first.

Equivalent to `dbt build` (seed -> run -> test), but each model's compiled SQL is dry-run and
logged to logs/query_costs.csv before dbt executes it, and the run stops if any estimate is
above 20 GB. Downstream models can only be dry-run once their parents exist, hence the
topological, one-node-at-a-time order.
"""

from __future__ import annotations

import json
import sys
from graphlib import TopologicalSorter
from pathlib import Path

from dbt.cli.main import dbtRunner

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.bq_utils import ROOT, get_client, log_cost  # noqa: E402
from scripts.bq_utils import dry_run as bq_dry_run  # noqa: E402

DBT_ARGS = ["--profiles-dir", str(ROOT), "--project-dir", str(ROOT)]


def invoke(runner: dbtRunner, *args: str):
    res = runner.invoke([*args, *DBT_ARGS])
    if not res.success:
        raise SystemExit(f"dbt {' '.join(args)} failed: {res.exception or ''}")
    for r in getattr(res.result, "results", []) or []:
        resp = getattr(r, "adapter_response", {}) or {}
        if "bytes_processed" in resp:
            log_cost(
                f"dbt:{r.node.unique_id}",
                "executed",
                resp.get("bytes_processed"),
                resp.get("bytes_billed"),
            )
    return res


def main() -> None:
    runner = dbtRunner()
    client = get_client()
    invoke(runner, "seed")  # load job: no query bytes
    invoke(runner, "compile")
    manifest = json.loads((ROOT / "target" / "manifest.json").read_text(encoding="utf-8"))
    nodes = manifest["nodes"]
    models = {k: v for k, v in nodes.items() if v["resource_type"] == "model"}
    graph = {
        k: [d for d in v["depends_on"]["nodes"] if d in models] for k, v in models.items()
    }
    order = list(TopologicalSorter(graph).static_order())

    for uid in order:
        node = models[uid]
        bq_dry_run(node["compiled_code"], f"dry_run:{uid}", client)
        invoke(runner, "run", "--select", node["name"])

    tests = {k: v for k, v in nodes.items() if v["resource_type"] == "test"}
    for uid, node in sorted(tests.items()):
        bq_dry_run(node["compiled_code"], f"dry_run:{uid}", client)
    invoke(runner, "test")
    print(f"Built {len(order)} models and ran {len(tests)} tests. Costs: logs/query_costs.csv")


if __name__ == "__main__":
    main()
