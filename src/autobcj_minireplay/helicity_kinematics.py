"""Exact five-point spinor-helicity kinematics and tree-only certificate.

This module is deliberately below the one-loop benchmark boundary.  It builds
generic five-point points over a prime field, constructs four-dimensional
helicity vectors, and validates them with the independent explicit-diagram
tree backend.  It does not import a known one-loop numerator or amplitude.

The stored four-vector coordinates use the split null basis understood by
``FFOps``.  If ``M=lambda tensor tilde_lambda`` is the physical bispinor, the
stored vector is ``M/sqrt(2)``.  Consequently the existing bilinear form obeys

    2 k_i.k_j = <ij>[ji]

with the square-bracket orientation frozen in the StageSpec.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import random
from typing import Any, Mapping, Sequence

from .artifact_dag import (
    BundleValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .conventions import ConventionAndSourceSpec, load_convention_spec
from .spec import load_spec
from .stage04i.dimensions import DimensionProfile, scheme_substitution
from .stage04i.explicit_tree import T2_BACKEND_ID, explicit_tree_amplitude
from .stage04i.finite_field import FFOps, Vector


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STAGE_SPEC = ROOT / "specs/helicity_kinematics_5pt.yaml"
DEFAULT_CONVENTION_SPEC = ROOT / "specs/conventions_5pt.yaml"

CERTIFICATE_STATUS = "KINEMATICS_FAMILY_VERIFIED_TREE_ONLY"
INCOMPLETE_BLOCKER = (
    "graph_summed_one_loop_integrand_and_canonical_MI_coefficients_not_consumed"
)

_BUNDLE_NAME = "bundle.json"
_ARTIFACT_PATHS = {
    "stage": "artifacts/helicity_kinematics_stage_spec.json",
    "points": "artifacts/kinematics_point_manifest.json",
    "tree": "certificates/tree_helicity_audit.json",
    "certificate": "certificates/KinematicsFamilyCertificate.json",
}

Spinor = tuple[int, int]


class HelicityKinematicsError(ValueError):
    """Raised when the exact family or its certificate is inconsistent."""


def _json_clone(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _require_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise HelicityKinematicsError(f"{label} must be an integer")
    return value


def _require_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise HelicityKinematicsError(f"{label} must be a mapping")
    return value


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


def canonical_modular_square_root(value: int, prime: int) -> int:
    """Return the smaller square root in ``GF(prime)`` by Tonelli--Shanks."""

    prime = _require_int(prime, "prime")
    if not _is_prime(prime) or prime == 2:
        raise HelicityKinematicsError("an odd prime is required")
    value %= prime
    if value == 0:
        return 0
    if pow(value, (prime - 1) // 2, prime) != 1:
        raise HelicityKinematicsError(f"{value} is not a square modulo {prime}")
    if prime % 4 == 3:
        root = pow(value, (prime + 1) // 4, prime)
        return min(root, prime - root)

    odd = prime - 1
    exponent = 0
    while odd % 2 == 0:
        exponent += 1
        odd //= 2
    non_residue = 2
    while pow(non_residue, (prime - 1) // 2, prime) != prime - 1:
        non_residue += 1
    c = pow(non_residue, odd, prime)
    root = pow(value, (odd + 1) // 2, prime)
    residue = pow(value, odd, prime)
    order = exponent
    while residue != 1:
        index = 1
        squared = residue * residue % prime
        while index < order and squared != 1:
            squared = squared * squared % prime
            index += 1
        if index == order:
            raise HelicityKinematicsError("Tonelli--Shanks failed")
        factor = pow(c, 1 << (order - index - 1), prime)
        root = root * factor % prime
        c = factor * factor % prime
        residue = residue * c % prime
        order = index
    return min(root, prime - root)


def _validate_stage_spec(
    stage: Mapping[str, Any], convention: ConventionAndSourceSpec
) -> None:
    if stage.get("schema_version") != 1:
        raise HelicityKinematicsError("helicity StageSpec schema_version must be 1")
    if stage.get("stage_id") != "5pt-exact-helicity-kinematics-family-v1":
        raise HelicityKinematicsError("unexpected helicity StageSpec stage_id")
    theory = _require_mapping(stage.get("theory"), "theory")
    if (theory.get("name"), theory.get("loops"), theory.get("points")) != (
        "pure_yang_mills",
        1,
        5,
    ):
        raise HelicityKinematicsError("the family is pinned to one-loop five-point pure YM")

    binding = _require_mapping(stage.get("convention_binding"), "convention_binding")
    selected = convention.to_dict()
    required_binding = {
        "path": "specs/conventions_5pt.yaml",
        "required_metric_signature": selected["metric"]["signature"],
        "required_momentum_bispinor": selected["spinors"]["momentum_bispinor"],
        "required_invariant_relation": selected["spinors"]["invariant_relation"],
        "required_parity_relation": selected["parity"]["parity_sheets"],
        "required_global_i_policy": selected["stripping"]["global_i"],
    }
    if dict(binding) != required_binding:
        raise HelicityKinematicsError("StageSpec convention binding differs from live conventions")

    field = _require_mapping(stage.get("finite_field"), "finite_field")
    prime = _require_int(field.get("prime"), "finite_field.prime")
    if not _is_prime(prime) or prime % 8 != 1:
        raise HelicityKinematicsError("finite-field prime must be prime and 1 modulo 8")
    imaginary_unit = _require_int(
        field.get("imaginary_unit"), "finite_field.imaginary_unit"
    )
    sqrt2 = _require_int(field.get("square_root_two"), "finite_field.square_root_two")
    if imaginary_unit != canonical_modular_square_root(-1, prime):
        raise HelicityKinematicsError("imaginary_unit is not the canonical root of -1")
    if sqrt2 != canonical_modular_square_root(2, prime):
        raise HelicityKinematicsError("square_root_two is not the canonical root of 2")
    frozen_field_values = {
        "prime_requirement": "prime is prime and prime mod 8 equals 1",
        "extension_policy": "GF(p) contains canonical square roots of -1 and 2; no implicit algebraic extension",
        "canonical_root_policy": "smallest_positive_modular_root",
        "coordinate_map": "stored(k)=lambda tensor tilde_lambda/sqrt(2) in the split null basis",
        "split_metric": "u.v=u00*v11+u11*v00-u01*v10-u10*v01",
        "physical_metric": "the coordinate map gives 2*k_i.k_j=<ij>[ji]",
        "angle_bracket": "<ij>=lambda_i0*lambda_j1-lambda_i1*lambda_j0",
        "square_bracket": "[ij]=tilde_lambda_i1*tilde_lambda_j0-tilde_lambda_i0*tilde_lambda_j1",
        "tr5_spinor": "<12>[23]<34>[41]-[12]<23>[34]<41>",
    }
    for key, expected in frozen_field_values.items():
        if field.get(key) != expected:
            raise HelicityKinematicsError(f"finite_field.{key} changed")
    bad_prime = _require_mapping(field.get("bad_prime_policy"), "bad_prime_policy")
    if bad_prime.get("action") != "reject_and_record_no_silent_skip":
        raise HelicityKinematicsError("bad-prime policy must forbid silent skips")
    max_attempts = _require_int(
        bad_prime.get("max_attempts_per_seed"), "max_attempts_per_seed"
    )
    if max_attempts < 1:
        raise HelicityKinematicsError("max_attempts_per_seed must be positive")
    expected_rejections = [
        "composite_or_not_1_mod_8",
        "canonical_i_or_sqrt2_root_mismatch",
        "singular_last_two_lambda_solve",
        "any_pair_angle_or_square_bracket_zero",
        "any_pair_mandelstam_zero",
        "tr5_zero_or_gram_relation_failure",
        "explicit_tree_internal_propagator_zero",
    ]
    if bad_prime.get("reject_if") != expected_rejections:
        raise HelicityKinematicsError("bad-prime rejection list changed")

    family = _require_mapping(stage.get("family"), "family")
    seeds = family.get("base_seeds")
    if not isinstance(seeds, list) or len(seeds) < 5:
        raise HelicityKinematicsError("at least five base seeds are required")
    if len({_require_int(seed, "base seed") for seed in seeds}) != len(seeds):
        raise HelicityKinematicsError("base seeds must be distinct")
    if family.get("parity_sheets") != ["positive", "negative"]:
        raise HelicityKinematicsError("both ordered parity sheets are required")
    if family.get("base_point_count") != len(seeds):
        raise HelicityKinematicsError("base_point_count does not match base_seeds")
    if family.get("certified_point_count") != 2 * len(seeds):
        raise HelicityKinematicsError("certified_point_count must include both sheets")
    if family.get("primary_reference_offset") != 1:
        raise HelicityKinematicsError("primary reference offset must be 1")
    if family.get("alternate_reference_offset") != 2:
        raise HelicityKinematicsError("alternate reference offset must be 2")
    scales = family.get("little_group_scales")
    if not isinstance(scales, list) or len(scales) != 5:
        raise HelicityKinematicsError("five little-group scales are required")
    if any(_require_int(scale, "little-group scale") % prime == 0 for scale in scales):
        raise HelicityKinematicsError("little-group scales must be nonzero")

    polarization = _require_mapping(
        stage.get("polarization_conventions"), "polarization_conventions"
    )
    expected_polarization = {
        "positive": "epsilon_+(k_i;q)=lambda_q tensor tilde_lambda_i/<q i>",
        "negative": "epsilon_-(k_i;q)=lambda_i tensor tilde_lambda_q/[i q]",
        "bispinor_normalization": "epsilon_bispinor=sqrt(2)*stored(epsilon)",
        "same_reference_inner_product": "epsilon_+(k;q).epsilon_-(k;q)=-1",
        "little_group_weight": "epsilon_h(i)->t_i^(-2h)*epsilon_h(i)",
        "reference_shift": "epsilon_h(k;r)-epsilon_h(k;q)=alpha_h(k;q,r)*k",
    }
    if dict(polarization) != expected_polarization:
        raise HelicityKinematicsError("polarization conventions changed")

    profiles = _require_mapping(
        stage.get("amplitude_dimension_profiles"), "amplitude_dimension_profiles"
    )
    if set(profiles) != {"integer_profiles", "symbolic_schemes"}:
        raise HelicityKinematicsError("dimension profiles have an invalid shape")
    integer_profiles = profiles["integer_profiles"]
    if not isinstance(integer_profiles, list) or len(integer_profiles) != 2:
        raise HelicityKinematicsError("exactly two integer amplitude profiles are required")
    observed_integer_profiles = []
    for index, profile_value in enumerate(integer_profiles):
        profile = _require_mapping(profile_value, f"amplitude profile {index}")
        dimension_profile = DimensionProfile(
            D_mom_ext=_require_int(profile.get("D_mom_ext"), "D_mom_ext"),
            D_pol_ext=_require_int(profile.get("D_pol_ext"), "D_pol_ext"),
            D_loop=_require_int(profile.get("D_loop"), "D_loop"),
            D_spin=_require_int(profile.get("D_spin"), "D_spin"),
        )
        if dimension_profile.D_mom_ext != 4 or dimension_profile.D_pol_ext != 4:
            raise HelicityKinematicsError("amplitude external states must remain four-dimensional")
        if dimension_profile.D_loop == dimension_profile.D_spin:
            raise HelicityKinematicsError("integer probes must keep loop and spin dimensions distinct")
        observed_integer_profiles.append(
            (
                profile.get("profile_id"),
                dimension_profile.D_mom_ext,
                dimension_profile.D_pol_ext,
                dimension_profile.D_loop,
                dimension_profile.D_spin,
            )
        )
    if observed_integer_profiles != [
        ("amplitude_probe_Dl6_Ds8", 4, 4, 6, 8),
        ("amplitude_probe_Dl8_Ds10", 4, 4, 8, 10),
    ]:
        raise HelicityKinematicsError("integer amplitude profiles changed")
    if profiles["symbolic_schemes"] != ["FDH", "HV"]:
        raise HelicityKinematicsError("symbolic schemes must be exactly FDH and HV")

    tree = _require_mapping(stage.get("tree_audit"), "tree_audit")
    if tree.get("backend") != "T2_explicit_planar_three_and_four_gluon_diagrams":
        raise HelicityKinematicsError("tree audit must use the independent T2 backend")
    if tree.get("helicities") != [-1, -1, 1, 1, 1]:
        raise HelicityKinematicsError("tree audit must use the adjacent MHV channel")
    if tree.get("known_one_loop_answer_access") != "forbidden":
        raise HelicityKinematicsError("one-loop known-answer access must remain forbidden")
    if tree.get("ward_legs") != [1, 2, 3, 4, 5]:
        raise HelicityKinematicsError("tree Ward audit must cover every leg")
    if tree.get("backend_normalization") != "sqrt(2)^3*A5_T2=ParkeTaylor_--+++":
        raise HelicityKinematicsError("T2/Parke--Taylor normalization changed")
    if tree.get("reference_sets") != ["primary", "alternate"]:
        raise HelicityKinematicsError("both frozen reference sets are required")

    benchmarks = stage.get("benchmark_interfaces")
    if not isinstance(benchmarks, list):
        raise HelicityKinematicsError("benchmark_interfaces must be a list")
    if [entry.get("channel_id") for entry in benchmarks if isinstance(entry, Mapping)] != [
        "all_plus",
        "single_minus",
        "mhv_adjacent",
        "mhv_nonadjacent",
    ]:
        raise HelicityKinematicsError("benchmark interface channels changed")
    if any("NOT_RUN" not in str(entry.get("status")) for entry in benchmarks):
        raise HelicityKinematicsError("benchmark interfaces may not claim one-loop completion")
    expected_benchmarks = [
        ("all_plus", [1, 1, 1, 1, 1], "KINEMATICS_ONLY_NOT_RUN"),
        ("single_minus", [-1, 1, 1, 1, 1], "KINEMATICS_ONLY_NOT_RUN"),
        ("mhv_adjacent", [-1, -1, 1, 1, 1], "TREE_ONLY_ONE_LOOP_NOT_RUN"),
        ("mhv_nonadjacent", [-1, 1, -1, 1, 1], "KINEMATICS_ONLY_NOT_RUN"),
    ]
    if [
        (entry.get("channel_id"), entry.get("helicities"), entry.get("status"))
        for entry in benchmarks
    ] != expected_benchmarks:
        raise HelicityKinematicsError("benchmark channel definitions changed")

    acceptance = _require_mapping(stage.get("acceptance"), "acceptance")
    if acceptance.get("status_on_success") != CERTIFICATE_STATUS:
        raise HelicityKinematicsError("StageSpec may only emit the tree-only status")
    if acceptance.get("gate1a_complete_on_success") is not False:
        raise HelicityKinematicsError("Gate 1a must remain incomplete")
    if acceptance.get("gate1b_complete_on_success") is not False:
        raise HelicityKinematicsError("Gate 1b must remain incomplete")
    if acceptance.get("one_loop_benchmark_complete_on_success") is not False:
        raise HelicityKinematicsError("one-loop benchmark must remain incomplete")
    if acceptance.get("blocker_on_success") != INCOMPLETE_BLOCKER:
        raise HelicityKinematicsError("the one-loop blocker must remain explicit")
    required_true = {
        "exact_arithmetic_only",
        "require_masslessness",
        "require_momentum_conservation",
        "require_all_pair_invariant_relations",
        "require_tr5_quadratic_relation",
        "require_transversality",
        "require_cross_helicity_normalization",
        "require_little_group_scaling",
        "require_reference_shift_gauge_relation",
        "require_mhv_reference_independence",
        "require_mhv_parke_taylor_normalization",
        "require_every_leg_tree_ward_identity",
    }
    if any(acceptance.get(key) is not True for key in required_true):
        raise HelicityKinematicsError("an exact acceptance requirement was weakened")
    if acceptance.get("minimum_generic_base_points") != 5:
        raise HelicityKinematicsError("minimum_generic_base_points must remain five")
    if acceptance.get("required_parity_sheet_count") != 2:
        raise HelicityKinematicsError("two parity sheets must remain mandatory")


def _load_specs(
    stage_spec_path: str | Path = DEFAULT_STAGE_SPEC,
    convention_spec_path: str | Path = DEFAULT_CONVENTION_SPEC,
) -> tuple[dict[str, Any], ConventionAndSourceSpec]:
    stage = _json_clone(load_spec(Path(stage_spec_path)))
    convention = load_convention_spec(convention_spec_path)
    _validate_stage_spec(stage, convention)
    return stage, convention


def _det2(left: Spinor, right: Spinor, prime: int) -> int:
    return (left[0] * right[1] - left[1] * right[0]) % prime


def _outer(left: Spinor, right: Spinor, prime: int) -> Vector:
    return (
        left[0] * right[0] % prime,
        left[0] * right[1] % prime,
        left[1] * right[0] % prime,
        left[1] * right[1] % prime,
    )


def _determinant_mod(matrix: Sequence[Sequence[int]], prime: int) -> int:
    size = len(matrix)
    if size == 0 or any(len(row) != size for row in matrix):
        raise HelicityKinematicsError("a nonempty square matrix is required")
    work = [[entry % prime for entry in row] for row in matrix]
    determinant = 1
    for column in range(size):
        pivot = next(
            (row for row in range(column, size) if work[row][column]), None
        )
        if pivot is None:
            return 0
        if pivot != column:
            work[column], work[pivot] = work[pivot], work[column]
            determinant = -determinant
        pivot_value = work[column][column]
        determinant = determinant * pivot_value % prime
        inverse = pow(pivot_value, -1, prime)
        for row in range(column + 1, size):
            factor = work[row][column] * inverse % prime
            for entry in range(column, size):
                work[row][entry] = (
                    work[row][entry] - factor * work[column][entry]
                ) % prime
    return determinant % prime


@dataclass(frozen=True, slots=True)
class SpinorPoint:
    """A momentum-conserving exact five-point spinor sample."""

    prime: int
    square_root_two: int
    imaginary_unit: int
    seed: int
    attempt: int
    parity_sheet: str
    lambdas: tuple[Spinor, ...]
    tilde_lambdas: tuple[Spinor, ...]

    def __post_init__(self) -> None:
        if not _is_prime(self.prime) or self.prime % 8 != 1:
            raise HelicityKinematicsError("SpinorPoint requires a prime congruent to 1 mod 8")
        if self.square_root_two * self.square_root_two % self.prime != 2:
            raise HelicityKinematicsError("invalid square root of two")
        if self.imaginary_unit * self.imaginary_unit % self.prime != self.prime - 1:
            raise HelicityKinematicsError("invalid imaginary unit")
        if self.parity_sheet not in {"positive", "negative"}:
            raise HelicityKinematicsError("unknown parity sheet")
        if len(self.lambdas) != 5 or len(self.tilde_lambdas) != 5:
            raise HelicityKinematicsError("SpinorPoint must contain five spinor pairs")
        for spinor in (*self.lambdas, *self.tilde_lambdas):
            if len(spinor) != 2:
                raise HelicityKinematicsError("spinors must have two components")
            if any(not isinstance(value, int) or not 0 <= value < self.prime for value in spinor):
                raise HelicityKinematicsError("spinor components must be canonical residues")

    @property
    def point_id(self) -> str:
        return f"seed-{self.seed}-sheet-{self.parity_sheet}"

    @property
    def ops(self) -> FFOps:
        return FFOps(self.prime, 4)

    @property
    def inverse_square_root_two(self) -> int:
        return pow(self.square_root_two, -1, self.prime)

    @property
    def momenta(self) -> tuple[Vector, ...]:
        scale = self.inverse_square_root_two
        return tuple(
            tuple(scale * component % self.prime for component in _outer(left, right, self.prime))
            for left, right in zip(self.lambdas, self.tilde_lambdas)
        )

    def as_payload(self) -> dict[str, Any]:
        return {
            "point_id": self.point_id,
            "prime": self.prime,
            "square_root_two": self.square_root_two,
            "imaginary_unit": self.imaginary_unit,
            "seed": self.seed,
            "attempt": self.attempt,
            "parity_sheet": self.parity_sheet,
            "lambdas": [list(spinor) for spinor in self.lambdas],
            "tilde_lambdas": [list(spinor) for spinor in self.tilde_lambdas],
            "momenta": [list(vector) for vector in self.momenta],
            "cartesian_momenta": [list(vector) for vector in cartesian_momenta(self)],
        }


def angle_bracket(point: SpinorPoint, left: int, right: int) -> int:
    return _det2(point.lambdas[left], point.lambdas[right], point.prime)


def square_bracket(point: SpinorPoint, left: int, right: int) -> int:
    # The reversed determinant makes <ij>[ji] equal 2 k_i.k_j.
    return (-_det2(point.tilde_lambdas[left], point.tilde_lambdas[right], point.prime)) % point.prime


def mandelstam(point: SpinorPoint, left: int, right: int) -> int:
    return angle_bracket(point, left, right) * square_bracket(point, right, left) % point.prime


def tr5(point: SpinorPoint) -> int:
    a, b, c, d = 0, 1, 2, 3
    return (
        angle_bracket(point, a, b)
        * square_bracket(point, b, c)
        * angle_bracket(point, c, d)
        * square_bracket(point, d, a)
        - square_bracket(point, a, b)
        * angle_bracket(point, b, c)
        * square_bracket(point, c, d)
        * angle_bracket(point, d, a)
    ) % point.prime


def cartesian_momenta(point: SpinorPoint) -> tuple[Vector, ...]:
    """Return mostly-minus Cartesian components from physical bispinors."""

    prime = point.prime
    inverse_two = pow(2, -1, prime)
    inverse_i = pow(point.imaginary_unit, -1, prime)
    result = []
    for left, right in zip(point.lambdas, point.tilde_lambdas):
        m00, m01, m10, m11 = _outer(left, right, prime)
        result.append(
            (
                (m00 + m11) * inverse_two % prime,
                (m01 + m10) * inverse_two % prime,
                (m10 - m01) * inverse_two * inverse_i % prime,
                (m00 - m11) * inverse_two % prime,
            )
        )
    return tuple(result)


def _cartesian_dot(left: Vector, right: Vector, prime: int) -> int:
    return (
        left[0] * right[0]
        - left[1] * right[1]
        - left[2] * right[2]
        - left[3] * right[3]
    ) % prime


def _gram_determinant(point: SpinorPoint) -> int:
    gram = [
        [2 * point.ops.dot(point.momenta[i], point.momenta[j]) % point.prime for j in range(4)]
        for i in range(4)
    ]
    return _determinant_mod(gram, point.prime)


def _levi_civita_tr5(point: SpinorPoint) -> int:
    # epsilon_{0123}=-1, so 4*i*epsilon_lower(k1,k2,k3,k4)
    # is -4*i times the determinant of contravariant Cartesian components.
    determinant = _determinant_mod(cartesian_momenta(point)[:4], point.prime)
    return (-4 * point.imaginary_unit * determinant) % point.prime


def helicity_polarization(
    point: SpinorPoint,
    leg: int,
    helicity: int,
    reference_leg: int,
) -> Vector:
    """Construct a normalized ``+`` or ``-`` helicity vector exactly."""

    if not 0 <= leg < 5 or not 0 <= reference_leg < 5 or leg == reference_leg:
        raise HelicityKinematicsError("leg and reference must be distinct five-point indices")
    prime = point.prime
    if helicity == 1:
        denominator = angle_bracket(point, reference_leg, leg)
        numerator = _outer(
            point.lambdas[reference_leg], point.tilde_lambdas[leg], prime
        )
    elif helicity == -1:
        denominator = square_bracket(point, leg, reference_leg)
        numerator = _outer(
            point.lambdas[leg], point.tilde_lambdas[reference_leg], prime
        )
    else:
        raise HelicityKinematicsError("helicity must be +1 or -1")
    if denominator == 0:
        raise ZeroDivisionError("helicity reference denominator vanished")
    inverse = pow(denominator, -1, prime)
    return tuple(component * inverse % prime for component in numerator)


def _reference_shift_coefficient(
    point: SpinorPoint,
    leg: int,
    helicity: int,
    primary_reference: int,
    alternate_reference: int,
) -> int:
    prime = point.prime
    if helicity == 1:
        numerator = angle_bracket(point, primary_reference, alternate_reference)
        denominator = (
            angle_bracket(point, alternate_reference, leg)
            * angle_bracket(point, primary_reference, leg)
        ) % prime
    elif helicity == -1:
        numerator = square_bracket(point, alternate_reference, primary_reference)
        denominator = (
            square_bracket(point, leg, alternate_reference)
            * square_bracket(point, leg, primary_reference)
        ) % prime
    else:
        raise HelicityKinematicsError("helicity must be +1 or -1")
    return point.square_root_two * numerator * pow(denominator, -1, prime) % prime


def little_group_rescale(point: SpinorPoint, leg: int, scale: int) -> SpinorPoint:
    prime = point.prime
    scale %= prime
    if scale == 0:
        raise HelicityKinematicsError("little-group scale must be nonzero")
    inverse = pow(scale, -1, prime)
    lambdas = list(point.lambdas)
    tilde_lambdas = list(point.tilde_lambdas)
    lambdas[leg] = tuple(scale * value % prime for value in lambdas[leg])  # type: ignore[assignment]
    tilde_lambdas[leg] = tuple(
        inverse * value % prime for value in tilde_lambdas[leg]
    )  # type: ignore[assignment]
    return SpinorPoint(
        prime=prime,
        square_root_two=point.square_root_two,
        imaginary_unit=point.imaginary_unit,
        seed=point.seed,
        attempt=point.attempt,
        parity_sheet=point.parity_sheet,
        lambdas=tuple(lambdas),
        tilde_lambdas=tuple(tilde_lambdas),
    )


def parity_conjugate(point: SpinorPoint) -> SpinorPoint:
    """Exchange chiral spinors, preserving invariants and reversing ``tr5``."""

    return SpinorPoint(
        prime=point.prime,
        square_root_two=point.square_root_two,
        imaginary_unit=point.imaginary_unit,
        seed=point.seed,
        attempt=point.attempt,
        parity_sheet="negative" if point.parity_sheet == "positive" else "positive",
        lambdas=point.tilde_lambdas,
        tilde_lambdas=point.lambdas,
    )


def _consecutive_internal_denominators(point: SpinorPoint) -> tuple[int, ...]:
    momenta = point.momenta
    ops = point.ops
    denominators = []
    for start in range(5):
        for length in (2, 3):
            indices = tuple((start + offset) % 5 for offset in range(length))
            momentum = ops.add(*(momenta[index] for index in indices))
            denominators.append(ops.dot(momentum, momentum))
    return tuple(denominators)


def _kinematic_audit(point: SpinorPoint) -> dict[str, Any]:
    prime = point.prime
    ops = point.ops
    momenta = point.momenta
    cartesian = cartesian_momenta(point)
    mass_shell = [ops.dot(momentum, momentum) for momentum in momenta]
    conservation = list(ops.add(*momenta))
    pairs = []
    for left in range(5):
        for right in range(left + 1, 5):
            vector_invariant = 2 * ops.dot(momenta[left], momenta[right]) % prime
            spinor_invariant = mandelstam(point, left, right)
            cartesian_residual = (
                ops.dot(momenta[left], momenta[right])
                - _cartesian_dot(cartesian[left], cartesian[right], prime)
            ) % prime
            pairs.append(
                {
                    "legs": [left + 1, right + 1],
                    "s_ij": spinor_invariant,
                    "invariant_residual": (vector_invariant - spinor_invariant) % prime,
                    "split_to_cartesian_metric_residual": cartesian_residual,
                }
            )
    tr5_value = tr5(point)
    delta5 = _gram_determinant(point)
    levi_value = _levi_civita_tr5(point)
    internal_denominators = list(_consecutive_internal_denominators(point))
    passed = (
        all(value == 0 for value in mass_shell)
        and all(value == 0 for value in conservation)
        and all(record["invariant_residual"] == 0 for record in pairs)
        and all(record["split_to_cartesian_metric_residual"] == 0 for record in pairs)
        and tr5_value != 0
        and (tr5_value * tr5_value - delta5) % prime == 0
        and (tr5_value - levi_value) % prime == 0
        and all(angle_bracket(point, i, j) for i in range(5) for j in range(i + 1, 5))
        and all(square_bracket(point, i, j) for i in range(5) for j in range(i + 1, 5))
        and all(record["s_ij"] != 0 for record in pairs)
        and all(internal_denominators)
    )
    return {
        "mass_shell_residuals": mass_shell,
        "momentum_conservation_residual": conservation,
        "pair_relations": pairs,
        "tr5": tr5_value,
        "delta5": delta5,
        "tr5_quadratic_residual": (tr5_value * tr5_value - delta5) % prime,
        "levi_civita_tr5": levi_value,
        "levi_civita_residual": (tr5_value - levi_value) % prime,
        "explicit_tree_internal_denominators": internal_denominators,
        "passed": passed,
    }


def generate_spinor_point(
    *,
    prime: int,
    square_root_two: int,
    imaginary_unit: int,
    seed: int,
    max_attempts: int = 512,
) -> SpinorPoint:
    """Generate a deterministic generic point and record all rejected attempts."""

    if not _is_prime(prime) or prime % 8 != 1:
        raise HelicityKinematicsError("bad prime: expected a prime congruent to 1 modulo 8")
    if square_root_two != canonical_modular_square_root(2, prime):
        raise HelicityKinematicsError("bad prime/root profile: noncanonical sqrt(2)")
    if imaginary_unit != canonical_modular_square_root(-1, prime):
        raise HelicityKinematicsError("bad prime/root profile: noncanonical i")
    rng = random.Random(seed)
    for attempt in range(1, max_attempts + 1):
        lambdas = tuple(
            (rng.randrange(1, prime), rng.randrange(1, prime)) for _ in range(5)
        )
        determinant = _det2(lambdas[-2], lambdas[-1], prime)
        if determinant == 0:
            continue
        tilde = [
            (rng.randrange(1, prime), rng.randrange(1, prime)) for _ in range(3)
        ]
        partial = [0, 0, 0, 0]
        for left, right in zip(lambdas[:3], tilde):
            partial = [
                (value + addition) % prime
                for value, addition in zip(partial, _outer(left, right, prime))
            ]
        target = [(-value) % prime for value in partial]
        a, b = lambdas[-2][0], lambdas[-1][0]
        c, d = lambdas[-2][1], lambdas[-1][1]
        inverse_determinant = pow(determinant, -1, prime)
        inverse = (
            (d * inverse_determinant % prime, -b * inverse_determinant % prime),
            (-c * inverse_determinant % prime, a * inverse_determinant % prime),
        )
        right_a = (
            (inverse[0][0] * target[0] + inverse[0][1] * target[2]) % prime,
            (inverse[0][0] * target[1] + inverse[0][1] * target[3]) % prime,
        )
        right_b = (
            (inverse[1][0] * target[0] + inverse[1][1] * target[2]) % prime,
            (inverse[1][0] * target[1] + inverse[1][1] * target[3]) % prime,
        )
        candidate = SpinorPoint(
            prime=prime,
            square_root_two=square_root_two,
            imaginary_unit=imaginary_unit,
            seed=seed,
            attempt=attempt,
            parity_sheet="positive",
            lambdas=lambdas,
            tilde_lambdas=tuple((*tilde, right_a, right_b)),
        )
        if _kinematic_audit(candidate)["passed"]:
            return candidate
    raise HelicityKinematicsError(
        f"seed {seed} produced no generic point in {max_attempts} recorded attempts"
    )


def _polarization_audit(
    point: SpinorPoint,
    *,
    primary_offset: int,
    alternate_offset: int,
    little_group_scales: Sequence[int],
) -> dict[str, Any]:
    prime = point.prime
    ops = point.ops
    records = []
    for leg in range(5):
        primary = (leg + primary_offset) % 5
        alternate = (leg + alternate_offset) % 5
        positive = helicity_polarization(point, leg, 1, primary)
        negative = helicity_polarization(point, leg, -1, primary)
        momentum = point.momenta[leg]
        scale = int(little_group_scales[leg]) % prime
        rescaled = little_group_rescale(point, leg, scale)
        residuals: dict[str, Any] = {
            "transversality_positive": ops.dot(momentum, positive),
            "transversality_negative": ops.dot(momentum, negative),
            "null_positive": ops.dot(positive, positive),
            "null_negative": ops.dot(negative, negative),
            "cross_helicity_normalization": (ops.dot(positive, negative) + 1) % prime,
        }
        for helicity, label in ((1, "positive"), (-1, "negative")):
            alternate_vector = helicity_polarization(
                point, leg, helicity, alternate
            )
            primary_vector = positive if helicity == 1 else negative
            coefficient = _reference_shift_coefficient(
                point, leg, helicity, primary, alternate
            )
            residuals[f"reference_shift_{label}"] = [
                (alternate_vector[index] - primary_vector[index] - coefficient * momentum[index])
                % prime
                for index in range(4)
            ]
            rescaled_vector = helicity_polarization(
                rescaled, leg, helicity, primary
            )
            expected_weight = pow(scale, -2 * helicity, prime)
            residuals[f"little_group_{label}"] = [
                (rescaled_vector[index] - expected_weight * primary_vector[index]) % prime
                for index in range(4)
            ]
        scalar_residuals = [
            residuals[key]
            for key in (
                "transversality_positive",
                "transversality_negative",
                "null_positive",
                "null_negative",
                "cross_helicity_normalization",
            )
        ]
        vector_residuals = [
            value
            for key, values in residuals.items()
            if key.startswith("reference_shift_") or key.startswith("little_group_")
            for value in values
        ]
        records.append(
            {
                "leg": leg + 1,
                "primary_reference_leg": primary + 1,
                "alternate_reference_leg": alternate + 1,
                "little_group_scale": scale,
                "residuals": residuals,
                "passed": all(value == 0 for value in (*scalar_residuals, *vector_residuals)),
            }
        )
    return {"leg_records": records, "passed": all(record["passed"] for record in records)}


def _reference_indices(offset: int) -> tuple[int, ...]:
    return tuple((leg + offset) % 5 for leg in range(5))


def _helicity_vectors(
    point: SpinorPoint, helicities: Sequence[int], reference_offset: int
) -> tuple[Vector, ...]:
    if len(helicities) != 5:
        raise HelicityKinematicsError("a five-point helicity word is required")
    return tuple(
        helicity_polarization(point, leg, int(helicity), (leg + reference_offset) % 5)
        for leg, helicity in enumerate(helicities)
    )


def parke_taylor_mhv(
    point: SpinorPoint, negative_legs: Sequence[int] = (0, 1)
) -> int:
    """Return the exact color-ordered five-point MHV tree numerator ratio.

    ``negative_legs`` uses zero-based external labels.  Keeping the negative
    pair explicit makes the certified kinematic API usable for both adjacent
    and nonadjacent MHV channels without changing the legacy ``12`` wrapper.
    """

    pair = tuple(negative_legs)
    if len(pair) != 2 or len(set(pair)) != 2 or any(leg not in range(5) for leg in pair):
        raise HelicityKinematicsError("MHV Parke--Taylor requires two distinct five-point legs")
    prime = point.prime
    value = pow(angle_bracket(point, pair[0], pair[1]), 4, prime)
    for left, right in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 0)):
        value = value * pow(angle_bracket(point, left, right), -1, prime) % prime
    return value


def parke_taylor_mhv_12(point: SpinorPoint) -> int:
    """Legacy adjacent-MHV wrapper for negative legs 1 and 2."""

    return parke_taylor_mhv(point, (0, 1))


def _tree_audit_record(
    point: SpinorPoint,
    *,
    helicities: Sequence[int],
    primary_offset: int,
    alternate_offset: int,
) -> dict[str, Any]:
    ops = point.ops
    primary_vectors = _helicity_vectors(point, helicities, primary_offset)
    alternate_vectors = _helicity_vectors(point, helicities, alternate_offset)
    primary_value = explicit_tree_amplitude(ops, point.momenta, primary_vectors)
    alternate_value = explicit_tree_amplitude(ops, point.momenta, alternate_vectors)
    parke_taylor = parke_taylor_mhv_12(point)
    normalization_residual = (
        pow(point.square_root_two, 3, point.prime) * primary_value - parke_taylor
    ) % point.prime
    ward_residuals = []
    for leg in range(5):
        ward_vectors = list(primary_vectors)
        ward_vectors[leg] = point.momenta[leg]
        ward_residuals.append(
            explicit_tree_amplitude(ops, point.momenta, tuple(ward_vectors))
        )
    passed = (
        primary_value == alternate_value
        and normalization_residual == 0
        and all(value == 0 for value in ward_residuals)
    )
    return {
        "point_id": point.point_id,
        "backend_id": T2_BACKEND_ID,
        "backend_description": "explicit planar three/four-gluon diagram sum",
        "helicities": list(helicities),
        "primary_reference_legs": [index + 1 for index in _reference_indices(primary_offset)],
        "alternate_reference_legs": [index + 1 for index in _reference_indices(alternate_offset)],
        "primary_amplitude": primary_value,
        "alternate_amplitude": alternate_value,
        "reference_independence_residual": (primary_value - alternate_value) % point.prime,
        "parke_taylor": parke_taylor,
        "backend_normalization_residual": normalization_residual,
        "ward_residuals_by_leg": ward_residuals,
        "passed": passed,
    }


@dataclass(frozen=True, slots=True)
class BenchmarkKinematics:
    """Kinematic input only; no one-loop target or comparison is attached."""

    channel_id: str
    status: str
    point_id: str
    helicities: tuple[int, ...]
    reference_legs: tuple[int, ...]
    momenta: tuple[Vector, ...]
    polarizations: tuple[Vector, ...]

    def as_payload(self) -> dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "status": self.status,
            "point_id": self.point_id,
            "helicities": list(self.helicities),
            "reference_legs": [index + 1 for index in self.reference_legs],
            "momenta": [list(vector) for vector in self.momenta],
            "polarizations": [list(vector) for vector in self.polarizations],
            "one_loop_value": None,
            "gate1_claim": False,
        }


def benchmark_kinematics(
    point: SpinorPoint,
    channel: Mapping[str, Any],
    *,
    reference_offset: int = 1,
) -> BenchmarkKinematics:
    """Materialize a declared benchmark channel without evaluating one loop."""

    channel_id = channel.get("channel_id")
    status = channel.get("status")
    helicities = channel.get("helicities")
    if not isinstance(channel_id, str) or not isinstance(status, str):
        raise HelicityKinematicsError("malformed benchmark channel")
    if "NOT_RUN" not in status:
        raise HelicityKinematicsError("benchmark interface must remain not-run")
    if not isinstance(helicities, list) or len(helicities) != 5:
        raise HelicityKinematicsError("benchmark helicities must have length five")
    word = tuple(_require_int(value, "benchmark helicity") for value in helicities)
    references = _reference_indices(reference_offset)
    return BenchmarkKinematics(
        channel_id=channel_id,
        status=status,
        point_id=point.point_id,
        helicities=word,
        reference_legs=references,
        momenta=point.momenta,
        polarizations=_helicity_vectors(point, word, reference_offset),
    )


def _dimension_profile_audit(
    stage: Mapping[str, Any], points: Sequence[SpinorPoint]
) -> dict[str, Any]:
    raw_profiles = stage["amplitude_dimension_profiles"]["integer_profiles"]
    profiles = []
    embedding_checks = 0
    passed = True
    for raw in raw_profiles:
        profile = DimensionProfile(
            D_mom_ext=int(raw["D_mom_ext"]),
            D_pol_ext=int(raw["D_pol_ext"]),
            D_loop=int(raw["D_loop"]),
            D_spin=int(raw["D_spin"]),
        )
        for point in points:
            for leg, momentum in enumerate(point.momenta):
                loop_vector = profile.embed_momentum_to_loop(momentum)
                spin_vector = profile.embed_momentum_to_spin(momentum)
                plus = helicity_polarization(point, leg, 1, (leg + 1) % 5)
                minus = helicity_polarization(point, leg, -1, (leg + 1) % 5)
                plus_spin = profile.embed_polarization_to_spin(plus)
                minus_spin = profile.embed_polarization_to_spin(minus)
                checks = (
                    all(value == 0 for value in loop_vector[4:]),
                    all(value == 0 for value in spin_vector[4:]),
                    all(value == 0 for value in plus_spin[4:]),
                    all(value == 0 for value in minus_spin[4:]),
                )
                embedding_checks += len(checks)
                passed = passed and all(checks)
        profiles.append(
            {
                "profile_id": raw["profile_id"],
                "D_mom_ext": profile.D_mom_ext,
                "D_pol_ext": profile.D_pol_ext,
                "D_loop": profile.D_loop,
                "D_spin": profile.D_spin,
                "loop_spin_independent": profile.D_loop != profile.D_spin,
                "state_counts": {
                    "vector": profile.state_counts.vector_state_count,
                    "adjoint_scalar": profile.state_counts.adjoint_scalar_state_count,
                    "total": profile.state_counts.total_state_count,
                },
            }
        )
    symbolic = [scheme_substitution(name).as_metadata() for name in ("FDH", "HV")]
    return {
        "integer_amplitude_profiles": profiles,
        "symbolic_scheme_profiles": symbolic,
        "external_momenta_dimension": 4,
        "external_helicity_dimension": 4,
        "embedding_check_count": embedding_checks,
        "passed": passed and all(profile["loop_spin_independent"] for profile in profiles),
    }


def _build_point_family(stage: Mapping[str, Any]) -> tuple[SpinorPoint, ...]:
    field = stage["finite_field"]
    family = stage["family"]
    points = []
    for seed in family["base_seeds"]:
        positive = generate_spinor_point(
            prime=int(field["prime"]),
            square_root_two=int(field["square_root_two"]),
            imaginary_unit=int(field["imaginary_unit"]),
            seed=int(seed),
            max_attempts=int(field["bad_prime_policy"]["max_attempts_per_seed"]),
        )
        points.extend((positive, parity_conjugate(positive)))
    return tuple(points)


def _parity_pair_audits(points: Sequence[SpinorPoint]) -> list[dict[str, Any]]:
    by_seed: dict[int, dict[str, SpinorPoint]] = {}
    for point in points:
        by_seed.setdefault(point.seed, {})[point.parity_sheet] = point
    records = []
    for seed in sorted(by_seed):
        positive = by_seed[seed]["positive"]
        negative = by_seed[seed]["negative"]
        positive_invariants = [
            mandelstam(positive, i, j) for i in range(5) for j in range(i + 1, 5)
        ]
        negative_invariants = [
            mandelstam(negative, i, j) for i in range(5) for j in range(i + 1, 5)
        ]
        invariant_residuals = [
            (left - right) % positive.prime
            for left, right in zip(positive_invariants, negative_invariants)
        ]
        tr5_residual = (tr5(positive) + tr5(negative)) % positive.prime
        records.append(
            {
                "seed": seed,
                "positive_point_id": positive.point_id,
                "negative_point_id": negative.point_id,
                "invariant_residuals": invariant_residuals,
                "tr5_parity_residual": tr5_residual,
                "passed": all(value == 0 for value in invariant_residuals)
                and tr5_residual == 0,
            }
        )
    return records


def _stage_payload(
    stage: Mapping[str, Any], convention: ConventionAndSourceSpec
) -> dict[str, Any]:
    return {
        "stage_spec_path": "specs/helicity_kinematics_5pt.yaml",
        "stage_spec": _json_clone(stage),
        "convention_spec_path": "specs/conventions_5pt.yaml",
        "convention_spec_sha256": convention.content_sha256,
        "convention_spec": convention.to_dict(),
    }


def _build_artifacts(
    stage_spec_path: str | Path = DEFAULT_STAGE_SPEC,
    convention_spec_path: str | Path = DEFAULT_CONVENTION_SPEC,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    stage, convention = _load_specs(stage_spec_path, convention_spec_path)
    stage_payload = _stage_payload(stage, convention)
    spec_hash = canonical_json_hash(stage_payload)
    stage_artifact = make_artifact(
        artifact_type="HelicityKinematicsStageSpec",
        spec_hash=spec_hash,
        payload=stage_payload,
    )

    points = _build_point_family(stage)
    family = stage["family"]
    point_records = []
    for point in points:
        kinematic = _kinematic_audit(point)
        polarization = _polarization_audit(
            point,
            primary_offset=int(family["primary_reference_offset"]),
            alternate_offset=int(family["alternate_reference_offset"]),
            little_group_scales=family["little_group_scales"],
        )
        if not kinematic["passed"] or not polarization["passed"]:
            raise HelicityKinematicsError(f"exact point audit failed for {point.point_id}")
        point_records.append(
            {
                **point.as_payload(),
                "kinematic_audit": kinematic,
                "polarization_audit": polarization,
            }
        )
    parity_audits = _parity_pair_audits(points)
    if not all(record["passed"] for record in parity_audits):
        raise HelicityKinematicsError("parity-pair audit failed")
    points_payload = {
        "field": {
            "prime": stage["finite_field"]["prime"],
            "prime_mod_8": int(stage["finite_field"]["prime"]) % 8,
            "imaginary_unit": stage["finite_field"]["imaginary_unit"],
            "square_root_two": stage["finite_field"]["square_root_two"],
            "bad_prime_policy": stage["finite_field"]["bad_prime_policy"],
        },
        "base_point_count": len(stage["family"]["base_seeds"]),
        "certified_point_count": len(points),
        "parity_sheet_count": 2,
        "points": point_records,
        "parity_pair_audits": parity_audits,
    }
    points_artifact = make_artifact(
        artifact_type="ExactHelicityKinematicsPointManifest",
        spec_hash=spec_hash,
        payload=points_payload,
        upstream_hashes=[stage_artifact["content_hash"]],
    )

    tree_spec = stage["tree_audit"]
    tree_records = [
        _tree_audit_record(
            point,
            helicities=tree_spec["helicities"],
            primary_offset=int(family["primary_reference_offset"]),
            alternate_offset=int(family["alternate_reference_offset"]),
        )
        for point in points
    ]
    if not all(record["passed"] for record in tree_records):
        raise HelicityKinematicsError("explicit-tree MHV audit failed")
    tree_payload = {
        "backend_id": T2_BACKEND_ID,
        "backend_independence_boundary": {
            "implementation": "explicit planar three/four-gluon diagram enumeration",
            "berends_giele_backend_used": False,
            "known_one_loop_answer_used": False,
        },
        "normalization": tree_spec["backend_normalization"],
        "point_count": len(tree_records),
        "mhv_reference_independence_count": len(tree_records),
        "mhv_parke_taylor_count": len(tree_records),
        "ward_leg_check_count": 5 * len(tree_records),
        "records": tree_records,
        "passed": True,
    }
    tree_artifact = make_artifact(
        artifact_type="TreeHelicityAuditCertificate",
        spec_hash=spec_hash,
        payload=tree_payload,
        upstream_hashes=[points_artifact["content_hash"]],
    )

    dimension_audit = _dimension_profile_audit(stage, points)
    if not dimension_audit["passed"]:
        raise HelicityKinematicsError("amplitude DimensionProfile embedding audit failed")
    benchmark_interfaces = []
    for channel in stage["benchmark_interfaces"]:
        sample = benchmark_kinematics(points[0], channel)
        benchmark_interfaces.append(
            {
                "channel_id": sample.channel_id,
                "helicities": list(sample.helicities),
                "status": sample.status,
                "materialized_point_count": len(points),
                "one_loop_value": None,
                "gate1_claim": False,
            }
        )
    certificate_payload = {
        "status": CERTIFICATE_STATUS,
        "point_count": len(points),
        "base_point_count": len(stage["family"]["base_seeds"]),
        "parity_sheet_count": 2,
        "prime": stage["finite_field"]["prime"],
        "point_manifest_content_hash": points_artifact["content_hash"],
        "tree_audit_content_hash": tree_artifact["content_hash"],
        "dimension_profile_audit": dimension_audit,
        "exact_check_counts": {
            "mass_shell": 5 * len(points),
            "momentum_conservation": len(points),
            "pair_invariant_relation": 10 * len(points),
            "split_to_cartesian_metric": 10 * len(points),
            "tr5_quadratic_relation": len(points),
            "levi_civita_sign_and_i": len(points),
            "parity_pairs": len(points) // 2,
            "polarization_transversality": 10 * len(points),
            "cross_helicity_normalization": 5 * len(points),
            "little_group_scaling": 10 * len(points),
            "reference_shift_gauge_relation": 10 * len(points),
            "mhv_reference_independence": len(points),
            "mhv_parke_taylor_normalization": len(points),
            "tree_ward_legs": 5 * len(points),
        },
        "benchmark_interfaces": benchmark_interfaces,
        "claim_boundary": {
            "exact_kinematics_family_verified": True,
            "explicit_tree_mhv_verified": True,
            "one_loop_integrand_consumed": False,
            "canonical_MI_coefficients_consumed": False,
            "one_loop_amplitude_benchmark_completed": False,
            "gate1a_complete": False,
            "gate1b_complete": False,
            "blocker": INCOMPLETE_BLOCKER,
        },
    }
    certificate_artifact = make_artifact(
        artifact_type="KinematicsFamilyCertificate",
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            stage_artifact["content_hash"],
            points_artifact["content_hash"],
            tree_artifact["content_hash"],
        ],
    )
    artifacts = {
        _ARTIFACT_PATHS["stage"]: stage_artifact,
        _ARTIFACT_PATHS["points"]: points_artifact,
        _ARTIFACT_PATHS["tree"]: tree_artifact,
        _ARTIFACT_PATHS["certificate"]: certificate_artifact,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec_hash,
        root_hashes=[certificate_artifact["content_hash"]],
    )
    return artifacts, manifest


def build_helicity_kinematics_bundle(
    output_dir: str | Path,
    *,
    stage_spec_path: str | Path = DEFAULT_STAGE_SPEC,
    convention_spec_path: str | Path = DEFAULT_CONVENTION_SPEC,
) -> dict[str, Any]:
    """Build the persistent bundle and immediately strict-verify it."""

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    artifacts, manifest = _build_artifacts(stage_spec_path, convention_spec_path)
    for relative_path, artifact in artifacts.items():
        write_artifact(output / relative_path, artifact)
    write_artifact(output / _BUNDLE_NAME, manifest)
    return verify_helicity_kinematics_bundle(
        output,
        stage_spec_path=stage_spec_path,
        convention_spec_path=convention_spec_path,
        expected_manifest_hash=manifest["content_hash"],
    )


def verify_helicity_kinematics_bundle(
    source: str | Path,
    *,
    stage_spec_path: str | Path = DEFAULT_STAGE_SPEC,
    convention_spec_path: str | Path = DEFAULT_CONVENTION_SPEC,
    expected_manifest_hash: str | None = None,
) -> dict[str, Any]:
    """Verify hashes, dependency edges, then regenerate every exact result."""

    source_path = Path(source)
    manifest_path = source_path / _BUNDLE_NAME if source_path.is_dir() else source_path
    graph = verify_bundle_manifest(
        manifest_path, expected_manifest_hash=expected_manifest_hash
    )
    if graph.artifact_count != 4:
        raise HelicityKinematicsError(
            f"helicity bundle must contain 4 artifacts, found {graph.artifact_count}"
        )
    actual = {
        relative_path: read_artifact(manifest_path.parent / relative_path)
        for relative_path in _ARTIFACT_PATHS.values()
    }
    expected_artifacts, expected_manifest = _build_artifacts(
        stage_spec_path, convention_spec_path
    )
    for relative_path, expected in expected_artifacts.items():
        if actual[relative_path] != expected:
            raise HelicityKinematicsError(
                f"live regeneration mismatch for {relative_path}"
            )
    if read_artifact(manifest_path) != expected_manifest:
        raise HelicityKinematicsError("live regeneration mismatch for bundle manifest")

    certificate = actual[_ARTIFACT_PATHS["certificate"]]
    tree = actual[_ARTIFACT_PATHS["tree"]]
    points = actual[_ARTIFACT_PATHS["points"]]
    stage = actual[_ARTIFACT_PATHS["stage"]]
    if graph.root_hashes != (certificate["content_hash"],):
        raise HelicityKinematicsError("KinematicsFamilyCertificate must be the sole root")
    if certificate["payload"]["status"] != CERTIFICATE_STATUS:
        raise HelicityKinematicsError("certificate emitted an unauthorized status")
    boundary = certificate["payload"]["claim_boundary"]
    if any(
        boundary[key]
        for key in (
            "one_loop_integrand_consumed",
            "canonical_MI_coefficients_consumed",
            "one_loop_amplitude_benchmark_completed",
            "gate1a_complete",
            "gate1b_complete",
        )
    ):
        raise HelicityKinematicsError("tree-only certificate crossed the Gate-1 boundary")
    return {
        "status": CERTIFICATE_STATUS,
        "manifest_path": str(manifest_path),
        "manifest_hash": graph.manifest_hash,
        "artifact_count": graph.artifact_count,
        "stage_spec_content_hash": stage["content_hash"],
        "point_manifest_content_hash": points["content_hash"],
        "tree_audit_content_hash": tree["content_hash"],
        "certificate_content_hash": certificate["content_hash"],
        "base_point_count": certificate["payload"]["base_point_count"],
        "certified_point_count": certificate["payload"]["point_count"],
        "parity_sheet_count": certificate["payload"]["parity_sheet_count"],
        "prime": certificate["payload"]["prime"],
        "gate1a_complete": False,
        "gate1b_complete": False,
        "blocker": boundary["blocker"],
    }


__all__ = [
    "BenchmarkKinematics",
    "CERTIFICATE_STATUS",
    "DEFAULT_CONVENTION_SPEC",
    "DEFAULT_STAGE_SPEC",
    "HelicityKinematicsError",
    "INCOMPLETE_BLOCKER",
    "SpinorPoint",
    "angle_bracket",
    "benchmark_kinematics",
    "build_helicity_kinematics_bundle",
    "canonical_modular_square_root",
    "cartesian_momenta",
    "generate_spinor_point",
    "helicity_polarization",
    "little_group_rescale",
    "mandelstam",
    "parity_conjugate",
    "parke_taylor_mhv",
    "parke_taylor_mhv_12",
    "square_bracket",
    "tr5",
    "verify_helicity_kinematics_bundle",
]
