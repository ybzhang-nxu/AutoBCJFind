#!/usr/bin/env python3
"""Run the H3/H4 frozen-profile adapter and promoted-522 reader no-store."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_frozen_profile_adapter_522_reader import (
    BLOCKER_STATUS,
    DEFAULT_SPEC_PATH,
    run_phase3_h3_h4_frozen_profile_522_reader_no_store,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-no-store", action="store_true", required=True)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--workers", type=int)
    arguments = parser.parse_args()
    result = run_phase3_h3_h4_frozen_profile_522_reader_no_store(
        arguments.spec,
        workers=arguments.workers,
    )
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 3 if result.get("status") == BLOCKER_STATUS else 0


if __name__ == "__main__":
    raise SystemExit(main())
