#!/usr/bin/env python3
"""Verify the workspace-local Singular installation and a finite-field smoke.

This is a deployability check.  It does not certify a numerator basis or a
contact-module quotient.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inspect_singular_toolchain(config_path: Path) -> dict[str, Any]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    executable = (ROOT / config["executable"]).resolve()
    package_root = ROOT / ".tools/singular-4.3.2/debs"
    checks: dict[str, bool] = {"executable_exists": executable.is_file()}
    observed_packages: dict[str, str | None] = {}
    for name, expected in config["package_sha256"].items():
        package = package_root / name
        observed = _sha256(package) if package.is_file() else None
        observed_packages[name] = observed
        checks[f"package_sha256:{name}"] = observed == expected

    version_output = ""
    if executable.is_file():
        version = subprocess.run(
            [str(executable), "--version"],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=20,
            check=False,
        )
        version_output = version.stdout
        checks["version_command_passed"] = version.returncode == 0
        checks["version_matches"] = (
            f"version {config['version']} ({config['build_id']}, 64 bit)"
            in version_output
        )
        checks["backend_versions_match"] = all(
            f"{name}({value})" in version_output
            for name, value in config["backend_versions"].items()
        )
    else:
        checks.update(
            version_command_passed=False,
            version_matches=False,
            backend_versions_match=False,
        )

    smoke_output = ""
    if executable.is_file():
        smoke = config["smoke_contract"]
        program = (
            f"ring r={smoke['field_characteristic']},{smoke['ring']}; "
            f"ideal I={','.join(smoke['ideal'])}; option(redSB); std(I); quit;\n"
        )
        completed = subprocess.run(
            [str(executable), "-q"],
            cwd=ROOT,
            input=program,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=20,
            check=False,
        )
        smoke_output = completed.stdout.strip()
        checks["smoke_command_passed"] = completed.returncode == 0
        checks["dynamic_procedure_module_loaded"] = (
            "Could not find dynamic library" not in smoke_output
        )
        checks["groebner_smoke_matches"] = all(
            generator in smoke_output
            for generator in smoke["expected_reduced_generators"]
        )
    else:
        checks.update(
            smoke_command_passed=False,
            dynamic_procedure_module_loaded=False,
            groebner_smoke_matches=False,
        )

    return {
        "status": "PASS" if checks and all(checks.values()) else "FAIL",
        "config": str(config_path),
        "checks": checks,
        "observed_package_sha256": observed_packages,
        "version_output_first_line": version_output.splitlines()[0]
        if version_output
        else "",
        "smoke_output": smoke_output,
        "scientific_scope": (
            "tool availability only; no basis, syzygy, solve, or Gate claim"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/singular_toolchain.json"),
    )
    args = parser.parse_args()
    result = inspect_singular_toolchain(args.config)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
