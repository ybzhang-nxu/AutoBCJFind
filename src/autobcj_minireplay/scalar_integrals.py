"""Pinned QCDLoop adapter with an explicit normalization contract.

The adapter returns QCDLoop's native Laurent coefficients.  It does not hide
the factors required by either ``ConventionAndSourceSpec`` or
``IntegralBasisSpec``: callers must consume the recorded bridge before mixing
the values with amplitude or canonical-master coefficients.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any, Iterable, Mapping

import yaml


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = ROOT / "config" / "scalar_toolchain.json"

_ARITY = {
    "tadpole": (1, 0),
    "bubble": (2, 1),
    "triangle": (3, 3),
    "box": (4, 6),
}
_PRECISIONS = {"double", "quadruple"}


@dataclass(frozen=True)
class ComplexDecimal:
    """A complex number whose components retain the backend's decimal text."""

    real: Decimal
    imag: Decimal

    def as_pair(self) -> tuple[str, str]:
        return (str(self.real), str(self.imag))


@dataclass(frozen=True)
class ScalarIntegralResult:
    """Three QCDLoop Laurent coefficients in the native normalization."""

    topology: str
    precision: str
    backend: str
    backend_version: str
    normalization_id: str
    coefficients: Mapping[int, ComplexDecimal]

    def coefficient(self, epsilon_power: int) -> ComplexDecimal:
        if epsilon_power not in self.coefficients:
            raise KeyError(
                f"QCDLoop result has no epsilon^{epsilon_power} coefficient; "
                "only -2, -1, and 0 are available"
            )
        return self.coefficients[epsilon_power]

    def as_payload(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "backend_version": self.backend_version,
            "topology": self.topology,
            "precision": self.precision,
            "normalization_id": self.normalization_id,
            "coefficients": {
                str(power): {
                    "real": str(value.real),
                    "imag": str(value.imag),
                }
                for power, value in sorted(self.coefficients.items())
            },
        }


def load_scalar_toolchain(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    return json.loads(config_path.read_text(encoding="utf-8"))


def normalization_contract(
    config_path: Path = DEFAULT_CONFIG_PATH,
) -> dict[str, Any]:
    """Return the immutable native/basis/convention bridge metadata."""

    config = load_scalar_toolchain(config_path)
    return {
        "normalization": config["normalization"],
        "spec_bindings": config["spec_bindings"],
        "scientific_scope": config["scientific_scope"],
    }


def selected_spec_binding_snapshot(repo_root: Path = ROOT) -> dict[str, Any]:
    """Return only the convention fields that define this adapter boundary."""

    conventions = yaml.safe_load(
        (repo_root / "specs/conventions_5pt.yaml").read_text(encoding="utf-8")
    )
    integral_basis = yaml.safe_load(
        (repo_root / "specs/integral_basis_5pt.yaml").read_text(encoding="utf-8")
    )
    return {
        "conventions": {
            "spec_id": conventions["spec_id"],
            "loop_measure": conventions["dimensional_regularization"]["loop_measure"],
            "propagator_denominator": conventions["dimensional_regularization"][
                "propagator_denominator"
            ],
            "c_gamma": conventions["dimensional_regularization"]["c_gamma"],
            "global_i": conventions["stripping"]["global_i"],
            "invariant_prescription": conventions["analytic_continuation"][
                "invariant_prescription"
            ],
        },
        "integral_basis": {
            "spec_id": integral_basis["spec_id"],
            "normalization_id": integral_basis["dimension_shift"][
                "normalization_id"
            ],
            "loop_measure": integral_basis["dimension_shift"]["loop_measure"],
            "extra_dimensional_sign": integral_basis["dimension_shift"][
                "extra_dimensional_sign"
            ],
            "shifted_pentagon_policy": integral_basis["epsilon_precision"][
                "exact_in_epsilon"
            ]["shifted_pentagon_policy"],
        },
    }


def selected_spec_binding_hashes(repo_root: Path = ROOT) -> dict[str, str]:
    """Hash each selected spec projection and their combined JSON object."""

    snapshot = selected_spec_binding_snapshot(repo_root)

    def digest(value: Any) -> str:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    return {
        "conventions_selected_fields_sha256": digest(snapshot["conventions"]),
        "integral_basis_selected_fields_sha256": digest(snapshot["integral_basis"]),
        "combined_selected_fields_sha256": digest(snapshot),
    }


def _expand_path(value: str) -> Path:
    return Path(os.path.expandvars(value.replace("$HOME", str(Path.home())))).expanduser()


def _decimal_argument(value: Decimal | int | float | str) -> str:
    if isinstance(value, Decimal):
        decimal_value = value
        text = str(value)
    elif isinstance(value, int):
        decimal_value = Decimal(value)
        text = str(value)
    elif isinstance(value, float):
        text = repr(value)
        decimal_value = Decimal(text)
    elif isinstance(value, str):
        text = value.strip()
        decimal_value = Decimal(text)
    else:
        raise TypeError(f"unsupported scalar argument type: {type(value).__name__}")
    if not decimal_value.is_finite():
        raise ValueError("scalar-integral arguments must be finite")
    if "," in text:
        raise ValueError("scalar-integral arguments cannot contain commas")
    return text


def _csv(values: Iterable[Decimal | int | float | str]) -> str:
    encoded = [_decimal_argument(value) for value in values]
    return ",".join(encoded) if encoded else "-"


def _machine_document(stdout: str) -> dict[str, Any]:
    # QCDLoop constructs a process-global splash object before main(), so the
    # helper cannot suppress every banner line.  Its final non-empty line is the
    # sole machine-readable JSON document.
    for line in reversed(stdout.splitlines()):
        candidate = line.strip()
        if candidate.startswith("{"):
            return json.loads(candidate)
    raise RuntimeError("QCDLoop adapter emitted no JSON document")


def evaluate_scalar_integral(
    topology: str,
    *,
    mu_R_squared: Decimal | int | float | str,
    masses_squared: Iterable[Decimal | int | float | str],
    invariants: Iterable[Decimal | int | float | str],
    precision: str = "quadruple",
    config_path: Path = DEFAULT_CONFIG_PATH,
    executable: Path | None = None,
    timeout: float = 30.0,
) -> ScalarIntegralResult:
    """Evaluate one real-kinematics scalar integral through ``epsilon^0``.

    ``masses_squared`` and ``invariants`` follow QCDLoop's topology ordering.
    The returned coefficients use ``qcdloop_native_rGamma_divided``; consult
    :func:`normalization_contract` before assembling a canonical master vector.
    """

    if topology not in _ARITY:
        raise ValueError(f"unsupported topology {topology!r}; expected one of {_ARITY}")
    if precision not in _PRECISIONS:
        raise ValueError("precision must be 'double' or 'quadruple'")
    masses = tuple(masses_squared)
    momenta = tuple(invariants)
    expected_masses, expected_invariants = _ARITY[topology]
    if (len(masses), len(momenta)) != (expected_masses, expected_invariants):
        raise ValueError(
            f"{topology} expects {expected_masses} squared masses and "
            f"{expected_invariants} invariants; received {len(masses)} and "
            f"{len(momenta)}"
        )

    config = load_scalar_toolchain(config_path)
    program = executable or _expand_path(config["adapter"]["executable"])
    if not program.is_file():
        raise FileNotFoundError(f"QCDLoop adapter is not installed: {program}")

    completed = subprocess.run(
        [
            str(program),
            precision,
            topology,
            _decimal_argument(mu_R_squared),
            _csv(masses),
            _csv(momenta),
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"QCDLoop adapter failed with exit {completed.returncode}: "
            f"{completed.stderr.strip()}"
        )
    document = _machine_document(completed.stdout)
    if document.get("backend") != config["library"]["name"]:
        raise RuntimeError("unexpected scalar-integral backend identity")
    if document.get("version") != config["library"]["version"]:
        raise RuntimeError("QCDLoop runtime version does not match the pin")
    if document.get("normalization") != config["normalization"]["normalization_id"]:
        raise RuntimeError("QCDLoop runtime normalization identity does not match the pin")
    if document.get("topology") != topology or document.get("precision") != precision:
        raise RuntimeError("QCDLoop adapter response does not match the request")

    raw_coefficients = document.get("coefficients", {})
    if set(raw_coefficients) != {"-2", "-1", "0"}:
        raise RuntimeError("QCDLoop adapter returned an unexpected Laurent range")
    coefficients = {
        int(power): ComplexDecimal(
            real=Decimal(value["real"]),
            imag=Decimal(value["imag"]),
        )
        for power, value in raw_coefficients.items()
    }
    return ScalarIntegralResult(
        topology=topology,
        precision=precision,
        backend=document["backend"],
        backend_version=document["version"],
        normalization_id=document["normalization"],
        coefficients=coefficients,
    )
