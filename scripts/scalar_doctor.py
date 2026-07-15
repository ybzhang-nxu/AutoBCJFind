#!/usr/bin/env python3
"""Verify the pinned QCDLoop install and its convention-normalization bridge.

Passing this doctor proves deployability for scalar tadpole/bubble/triangle/box
coefficients through epsilon^0.  It does not certify a five-point master vector
or the exact shifted-dimension pentagon.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from autobcj_minireplay.scalar_integrals import (  # noqa: E402
    evaluate_scalar_integral,
    selected_spec_binding_hashes,
    selected_spec_binding_snapshot,
)


def _expand(raw: str, *, home: Path) -> Path:
    return Path(
        os.path.expandvars(raw.replace("$HOME", str(home)))
    ).expanduser()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _close(value: Decimal, expected: Decimal, tolerance: Decimal) -> bool:
    return abs(value - expected) <= tolerance


def inspect_scalar_toolchain(
    config_path: Path,
    *,
    home: Path | None = None,
    run_smoke: bool = True,
) -> dict[str, Any]:
    config_path = config_path.resolve()
    repo_root = config_path.parent.parent
    config = json.loads(config_path.read_text(encoding="utf-8"))
    home = (home or Path.home()).resolve()

    library = config["library"]
    adapter_config = config["adapter"]
    build = config["build"]
    source_archive = _expand(library["source_archive"], home=home)
    shared_library = _expand(library["shared_library"], home=home)
    config_program = _expand(library["config_program"], home=home)
    adapter = _expand(adapter_config["executable"], home=home)
    adapter_source = repo_root / adapter_config["source"]
    quadmath = Path(build["quadmath_library"])

    files = {
        "source_archive": (source_archive, library["source_archive_sha256"]),
        "shared_library": (shared_library, library["shared_library_sha256"]),
        "config_program": (config_program, library["config_program_sha256"]),
        "adapter": (adapter, adapter_config["executable_sha256"]),
        "adapter_source": (adapter_source, adapter_config["source_sha256"]),
        "quadmath": (quadmath, build["quadmath_sha256"]),
    }
    checks: dict[str, bool] = {}
    observed_hashes: dict[str, str | None] = {}
    for name, (path, expected_hash) in files.items():
        checks[f"{name}_exists"] = path.is_file()
        observed_hashes[name] = _sha256(path) if path.is_file() else None
        checks[f"{name}_hash_matches"] = observed_hashes[name] == expected_hash

    version_output = ""
    if config_program.is_file():
        completed = subprocess.run(
            [str(config_program), "--version"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=20,
            check=False,
        )
        version_output = completed.stdout.strip()
        checks["version_command_passed"] = completed.returncode == 0
        checks["version_matches"] = version_output == library["version"]
    else:
        checks["version_command_passed"] = False
        checks["version_matches"] = False

    selected_fields = selected_spec_binding_snapshot(repo_root)
    selected_hashes = selected_spec_binding_hashes(repo_root)
    selected_hash = selected_hashes["combined_selected_fields_sha256"]
    checks["convention_and_basis_bindings_match"] = (
        selected_hash == config["spec_bindings"]["selected_fields_sha256"]
    )
    checks["basis_bridge_is_explicit"] = config["normalization"][
        "integral_basis_bridge"
    ] == "I_n^normalized_i_pi_D_over_2=rGamma*I_n^QCDLoop"
    checks["convention_bridge_is_explicit"] = config["normalization"][
        "convention_measure_bridge"
    ].endswith("=i*cGamma*I_n^QCDLoop")
    checks["global_i_not_silently_stripped"] = config["normalization"][
        "global_i_policy"
    ].startswith("The adapter does not strip i.")
    capabilities = config["capabilities"]
    checks["shifted_pentagon_not_claimed"] = (
        capabilities["direct_pentagon"] is False
        and capabilities["direct_shifted_Dplus2_pentagon"] is False
        and capabilities["exact_in_epsilon"] is False
    )

    smoke_payload: dict[str, Any] = {}
    if run_smoke and adapter.is_file():
        euclidean_results = {}
        for precision, tolerance in (
            ("double", Decimal("1e-14")),
            ("quadruple", Decimal("1e-33")),
        ):
            result = evaluate_scalar_integral(
                "bubble",
                mu_R_squared="1",
                masses_squared=("0", "0"),
                invariants=("-1",),
                precision=precision,
                config_path=config_path,
                executable=adapter,
            )
            euclidean_results[precision] = result.as_payload()
            checks[f"euclidean_bubble_{precision}"] = all(
                (
                    _close(result.coefficient(0).real, Decimal(2), tolerance),
                    _close(result.coefficient(0).imag, Decimal(0), tolerance),
                    _close(result.coefficient(-1).real, Decimal(1), tolerance),
                    _close(result.coefficient(-1).imag, Decimal(0), tolerance),
                    _close(result.coefficient(-2).real, Decimal(0), tolerance),
                    _close(result.coefficient(-2).imag, Decimal(0), tolerance),
                )
            )

        timelike = evaluate_scalar_integral(
            "bubble",
            mu_R_squared="1",
            masses_squared=("0", "0"),
            invariants=("1",),
            precision="quadruple",
            config_path=config_path,
            executable=adapter,
        )
        pi = Decimal("3.1415926535897932384626433832795028841971693993751")
        checks["timelike_bubble_plus_i0_branch"] = all(
            (
                _close(timelike.coefficient(0).real, Decimal(2), Decimal("1e-33")),
                _close(timelike.coefficient(0).imag, pi, Decimal("1e-33")),
                timelike.coefficient(0).imag > 0,
            )
        )
        smoke_payload = {
            "euclidean_massless_bubble": euclidean_results,
            "timelike_massless_bubble": timelike.as_payload(),
        }
    elif run_smoke:
        checks["euclidean_bubble_double"] = False
        checks["euclidean_bubble_quadruple"] = False
        checks["timelike_bubble_plus_i0_branch"] = False

    return {
        "status": "PASS" if checks and all(checks.values()) else "FAIL",
        "config": str(config_path),
        "checks": checks,
        "observed_hashes": observed_hashes,
        "version_output": version_output,
        "selected_fields": selected_fields,
        "selected_fields_sha256": selected_hash,
        "selected_field_hashes": selected_hashes,
        "normalization": config["normalization"],
        "smoke": smoke_payload,
        "scientific_scope": config["scientific_scope"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/scalar_toolchain.json"),
    )
    parser.add_argument("--no-smoke", action="store_true")
    args = parser.parse_args()
    result = inspect_scalar_toolchain(args.config, run_smoke=not args.no_smoke)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
