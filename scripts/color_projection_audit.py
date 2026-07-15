#!/usr/bin/env python3
"""Build or strictly verify the five-point ColorProjectionCertificate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.artifact_dag import read_artifact
from autobcj_minireplay.color_projection import (
    DEFAULT_CONVENTION_PATH,
    DEFAULT_GRAPH_SPEC_PATH,
    DEFAULT_SPEC_PATH,
    verify_color_projection_certificate,
    write_color_projection_certificate,
)


DEFAULT_OUTPUT = Path("artifacts/color-projection/color_projection_certificate.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--graph-spec", type=Path, default=DEFAULT_GRAPH_SPEC_PATH)
    parser.add_argument("--conventions", type=Path, default=DEFAULT_CONVENTION_PATH)
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="verify the existing output instead of regenerating it first",
    )
    arguments = parser.parse_args()
    if arguments.verify_only:
        certificate = read_artifact(arguments.output)
    else:
        write_color_projection_certificate(
            arguments.output,
            arguments.spec,
            graph_spec_path=arguments.graph_spec,
            convention_path=arguments.conventions,
        )
        certificate = read_artifact(arguments.output)
    result = verify_color_projection_certificate(
        certificate,
        arguments.spec,
        graph_spec_path=arguments.graph_spec,
        convention_path=arguments.conventions,
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "certificate_hash": result.certificate_hash,
                "projection_spec_hash": result.projection_spec_hash,
                "graph_registry_hash": result.graph_registry_hash,
                "ring_matrix_shape": list(result.ring_matrix_shape),
                "ring_rank": result.ring_rank,
                "raw_trace_matrix_shape": list(result.raw_trace_matrix_shape),
                "reduced_trace_matrix_shape": list(result.reduced_trace_matrix_shape),
                "jacobi_triplets_verified": result.jacobi_triplets_verified,
                "explicit_index_checks": result.explicit_index_checks,
                "gate1_complete": result.gate1_complete,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
