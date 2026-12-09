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


def main(argv: list[str] | None = None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--resume-from", help="model name to restart from; earlier models (and "
                    "their tests) are assumed already built and passing")
    args = ap.parse_args(argv)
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

    tests = {k: v for k, v in nodes.items() if v["resource_type"] == "test"}
    built: set[str] = set(k for k, v in nodes.items() if v["resource_type"] == "seed")
    done: set[str] = set()
    if args.resume_from:
        names = [models[u]["name"] for u in order]
        i = names.index(args.resume_from)
        built.update(order[:i])
        done.update(
            t for t, tn in tests.items()
            if {d for d in tn["depends_on"]["nodes"] if not d.startswith("source.")} <= built
        )
        order = order[i:]
    for uid in order:
        node = models[uid]
        bq_dry_run(node["compiled_code"], f"dry_run:{uid}", client)
        invoke(runner, "run", "--select", node["name"])
        built.add(uid)
        # Like `dbt build`: test each model as soon as its inputs exist, and stop on failure
        # before anything downstream is built.
        ready = sorted(
            t for t, tn in tests.items()
            if t not in done
            and {d for d in tn["depends_on"]["nodes"] if not d.startswith("source.")} <= built
        )
        for t in ready:
            bq_dry_run(tests[t]["compiled_code"], f"dry_run:{t}", client)
        if ready:
            invoke(runner, "test", "--select", *[tests[t]["name"] for t in ready])
            done.update(ready)
    missing = set(tests) - done
    if missing:
        raise SystemExit(f"{len(missing)} tests never ran: {sorted(missing)[:5]}")
    print(f"Built {len(order)} models and ran {len(tests)} tests. Costs: logs/query_costs.csv")


if __name__ == "__main__":
    main()
