#!/usr/bin/env python3
"""Build or replay the scoped MHV amputated-observable authorization."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.mhv_external_field_delta_z_bridge import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SOURCE_ROOT,
    DEFAULT_SPEC_PATH,
    build_mhv_external_field_delta_z_bridge,
    primary_source_fetch_commands,
    replay_mhv_external_field_delta_z_bridge,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "Audit pinned MHV/LSZ primary sources, authorize the repository's "
            "BDK-normalized amputated observable without an extra delta-Z term, "
            "and keep the explicit residue decomposition blocked.\n\n"
            "Primary PDF bytes are local replay inputs only: they never enter "
            "the artifact DAG or CAS. The default /tmp cache is not an offline "
            "self-contained release bundle, and build/replay never fetches it."
        ),
        epilog=(
            "Use --print-fetch-commands to print the five versioned downloads "
            "and an individual SHA-256 check after each download. Missing or "
            "changed PDFs make build/replay fail closed."
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--source-root", type=Path, default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--replay-authorization", metavar="AUTHORIZATION_SHA256")
    action.add_argument("--print-fetch-commands", action="store_true")
    arguments = parser.parse_args()
    if arguments.print_fetch_commands:
        print("# Local replay cache only; PDF bytes are not bundled into artifacts/CAS.")
        print("# Run each SHA-256 check before attempting build or replay.")
        for command in primary_source_fetch_commands(
            spec_path=arguments.spec,
            source_root=arguments.source_root,
        ):
            print(command)
        return 0
    if arguments.build:
        result = build_mhv_external_field_delta_z_bridge(
            spec_path=arguments.spec,
            source_root=arguments.source_root,
            artifact_root=arguments.artifact_root,
        )
    else:
        result = replay_mhv_external_field_delta_z_bridge(
            arguments.replay_authorization,
            spec_path=arguments.spec,
            source_root=arguments.source_root,
            artifact_root=arguments.artifact_root,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
