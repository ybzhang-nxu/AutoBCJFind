#!/usr/bin/env python3
"""Inspect or run the fail-closed H1/H2 functional gauge stream successor."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from autobcj_minireplay.phase3_h1_h2_functional_gauge_replacement_stream import (
    DEFAULT_OUTPUT_ROOT,
    DEFAULT_SPEC_PATH,
    _synthetic_protocol_append,
    _synthetic_protocol_build,
    _synthetic_protocol_public,
    append_fresh_clean_replay,
    build_registered,
    compute_bundle_no_store,
    inspect_readiness,
    public_zero_write_replay,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "inspect-readiness",
            "discover-no-store",
            "build-registered",
            "append-fresh-clean-replay",
            "public-zero-write-replay",
            "protocol-test-build-synthetic",
            "protocol-test-append-synthetic",
            "protocol-test-public-synthetic",
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--workers", type=int)
    parser.add_argument("--payload-file", type=Path)
    parser.add_argument("--authorize-formal-write", action="store_true")
    parser.add_argument("--authorize-clean-append", action="store_true")
    parser.add_argument("--authorize-public-replay", action="store_true")
    parser.add_argument("--compact", action="store_true")
    arguments = parser.parse_args()

    synthetic_actions = {
        "protocol-test-build-synthetic",
        "protocol-test-append-synthetic",
        "protocol-test-public-synthetic",
    }
    if arguments.action in synthetic_actions:
        repository_artifacts = Path(__file__).resolve().parents[1] / "artifacts"
        supplied = arguments.output_root.resolve(strict=False)
        if (
            supplied == DEFAULT_OUTPUT_ROOT.resolve(strict=False)
            or supplied.is_relative_to(repository_artifacts.resolve(strict=False))
        ):
            parser.error(
                "synthetic protocol actions require an explicit non-production output root"
            )

    if arguments.action == "protocol-test-build-synthetic":
        if arguments.payload_file is None:
            parser.error("protocol-test-build-synthetic requires --payload-file")
        result = _synthetic_protocol_build(
            spec_path=arguments.spec,
            payload_file=arguments.payload_file,
            output_root=arguments.output_root,
        )
    elif arguments.action == "protocol-test-append-synthetic":
        if arguments.payload_file is None:
            parser.error("protocol-test-append-synthetic requires --payload-file")
        result = _synthetic_protocol_append(
            spec_path=arguments.spec,
            payload_file=arguments.payload_file,
            output_root=arguments.output_root,
        )
    elif arguments.action == "protocol-test-public-synthetic":
        result = _synthetic_protocol_public(
            spec_path=arguments.spec, output_root=arguments.output_root
        )
    elif arguments.action == "inspect-readiness":
        result = inspect_readiness(spec_path=arguments.spec)
    elif arguments.action == "discover-no-store":
        readiness = inspect_readiness(spec_path=arguments.spec)
        discovery_blockers = list(readiness["ordered_blockers"])
        if not readiness["resource_gate"]["resource_gate_passed"]:
            discovery_blockers.append("RESOURCE_GATE_FAILED")
        if discovery_blockers:
            result = {
                **readiness,
                "action": "discover-no-store",
                "blocked_no_store": True,
                "discovery_executed": False,
                "discovery_blockers": discovery_blockers,
            }
        else:
            result = compute_bundle_no_store(
                spec_path=arguments.spec, workers=arguments.workers
            )
            # Lossless payloads are intended for the formal builder, not terminal
            # progress output; roots and diagnostics are sufficient here.
            result = {key: value for key, value in result.items() if key != "payloads"}
    elif arguments.action == "build-registered":
        result = asdict(
            build_registered(
                spec_path=arguments.spec,
                output_root=arguments.output_root,
                workers=arguments.workers,
                authorize_formal_write=arguments.authorize_formal_write,
            )
        )
    elif arguments.action == "append-fresh-clean-replay":
        result = asdict(
            append_fresh_clean_replay(
                spec_path=arguments.spec,
                output_root=arguments.output_root,
                workers=arguments.workers,
                authorize_clean_append=arguments.authorize_clean_append,
            )
        )
    else:
        result = asdict(
            public_zero_write_replay(
                spec_path=arguments.spec,
                output_root=arguments.output_root,
                authorize_public_replay=arguments.authorize_public_replay,
            )
        )
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":") if arguments.compact else None,
            indent=None if arguments.compact else 2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
