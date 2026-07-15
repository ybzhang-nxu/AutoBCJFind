#!/usr/bin/env python3
"""Inspect or run the no-store complex scalar Laurent smoke certificate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import resource

from autobcj_minireplay.complex_scalar_laurent import (
    DEFAULT_SPEC_PATH,
    build_smoke_certificate,
    readiness,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--workers", type=int, default=1)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true")
    action.add_argument("--smoke", action="store_true")
    arguments = parser.parse_args()

    if arguments.status:
        result = readiness(arguments.spec)
    else:
        result = build_smoke_certificate(
            arguments.spec,
            max_workers=arguments.workers,
            include_qcdloop=True,
            include_wolfram=True,
            allow_draft=False,
        )
        result["operational_resources"] = {
            "parent_process_maxrss_kib": resource.getrusage(
                resource.RUSAGE_SELF
            ).ru_maxrss,
            "worker_count": arguments.workers,
            "wolfram_process_limit": 2,
            "operational_fields_excluded_from_certificate_sha256": True,
        }
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
