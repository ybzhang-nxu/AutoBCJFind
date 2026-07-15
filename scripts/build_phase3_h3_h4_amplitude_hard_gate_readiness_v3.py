#!/usr/bin/env python3
"""CLI for the read-only H3/H4 amplitude hard-gate readiness v3."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
from pathlib import Path  # noqa: E402


os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from autobcj_minireplay.phase3_h3_h4_amplitude_hard_gate_readiness_v3 import (  # noqa: E402
    DEFAULT_SPEC_PATH,
    inspect_readiness,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compose registered H3/H4 endpoint gates and functional blockers"
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()
    result = inspect_readiness(args.spec)
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":") if args.compact else None,
            indent=None if args.compact else 2,
        )
    )


if __name__ == "__main__":
    main()
