#!/usr/bin/env python3
"""Inspect the answer-blind Phase-3 H3/H4 hard-gate readiness boundary."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.phase3_h3_h4_amplitude_hard_gate_readiness import (
    DEFAULT_SPEC_PATH,
    inspect_phase3_h3_h4_amplitude_hard_gate_readiness,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect-readiness", action="store_true", required=True)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    arguments = parser.parse_args()
    result = inspect_phase3_h3_h4_amplitude_hard_gate_readiness(
        arguments.spec
    )
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
