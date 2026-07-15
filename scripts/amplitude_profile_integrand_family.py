#!/usr/bin/env python3
"""Build or strictly verify the exact affine amplitude-profile integrand family."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time

from autobcj_minireplay.amplitude_profile_integrand_family import (
    DEFAULT_ASSEMBLY_CERTIFICATE_PATH,
    DEFAULT_FIXED_BRIDGE_CERTIFICATE_PATH,
    DEFAULT_HELICITY_BUNDLE_PATH,
    DEFAULT_HELICITY_POINT_PATH,
    DEFAULT_OUTPUT_DIRECTORY,
    DEFAULT_SPEC_PATH,
    verify_amplitude_profile_integrand_family_artifacts,
    write_amplitude_profile_integrand_family_artifacts,
)
from autobcj_minireplay.artifact_dag import read_artifact


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path, default=DEFAULT_OUTPUT_DIRECTORY)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument(
        "--assembly-certificate",
        type=Path,
        default=DEFAULT_ASSEMBLY_CERTIFICATE_PATH,
    )
    parser.add_argument("--helicity-bundle", type=Path, default=DEFAULT_HELICITY_BUNDLE_PATH)
    parser.add_argument("--helicity-points", type=Path, default=DEFAULT_HELICITY_POINT_PATH)
    parser.add_argument(
        "--fixed-bridge-certificate",
        type=Path,
        default=DEFAULT_FIXED_BRIDGE_CERTIFICATE_PATH,
    )
    parser.add_argument(
        "--workers",
        type=int,
        help="parallel point/u polynomial workers (default: min(tasks, CPUs, 8))",
    )
    parser.add_argument("--verify-only", action="store_true")
    arguments = parser.parse_args()
    if arguments.workers is not None:
        if arguments.workers < 1:
            parser.error("--workers must be positive")
        os.environ["AUTOBCJ_PROFILE_FAMILY_WORKERS"] = str(arguments.workers)
    kwargs = {
        "assembly_certificate_path": arguments.assembly_certificate,
        "helicity_bundle_path": arguments.helicity_bundle,
        "helicity_point_path": arguments.helicity_points,
        "fixed_bridge_certificate_path": arguments.fixed_bridge_certificate,
    }
    started = time.perf_counter()
    data_path = arguments.output_directory / "AmplitudeProfileIntegrandFamilyData.json"
    certificate_path = (
        arguments.output_directory / "AmplitudeProfileIntegrandFamilyCertificate.json"
    )
    if not arguments.verify_only:
        data_path, certificate_path = write_amplitude_profile_integrand_family_artifacts(
            arguments.output_directory,
            arguments.spec,
            **kwargs,
        )
    data = read_artifact(data_path)
    certificate = read_artifact(certificate_path)
    result = verify_amplitude_profile_integrand_family_artifacts(
        data,
        certificate,
        arguments.spec,
        **kwargs,
    )
    elapsed = time.perf_counter() - started
    print(
        json.dumps(
            {
                "status": result.status,
                "data_hash": result.data_hash,
                "certificate_hash": result.certificate_hash,
                "spec_hash": result.spec_hash,
                "assembly_certificate_hash": result.assembly_certificate_hash,
                "coefficient_hash": result.coefficient_hash,
                "point_count": result.point_count,
                "parity_sheet_count": result.parity_sheet_count,
                "nonzero_color_graphs_per_point": result.nonzero_color_graphs_per_point,
                "regular_graphs_per_point": result.regular_graphs_per_point,
                "external_bubble_graphs_per_point": result.external_bubble_graphs_per_point,
                "source_union_term_counts": list(result.source_union_term_counts),
                "unseen_u_values": list(result.unseen_u_values),
                "graph_holdout_checks": result.graph_holdout_checks,
                "ibp_complete": result.ibp_complete,
                "gate1_complete": result.gate1_complete,
                "elapsed_seconds": round(elapsed, 3),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
