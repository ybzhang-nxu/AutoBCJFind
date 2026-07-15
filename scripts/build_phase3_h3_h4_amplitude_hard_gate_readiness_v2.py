#!/usr/bin/env python3
"""Inspect registered-endpoint, target-unread H3/H4 amplitude readiness v2."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_amplitude_hard_gate_readiness_v2 import (
    DEFAULT_SPEC_PATH,
    inspect_readiness,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--compact", action="store_true")
    arguments = parser.parse_args()
    result = inspect_readiness(arguments.spec)
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":") if arguments.compact else None,
            indent=None if arguments.compact else 2,
        )
    )
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
