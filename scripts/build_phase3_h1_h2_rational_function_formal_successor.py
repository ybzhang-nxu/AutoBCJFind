#!/usr/bin/env python3
"""CLI for the independent Phase-3 H1/H2 formal successor."""
from __future__ import annotations

import os
import sys


# Set these before importing the successor or any FLINT/BLAS-adjacent module so
# spawned children inherit a strict single-thread, no-bytecode-write boundary.
for _key in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[_key] = "1"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True

from autobcj_minireplay.phase3_h1_h2_rational_function_formal_successor import (  # noqa: E402
    main,
)


if __name__ == "__main__":
    raise SystemExit(main())
