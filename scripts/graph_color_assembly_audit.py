#!/usr/bin/env python3
"""Build or strictly verify the coefficient-linked graph/color assembly."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.artifact_dag import read_artifact
from autobcj_minireplay.graph_color_assembly import (
    DEFAULT_COLOR_CERTIFICATE_PATH,
    DEFAULT_CONVENTION_PATH,
    DEFAULT_FORMULA_MANIFEST_PATH,
    DEFAULT_GRAPH_SPEC_PATH,
    DEFAULT_SPEC_PATH,
    verify_graph_color_assembly_certificate,
    write_graph_color_assembly_certificate,
)


DEFAULT_OUTPUT = Path(
    "artifacts/graph-color-assembly/graph_color_assembly_certificate.json"
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--graph-spec", type=Path, default=DEFAULT_GRAPH_SPEC_PATH)
    parser.add_argument("--conventions", type=Path, default=DEFAULT_CONVENTION_PATH)
    parser.add_argument("--formula-manifest", type=Path, default=DEFAULT_FORMULA_MANIFEST_PATH)
    parser.add_argument("--color-certificate", type=Path, default=DEFAULT_COLOR_CERTIFICATE_PATH)
    parser.add_argument("--verify-only", action="store_true")
    arguments = parser.parse_args()
    kwargs = {
        "graph_spec_path": arguments.graph_spec,
        "convention_path": arguments.conventions,
        "formula_manifest_path": arguments.formula_manifest,
        "color_certificate_path": arguments.color_certificate,
    }
    if arguments.verify_only:
        certificate = read_artifact(arguments.output)
    else:
        write_graph_color_assembly_certificate(
            arguments.output, arguments.spec, **kwargs
        )
        certificate = read_artifact(arguments.output)
    result = verify_graph_color_assembly_certificate(
        certificate, arguments.spec, **kwargs
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "certificate_hash": result.certificate_hash,
                "assembly_spec_hash": result.assembly_spec_hash,
                "coefficient_hash": result.coefficient_hash,
                "graph_count": result.graph_count,
                "descendant_lift_shape": list(result.descendant_lift_shape),
                "descendant_lift_rank": result.descendant_lift_rank,
                "graph_to_ring_shape": list(result.graph_to_ring_shape),
                "graph_to_trace_shape": list(result.graph_to_trace_shape),
                "graph_to_trace_rank": result.graph_to_trace_rank,
                "routed_jacobi_witnesses": result.routed_jacobi_witnesses,
                "fresh_samples": result.fresh_samples,
                "gate1_complete": result.gate1_complete,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
