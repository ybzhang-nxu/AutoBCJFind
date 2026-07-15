#!/usr/bin/env python3
"""Inspect, pilot, or fully run the no-store H3/H4 scalar path inventory."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import resource

from autobcj_minireplay.phase3_h3_h4_complex_scalar_path_inventory import (
    DEFAULT_SPEC_PATH,
    build_inventory_certificate,
    readiness,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument(
        "--workers",
        type=int,
        default=3,
        help="spawned FLINT workers (1..48; use 1/3 for pilot comparison)",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true")
    action.add_argument("--pilot", action="store_true")
    action.add_argument("--full", action="store_true")
    arguments = parser.parse_args()
    if not 1 <= arguments.workers <= 48:
        parser.error("--workers must be in [1,48]")

    if arguments.status:
        result = readiness(arguments.spec)
    else:
        result = build_inventory_certificate(
            arguments.spec,
            mode="full" if arguments.full else "pilot",
            max_workers=arguments.workers,
            include_qcdloop=True,
            include_wolfram=True,
            allow_draft=False,
        )
        result["operational_resources"] = {
            "logical_cpu_count": os.cpu_count(),
            "parent_process_maxrss_kib": resource.getrusage(
                resource.RUSAGE_SELF
            ).ru_maxrss,
            "flint_spawned_worker_count": arguments.workers,
            "flint_worker_hard_limit": 48,
            "flint_num_threads_per_worker": os.environ.get("FLINT_NUM_THREADS", "1"),
            "qcdloop_thread_limit": min(16, arguments.workers),
            "wolfram_external_process_limit": 2,
            "wolfram_parallel_subkernels": 0,
            "operational_fields_excluded_from_certificate_sha256": True,
        }
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    # A fully successful pilot remains diagnostic by design; exit zero means the
    # requested diagnostic ran, not that the 100-job inventory is VERIFIED.
    if arguments.pilot and result.get("status", "").endswith("_DIAGNOSTIC"):
        return 0
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
