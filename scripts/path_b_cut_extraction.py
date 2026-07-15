#!/usr/bin/env python3
"""Build or strictly verify the D-dimensional Path-B cut extraction stage."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

from autobcj_minireplay.artifact_dag import read_artifact
from autobcj_minireplay.path_b_cut_extraction import (
    DEFAULT_ASSEMBLY_PATH,
    DEFAULT_CERTIFICATE_PATH,
    DEFAULT_EXTRACTION_ARTIFACT_PATH,
    DEFAULT_INPUT_ARTIFACT_PATH,
    DEFAULT_OUTPUT_DIRECTORY,
    DEFAULT_PROFILE_CERTIFICATE_PATH,
    DEFAULT_PROFILE_DATA_PATH,
    DEFAULT_SPEC_PATH,
    DEFAULT_SYMBOLIC_CERTIFICATE_PATH,
    DEFAULT_SYMBOLIC_MANIFEST_PATH,
    DEFAULT_SYMBOLIC_TABLE_PATH,
    verify_path_b_cut_extraction_artifacts,
    write_path_b_cut_extraction_artifacts,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path, default=DEFAULT_OUTPUT_DIRECTORY)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--profile-data", type=Path, default=DEFAULT_PROFILE_DATA_PATH)
    parser.add_argument(
        "--profile-certificate", type=Path, default=DEFAULT_PROFILE_CERTIFICATE_PATH
    )
    parser.add_argument("--assembly", type=Path, default=DEFAULT_ASSEMBLY_PATH)
    parser.add_argument(
        "--symbolic-manifest", type=Path, default=DEFAULT_SYMBOLIC_MANIFEST_PATH
    )
    parser.add_argument("--symbolic-table", type=Path, default=DEFAULT_SYMBOLIC_TABLE_PATH)
    parser.add_argument(
        "--symbolic-certificate", type=Path, default=DEFAULT_SYMBOLIC_CERTIFICATE_PATH
    )
    parser.add_argument("--verify-only", action="store_true")
    arguments = parser.parse_args()
    kwargs = {
        "profile_data_path": arguments.profile_data,
        "profile_certificate_path": arguments.profile_certificate,
        "assembly_path": arguments.assembly,
        "symbolic_manifest_path": arguments.symbolic_manifest,
        "symbolic_table_path": arguments.symbolic_table,
        "symbolic_certificate_path": arguments.symbolic_certificate,
    }
    started = time.perf_counter()
    paths = (
        arguments.output_directory / DEFAULT_INPUT_ARTIFACT_PATH.name,
        arguments.output_directory / DEFAULT_EXTRACTION_ARTIFACT_PATH.name,
        arguments.output_directory / DEFAULT_CERTIFICATE_PATH.name,
    )
    if not arguments.verify_only:
        paths = write_path_b_cut_extraction_artifacts(
            arguments.output_directory, arguments.spec, **kwargs
        )
    artifacts = tuple(read_artifact(path) for path in paths)
    result = verify_path_b_cut_extraction_artifacts(
        *artifacts, arguments.spec, **kwargs
    )
    print(
        json.dumps(
            {
                "status": result.status,
                "spec_hash": result.spec_hash,
                "input_hash": result.input_hash,
                "extraction_hash": result.extraction_hash,
                "certificate_hash": result.certificate_hash,
                "point_count": result.point_count,
                "recovered_source_count": result.recovered_source_count,
                "kernel_source_count": result.kernel_source_count,
                "training_sample_count": result.training_sample_count,
                "holdout_sample_count": result.holdout_sample_count,
                "component_comparison_count": result.component_comparison_count,
                "vector_hashes": list(result.vector_hashes),
                "external_graph_bubble_resolved": result.external_graph_bubble_resolved,
                "gate1_complete": result.gate1_complete,
                "elapsed_seconds": round(time.perf_counter() - started, 3),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
