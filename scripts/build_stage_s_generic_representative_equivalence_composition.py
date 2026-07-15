#!/usr/bin/env python3
"""Inspect, build, or replay generic representative-equivalence composition."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from autobcj_minireplay.stage_s_generic_representative_equivalence_composition import (
    DEFAULT_ARTIFACT_ROOT,
    DEFAULT_SPEC_PATH,
    inspect_generic_representative_equivalence_readiness,
    load_spec,
    promote_generic_representative_equivalence_composition,
    replay_and_promote_generic_representative_equivalence_composition,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--inspect-readiness", action="store_true")
    action.add_argument("--build-formal", action="store_true")
    action.add_argument("--replay-formal", metavar="CERTIFICATE_SHA256")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    arguments = parser.parse_args()
    if arguments.inspect_readiness:
        result = inspect_generic_representative_equivalence_readiness(arguments.spec)
    else:
        spec, _, scientific_hash = load_spec(arguments.spec)
        if arguments.build_formal:
            result = promote_generic_representative_equivalence_composition(
                spec,
                scientific_hash,
                artifact_root=arguments.artifact_root,
                formal_write_authorized=True,
            )
        else:
            result = (
                replay_and_promote_generic_representative_equivalence_composition(
                    spec,
                    scientific_hash,
                    arguments.replay_formal,
                    artifact_root=arguments.artifact_root,
                    formal_write_authorized=True,
                )
            )
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result.get("ok") is True else 2


if __name__ == "__main__":
    raise SystemExit(main())
