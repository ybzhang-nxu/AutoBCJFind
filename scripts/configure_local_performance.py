#!/usr/bin/env python3
"""Generate a host-local execution profile without changing host settings."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from perf_doctor import build_report, format_cpu_list, parse_cpu_list


SERIAL_ENV = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "FLINT_NUM_THREADS": "1",
}


def _profile(cpus: list[int], workers: int, memory_gib: int) -> dict[str, Any]:
    selected = cpus[:workers]
    return {
        "workers": len(selected),
        "cpu_set": format_cpu_list(selected),
        "cpus_per_task": 1,
        "pin": True,
        "memory_budget_gib": memory_gib,
        "max_concurrent_writers": max(1, min(16, len(selected))),
        "env": dict(SERIAL_ENV),
    }


def build_config(root: Path) -> dict[str, Any]:
    report = build_report(root)
    cpu = report["host"]["cpu"]
    memory = report["host"]["memory"]
    recommended = report["recommended"]
    physical_ids = parse_cpu_list(cpu["physical_cpu_ids"])
    if not physical_ids:
        physical_ids = parse_cpu_list(cpu["affinity"])
    budget = int(recommended["memory_budget_gib"])
    balanced_workers = min(
        len(physical_ids), int(recommended["balanced_process_workers"])
    )
    memory_workers = min(
        len(physical_ids), int(recommended["memory_bound_workers"])
    )
    return {
        "schema_version": 1,
        "machine": {
            "cpu_model": cpu["model"],
            "logical_cpus": cpu["logical_cpus"],
            "physical_cores": len(physical_ids),
            "memory_gib": memory["total_gib"],
            "memory_budget_gib": budget,
            "cpu_affinity_at_scan": cpu["affinity"],
        },
        "tool_paths": {
            "python": "python3",
            "kira": "kira",
            "fire": "FIRE6",
            "wolframscript": "wolframscript",
        },
        "profiles": {
            "single_exact_longrun": _profile(physical_ids, 1, budget),
            "balanced": _profile(physical_ids, balanced_workers, budget),
            "max_physical": _profile(physical_ids, len(physical_ids), budget),
            "memory_bound": _profile(physical_ids, memory_workers, budget),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--output", type=Path, default=Path("config/local_performance.json")
    )
    args = parser.parse_args()
    config = build_config(args.root.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(config, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {args.output} with {config['machine']['physical_cores']} physical cores")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
