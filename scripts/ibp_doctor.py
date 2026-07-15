#!/usr/bin/env python3
"""Verify the pinned Kira/Fermat and FORM/TFORM installations.

This is a deployability check only.  It deliberately does not promote any
five-point IBP or symbolic-algebra result to a scientific certificate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any


def _expand(raw: str, *, home: Path) -> Path:
    value = raw.replace("$HOME", str(home))
    return Path(os.path.expandvars(value)).expanduser()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_ibp_toolchain(
    config_path: Path,
    *,
    home: Path | None = None,
    run_version: bool = True,
) -> dict[str, Any]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    home = (home or Path.home()).resolve()
    backend = config["primary_backend"]
    symbolic = config["symbolic_backend"]
    fermat = config["dependencies"]["Fermat"]
    wrapper = _expand(backend["wrapper"], home=home)
    binary = _expand(backend["binary"], home=home)
    fermat_binary = _expand(fermat["binary"], home=home)
    form_wrapper = _expand(symbolic["scalar_wrapper"], home=home)
    tform_wrapper = _expand(symbolic["threaded_wrapper"], home=home)
    form_binary = _expand(symbolic["scalar_binary"], home=home)
    tform_binary = _expand(symbolic["threaded_binary"], home=home)

    checks: dict[str, bool] = {
        "wrapper_exists": wrapper.is_file(),
        "binary_exists": binary.is_file(),
        "fermat_exists": fermat_binary.is_file(),
        "form_wrapper_exists": form_wrapper.is_file(),
        "tform_wrapper_exists": tform_wrapper.is_file(),
        "form_binary_exists": form_binary.is_file(),
        "tform_binary_exists": tform_binary.is_file(),
    }
    observed_hashes: dict[str, str | None] = {
        "kira": None,
        "fermat": None,
        "form": None,
        "tform": None,
    }
    if binary.is_file():
        observed_hashes["kira"] = _sha256(binary)
        checks["kira_hash_matches"] = observed_hashes["kira"] == backend["binary_sha256"]
    else:
        checks["kira_hash_matches"] = False
    if fermat_binary.is_file():
        observed_hashes["fermat"] = _sha256(fermat_binary)
        checks["fermat_hash_matches"] = (
            observed_hashes["fermat"] == fermat["binary_sha256"]
        )
    else:
        checks["fermat_hash_matches"] = False
    for name, path, expected in (
        ("form", form_binary, symbolic["scalar_binary_sha256"]),
        ("tform", tform_binary, symbolic["threaded_binary_sha256"]),
    ):
        if path.is_file():
            observed_hashes[name] = _sha256(path)
            checks[f"{name}_hash_matches"] = observed_hashes[name] == expected
        else:
            checks[f"{name}_hash_matches"] = False

    version_output = ""
    if run_version and wrapper.is_file():
        completed = subprocess.run(
            [str(wrapper), "--version"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=20,
            check=False,
        )
        version_output = completed.stdout.strip()
        checks["version_command_passed"] = completed.returncode == 0
        checks["version_is_3_1"] = "Kira version: 3.1" in version_output
        checks["firefly_flint_enabled"] = "with FireFly" in version_output and "FLINT" in version_output
    elif run_version:
        checks["version_command_passed"] = False
        checks["version_is_3_1"] = False
        checks["firefly_flint_enabled"] = False

    symbolic_version_output: dict[str, str] = {}
    if run_version:
        for name, wrapper, marker in (
            ("form", form_wrapper, "FORM 4.3.1"),
            ("tform", tform_wrapper, "TFORM 4.3.1"),
        ):
            if wrapper.is_file():
                completed = subprocess.run(
                    [str(wrapper), "-v"],
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=20,
                    check=False,
                )
                symbolic_version_output[name] = completed.stdout.strip()
                checks[f"{name}_version_command_passed"] = completed.returncode == 0
                checks[f"{name}_version_is_4_3_1"] = marker in completed.stdout
            else:
                checks[f"{name}_version_command_passed"] = False
                checks[f"{name}_version_is_4_3_1"] = False

    return {
        "status": "PASS" if checks and all(checks.values()) else "FAIL",
        "config": str(config_path),
        "checks": checks,
        "observed_hashes": observed_hashes,
        "version_output": version_output,
        "symbolic_version_output": symbolic_version_output,
        "scientific_scope": config["scientific_scope_note"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/ibp_toolchain.json"),
    )
    parser.add_argument("--no-version", action="store_true")
    args = parser.parse_args()
    result = inspect_ibp_toolchain(args.config, run_version=not args.no_version)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
