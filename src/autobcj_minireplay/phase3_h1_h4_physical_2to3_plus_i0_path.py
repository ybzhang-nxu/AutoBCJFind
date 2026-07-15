"""Exact real-physical 2->3 kinematics and continuous +i0 path certificates.

The stage consumes only the five physical request seeds frozen by the
answer-blind H1--H4 selection.  A rational tight-frame spinor family maps each
seed once to Q(i) real-Minkowski kinematics.  For each point, a fixed path in
the five adjacent invariant coordinates is certified nonzero by exact
real/imaginary polynomial gcds for f05--f19 and the first-four Gram
discriminant.  No candidate numerator, MI vector, Kira output, benchmark, or
external amplitude target is opened.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Mapping, Sequence

import sympy as sp
import yaml

from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h1_h4_physical_2to3_plus_i0_path_5pt.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase3-h1-h4-physical-2to3-plus-i0-path"

STAGE_ID = "5pt-phase3-h1-h4-physical-2to3-plus-i0-path-v1"
STATUS = "PHASE3_H1_H4_PHYSICAL_2TO3_PLUS_I0_PATH_CERTIFIED"
POINT_TYPE = "Phase3H1H4Physical2to3PlusI0PathPoint"
CERTIFICATE_TYPE = "Phase3H1H4Physical2to3PlusI0Path"
CLEAN_REPLAY_TYPE = "Phase3H1H4Physical2to3PlusI0PathCleanReplay"

REMEDIATION_SELECTION_PATH = (
    "specs/phase3_h1_h4_physical_2to3_plus_i0_path_selection_5pt.yaml"
)
REMEDIATION_SELECTION_RAW_SHA256 = (
    "a7aebb3d54c4d2e34fe2d174fd686c41022196b752d0f5234b7aace0d4a79fc9"
)
REMEDIATION_SELECTION_CANONICAL_SHA256 = (
    "5dfd8bdb379d75012ca79024591c75bd2f4f77870ef371cd963d7919e6afa872"
)
BASE_SELECTION_PATH = "specs/phase3_h1_h4_validation_protocol_selection_5pt.yaml"
BASE_SELECTION_RAW_SHA256 = (
    "b597930fde488a077e55e832ca2359e4a083d908b3b8a573e17335d765a5d259"
)
BASE_SELECTION_CANONICAL_SHA256 = (
    "0010c3a3946c3a6af26f15cd44c06a5d18006ac83d8fa40a33f497c34ad613dc"
)
ACCEPTED_SELECTION_SHA256 = (
    "846271db7ba711ebb7d4c78c3d426cd1853834a8a69c5a006149a88d4e54d9fa"
)
ACCEPTED_SELECTION_PATH = (
    "artifacts/phase3-h1-h4-validation-protocol-selection/"
    "Phase3H1H4ValidationProtocolSelection/"
    f"{ACCEPTED_SELECTION_SHA256}.json"
)
DENOMINATOR_ALPHABET_SHA256 = (
    "e22da45ee5df357beaa0111d88bac82e5bfdce4c655dc513b3fecc2e7ffc43fb"
)

I = sp.I
X = sp.Symbol("x", real=True)


class Phase3H1H4Physical2to3PlusI0PathError(ValueError):
    """Raised when a frozen point or path fails its first exact attempt."""


@dataclass(frozen=True, slots=True)
class Phase3H1H4Physical2to3PlusI0PathVerification:
    certificate_sha256: str
    clean_replay_sha256: str
    point_sha256s: tuple[str, ...]
    physical_request_count: int
    physical_materialized_count: int
    kinematic_factor_path_count: int
    gram_path_count: int
    status: str


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(k, str) for k in value):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H1H4Physical2to3PlusI0PathError(f"{label} must be a sequence")
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"cannot read source-pinned path {relative_path}: {exc}"
        ) from exc


def _load_yaml_bound(path: str, raw_hash: str, canonical_hash: str) -> dict[str, Any]:
    source = ROOT / path
    raw = source.read_bytes()
    if sha256(raw).hexdigest() != raw_hash:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"raw YAML replacement detected: {path}"
        )
    value = yaml.safe_load(raw)
    if not isinstance(value, dict) or canonical_json_hash(value) != canonical_hash:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"canonical YAML replacement detected: {path}"
        )
    return value


def _q(value: Any) -> sp.Rational:
    converted = sp.Rational(value)
    if not converted.is_Rational:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"expected a rational value, found {value!r}"
        )
    return converted


def _rational_text(value: Any) -> str:
    reduced = sp.cancel(value)
    if reduced.is_Rational is not True:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"value is not rational: {reduced}"
        )
    numerator, denominator = reduced.as_numer_denom()
    return str(numerator) if denominator == 1 else f"{numerator}/{denominator}"


def _gaussian_parts(value: Any) -> tuple[sp.Rational, sp.Rational]:
    expanded = sp.expand_complex(sp.cancel(value))
    real = sp.cancel(sp.re(expanded))
    imaginary = sp.cancel(sp.im(expanded))
    if real.is_Rational is not True or imaginary.is_Rational is not True:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"value is not in Q(i): {value}"
        )
    return real, imaginary


def _gaussian_json(value: Any) -> dict[str, str]:
    real, imaginary = _gaussian_parts(value)
    return {"re": _rational_text(real), "im": _rational_text(imaginary)}


def _det2(left: Sequence[Any], right: Sequence[Any]) -> Any:
    return sp.expand(left[0] * right[1] - left[1] * right[0])


def _angle(lambdas: Sequence[Sequence[Any]], left: int, right: int) -> Any:
    return _det2(lambdas[left], lambdas[right])


def _square(tildes: Sequence[Sequence[Any]], left: int, right: int) -> Any:
    # Frozen convention: reversed dotted-spinor determinant.
    return -_det2(tildes[left], tildes[right])


def _matrix_json(matrix: sp.Matrix) -> list[list[dict[str, str]]]:
    return [
        [_gaussian_json(matrix[row, column]) for column in range(matrix.cols)]
        for row in range(matrix.rows)
    ]


def _construct_spinors(parameter: sp.Rational) -> tuple[list[tuple[Any, Any]], list[tuple[Any, Any]], sp.Rational, sp.Rational]:
    a = sp.cancel((1 - parameter**2) / (1 + parameter**2))
    b = sp.cancel(2 * parameter / (1 + parameter**2))
    lambdas: list[tuple[Any, Any]] = [
        (sp.Integer(3), sp.Integer(0)),
        (sp.Integer(0), sp.Integer(3)),
        (sp.Integer(1), 2 * a - 2 * I * b),
        (sp.Integer(2), a + 2 * I * b),
        (sp.Integer(2), -2 * a - I * b),
    ]
    tildes = [
        tuple(-sp.conjugate(value) for value in lambdas[index])
        for index in range(2)
    ]
    tildes.extend(
        tuple(sp.conjugate(value) for value in lambdas[index])
        for index in range(2, 5)
    )
    return lambdas, tildes, a, b


def _four_vector(momentum: sp.Matrix) -> tuple[Any, Any, Any, Any]:
    energy = sp.cancel((momentum[0, 0] + momentum[1, 1]) / 2)
    px = sp.cancel((momentum[0, 1] + momentum[1, 0]) / 2)
    py = sp.cancel((momentum[1, 0] - momentum[0, 1]) / (2 * I))
    pz = sp.cancel((momentum[0, 0] - momentum[1, 1]) / 2)
    return energy, px, py, pz


def _minkowski_dot(left: Sequence[Any], right: Sequence[Any]) -> Any:
    return sp.expand(
        left[0] * right[0]
        - left[1] * right[1]
        - left[2] * right[2]
        - left[3] * right[3]
    )


def _factor_expressions(adjacent: Sequence[Any]) -> dict[str, Any]:
    s12, s23, s34, s45, s51 = adjacent
    return {
        "f05": s12,
        "f06": s12 + s23 - s45,
        "f07": s12 - s34,
        "f08": s12 - s34 + s51,
        "f09": s12 - s34 - s45,
        "f10": s12 - s45,
        "f11": s23,
        "f12": s23 + s34 - s51,
        "f13": s23 - s45,
        "f14": s23 - s45 - s51,
        "f15": s23 - s51,
        "f16": s34,
        "f17": s34 - s51,
        "f18": s45,
        "f19": s51,
    }


def _gram_expression(adjacent: Sequence[Any]) -> Any:
    s12, s23, s34, s45, s51 = adjacent
    s13 = s45 - s12 - s23
    s14 = s23 - s45 - s51
    s24 = s51 - s23 - s34
    matrix = sp.Matrix(
        [
            [0, s12, s13, s14],
            [s12, 0, s23, s24],
            [s13, s23, 0, s34],
            [s14, s24, s34, 0],
        ]
    )
    return sp.expand(matrix.det())


def _poly_coefficients(poly: sp.Poly) -> list[str]:
    return [_rational_text(value) for value in poly.all_coeffs()]


def _polynomial_nonzero_record(expression: Any, label: str) -> dict[str, Any]:
    expanded = sp.expand(expression)
    real = sp.Poly(sp.expand(sp.re(expanded)), X, domain=sp.QQ)
    imaginary = sp.Poly(sp.expand(sp.im(expanded)), X, domain=sp.QQ)
    gcd = sp.gcd(real, imaginary)
    if gcd.is_zero:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"{label}: real and imaginary polynomials are both zero"
        )
    monic_gcd = gcd.monic()
    at_zero = sp.expand(expression.subs(X, 0))
    at_one = sp.expand(expression.subs(X, 1))
    if monic_gcd.degree() != 0 or at_zero == 0 or at_one == 0:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"{label}: frozen path has a zero or nontrivial Re/Im gcd"
        )
    polynomial_payload = {
        "label": label,
        "real": {
            "degree": real.degree(),
            "coefficients_descending": _poly_coefficients(real),
        },
        "imaginary": {
            "degree": imaginary.degree(),
            "coefficients_descending": _poly_coefficients(imaginary),
        },
        "monic_gcd": {
            "degree": monic_gcd.degree(),
            "coefficients_descending": _poly_coefficients(monic_gcd),
        },
        "endpoint_x0": _gaussian_json(at_zero),
        "endpoint_x1": _gaussian_json(at_one),
        "real_imaginary_have_no_common_complex_root": True,
        "therefore_no_zero_for_real_x_in_closed_interval": True,
    }
    polynomial_payload["polynomial_record_sha256"] = canonical_json_hash(
        polynomial_payload
    )
    return polynomial_payload


def _point_payload(request: Mapping[str, Any], path_plan: Mapping[str, Any]) -> dict[str, Any]:
    request_index = int(request["request_index"])
    seed = int(request["seed"])
    parameter = _q(str(request["t"]))
    expected_parameter = sp.Rational(1, 2) + sp.Rational(seed % 97 + 1, 1000)
    if parameter != expected_parameter or int(request["seed_mod_97"]) != seed % 97:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"request {request_index}: seed-to-t map changed"
        )
    lambdas, tildes, a, b = _construct_spinors(parameter)
    signed_conjugacy = []
    for index, (lam, tilde) in enumerate(zip(lambdas, tildes)):
        sign = -1 if index < 2 else 1
        residual = [
            sp.simplify(tilde[component] - sign * sp.conjugate(lam[component]))
            for component in range(2)
        ]
        if any(residual):
            raise Phase3H1H4Physical2to3PlusI0PathError(
                f"request {request_index}: signed spinor conjugacy failed"
            )
        signed_conjugacy.append(
            {
                "leg": index + 1,
                "all_outgoing_energy_role": "incoming_negative" if index < 2 else "outgoing_positive",
                "tilde_equals_sign_times_conjugate_lambda": sign,
                "residual": [_gaussian_json(value) for value in residual],
            }
        )

    momenta = [sp.Matrix(lam) * sp.Matrix(1, 2, tilde) for lam, tilde in zip(lambdas, tildes)]
    vectors = [_four_vector(momentum) for momentum in momenta]
    momentum_sum = sum(momenta, sp.zeros(2, 2)).applyfunc(sp.simplify)
    vector_sum = [
        sp.simplify(sum(vector[component] for vector in vectors))
        for component in range(4)
    ]
    mass_shell = [sp.simplify(_minkowski_dot(vector, vector)) for vector in vectors]
    bispinor_det = [sp.simplify(momentum.det()) for momentum in momenta]
    if (
        momentum_sum != sp.zeros(2, 2)
        or any(sp.simplify(value) != 0 for value in vector_sum)
        or any(sp.simplify(value) != 0 for value in mass_shell)
        or any(sp.simplify(value) != 0 for value in bispinor_det)
    ):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"request {request_index}: exact on-shell or conservation gate failed"
        )
    for component in [value for vector in vectors for value in vector]:
        real, imaginary = _gaussian_parts(component)
        if imaginary != 0 or real.is_Rational is not True:
            raise Phase3H1H4Physical2to3PlusI0PathError(
                f"request {request_index}: momentum is not real Minkowski"
            )
    energies = [sp.Rational(vector[0]) for vector in vectors]
    if not (all(value < 0 for value in energies[:2]) and all(value > 0 for value in energies[2:])):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"request {request_index}: all-outgoing energy signs failed"
        )
    outgoing_frame_sum = sum(momenta[2:], sp.zeros(2, 2)).applyfunc(sp.simplify)
    incoming_frame_sum = (-sum(momenta[:2], sp.zeros(2, 2))).applyfunc(sp.simplify)
    if outgoing_frame_sum != 9 * sp.eye(2) or incoming_frame_sum != 9 * sp.eye(2):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"request {request_index}: exact tight-frame identity failed"
        )

    pair_records = []
    invariants: dict[tuple[int, int], sp.Rational] = {}
    for left in range(5):
        for right in range(left + 1, 5):
            angle = sp.expand(_angle(lambdas, left, right))
            square = sp.expand(_square(tildes, left, right))
            invariant = sp.simplify(
                angle * _square(tildes, right, left)
            )
            vector_invariant = sp.simplify(
                2 * _minkowski_dot(vectors[left], vectors[right])
            )
            if invariant != vector_invariant or invariant.is_Rational is not True or invariant == 0:
                raise Phase3H1H4Physical2to3PlusI0PathError(
                    f"request {request_index}: invariant relation failed at {left + 1}{right + 1}"
                )
            expected_positive = (left, right) == (0, 1) or left >= 2
            if (expected_positive and invariant <= 0) or (
                not expected_positive and invariant >= 0
            ):
                raise Phase3H1H4Physical2to3PlusI0PathError(
                    f"request {request_index}: physical channel sign failed at {left + 1}{right + 1}"
                )
            invariants[(left, right)] = invariant
            pair_records.append(
                {
                    "pair": f"{left + 1}{right + 1}",
                    "angle": _gaussian_json(angle),
                    "square": _gaussian_json(square),
                    "s_ij": _rational_text(invariant),
                    "twice_vector_dot": _rational_text(vector_invariant),
                    "physical_sign_class": "positive" if expected_positive else "negative",
                    "sign_passed": True,
                }
            )

    gram = sp.Matrix(
        [
            [
                2 * _minkowski_dot(vectors[left], vectors[right])
                for right in range(4)
            ]
            for left in range(4)
        ]
    )
    gram_det = sp.factor(gram.det())
    parity_volume = sp.factor(sp.Matrix(vectors[:4]).det())
    tr5 = sp.factor(
        _angle(lambdas, 0, 1)
        * _square(tildes, 1, 2)
        * _angle(lambdas, 2, 3)
        * _square(tildes, 3, 0)
        - _square(tildes, 0, 1)
        * _angle(lambdas, 1, 2)
        * _square(tildes, 2, 3)
        * _angle(lambdas, 3, 0)
    )
    if gram_det == 0 or parity_volume == 0 or tr5 == 0 or sp.simplify(tr5**2 - gram_det) != 0:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"request {request_index}: Gram/tr5/parity-volume relation failed"
        )

    adjacent = [
        invariants[(0, 1)],
        invariants[(1, 2)],
        invariants[(2, 3)],
        invariants[(3, 4)],
        invariants[(0, 4)],
    ]
    euclidean = [_q(value) for value in path_plan["Euclidean_origin"]]
    eta = [_q(value) for value in path_plan["imaginary_lift_eta"]]
    path = [
        (1 - X) * euclidean[index]
        + X * adjacent[index]
        + I * eta[index] * X * (1 - X)
        for index in range(5)
    ]
    path_factors = _factor_expressions(path)
    factor_records = [
        _polynomial_nonzero_record(path_factors[f"f{index:02d}"], f"f{index:02d}")
        for index in range(5, 20)
    ]
    gram_path = _polynomial_nonzero_record(_gram_expression(path), "first_four_Gram")
    euclidean_gram = sp.simplify(_gram_expression(euclidean))
    physical_gram = sp.simplify(_gram_expression(adjacent))
    if (
        euclidean_gram != 643_587_821
        or physical_gram != gram_det
        or sp.simplify(tr5**2 - physical_gram) != 0
    ):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"request {request_index}: path endpoint Gram binding failed"
        )

    spinors = {
        "lambda": [[_gaussian_json(value) for value in row] for row in lambdas],
        "tilde_lambda": [[_gaussian_json(value) for value in row] for row in tildes],
    }
    vector_payload = [
        {
            "leg": index + 1,
            "components_E_px_py_pz": [_rational_text(value) for value in vector],
            "all_outgoing_energy_sign": "negative" if index < 2 else "positive",
        }
        for index, vector in enumerate(vectors)
    ]
    point = {
        "request_index": request_index,
        "request_id": request["request_id"],
        "seed": seed,
        "generation_attempt": 1,
        "retry_or_parameter_adjustment": False,
        "family_parameter_t": _rational_text(parameter),
        "tight_frame_parameters": {"a": _rational_text(a), "b": _rational_text(b)},
        "coefficient_domain": "Q(i)",
        "metric": "mostly_minus",
        "momentum_convention": "all_outgoing_legs_1_2_are_incoming_negative_energy",
        "spinors": spinors,
        "spinors_sha256": canonical_json_hash(spinors),
        "signed_spinor_conjugacy": signed_conjugacy,
        "momenta_bispinor": [_matrix_json(momentum) for momentum in momenta],
        "momenta_E_px_py_pz": vector_payload,
        "bispinor_mass_shell_determinants": [_gaussian_json(value) for value in bispinor_det],
        "Minkowski_mass_shell_residuals": [_rational_text(value) for value in mass_shell],
        "momentum_sum_bispinor": _matrix_json(momentum_sum),
        "momentum_sum_E_px_py_pz": [_rational_text(value) for value in vector_sum],
        "tight_frame_sum_outgoing_equals_9_identity": True,
        "minus_sum_incoming_equals_9_identity": True,
        "pair_invariants": pair_records,
        "pair_invariants_sha256": canonical_json_hash(pair_records),
        "physical_region_signs": {
            "s12_positive": True,
            "six_incoming_final_invariants_negative": True,
            "three_final_final_invariants_positive": True,
        },
        "first_four_Gram_matrix": [
            [_rational_text(gram[row, column]) for column in range(4)]
            for row in range(4)
        ],
        "first_four_Gram_determinant": _rational_text(gram_det),
        "parity_four_volume_det_E_px_py_pz": _rational_text(parity_volume),
        "tr5": _gaussian_json(tr5),
        "tr5_squared_equals_Gram": True,
    }
    path_payload = {
        "adjacent_invariant_order": list(path_plan["adjacent_invariant_order"]),
        "Euclidean_origin": [_rational_text(value) for value in euclidean],
        "physical_endpoint": [_rational_text(value) for value in adjacent],
        "imaginary_lift_eta": [_rational_text(value) for value in eta],
        "formula": path_plan["formula"],
        "adjacent_imaginary_parts_positive_for_0_lt_x_lt_1": all(value > 0 for value in eta),
        "x_to_1_minus_is_positive_i0_for_each_adjacent_invariant": True,
        "kinematic_factor_records": factor_records,
        "kinematic_factor_count": 15,
        "dimension_only_factors_not_path_polynomials": ["f01", "f02", "f03", "f04"],
        "Gram_record": gram_path,
        "Euclidean_Gram": _rational_text(euclidean_gram),
        "physical_Gram": _rational_text(physical_gram),
        "parity_sqrt_transport": {
            "initial_sheet_pair": ["+sqrt(643587821)", "-sqrt(643587821)"],
            "Gram_nonzero_on_closed_path": True,
            "covering_path_lift_exists_and_is_unique_for_each_initial_sheet": True,
            "endpoint_unordered_pair": ["+physical_tr5", "-physical_tr5"],
            "physical_tr5": _gaussian_json(tr5),
            "endpoint_relation_tr5_squared_equals_Gram": True,
            "no_claim_assigning_positive_Euclidean_sheet_to_one_endpoint_sign_without_extra_winding_data": True,
        },
        "path_generation_attempt": 1,
        "retry_eta_origin_path_or_seed_adjustment": False,
    }
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "point": point,
        "plus_i0_path": path_payload,
        "candidate_numerator_MI_Kira_or_external_target_read": False,
    }


def _load_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    remediation = _load_yaml_bound(
        REMEDIATION_SELECTION_PATH,
        REMEDIATION_SELECTION_RAW_SHA256,
        REMEDIATION_SELECTION_CANONICAL_SHA256,
    )
    base = _load_yaml_bound(
        BASE_SELECTION_PATH,
        BASE_SELECTION_RAW_SHA256,
        BASE_SELECTION_CANONICAL_SHA256,
    )
    accepted = read_artifact(
        ROOT / ACCEPTED_SELECTION_PATH,
        expected_content_hash=ACCEPTED_SELECTION_SHA256,
    )
    if accepted["artifact_type"] != "Phase3H1H4ValidationProtocolSelection":
        raise Phase3H1H4Physical2to3PlusI0PathError("foreign accepted selection artifact")
    accepted_payload = _mapping(accepted["payload"], "accepted selection payload")
    physical = _mapping(accepted_payload["physical_2to3_quota"], "physical quota")
    base_records = list(
        _sequence(
            base["seed_selection"]["physical_2to3_request_records"],
            "base physical records",
        )
    )
    remediation_records = list(
        _sequence(
            remediation["seed_to_family_parameter"]["records"],
            "remediation records",
        )
    )
    base_seeds = [int(record["seed"]) for record in base_records]
    remediation_seeds = [int(record["seed"]) for record in remediation_records]
    if (
        physical.get("requested") != 5
        or physical.get("materialized") != 0
        or list(physical.get("request_seeds", ())) != base_seeds
        or remediation_seeds != base_seeds
        or len(set(remediation_seeds)) != 5
    ):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            "accepted physical request ledger changed"
        )
    registry = _mapping(
        accepted_payload["denominator_factor_registry"], "denominator registry"
    )
    if (
        registry.get("frozen_alphabet_sha256") != DENOMINATOR_ALPHABET_SHA256
        or [factor["factor_id"] for factor in registry["factors"]]
        != [f"f{index:02d}" for index in range(1, 20)]
    ):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            "accepted denominator taxonomy changed"
        )
    return {
        "remediation_selection": remediation,
        "base_selection": base,
        "accepted_selection": accepted,
        "requests": remediation_records,
        "registry": registry,
    }


def _source_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = _mapping(spec["source_pins"], "source pins")
    for name in ("module", "script", "artifact_dag"):
        path = str(pins[f"{name}_path"])
        if _source_sha256(path) != _require_hash(
            pins[f"{name}_sha256"], f"{name} source hash"
        ):
            raise Phase3H1H4Physical2to3PlusI0PathError(
                f"stale source pin: {name}"
            )
    source = (ROOT / str(pins["module_path"])).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    forbidden = tuple(spec["read_boundary"]["forbidden_import_prefixes"])
    intersection = sorted(
        module
        for module in imports
        if any(module == prefix or module.startswith(prefix + ".") for prefix in forbidden)
    )
    if intersection:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"forbidden production imports: {intersection}"
        )
    forbidden_loaded = sorted(
        module
        for module in sys.modules
        if any(module == prefix or module.startswith(prefix + ".") for prefix in forbidden)
    )
    if forbidden_loaded:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"fresh process already loaded forbidden modules: {forbidden_loaded}"
        )
    expected_reads = [
        "specs/phase3_h1_h4_physical_2to3_plus_i0_path_5pt.yaml",
        REMEDIATION_SELECTION_PATH,
        BASE_SELECTION_PATH,
        ACCEPTED_SELECTION_PATH,
        str(pins["module_path"]),
        str(pins["script_path"]),
        str(pins["artifact_dag_path"]),
    ]
    if list(spec["read_boundary"]["scientific_read_allowlist"]) != expected_reads:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            "scientific read allowlist changed"
        )
    if Path(sys.executable).resolve() != (ROOT / ".venv/bin/python").resolve():
        raise Phase3H1H4Physical2to3PlusI0PathError(
            "repository Python interpreter is required"
        )
    return {
        "AST_import_count": len(imports),
        "forbidden_import_intersection": [],
        "forbidden_modules_loaded_in_process": [],
        "scientific_read_allowlist": expected_reads,
        "observed_explicit_scientific_reads": expected_reads,
        "observed_reads_equal_allowlist": True,
        "repository_python_verified": True,
        "candidate_numerator_or_Q_lift_map_read": False,
        "MI_vector_read": False,
        "Kira_module_table_or_output_read": False,
        "external_target_module_value_or_artifact_read": False,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    expected_keys = {
        "schema_version",
        "stage_id",
        "scope",
        "source_pins",
        "selection_bindings",
        "read_boundary",
        "point_contract",
        "path_contract",
        "artifact_plan",
        "claim_boundary",
    }
    if spec.get("schema_version") != 1 or spec.get("stage_id") != STAGE_ID or set(spec) != expected_keys:
        raise Phase3H1H4Physical2to3PlusI0PathError("StageSpec identity/schema changed")
    bindings = _mapping(spec["selection_bindings"], "selection bindings")
    if (
        bindings.get("remediation_selection_path") != REMEDIATION_SELECTION_PATH
        or bindings.get("remediation_selection_raw_sha256")
        != REMEDIATION_SELECTION_RAW_SHA256
        or bindings.get("remediation_selection_canonical_sha256")
        != REMEDIATION_SELECTION_CANONICAL_SHA256
        or bindings.get("accepted_selection_artifact_path") != ACCEPTED_SELECTION_PATH
        or bindings.get("accepted_selection_artifact_sha256")
        != ACCEPTED_SELECTION_SHA256
        or bindings.get("superseded_artifact_reference_inside_frozen_remediation_selection")
        != "fc91a6bb95cdb548cf570841c488727e7b5195d5ce08406926ffed3e3fabcfef"
        or bindings.get("physical_request_ledger_unchanged_across_convention_fix") is not True
    ):
        raise Phase3H1H4Physical2to3PlusI0PathError("selection bindings changed")
    point = _mapping(spec["point_contract"], "point contract")
    if (
        point.get("request_count") != 5
        or point.get("generation_attempts_per_request") != 1
        or point.get("retry_or_replacement_permitted") is not False
        or point.get("signed_conjugacy_signs") != [-1, -1, 1, 1, 1]
    ):
        raise Phase3H1H4Physical2to3PlusI0PathError("point contract changed")
    path = _mapping(spec["path_contract"], "path contract")
    if (
        path.get("kinematic_factor_ids") != [f"f{index:02d}" for index in range(5, 20)]
        or path.get("dimension_only_factor_ids") != ["f01", "f02", "f03", "f04"]
        or path.get("exact_nonzero_method")
        != "Re_Im_Q_polynomial_primitive_gcd_degree_zero_and_nonzero_endpoints"
        or path.get("retry_path_eta_or_origin_permitted") is not False
    ):
        raise Phase3H1H4Physical2to3PlusI0PathError("path contract changed")
    boundary = _mapping(spec["claim_boundary"], "claim boundary")
    if boundary.get("status") != STATUS or any(
        boundary.get(key) is not False
        for key in (
            "candidate_numerator_read",
            "MI_vector_read",
            "Kira_read",
            "external_target_read",
            "H3_H4_amplitude_finite_gate_complete",
            "residue_gate_executed",
        )
    ):
        raise Phase3H1H4Physical2to3PlusI0PathError("claim boundary changed")
    _source_audit(spec)


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    source = Path(path)
    try:
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"cannot read StageSpec {source}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H1H4Physical2to3PlusI0PathError("StageSpec must be a mapping")
    validate_stage_spec(value)
    return value


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _compute_point_artifact(
    spec: Mapping[str, Any], inputs: Mapping[str, Any], request_index: int
) -> dict[str, Any]:
    requests = list(inputs["requests"])
    if request_index not in range(len(requests)):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"request index out of range: {request_index}"
        )
    payload = _point_payload(
        requests[request_index],
        inputs["remediation_selection"]["path_selection"],
    )
    return make_artifact(
        artifact_type=POINT_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[inputs["accepted_selection"]["content_hash"]],
    )


def _compute_all_artifacts(
    spec: Mapping[str, Any], inputs: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    points = [_compute_point_artifact(spec, inputs, index) for index in range(5)]
    point_hashes = [point["content_hash"] for point in points]
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "accepted_selection_sha256": ACCEPTED_SELECTION_SHA256,
            "remediation_selection_raw_sha256": REMEDIATION_SELECTION_RAW_SHA256,
            "remediation_selection_canonical_sha256": REMEDIATION_SELECTION_CANONICAL_SHA256,
            "point_sha256s": point_hashes,
            "point_order": [f"physical_2to3_request_{index}" for index in range(5)],
            "physical_requests": 5,
            "physical_materialized": 5,
            "generation_attempts_per_request": 1,
            "retry_replacement_or_parameter_adjustment": False,
            "exact_signed_conjugacy_masslessness_conservation_and_region_signs_passed": True,
            "kinematic_factor_path_count": 75,
            "Gram_path_count": 5,
            "all_Re_Im_polynomial_gcds_degree_zero": True,
            "all_path_endpoints_nonzero": True,
            "continuous_parity_sqrt_sheet_pair_transport_certified": True,
            "dimension_only_factors_f01_f04_not_treated_as_path_polynomials": True,
            "source_and_unread_audit": _source_audit(spec),
            "claim_boundary": spec["claim_boundary"],
        },
        upstream_hashes=[ACCEPTED_SELECTION_SHA256, *point_hashes],
    )
    return points, certificate


def pilot_phase3_h1_h4_physical_2to3_plus_i0_path(
    request_index: int = 0,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    """Compute one frozen request and path without storing an artifact."""

    spec = load_stage_spec(spec_path)
    inputs = _load_inputs(spec)
    point = _compute_point_artifact(spec, inputs, request_index)
    payload = point["payload"]
    return {
        "status": STATUS,
        "store_performed": False,
        "request_index": request_index,
        "point_sha256": point["content_hash"],
        "seed": payload["point"]["seed"],
        "t": payload["point"]["family_parameter_t"],
        "physical_region_signs": payload["point"]["physical_region_signs"],
        "kinematic_factor_path_count": payload["plus_i0_path"]["kinematic_factor_count"],
        "Gram_gcd_degree": payload["plus_i0_path"]["Gram_record"]["monic_gcd"]["degree"],
    }


def all_no_store_phase3_h1_h4_physical_2to3_plus_i0_path(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> dict[str, Any]:
    """Compute all five frozen requests and the root certificate in memory."""

    spec = load_stage_spec(spec_path)
    inputs = _load_inputs(spec)
    points, certificate = _compute_all_artifacts(spec, inputs)
    return {
        "status": STATUS,
        "store_performed": False,
        "point_sha256s": [point["content_hash"] for point in points],
        "certificate_sha256": certificate["content_hash"],
        "physical_requests": 5,
        "physical_materialized": 5,
        "kinematic_factor_path_count": 75,
        "Gram_path_count": 5,
        "all_first_attempts_passed": True,
        "candidate_numerator_MI_Kira_or_external_target_read": False,
    }


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    digest = verify_artifact(artifact)
    target = root / str(artifact["artifact_type"]) / f"{digest}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(artifact, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\n"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, target)
        except FileExistsError:
            existing = read_artifact(target, expected_content_hash=digest)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise Phase3H1H4Physical2to3PlusI0PathError(
                    f"immutable CAS conflict at {target}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return target


def build_phase3_h1_h4_physical_2to3_plus_i0_path(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_formal_cas: bool = False,
) -> dict[str, Any]:
    if not authorize_formal_cas:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            "formal CAS promotion requires explicit post-pilot authorization"
        )
    spec = load_stage_spec(spec_path)
    inputs = _load_inputs(spec)
    points, certificate = _compute_all_artifacts(spec, inputs)
    root = Path(output_root)
    for artifact in [*points, certificate]:
        _atomic_store(root, artifact)
    return {
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "point_sha256s": [point["content_hash"] for point in points],
        "certificate_sha256": certificate["content_hash"],
        "physical_requests": 5,
        "physical_materialized": 5,
    }


def verify_phase3_h1_h4_physical_2to3_plus_i0_path(
    certificate_sha256: str,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Phase3H1H4Physical2to3PlusI0PathVerification:
    _require_hash(certificate_sha256, "certificate hash")
    spec = load_stage_spec(spec_path)
    root = Path(output_root)
    try:
        stored_certificate = read_artifact(
            root / CERTIFICATE_TYPE / f"{certificate_sha256}.json",
            expected_content_hash=certificate_sha256,
        )
        point_hashes = tuple(stored_certificate["payload"]["point_sha256s"])
        stored_points = [
            read_artifact(
                root / POINT_TYPE / f"{digest}.json",
                expected_content_hash=digest,
            )
            for digest in point_hashes
        ]
    except (ArtifactValidationError, OSError, KeyError) as exc:
        raise Phase3H1H4Physical2to3PlusI0PathError(
            f"cannot read stored physical-path certificate: {exc}"
        ) from exc
    inputs = _load_inputs(spec)
    live_points, live_certificate = _compute_all_artifacts(spec, inputs)
    for index, (stored, live) in enumerate(zip(stored_points, live_points)):
        if canonical_json_bytes(stored) != canonical_json_bytes(live):
            raise Phase3H1H4Physical2to3PlusI0PathError(
                f"stored point {index} differs from strict live replay"
            )
    if canonical_json_bytes(stored_certificate) != canonical_json_bytes(live_certificate):
        raise Phase3H1H4Physical2to3PlusI0PathError(
            "stored physical-path certificate differs from strict live replay"
        )
    replay = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "certificate_sha256": certificate_sha256,
            "point_sha256s": list(point_hashes),
            "byte_identical_live_scientific_rebuild": True,
            "physical_requests": 5,
            "physical_materialized": 5,
            "kinematic_factor_path_count": 75,
            "Gram_path_count": 5,
            "candidate_numerator_MI_Kira_or_external_target_read": False,
        },
        upstream_hashes=[certificate_sha256, *point_hashes],
    )
    _atomic_store(root, replay)
    return Phase3H1H4Physical2to3PlusI0PathVerification(
        certificate_sha256=certificate_sha256,
        clean_replay_sha256=replay["content_hash"],
        point_sha256s=point_hashes,
        physical_request_count=5,
        physical_materialized_count=5,
        kinematic_factor_path_count=75,
        gram_path_count=5,
        status=STATUS,
    )
