#!/usr/bin/env python3
"""Build or strictly verify the graph-summed unreduced integral target."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.artifact_dag import read_artifact
from autobcj_minireplay.integrand_reduction_bridge import (
    DEFAULT_ASSEMBLY_CERTIFICATE_PATH,
    DEFAULT_HELICITY_BUNDLE_PATH,
    DEFAULT_HELICITY_POINT_PATH,
    DEFAULT_SPEC_PATH,
    verify_integrand_reduction_bridge_certificate,
    write_integrand_reduction_bridge_certificate,
)


DEFAULT_OUTPUT = Path(
    "artifacts/integrand-reduction-bridge/integrand_reduction_bridge_certificate.json"
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument(
        "--assembly-certificate", type=Path, default=DEFAULT_ASSEMBLY_CERTIFICATE_PATH
    )
    parser.add_argument("--helicity-bundle", type=Path, default=DEFAULT_HELICITY_BUNDLE_PATH)
    parser.add_argument("--helicity-points", type=Path, default=DEFAULT_HELICITY_POINT_PATH)
    parser.add_argument("--verify-only", action="store_true")
    arguments = parser.parse_args()
    kwargs = {
        "assembly_certificate_path": arguments.assembly_certificate,
        "helicity_bundle_path": arguments.helicity_bundle,
        "helicity_point_path": arguments.helicity_points,
    }
    if arguments.verify_only:
        certificate = read_artifact(arguments.output)
    else:
        write_integrand_reduction_bridge_certificate(
            arguments.output, arguments.spec, **kwargs
        )
        certificate = read_artifact(arguments.output)
    result = verify_integrand_reduction_bridge_certificate(
        certificate, arguments.spec, **kwargs
    )
    print(
        json.dumps(
            {
                "status": result.status,
                "certificate_hash": result.certificate_hash,
                "spec_hash": result.spec_hash,
                "assembly_certificate_hash": result.assembly_certificate_hash,
                "coefficient_hash": result.coefficient_hash,
                "ring_id": result.ring_id,
                "graph_count": result.graph_count,
                "nonzero_color_graphs": result.nonzero_color_graphs,
                "regular_graphs": result.regular_graphs,
                "external_bubble_graphs": result.external_bubble_graphs,
                "integral_term_count": result.integral_term_count,
                "nonzero_external_bubble_residues": result.nonzero_external_bubble_residues,
                "ibp_complete": result.ibp_complete,
                "gate1_complete": result.gate1_complete,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
