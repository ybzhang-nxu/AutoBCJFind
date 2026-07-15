"""Answer-blind exact soft/collinear kinematics families at five points.

This module certifies only the geometry of limit families.  It never imports a
one-loop numerator, master-integral vector, benchmark formula, soft factor, or
splitting amplitude.  The resulting ``KinematicsFamilyCertificate`` records
future normalization and leading-power contracts, but deliberately does not
claim that any amplitude factorizes.

The deformations are evaluated over one rational and two prime-field profiles.
For every stored value of ``tau`` they are checked exactly for

* ``det(lambda_i tensor tilde_lambda_i) = k_i^2 = 0``; and
* ``sum_i lambda_i tensor tilde_lambda_i = 0``.

The finite-field samples use the same spinor convention as
``helicity_kinematics``.  No square roots or floating-point approximations enter
the deformations themselves.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .conventions import ConventionAndSourceSpec, load_convention_spec
from .helicity_kinematics import (
    canonical_modular_square_root,
    generate_spinor_point,
)
from .spec import load_spec


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STAGE_SPEC = ROOT / "specs/factorization_kinematics_family_5pt.yaml"
DEFAULT_CONVENTION_SPEC = ROOT / "specs/conventions_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/factorization-kinematics-family"

CERTIFICATE_STATUS = "EXACT_LIMIT_KINEMATICS_FAMILIES_VERIFIED_ANSWER_BLIND"
CLAIM_BLOCKER = (
    "one_loop_amplitude_soft_and_collinear_targets_not_bound_or_evaluated"
)

_BUNDLE_NAME = "bundle.json"
_ARTIFACT_PATHS = {
    "stage": "artifacts/factorization_kinematics_stage_spec.json",
    "samples": "artifacts/exact_limit_kinematics_samples.json",
    "certificate": "certificates/KinematicsFamilyCertificate.json",
}

Scalar = Fraction | int
Spinor = tuple[Scalar, Scalar]
Momentum = tuple[Scalar, Scalar, Scalar, Scalar]


class FactorizationKinematicsError(ValueError):
    """Raised when the limit-family contract or exact audit is inconsistent."""


def _json_clone(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _require_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FactorizationKinematicsError(f"{label} must be a mapping")
    return value


def _require_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise FactorizationKinematicsError(f"{label} must be a list")
    return value


def _require_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise FactorizationKinematicsError(f"{label} must be an integer")
    return value


def _exact_keys(value: Mapping[str, Any], keys: set[str], label: str) -> None:
    if set(value) != keys:
        raise FactorizationKinematicsError(
            f"{label} keys changed: expected {sorted(keys)}, found {sorted(value)}"
        )


def _is_prime(value: int) -> bool:
    if value < 2:
        return False
    if value in (2, 3):
        return True
    if value % 2 == 0 or value % 3 == 0:
        return False
    divisor = 5
    step = 2
    while divisor * divisor <= value:
        if value % divisor == 0:
            return False
        divisor += step
        step = 6 - step
    return True


def _parse_fraction(value: Any, label: str) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise FactorizationKinematicsError(f"{label} must be a canonical fraction string")
    try:
        parsed = Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise FactorizationKinematicsError(f"invalid fraction at {label}: {value!r}") from exc
    if isinstance(value, str) and _fraction_text(parsed) != value:
        raise FactorizationKinematicsError(
            f"noncanonical fraction at {label}: expected {_fraction_text(parsed)!r}"
        )
    return parsed


def _fraction_text(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


@dataclass(frozen=True, slots=True)
class ExactArithmetic:
    """Small exact scalar interface shared by Q and GF(p)."""

    profile_id: str
    kind: str
    prime: int | None = None

    def __post_init__(self) -> None:
        if not self.profile_id:
            raise FactorizationKinematicsError("arithmetic profile_id cannot be empty")
        if self.kind not in {"rational", "finite_field"}:
            raise FactorizationKinematicsError("unsupported exact arithmetic kind")
        if self.kind == "finite_field":
            if self.prime is None or not _is_prime(self.prime):
                raise FactorizationKinematicsError("finite-field profile requires a prime")
        elif self.prime is not None:
            raise FactorizationKinematicsError("rational profile may not carry a prime")

    @property
    def zero(self) -> Scalar:
        return Fraction(0) if self.kind == "rational" else 0

    @property
    def one(self) -> Scalar:
        return Fraction(1) if self.kind == "rational" else 1

    def normalize(self, value: Scalar) -> Scalar:
        if self.kind == "rational":
            return value if isinstance(value, Fraction) else Fraction(value)
        assert self.prime is not None
        if isinstance(value, Fraction):
            return value.numerator * pow(value.denominator, -1, self.prime) % self.prime
        return value % self.prime

    def add(self, left: Scalar, right: Scalar) -> Scalar:
        return self.normalize(left + right)

    def sub(self, left: Scalar, right: Scalar) -> Scalar:
        return self.normalize(left - right)

    def mul(self, left: Scalar, right: Scalar) -> Scalar:
        return self.normalize(left * right)

    def neg(self, value: Scalar) -> Scalar:
        return self.normalize(-value)

    def inv(self, value: Scalar) -> Scalar:
        value = self.normalize(value)
        if value == self.zero:
            raise ZeroDivisionError(f"zero denominator in profile {self.profile_id}")
        if self.kind == "rational":
            assert isinstance(value, Fraction)
            return Fraction(1, 1) / value
        assert self.prime is not None and isinstance(value, int)
        return pow(value, -1, self.prime)

    def div(self, numerator: Scalar, denominator: Scalar) -> Scalar:
        return self.mul(numerator, self.inv(denominator))

    def encode(self, value: Scalar) -> str | int:
        normal = self.normalize(value)
        if self.kind == "rational":
            assert isinstance(normal, Fraction)
            return _fraction_text(normal)
        assert isinstance(normal, int)
        return normal


def _spinor_add(ops: ExactArithmetic, left: Spinor, right: Spinor) -> Spinor:
    return (ops.add(left[0], right[0]), ops.add(left[1], right[1]))


def _spinor_sub(ops: ExactArithmetic, left: Spinor, right: Spinor) -> Spinor:
    return (ops.sub(left[0], right[0]), ops.sub(left[1], right[1]))


def _spinor_scale(ops: ExactArithmetic, scale: Scalar, value: Spinor) -> Spinor:
    return (ops.mul(scale, value[0]), ops.mul(scale, value[1]))


def _det2(ops: ExactArithmetic, left: Spinor, right: Spinor) -> Scalar:
    return ops.sub(ops.mul(left[0], right[1]), ops.mul(left[1], right[0]))


def _outer(ops: ExactArithmetic, left: Spinor, right: Spinor) -> Momentum:
    return (
        ops.mul(left[0], right[0]),
        ops.mul(left[0], right[1]),
        ops.mul(left[1], right[0]),
        ops.mul(left[1], right[1]),
    )


def _momentum_add(ops: ExactArithmetic, *values: Momentum) -> Momentum:
    result = [ops.zero, ops.zero, ops.zero, ops.zero]
    for value in values:
        for component in range(4):
            result[component] = ops.add(result[component], value[component])
    return tuple(result)  # type: ignore[return-value]


def _momentum_sub(
    ops: ExactArithmetic, left: Momentum, right: Momentum
) -> Momentum:
    return tuple(ops.sub(a, b) for a, b in zip(left, right))  # type: ignore[return-value]


def _momentum_scale(
    ops: ExactArithmetic, scale: Scalar, value: Momentum
) -> Momentum:
    return tuple(ops.mul(scale, item) for item in value)  # type: ignore[return-value]


def _angle(ops: ExactArithmetic, lambdas: Sequence[Spinor], i: int, j: int) -> Scalar:
    return _det2(ops, lambdas[i], lambdas[j])


def _square(
    ops: ExactArithmetic, tilde_lambdas: Sequence[Spinor], i: int, j: int
) -> Scalar:
    # Same reversed-determinant convention as helicity_kinematics.square_bracket.
    return ops.neg(_det2(ops, tilde_lambdas[i], tilde_lambdas[j]))


def _invariant(
    ops: ExactArithmetic,
    lambdas: Sequence[Spinor],
    tilde_lambdas: Sequence[Spinor],
    i: int,
    j: int,
) -> Scalar:
    return ops.mul(_angle(ops, lambdas, i, j), _square(ops, tilde_lambdas, j, i))


def _encode_spinors(
    ops: ExactArithmetic, values: Sequence[Spinor]
) -> list[list[str | int]]:
    return [[ops.encode(item) for item in spinor] for spinor in values]


def _encode_momenta(
    ops: ExactArithmetic, values: Sequence[Momentum]
) -> list[list[str | int]]:
    return [[ops.encode(item) for item in momentum] for momentum in values]


def _parse_spinor_table(value: Any, label: str) -> tuple[Spinor, ...]:
    rows = _require_list(value, label)
    if len(rows) != 5:
        raise FactorizationKinematicsError(f"{label} must have five rows")
    result: list[Spinor] = []
    for row_index, row in enumerate(rows):
        components = _require_list(row, f"{label}[{row_index}]")
        if len(components) != 2:
            raise FactorizationKinematicsError(f"{label}[{row_index}] must have two entries")
        result.append(
            (
                _parse_fraction(components[0], f"{label}[{row_index}][0]"),
                _parse_fraction(components[1], f"{label}[{row_index}][1]"),
            )
        )
    return tuple(result)


def _base_point_audit(
    ops: ExactArithmetic,
    lambdas: Sequence[Spinor],
    tilde_lambdas: Sequence[Spinor],
) -> dict[str, Any]:
    momenta = tuple(_outer(ops, left, right) for left, right in zip(lambdas, tilde_lambdas))
    mass_shell = [
        ops.sub(ops.mul(k[0], k[3]), ops.mul(k[1], k[2])) for k in momenta
    ]
    conservation = _momentum_add(ops, *momenta)
    angle_values = [
        _angle(ops, lambdas, i, j) for i in range(5) for j in range(i + 1, 5)
    ]
    square_values = [
        _square(ops, tilde_lambdas, i, j)
        for i in range(5)
        for j in range(i + 1, 5)
    ]
    passed = (
        all(value == ops.zero for value in mass_shell)
        and all(value == ops.zero for value in conservation)
        and all(value != ops.zero for value in angle_values)
        and all(value != ops.zero for value in square_values)
    )
    return {
        "mass_shell_residuals": [ops.encode(value) for value in mass_shell],
        "momentum_conservation_residual": [ops.encode(value) for value in conservation],
        "all_pair_angle_brackets_nonzero": all(value != ops.zero for value in angle_values),
        "all_pair_square_brackets_nonzero": all(value != ops.zero for value in square_values),
        "passed": passed,
    }


def _arithmetic_profiles(
    stage: Mapping[str, Any],
) -> list[tuple[ExactArithmetic, tuple[Spinor, ...], tuple[Spinor, ...], dict[str, Any]]]:
    profiles = _require_mapping(stage["arithmetic_profiles"], "arithmetic_profiles")
    rational = _require_mapping(profiles["rational"], "arithmetic_profiles.rational")
    q_ops = ExactArithmetic(str(rational["profile_id"]), "rational")
    q_lambdas = _parse_spinor_table(rational["lambdas"], "rational.lambdas")
    q_tildes = _parse_spinor_table(
        rational["tilde_lambdas"], "rational.tilde_lambdas"
    )
    result = [
        (
            q_ops,
            q_lambdas,
            q_tildes,
            {"profile_id": q_ops.profile_id, "kind": q_ops.kind, "prime": None},
        )
    ]
    for profile in _require_list(profiles["finite_fields"], "finite_fields"):
        row = _require_mapping(profile, "finite-field profile")
        prime = _require_int(row["prime"], "prime")
        ops = ExactArithmetic(str(row["profile_id"]), "finite_field", prime)
        point = generate_spinor_point(
            prime=prime,
            square_root_two=_require_int(row["square_root_two"], "square_root_two"),
            imaginary_unit=_require_int(row["imaginary_unit"], "imaginary_unit"),
            seed=_require_int(row["seed"], "seed"),
            max_attempts=_require_int(row["max_attempts"], "max_attempts"),
        )
        result.append(
            (
                ops,
                tuple(tuple(value for value in spinor) for spinor in point.lambdas),
                tuple(tuple(value for value in spinor) for spinor in point.tilde_lambdas),
                {
                    "profile_id": ops.profile_id,
                    "kind": ops.kind,
                    "prime": prime,
                    "seed": point.seed,
                    "accepted_attempt": point.attempt,
                    "imaginary_unit": point.imaginary_unit,
                    "square_root_two": point.square_root_two,
                },
            )
        )
    return result


def soft_holomorphic_deformation(
    ops: ExactArithmetic,
    lambdas: Sequence[Spinor],
    tilde_lambdas: Sequence[Spinor],
    *,
    soft_leg: int,
    recoil_legs: tuple[int, int],
    tau: Scalar,
) -> tuple[tuple[Spinor, ...], tuple[Spinor, ...]]:
    """Return the exact momentum-conserving holomorphic soft family."""

    if len({soft_leg, *recoil_legs}) != 3:
        raise FactorizationKinematicsError("soft and recoil legs must be distinct")
    tau = ops.normalize(tau)
    one_minus_tau = ops.sub(ops.one, tau)
    a, b = recoil_legs
    denominator = _angle(ops, lambdas, a, b)
    coefficient_a = ops.div(_angle(ops, lambdas, soft_leg, b), denominator)
    coefficient_b = ops.div(_angle(ops, lambdas, a, soft_leg), denominator)

    new_lambdas = list(lambdas)
    new_tildes = list(tilde_lambdas)
    new_lambdas[soft_leg] = _spinor_scale(ops, tau, lambdas[soft_leg])
    new_tildes[a] = _spinor_add(
        ops,
        tilde_lambdas[a],
        _spinor_scale(
            ops, ops.mul(one_minus_tau, coefficient_a), tilde_lambdas[soft_leg]
        ),
    )
    new_tildes[b] = _spinor_add(
        ops,
        tilde_lambdas[b],
        _spinor_scale(
            ops, ops.mul(one_minus_tau, coefficient_b), tilde_lambdas[soft_leg]
        ),
    )
    return tuple(new_lambdas), tuple(new_tildes)


def collinear_holomorphic_deformation(
    ops: ExactArithmetic,
    lambdas: Sequence[Spinor],
    tilde_lambdas: Sequence[Spinor],
    *,
    pair: tuple[int, int],
    recoil_legs: tuple[int, int],
    tau: Scalar,
    rho: Scalar,
) -> tuple[tuple[Spinor, ...], tuple[Spinor, ...]]:
    """Return an exact angle-branch collinear family with two-leg recoil."""

    i, j = pair
    a, b = recoil_legs
    if len({i, j, a, b}) != 4:
        raise FactorizationKinematicsError("collinear and recoil legs must be distinct")
    tau = ops.normalize(tau)
    rho = ops.normalize(rho)
    one_minus_tau = ops.sub(ops.one, tau)
    embedded = _spinor_scale(ops, rho, lambdas[i])
    displacement = _spinor_sub(ops, embedded, lambdas[j])
    denominator = _angle(ops, lambdas, a, b)
    coefficient_a = ops.div(_det2(ops, displacement, lambdas[b]), denominator)
    coefficient_b = ops.div(_det2(ops, lambdas[a], displacement), denominator)

    new_lambdas = list(lambdas)
    new_tildes = list(tilde_lambdas)
    new_lambdas[j] = _spinor_add(
        ops, embedded, _spinor_scale(ops, tau, _spinor_sub(ops, lambdas[j], embedded))
    )
    new_tildes[a] = _spinor_sub(
        ops,
        tilde_lambdas[a],
        _spinor_scale(
            ops, ops.mul(one_minus_tau, coefficient_a), tilde_lambdas[j]
        ),
    )
    new_tildes[b] = _spinor_sub(
        ops,
        tilde_lambdas[b],
        _spinor_scale(
            ops, ops.mul(one_minus_tau, coefficient_b), tilde_lambdas[j]
        ),
    )
    return tuple(new_lambdas), tuple(new_tildes)


def _family_definitions(stage: Mapping[str, Any]) -> list[dict[str, Any]]:
    families = _require_mapping(stage["families"], "families")
    result: list[dict[str, Any]] = []
    for leg in families["soft_holomorphic"]["cyclic_soft_legs"]:
        index = int(leg) - 1
        result.append(
            {
                "family_id": f"soft_holomorphic_leg_{leg}",
                "kind": "soft_holomorphic",
                "soft_leg": index,
                "recoil_legs": [(index + 1) % 5, (index + 2) % 5],
                "pair": None,
                "rho": None,
                "metadata": _json_clone(families["soft_holomorphic"]),
            }
        )
    for family_key, kind in (
        ("adjacent_collinear_holomorphic", "adjacent_collinear_holomorphic"),
        ("nonadjacent_collinear_negative_control", "nonadjacent_collinear_negative_control"),
    ):
        family_spec = families[family_key]
        for left, right in family_spec["cyclic_ordered_pairs"]:
            i, j = int(left) - 1, int(right) - 1
            result.append(
                {
                    "family_id": (
                        f"adjacent_collinear_{left}_{right}"
                        if kind == "adjacent_collinear_holomorphic"
                        else f"nonadjacent_collinear_control_{left}_{right}"
                    ),
                    "kind": kind,
                    "soft_leg": None,
                    "pair": [i, j],
                    "recoil_legs": [(j + 1) % 5, (j + 2) % 5],
                    "rho": family_spec["lambda_embedding_ratio_rho"],
                    "metadata": _json_clone(family_spec),
                }
            )
    return result


def _tau_values(stage: Mapping[str, Any]) -> list[tuple[str, Fraction]]:
    sampling = _require_mapping(stage["parameter_sampling"], "parameter_sampling")
    return [
        (str(value), _parse_fraction(value, "parameter sample"))
        for value in sampling["exact_rational_values"]
    ]


def _sample_audit(
    ops: ExactArithmetic,
    base_lambdas: Sequence[Spinor],
    base_tildes: Sequence[Spinor],
    lambdas: Sequence[Spinor],
    tilde_lambdas: Sequence[Spinor],
    family: Mapping[str, Any],
    tau: Scalar,
) -> dict[str, Any]:
    momenta = tuple(_outer(ops, left, right) for left, right in zip(lambdas, tilde_lambdas))
    base_momenta = tuple(
        _outer(ops, left, right) for left, right in zip(base_lambdas, base_tildes)
    )
    mass_shell = [
        ops.sub(ops.mul(k[0], k[3]), ops.mul(k[1], k[2])) for k in momenta
    ]
    conservation = _momentum_add(ops, *momenta)
    kind = str(family["kind"])
    normalization: dict[str, Any]
    endpoint: dict[str, Any] = {"is_endpoint": tau == ops.zero, "passed": True}

    if kind == "soft_holomorphic":
        soft_leg = int(family["soft_leg"])
        momentum_residual = _momentum_sub(
            ops,
            momenta[soft_leg],
            _momentum_scale(ops, tau, base_momenta[soft_leg]),
        )
        invariant_residuals = []
        for hard_leg in range(5):
            if hard_leg == soft_leg:
                continue
            actual = _invariant(ops, lambdas, tilde_lambdas, soft_leg, hard_leg)
            expected = ops.mul(
                tau,
                _invariant(
                    ops, base_lambdas, base_tildes, soft_leg, hard_leg
                ),
            )
            invariant_residuals.append(ops.sub(actual, expected))
        normalization_passed = all(value == ops.zero for value in momentum_residual) and all(
            value == ops.zero for value in invariant_residuals
        )
        normalization = {
            "soft_momentum_scaling_residual": [
                ops.encode(value) for value in momentum_residual
            ],
            "soft_invariant_scaling_residuals": [
                ops.encode(value) for value in invariant_residuals
            ],
            "passed": normalization_passed,
        }
        if tau == ops.zero:
            hard_invariants = [
                _invariant(ops, lambdas, tilde_lambdas, i, j)
                for i in range(5)
                for j in range(i + 1, 5)
                if soft_leg not in {i, j}
            ]
            endpoint = {
                "is_endpoint": True,
                "soft_momentum_zero": all(
                    value == ops.zero for value in momenta[soft_leg]
                ),
                "hard_pair_invariants_nonzero": all(
                    value != ops.zero for value in hard_invariants
                ),
                "passed": all(value == ops.zero for value in momenta[soft_leg])
                and all(value != ops.zero for value in hard_invariants),
            }
    else:
        i, j = (int(value) for value in family["pair"])
        angle_residual = ops.sub(
            _angle(ops, lambdas, i, j),
            ops.mul(tau, _angle(ops, base_lambdas, i, j)),
        )
        invariant_residual = ops.sub(
            _invariant(ops, lambdas, tilde_lambdas, i, j),
            ops.mul(
                tau, _invariant(ops, base_lambdas, base_tildes, i, j)
            ),
        )
        square_residual = ops.sub(
            _square(ops, tilde_lambdas, i, j),
            _square(ops, base_tildes, i, j),
        )
        normalization_passed = (
            angle_residual == ops.zero
            and invariant_residual == ops.zero
            and square_residual == ops.zero
        )
        normalization = {
            "angle_bracket_scaling_residual": ops.encode(angle_residual),
            "pair_invariant_scaling_residual": ops.encode(invariant_residual),
            "square_bracket_fixed_residual": ops.encode(square_residual),
            "passed": normalization_passed,
        }
        if tau == ops.zero:
            adjacent_values = [
                _invariant(ops, lambdas, tilde_lambdas, leg, (leg + 1) % 5)
                for leg in range(5)
            ]
            target_value = _invariant(ops, lambdas, tilde_lambdas, i, j)
            target_angle = _angle(ops, lambdas, i, j)
            target_square = _square(ops, tilde_lambdas, i, j)
            if kind == "adjacent_collinear_holomorphic":
                target_start = i
                other_adjacent_nonzero = all(
                    value != ops.zero
                    for leg, value in enumerate(adjacent_values)
                    if leg != target_start
                )
                endpoint_passed = (
                    target_angle == ops.zero
                    and target_value == ops.zero
                    and target_square != ops.zero
                    and other_adjacent_nonzero
                )
                endpoint = {
                    "is_endpoint": True,
                    "target_angle_bracket_zero": target_angle == ops.zero,
                    "target_square_bracket_nonzero": target_square != ops.zero,
                    "target_pair_invariant_zero": target_value == ops.zero,
                    "other_adjacent_pair_invariants_nonzero": other_adjacent_nonzero,
                    "adjacent_pair_invariants": [
                        ops.encode(value) for value in adjacent_values
                    ],
                    "passed": endpoint_passed,
                }
            else:
                all_adjacent_nonzero = all(
                    value != ops.zero for value in adjacent_values
                )
                endpoint_passed = (
                    target_angle == ops.zero
                    and target_value == ops.zero
                    and target_square != ops.zero
                    and all_adjacent_nonzero
                )
                endpoint = {
                    "is_endpoint": True,
                    "target_angle_bracket_zero": target_angle == ops.zero,
                    "target_square_bracket_nonzero": target_square != ops.zero,
                    "target_nonadjacent_invariant_zero": target_value == ops.zero,
                    "all_color_adjacent_pair_invariants_nonzero": all_adjacent_nonzero,
                    "adjacent_pair_invariants": [
                        ops.encode(value) for value in adjacent_values
                    ],
                    "passed": endpoint_passed,
                }

    passed = (
        all(value == ops.zero for value in mass_shell)
        and all(value == ops.zero for value in conservation)
        and bool(normalization["passed"])
        and bool(endpoint["passed"])
    )
    return {
        "mass_shell_residuals": [ops.encode(value) for value in mass_shell],
        "momentum_conservation_residual": [ops.encode(value) for value in conservation],
        "normalization": normalization,
        "endpoint": endpoint,
        "passed": passed,
    }


def _build_sample_payload(stage: Mapping[str, Any]) -> dict[str, Any]:
    profiles = _arithmetic_profiles(stage)
    families = _family_definitions(stage)
    tau_values = _tau_values(stage)
    profile_records = []
    samples = []
    for ops, base_lambdas, base_tildes, profile_metadata in profiles:
        base_audit = _base_point_audit(ops, base_lambdas, base_tildes)
        if not base_audit["passed"]:
            raise FactorizationKinematicsError(
                f"generic base-point audit failed for {ops.profile_id}"
            )
        profile_records.append(
            {
                **profile_metadata,
                "base_lambdas": _encode_spinors(ops, base_lambdas),
                "base_tilde_lambdas": _encode_spinors(ops, base_tildes),
                "base_audit": base_audit,
            }
        )
        for family in families:
            for tau_text, tau_fraction in tau_values:
                tau = ops.normalize(tau_fraction)
                if family["kind"] == "soft_holomorphic":
                    lambdas, tildes = soft_holomorphic_deformation(
                        ops,
                        base_lambdas,
                        base_tildes,
                        soft_leg=int(family["soft_leg"]),
                        recoil_legs=tuple(family["recoil_legs"]),
                        tau=tau,
                    )
                else:
                    lambdas, tildes = collinear_holomorphic_deformation(
                        ops,
                        base_lambdas,
                        base_tildes,
                        pair=tuple(family["pair"]),
                        recoil_legs=tuple(family["recoil_legs"]),
                        tau=tau,
                        rho=ops.normalize(_parse_fraction(family["rho"], "rho")),
                    )
                audit = _sample_audit(
                    ops,
                    base_lambdas,
                    base_tildes,
                    lambdas,
                    tildes,
                    family,
                    tau,
                )
                if not audit["passed"]:
                    raise FactorizationKinematicsError(
                        f"exact sample audit failed for {ops.profile_id}/"
                        f"{family['family_id']}/tau={tau_text}"
                    )
                momenta = tuple(
                    _outer(ops, left, right) for left, right in zip(lambdas, tildes)
                )
                samples.append(
                    {
                        "sample_id": f"{ops.profile_id}::{family['family_id']}::tau={tau_text}",
                        "profile_id": ops.profile_id,
                        "arithmetic_kind": ops.kind,
                        "prime": ops.prime,
                        "family_id": family["family_id"],
                        "family_kind": family["kind"],
                        "soft_leg": (
                            int(family["soft_leg"]) + 1
                            if family["soft_leg"] is not None
                            else None
                        ),
                        "ordered_pair": (
                            [int(value) + 1 for value in family["pair"]]
                            if family["pair"] is not None
                            else None
                        ),
                        "recoil_legs": [
                            int(value) + 1 for value in family["recoil_legs"]
                        ],
                        "tau_rational": tau_text,
                        "tau_exact_value": ops.encode(tau),
                        "lambdas": _encode_spinors(ops, lambdas),
                        "tilde_lambdas": _encode_spinors(ops, tildes),
                        "bispinor_momenta": _encode_momenta(ops, momenta),
                        "audit": audit,
                    }
                )
    if not all(sample["audit"]["passed"] for sample in samples):
        raise FactorizationKinematicsError("one or more exact kinematics samples failed")
    family_records = [
        {
            "family_id": family["family_id"],
            "family_kind": family["kind"],
            "soft_leg": (
                int(family["soft_leg"]) + 1 if family["soft_leg"] is not None else None
            ),
            "ordered_pair": (
                [int(value) + 1 for value in family["pair"]]
                if family["pair"] is not None
                else None
            ),
            "recoil_legs": [int(value) + 1 for value in family["recoil_legs"]],
            "rho": family["rho"],
            "branch": family["metadata"]["branch"],
            "analytic_deformation": family["metadata"]["deformation"],
            "analytic_conservation_identity": family["metadata"][
                "analytic_conservation_identity"
            ],
            "exact_normalization": family["metadata"]["exact_normalization"],
            "leading_power_metadata": family["metadata"]["leading_power_metadata"],
        }
        for family in families
    ]
    return {
        "scalar_coordinate_convention": {
            "momentum": "k_{alpha dotalpha}=lambda_alpha*tilde_lambda_dotalpha",
            "mass_shell_check": "det(k_i)=0",
            "momentum_conservation_check": "componentwise sum of five bispinors",
            "rational_encoding": "canonical numerator/denominator string; denominator omitted when one",
            "finite_field_encoding": "canonical integer residue in [0,p)",
        },
        "profile_count": len(profiles),
        "family_count": len(families),
        "parameter_count": len(tau_values),
        "sample_count": len(samples),
        "profiles": profile_records,
        "families": family_records,
        "samples": samples,
        "all_samples_passed": True,
    }


def _implementation_boundary_audit() -> dict[str, Any]:
    source_path = Path(__file__)
    source = source_path.read_bytes()
    tree = ast.parse(source.decode("utf-8"), filename=str(source_path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.add(node.module or "")
    local_imports = sorted(name for name in imports if name.startswith("autobcj_minireplay"))
    # Relative imports have module names without the package prefix in the AST.
    relative_imports = sorted(
        name
        for name in imports
        if name in {"artifact_dag", "conventions", "helicity_kinematics", "spec"}
    )
    forbidden_fragments = (
        "current_formula",
        "bdk_target",
        "numerator_solver",
        "gate1",
        "mhv_pole",
        "all_plus",
        "integral_basis",
    )
    forbidden_imports = sorted(
        name for name in imports if any(fragment in name for fragment in forbidden_fragments)
    )
    passed = not local_imports and not forbidden_imports and relative_imports == [
        "artifact_dag",
        "conventions",
        "helicity_kinematics",
        "spec",
    ]
    return {
        "module_sha256": hashlib.sha256(source).hexdigest(),
        "relative_scientific_imports": relative_imports,
        "package_absolute_imports": local_imports,
        "forbidden_import_fragments": list(forbidden_fragments),
        "forbidden_imports_found": forbidden_imports,
        "known_one_loop_answer_imported": False,
        "benchmark_target_imported": False,
        "passed": passed,
    }


def _validate_stage_spec(
    stage: Mapping[str, Any], convention: ConventionAndSourceSpec
) -> None:
    _exact_keys(
        stage,
        {
            "schema_version",
            "stage_id",
            "theory",
            "convention_binding",
            "answer_blind_boundary",
            "arithmetic_profiles",
            "parameter_sampling",
            "families",
            "future_factorization_contract",
            "acceptance",
        },
        "StageSpec",
    )
    if stage["schema_version"] != 1 or stage["stage_id"] != "5pt-factorization-kinematics-family-v1":
        raise FactorizationKinematicsError("unexpected factorization-kinematics StageSpec")
    if dict(stage["theory"]) != {
        "name": "pure_yang_mills",
        "loops": 1,
        "points": 5,
        "color_order": [1, 2, 3, 4, 5],
    }:
        raise FactorizationKinematicsError("theory/color-order scope changed")
    selected = convention.to_dict()
    expected_binding = {
        "path": "specs/conventions_5pt.yaml",
        "required_metric_signature": selected["metric"]["signature"],
        "required_momentum_bispinor": selected["spinors"]["momentum_bispinor"],
        "required_invariant_relation": selected["spinors"]["invariant_relation"],
        "required_global_i_policy": selected["stripping"]["global_i"],
    }
    if dict(stage["convention_binding"]) != expected_binding:
        raise FactorizationKinematicsError("live convention binding changed")

    blind = dict(_require_mapping(stage["answer_blind_boundary"], "answer_blind_boundary"))
    if blind != {
        "known_one_loop_answer_access": "forbidden",
        "benchmark_target_access": "forbidden",
        "graph_summed_numerator_access": "forbidden",
        "canonical_MI_vector_access": "forbidden",
        "permitted_upstream_code": [
            "exact_generic_spinor_point_generator",
            "convention_loader",
            "content_addressed_artifact_primitives",
        ],
    }:
        raise FactorizationKinematicsError("answer-blind boundary changed")

    profiles = _require_mapping(stage["arithmetic_profiles"], "arithmetic_profiles")
    _exact_keys(profiles, {"rational", "finite_fields"}, "arithmetic_profiles")
    rational = _require_mapping(profiles["rational"], "rational profile")
    _exact_keys(
        rational,
        {"profile_id", "scalar_encoding", "lambdas", "tilde_lambdas"},
        "rational profile",
    )
    if rational["profile_id"] != "Q_exact_base_r1" or rational["scalar_encoding"] != "canonical_fraction_numerator_slash_denominator":
        raise FactorizationKinematicsError("rational profile identity/encoding changed")
    _parse_spinor_table(rational["lambdas"], "rational.lambdas")
    _parse_spinor_table(rational["tilde_lambdas"], "rational.tilde_lambdas")
    finite = _require_list(profiles["finite_fields"], "finite_fields")
    if len(finite) != 2:
        raise FactorizationKinematicsError("exactly two frozen finite fields are required")
    expected_finite = [
        ("GF1000033_seed8123", 1_000_033, 350_504, 95_913, 8_123),
        ("GF1000081_seed9341", 1_000_081, 111_009, 346_769, 9_341),
    ]
    observed = []
    for value in finite:
        row = _require_mapping(value, "finite-field profile")
        _exact_keys(
            row,
            {
                "profile_id",
                "prime",
                "prime_requirement",
                "imaginary_unit",
                "square_root_two",
                "seed",
                "max_attempts",
            },
            "finite-field profile",
        )
        prime = _require_int(row["prime"], "prime")
        if not _is_prime(prime) or prime % 8 != 1:
            raise FactorizationKinematicsError("finite-field prime is not prime/1 mod 8")
        if row["prime_requirement"] != "prime_is_prime_and_congruent_to_1_mod_8":
            raise FactorizationKinematicsError("prime requirement changed")
        if row["imaginary_unit"] != canonical_modular_square_root(-1, prime):
            raise FactorizationKinematicsError("finite-field canonical i changed")
        if row["square_root_two"] != canonical_modular_square_root(2, prime):
            raise FactorizationKinematicsError("finite-field canonical sqrt(2) changed")
        if row["max_attempts"] != 512:
            raise FactorizationKinematicsError("finite-field max_attempts changed")
        observed.append(
            (
                row["profile_id"],
                prime,
                row["imaginary_unit"],
                row["square_root_two"],
                row["seed"],
            )
        )
    if observed != expected_finite:
        raise FactorizationKinematicsError("frozen finite-field profiles changed")

    sampling = dict(_require_mapping(stage["parameter_sampling"], "parameter_sampling"))
    if sampling != {
        "parameter": "tau",
        "approach": "tau_to_zero",
        "exact_rational_values": ["1", "1/2", "1/3", "1/5", "0"],
        "finite_field_lift": "numerator_times_inverse_denominator_mod_prime",
        "base_parameter": "1",
        "endpoint_parameter": "0",
        "silent_sample_rejection": "forbidden",
    }:
        raise FactorizationKinematicsError("parameter sampling contract changed")
    _tau_values(stage)

    families = _require_mapping(stage["families"], "families")
    _exact_keys(
        families,
        {
            "soft_holomorphic",
            "adjacent_collinear_holomorphic",
            "nonadjacent_collinear_negative_control",
        },
        "families",
    )
    soft = families["soft_holomorphic"]
    adjacent = families["adjacent_collinear_holomorphic"]
    control = families["nonadjacent_collinear_negative_control"]
    if soft["cyclic_soft_legs"] != [1, 2, 3, 4, 5]:
        raise FactorizationKinematicsError("cyclic soft-leg coverage changed")
    if adjacent["cyclic_ordered_pairs"] != [[1, 2], [2, 3], [3, 4], [4, 5], [5, 1]]:
        raise FactorizationKinematicsError("adjacent-pair coverage changed")
    if control["cyclic_ordered_pairs"] != [[1, 3], [2, 4], [3, 5], [4, 1], [5, 2]]:
        raise FactorizationKinematicsError("nonadjacent-control coverage changed")
    if soft["leading_power_metadata"] != {
        "series_coordinate": "tau",
        "first_candidate_amplitude_power": -2,
        "applies_when_soft_helicity": 1,
        "coefficient_may_vanish": False,
        "logarithm_coordinate": "log_tau",
        "verified_by_this_stage": False,
    }:
        raise FactorizationKinematicsError("soft leading-power metadata changed")
    if adjacent["leading_power_metadata"] != {
        "series_coordinate": "tau",
        "first_candidate_amplitude_power": -1,
        "coefficient_may_vanish_by_helicity": True,
        "logarithm_coordinate": "log_tau",
        "verified_by_this_stage": False,
    }:
        raise FactorizationKinematicsError("adjacent leading-power metadata changed")
    if control["leading_power_metadata"] != {
        "series_coordinate": "tau",
        "first_allowed_color_ordered_amplitude_power": 0,
        "forbidden_negative_powers": True,
        "logarithm_coordinate": "log_tau",
        "absence_of_pole_verified_by_this_stage": False,
    }:
        raise FactorizationKinematicsError("negative-control leading-power metadata changed")
    if soft["branch"] != "holomorphic_soft_positive_helicity" or adjacent["branch"] != "angle_bracket_zero" or control["branch"] != "angle_bracket_zero_nonadjacent_control":
        raise FactorizationKinematicsError("limit branch metadata changed")
    expected_soft_deformation = "lambda_s(tau)=tau*lambda_s; tilde_a(tau)=tilde_a+(1-tau)*<s b>/<a b>*tilde_s; tilde_b(tau)=tilde_b+(1-tau)*<a s>/<a b>*tilde_s"
    expected_soft_identity = "lambda_s=(<s b>/<a b>)*lambda_a+(<a s>/<a b>)*lambda_b, so delta k_s+delta k_a+delta k_b=0 identically in tau"
    expected_collinear_deformation = "v=rho*lambda_i-lambda_j=c_a*lambda_a+c_b*lambda_b with c_a=<v b>/<a b>, c_b=<a v>/<a b>; lambda_j(tau)=lambda_j+(1-tau)*v; tilde_a(tau)=tilde_a-(1-tau)*c_a*tilde_j; tilde_b(tau)=tilde_b-(1-tau)*c_b*tilde_j"
    expected_collinear_identity = "delta k_j=(1-tau)*v*tilde_j and delta k_a+delta k_b=-(1-tau)*(c_a*lambda_a+c_b*lambda_b)*tilde_j=-delta k_j"
    if (
        soft["deformation"] != expected_soft_deformation
        or soft["analytic_conservation_identity"] != expected_soft_identity
    ):
        raise FactorizationKinematicsError("soft analytic deformation identity changed")
    for family in (adjacent, control):
        if (
            family["deformation"] != expected_collinear_deformation
            or family["analytic_conservation_identity"]
            != expected_collinear_identity
        ):
            raise FactorizationKinematicsError(
                "collinear analytic deformation identity changed"
            )
    if adjacent["lambda_embedding_ratio_rho"] != "2" or control["lambda_embedding_ratio_rho"] != "2":
        raise FactorizationKinematicsError("collinear embedding ratio changed")
    if len(_family_definitions(stage)) != 15:
        raise FactorizationKinematicsError("exactly fifteen cyclic families are required")

    future = dict(
        _require_mapping(stage["future_factorization_contract"], "future contract")
    )
    expected_future = {
        "amplitude_normalization": "convention_global_i_stripped_color_ordered_partial_amplitude",
        "soft_target": "A5^(1) -> S^(0) A4^(1) + S^(1) A4^(0)",
        "collinear_target": "A5^(1) -> sum_h[Split^(0)_(-h) A4^(1) + Split^(1)_(-h) A4^(0)]",
        "epsilon_coefficients": ["epsilon^-2", "epsilon^-1", "epsilon^0"],
        "limit_coefficients": ["leading_power", "leading_log"],
        "scheme_profiles_to_bind_later": ["FDH", "HV"],
        "analytic_branch_to_bind_later": "required_before_amplitude_comparison",
        "target_status": "NOT_BOUND_NOT_EVALUATED",
    }
    if future != expected_future:
        raise FactorizationKinematicsError("future factorization contract changed")

    acceptance = dict(_require_mapping(stage["acceptance"], "acceptance"))
    expected_acceptance = {
        "status_on_success": CERTIFICATE_STATUS,
        "require_arithmetic_profile_count": 3,
        "require_family_count": 15,
        "require_samples_per_family_and_profile": 5,
        "require_exact_mass_shell_for_every_leg_and_sample": True,
        "require_exact_momentum_conservation_for_every_sample": True,
        "require_soft_normalization_for_every_soft_sample": True,
        "require_collinear_normalization_for_every_collinear_sample": True,
        "require_isolated_adjacent_endpoint": True,
        "require_all_adjacent_channels_nonzero_at_negative_control_endpoint": True,
        "one_loop_factorization_verified_on_success": False,
        "one_loop_target_consumed_on_success": False,
        "benchmark_target_consumed_on_success": False,
        "negative_control_pole_absence_verified_on_success": False,
    }
    if acceptance != expected_acceptance:
        raise FactorizationKinematicsError("acceptance boundary changed")


def _load_specs(
    stage_spec_path: str | Path = DEFAULT_STAGE_SPEC,
    convention_spec_path: str | Path = DEFAULT_CONVENTION_SPEC,
) -> tuple[dict[str, Any], ConventionAndSourceSpec]:
    stage = _json_clone(load_spec(Path(stage_spec_path)))
    convention = load_convention_spec(convention_spec_path)
    _validate_stage_spec(stage, convention)
    return stage, convention


def _stage_payload(
    stage: Mapping[str, Any], convention: ConventionAndSourceSpec
) -> dict[str, Any]:
    return {
        "stage_spec_path": "specs/factorization_kinematics_family_5pt.yaml",
        "stage_spec": _json_clone(stage),
        "convention_spec_path": "specs/conventions_5pt.yaml",
        "convention_spec_sha256": convention.content_sha256,
        "convention_spec": convention.to_dict(),
    }


def build_artifacts(
    stage_spec_path: str | Path = DEFAULT_STAGE_SPEC,
    convention_spec_path: str | Path = DEFAULT_CONVENTION_SPEC,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Build the exact three-artifact DAG in memory."""

    stage, convention = _load_specs(stage_spec_path, convention_spec_path)
    stage_payload = _stage_payload(stage, convention)
    spec_hash = canonical_json_hash(stage_payload)
    stage_artifact = make_artifact(
        artifact_type="FactorizationKinematicsStageSpec",
        spec_hash=spec_hash,
        payload=stage_payload,
    )
    sample_payload = _build_sample_payload(stage)
    samples_artifact = make_artifact(
        artifact_type="ExactLimitKinematicsSampleManifest",
        spec_hash=spec_hash,
        payload=sample_payload,
        upstream_hashes=[stage_artifact["content_hash"]],
    )
    implementation_audit = _implementation_boundary_audit()
    if not implementation_audit["passed"]:
        raise FactorizationKinematicsError("answer-blind implementation import audit failed")
    sample_count = int(sample_payload["sample_count"])
    soft_sample_count = sum(
        sample["family_kind"] == "soft_holomorphic"
        for sample in sample_payload["samples"]
    )
    adjacent_sample_count = sum(
        sample["family_kind"] == "adjacent_collinear_holomorphic"
        for sample in sample_payload["samples"]
    )
    control_sample_count = sum(
        sample["family_kind"] == "nonadjacent_collinear_negative_control"
        for sample in sample_payload["samples"]
    )
    endpoint_count = sum(
        sample["audit"]["endpoint"]["is_endpoint"]
        for sample in sample_payload["samples"]
    )
    certificate_payload = {
        "status": CERTIFICATE_STATUS,
        "answer_blind_implementation_audit": implementation_audit,
        "sample_manifest_content_hash": samples_artifact["content_hash"],
        "arithmetic_profile_count": sample_payload["profile_count"],
        "rational_profile_count": 1,
        "finite_field_profile_count": 2,
        "family_count": sample_payload["family_count"],
        "soft_family_count": 5,
        "adjacent_collinear_family_count": 5,
        "nonadjacent_negative_control_family_count": 5,
        "parameter_count_per_family_and_profile": sample_payload["parameter_count"],
        "sample_count": sample_count,
        "soft_sample_count": soft_sample_count,
        "adjacent_collinear_sample_count": adjacent_sample_count,
        "nonadjacent_negative_control_sample_count": control_sample_count,
        "endpoint_sample_count": endpoint_count,
        "exact_check_counts": {
            "mass_shell": 5 * sample_count,
            "momentum_conservation": sample_count,
            "soft_momentum_scaling": soft_sample_count,
            "soft_all_hard_invariant_scaling": soft_sample_count,
            "collinear_angle_scaling": adjacent_sample_count + control_sample_count,
            "collinear_invariant_scaling": adjacent_sample_count + control_sample_count,
            "soft_endpoints": 15,
            "isolated_adjacent_collinear_endpoints": 15,
            "nonadjacent_negative_control_endpoints": 15,
        },
        "normalization_and_leading_power_contract": _json_clone(
            stage["future_factorization_contract"]
        ),
        "analytic_deformation_proof_contract": {
            "masslessness_identity": "every deformed k_i is stored as one outer product lambda_i(tau)*tilde_lambda_i(tau), hence det(k_i)=0 identically",
            "soft_conservation_identity": stage["families"]["soft_holomorphic"][
                "analytic_conservation_identity"
            ],
            "collinear_conservation_identity": stage["families"][
                "adjacent_collinear_holomorphic"
            ]["analytic_conservation_identity"],
            "analytic_definitions_recorded_in_sample_family_manifest": True,
            "every_frozen_parameter_independently_exact_checked": True,
        },
        "family_leading_power_metadata": {
            key: _json_clone(value["leading_power_metadata"])
            for key, value in stage["families"].items()
        },
        "claim_boundary": {
            "exact_on_shell_momentum_conserving_families_verified": True,
            "soft_kinematic_normalization_verified": True,
            "adjacent_collinear_kinematic_normalization_verified": True,
            "nonadjacent_negative_control_kinematics_verified": True,
            "normalization_metadata_frozen": True,
            "leading_power_metadata_frozen": True,
            "known_one_loop_answer_consumed": False,
            "benchmark_target_consumed": False,
            "graph_summed_numerator_consumed": False,
            "canonical_MI_coefficients_consumed": False,
            "one_loop_soft_factorization_verified": False,
            "one_loop_collinear_factorization_verified": False,
            "negative_control_absence_of_pole_verified": False,
            "epsilon_poles_or_finite_terms_compared": False,
            "factorization_gate_complete": False,
            "blocker": CLAIM_BLOCKER,
        },
    }
    certificate_artifact = make_artifact(
        artifact_type="KinematicsFamilyCertificate",
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            stage_artifact["content_hash"],
            samples_artifact["content_hash"],
        ],
    )
    artifacts = {
        _ARTIFACT_PATHS["stage"]: stage_artifact,
        _ARTIFACT_PATHS["samples"]: samples_artifact,
        _ARTIFACT_PATHS["certificate"]: certificate_artifact,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec_hash,
        root_hashes=[certificate_artifact["content_hash"]],
    )
    return artifacts, manifest


def build_bundle(
    output_dir: str | Path = DEFAULT_ARTIFACT_ROOT,
    *,
    stage_spec_path: str | Path = DEFAULT_STAGE_SPEC,
    convention_spec_path: str | Path = DEFAULT_CONVENTION_SPEC,
) -> dict[str, Any]:
    """Write and immediately strict-regenerate the certificate bundle."""

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    artifacts, manifest = build_artifacts(stage_spec_path, convention_spec_path)
    for relative_path, artifact in artifacts.items():
        write_artifact(output / relative_path, artifact)
    write_artifact(output / _BUNDLE_NAME, manifest)
    return verify_bundle(
        output,
        stage_spec_path=stage_spec_path,
        convention_spec_path=convention_spec_path,
        expected_manifest_hash=manifest["content_hash"],
    )


def verify_bundle(
    source: str | Path = DEFAULT_ARTIFACT_ROOT,
    *,
    stage_spec_path: str | Path = DEFAULT_STAGE_SPEC,
    convention_spec_path: str | Path = DEFAULT_CONVENTION_SPEC,
    expected_manifest_hash: str | None = None,
) -> dict[str, Any]:
    """Verify the DAG and live-regenerate every exact sample and certificate."""

    source_path = Path(source)
    manifest_path = source_path / _BUNDLE_NAME if source_path.is_dir() else source_path
    graph = verify_bundle_manifest(
        manifest_path, expected_manifest_hash=expected_manifest_hash
    )
    if graph.artifact_count != 3:
        raise FactorizationKinematicsError(
            f"factorization kinematics bundle must contain 3 artifacts, found {graph.artifact_count}"
        )
    actual = {
        relative_path: read_artifact(manifest_path.parent / relative_path)
        for relative_path in _ARTIFACT_PATHS.values()
    }
    expected_artifacts, expected_manifest = build_artifacts(
        stage_spec_path, convention_spec_path
    )
    for relative_path, expected in expected_artifacts.items():
        if actual[relative_path] != expected:
            raise FactorizationKinematicsError(
                f"live regeneration mismatch for {relative_path}"
            )
    if read_artifact(manifest_path) != expected_manifest:
        raise FactorizationKinematicsError(
            "live regeneration mismatch for factorization kinematics bundle manifest"
        )
    certificate = actual[_ARTIFACT_PATHS["certificate"]]
    samples = actual[_ARTIFACT_PATHS["samples"]]
    stage = actual[_ARTIFACT_PATHS["stage"]]
    if graph.root_hashes != (certificate["content_hash"],):
        raise FactorizationKinematicsError(
            "KinematicsFamilyCertificate must be the sole bundle root"
        )
    payload = certificate["payload"]
    if payload["status"] != CERTIFICATE_STATUS:
        raise FactorizationKinematicsError("certificate emitted an unauthorized status")
    boundary = payload["claim_boundary"]
    forbidden_claims = (
        "known_one_loop_answer_consumed",
        "benchmark_target_consumed",
        "graph_summed_numerator_consumed",
        "canonical_MI_coefficients_consumed",
        "one_loop_soft_factorization_verified",
        "one_loop_collinear_factorization_verified",
        "negative_control_absence_of_pole_verified",
        "epsilon_poles_or_finite_terms_compared",
        "factorization_gate_complete",
    )
    if any(boundary[key] for key in forbidden_claims):
        raise FactorizationKinematicsError("answer-blind certificate crossed its claim boundary")
    if not samples["payload"]["all_samples_passed"]:
        raise FactorizationKinematicsError("stored sample manifest did not pass")
    return {
        "status": CERTIFICATE_STATUS,
        "manifest_path": str(manifest_path),
        "manifest_hash": graph.manifest_hash,
        "artifact_count": graph.artifact_count,
        "stage_spec_content_hash": stage["content_hash"],
        "sample_manifest_content_hash": samples["content_hash"],
        "certificate_content_hash": certificate["content_hash"],
        "arithmetic_profile_count": payload["arithmetic_profile_count"],
        "family_count": payload["family_count"],
        "sample_count": payload["sample_count"],
        "endpoint_sample_count": payload["endpoint_sample_count"],
        "one_loop_factorization_verified": False,
        "benchmark_target_consumed": False,
    }


__all__ = [
    "CERTIFICATE_STATUS",
    "CLAIM_BLOCKER",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_CONVENTION_SPEC",
    "DEFAULT_STAGE_SPEC",
    "ExactArithmetic",
    "FactorizationKinematicsError",
    "build_artifacts",
    "build_bundle",
    "collinear_holomorphic_deformation",
    "soft_holomorphic_deformation",
    "verify_bundle",
]
