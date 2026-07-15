"""Answer-blind Phase-3 H1--H4 validation-protocol selection.

This stage materializes only five exact rational points in complexified
five-point kinematics and two exact parity conjugates.  It evaluates no
amplitude, numerator, master-integral vector, or external target.  The five
pre-registered real physical 2->3 requests remain unmaterialized and produce
one fail-closed blocker because the repository has no source-pinned builder
that also supplies a continuous point-level Feynman +i0 path certificate.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Mapping, Sequence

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
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h1_h4_validation_protocol_selection_stage_5pt.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase3-h1-h4-validation-protocol-selection"

STAGE_ID = "5pt-phase3-h1-h4-validation-protocol-selection-v1"
STATUS = "PHASE3_H1_H4_SELECTION_FROZEN_PHYSICAL_2TO3_BLOCKED"
SELECTION_TYPE = "Phase3H1H4ValidationProtocolSelection"
BLOCKER_TYPE = "Phase3H1H4ValidationProtocolPhysicalBlocker"
BUNDLE_TYPE = "Phase3H1H4ValidationProtocolSelectionBundle"
CLEAN_REPLAY_TYPE = "Phase3H1H4ValidationProtocolSelectionCleanReplay"

SELECTION_PATH = "specs/phase3_h1_h4_validation_protocol_selection_5pt.yaml"
SELECTION_RAW_SHA256 = "b597930fde488a077e55e832ca2359e4a083d908b3b8a573e17335d765a5d259"
SELECTION_CANONICAL_SHA256 = "0010c3a3946c3a6af26f15cd44c06a5d18006ac83d8fa40a33f497c34ad613dc"
DENOMINATOR_ALPHABET_SHA256 = (
    "e22da45ee5df357beaa0111d88bac82e5bfdce4c655dc513b3fecc2e7ffc43fb"
)


class Phase3H1H4ValidationProtocolSelectionError(ValueError):
    """Raised when a frozen selection, audit, or claim boundary changes."""


@dataclass(frozen=True, slots=True)
class Phase3H1H4ValidationProtocolSelectionVerification:
    bundle_sha256: str
    selection_sha256: str
    blocker_sha256: str
    clean_replay_sha256: str
    complex_generic_materialized: int
    parity_record_count: int
    physical_requests: int
    physical_materialized: int
    status: str


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(k, str) for k in value):
        raise Phase3H1H4ValidationProtocolSelectionError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H1H4ValidationProtocolSelectionError(f"{label} must be a sequence")
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise Phase3H1H4ValidationProtocolSelectionError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _source_sha256(relative_path: str) -> str:
    path = ROOT / relative_path
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise Phase3H1H4ValidationProtocolSelectionError(
            f"cannot read pinned source {relative_path}: {exc}"
        ) from exc


def _fraction_text(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def _matrix_det(matrix: Sequence[Sequence[Fraction]]) -> Fraction:
    work = [list(row) for row in matrix]
    determinant = Fraction(1)
    sign = 1
    for column in range(len(work)):
        pivot = next(
            (row for row in range(column, len(work)) if work[row][column]), None
        )
        if pivot is None:
            return Fraction(0)
        if pivot != column:
            work[column], work[pivot] = work[pivot], work[column]
            sign *= -1
        value = work[column][column]
        determinant *= value
        for row in range(column + 1, len(work)):
            scale = work[row][column] / value
            for entry in range(column, len(work)):
                work[row][entry] -= scale * work[column][entry]
    return sign * determinant


def _bracket(left: Sequence[Fraction], right: Sequence[Fraction]) -> Fraction:
    return left[0] * right[1] - left[1] * right[0]


def _sha_coordinates(label: str, seed: int) -> list[int]:
    coordinates = []
    for index in range(16):
        digest = sha256(
            f"{label}|seed={seed}|coordinate={index}".encode("utf-8")
        ).digest()
        magnitude = int.from_bytes(digest[:4], "big") % 97 + 1
        coordinates.append(magnitude if digest[4] & 1 else -magnitude)
    return coordinates


def _construct_point(record: Mapping[str, Any]) -> tuple[list[tuple[Fraction, Fraction]], list[tuple[Fraction, Fraction]]]:
    values = _sha_coordinates(str(record["label"]), int(record["seed"]))
    lambdas = [
        (Fraction(values[2 * index]), Fraction(values[2 * index + 1]))
        for index in range(5)
    ]
    tildes = [
        (Fraction(values[10 + 2 * index]), Fraction(values[11 + 2 * index]))
        for index in range(3)
    ]
    determinant = _bracket(lambdas[3], lambdas[4])
    if determinant == 0:
        raise Phase3H1H4ValidationProtocolSelectionError(
            "pre-registered first attempt has zero last-two-spinor solve determinant"
        )
    fourth: list[Fraction] = []
    fifth: list[Fraction] = []
    for dotted in range(2):
        rhs_zero = -sum(
            lambdas[index][0] * tildes[index][dotted] for index in range(3)
        )
        rhs_one = -sum(
            lambdas[index][1] * tildes[index][dotted] for index in range(3)
        )
        fourth.append(
            (rhs_zero * lambdas[4][1] - lambdas[4][0] * rhs_one)
            / determinant
        )
        fifth.append(
            (lambdas[3][0] * rhs_one - rhs_zero * lambdas[3][1])
            / determinant
        )
    tildes.extend([(fourth[0], fourth[1]), (fifth[0], fifth[1])])
    return lambdas, tildes


def _qi(value: Fraction, *, imaginary: bool = False) -> dict[str, str]:
    return {
        "re": "0" if imaginary else _fraction_text(value),
        "im": _fraction_text(value) if imaginary else "0",
    }


def _point_audit(
    point_id: str,
    lambdas: Sequence[Sequence[Fraction]],
    tildes: Sequence[Sequence[Fraction]],
    *,
    prime: int,
    parity_of: str | None = None,
) -> dict[str, Any]:
    momentum_matrices = [
        [
            [lambdas[i][a] * tildes[i][b] for b in range(2)]
            for a in range(2)
        ]
        for i in range(5)
    ]
    mass_shell = [_matrix_det(matrix) for matrix in momentum_matrices]
    momentum_sum = [
        [sum(momentum_matrices[i][a][b] for i in range(5)) for b in range(2)]
        for a in range(2)
    ]
    if any(mass_shell) or any(value for row in momentum_sum for value in row):
        raise Phase3H1H4ValidationProtocolSelectionError(
            f"{point_id}: exact masslessness or momentum conservation failed"
        )

    angles: dict[tuple[int, int], Fraction] = {}
    squares: dict[tuple[int, int], Fraction] = {}
    pair_records = []
    modular_nonzero = True
    for i in range(5):
        for j in range(i + 1, 5):
            angle = _bracket(lambdas[i], lambdas[j])
            # The frozen convention uses the reversed dotted-spinor
            # determinant so that <ij>[ji]=2*k_i.k_j.
            square = -_bracket(tildes[i], tildes[j])
            invariant = -angle * square
            if not angle or not square or not invariant:
                raise Phase3H1H4ValidationProtocolSelectionError(
                    f"{point_id}: pre-registered first attempt is nongeneric at pair {i + 1}{j + 1}"
                )
            for value in (angle, square, invariant):
                modular_nonzero &= value.numerator % prime != 0
                modular_nonzero &= value.denominator % prime != 0
            angles[(i, j)] = angle
            squares[(i, j)] = square
            pair_records.append(
                {
                    "pair": f"{i + 1}{j + 1}",
                    "angle": _fraction_text(angle),
                    "square": _fraction_text(square),
                    "s_ij": _fraction_text(invariant),
                }
            )

    def angle(i: int, j: int) -> Fraction:
        return angles[(i, j)] if i < j else -angles[(j, i)]

    def square(i: int, j: int) -> Fraction:
        return squares[(i, j)] if i < j else -squares[(j, i)]

    gram = [
        [
            Fraction(0)
            if i == j
            else angle(i, j) * square(j, i)
            for j in range(4)
        ]
        for i in range(4)
    ]
    gram_det = _matrix_det(gram)
    tr5 = (
        angle(0, 1) * square(1, 2) * angle(2, 3) * square(3, 0)
        - square(0, 1) * angle(1, 2) * square(2, 3) * angle(3, 0)
    )
    if gram_det == 0 or tr5 == 0 or not modular_nonzero:
        raise Phase3H1H4ValidationProtocolSelectionError(
            f"{point_id}: Gram/tr5/modular genericity gate failed"
        )

    four_vectors = []
    for matrix in momentum_matrices:
        energy = (matrix[0][0] + matrix[1][1]) / 2
        pz = (matrix[0][0] - matrix[1][1]) / 2
        px = (matrix[0][1] + matrix[1][0]) / 2
        py_imaginary = -(matrix[1][0] - matrix[0][1]) / 2
        four_vectors.append(
            {
                "E": _qi(energy),
                "px": _qi(px),
                "py": _qi(py_imaginary, imaginary=True),
                "pz": _qi(pz),
            }
        )
    spinors = {
        "lambda": [[_fraction_text(value) for value in row] for row in lambdas],
        "tilde_lambda": [[_fraction_text(value) for value in row] for row in tildes],
    }
    return {
        "point_id": point_id,
        "parity_of": parity_of,
        "coefficient_domain": "Q_subset_C_complexified_Minkowski",
        "real_Euclidean_claim": False,
        "real_physical_2to3_claim": False,
        "spinors": spinors,
        "spinors_sha256": canonical_json_hash(spinors),
        "four_vectors_Qi": four_vectors,
        "mass_shell_determinants": [_fraction_text(value) for value in mass_shell],
        "momentum_sum_bispinor": [
            [_fraction_text(value) for value in row] for row in momentum_sum
        ],
        "pair_letters": pair_records,
        "pair_letters_sha256": canonical_json_hash(pair_records),
        "first_four_gram": [
            [_fraction_text(value) for value in row] for row in gram
        ],
        "first_four_gram_determinant": _fraction_text(gram_det),
        "tr5_spinor_convention": _fraction_text(tr5),
        "paired_future_modular_prime": prime,
        "all_required_rational_letters_nonzero_mod_paired_prime": True,
        "first_attempt_accepted": True,
    }


def _is_prime_32(value: int) -> bool:
    if value < 2:
        return False
    for small in (2, 3, 5, 7, 11):
        if value % small == 0:
            return value == small
    odd = value - 1
    power = 0
    while odd % 2 == 0:
        power += 1
        odd //= 2
    for base in (2, 3, 5, 7, 11):
        x = pow(base, odd, value)
        if x in (1, value - 1):
            continue
        for _ in range(power - 1):
            x = x * x % value
            if x == value - 1:
                break
        else:
            return False
    return True


def _selected_primes(selection: Mapping[str, Any]) -> list[int]:
    plan = _mapping(selection["prime_selection"], "prime selection")
    forbidden = {
        int(value)
        for values in _mapping(plan["forbidden_role_sets"], "forbidden primes").values()
        for value in _sequence(values, "forbidden prime role")
    }
    derived = []
    candidate = int(plan["candidate_upper_bound_exclusive"]) - 1
    candidate -= (candidate - 1) % 8
    while len(derived) < 5:
        if candidate not in forbidden and _is_prime_32(candidate):
            derived.append(candidate)
        candidate -= 8
    selected = [int(value) for value in _sequence(plan["selected"], "selected primes")]
    if selected != derived or any(prime % 8 != 1 for prime in selected):
        raise Phase3H1H4ValidationProtocolSelectionError(
            "selected prime derivation or primality contract changed"
        )
    return selected


def _load_selection(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != SELECTION_RAW_SHA256:
        raise Phase3H1H4ValidationProtocolSelectionError("selection raw hash changed")
    value = yaml.safe_load(raw)
    if not isinstance(value, dict) or canonical_json_hash(value) != SELECTION_CANONICAL_SHA256:
        raise Phase3H1H4ValidationProtocolSelectionError(
            "selection canonical hash changed"
        )
    if value.get("selection_id") != "5pt-phase3-h1-h4-validation-protocol-selection-v1":
        raise Phase3H1H4ValidationProtocolSelectionError("foreign selection contract")
    return value


def _source_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = _mapping(spec["source_pins"], "source pins")
    read_paths = []
    for name in ("module", "script", "artifact_dag"):
        path = str(pins[f"{name}_path"])
        digest = _require_hash(pins[f"{name}_sha256"], f"{name} source hash")
        if _source_sha256(path) != digest:
            raise Phase3H1H4ValidationProtocolSelectionError(
                f"stale source pin: {name}"
            )
        read_paths.append(path)
    source_path = ROOT / str(pins["module_path"])
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    forbidden = tuple(str(item) for item in spec["read_boundary"]["forbidden_import_prefixes"])
    if any(module == prefix or module.startswith(prefix + ".") for module in imports for prefix in forbidden):
        raise Phase3H1H4ValidationProtocolSelectionError("forbidden production import found")
    if any(isinstance(node, ast.Constant) and isinstance(node.value, (float, complex)) for node in ast.walk(tree)):
        raise Phase3H1H4ValidationProtocolSelectionError(
            "production source contains a floating or complex target-like literal"
        )
    forbidden_loaded = sorted(
        module
        for module in sys.modules
        if any(module == prefix or module.startswith(prefix + ".") for prefix in forbidden)
    )
    if forbidden_loaded:
        raise Phase3H1H4ValidationProtocolSelectionError(
            f"fresh build process already loaded forbidden modules: {forbidden_loaded}"
        )
    allowlist = list(
        _sequence(
            spec["read_boundary"]["scientific_read_allowlist"],
            "scientific read allowlist",
        )
    )
    expected_allowlist = [
        "specs/phase3_h1_h4_validation_protocol_selection_stage_5pt.yaml",
        SELECTION_PATH,
        "specs/conventions_5pt.yaml",
        str(pins["module_path"]),
        str(pins["script_path"]),
        str(pins["artifact_dag_path"]),
    ]
    if allowlist != expected_allowlist:
        raise Phase3H1H4ValidationProtocolSelectionError(
            "scientific read allowlist changed"
        )
    repository_python = ROOT / ".venv/bin/python"
    if Path(sys.executable).resolve() != repository_python.resolve():
        raise Phase3H1H4ValidationProtocolSelectionError(
            "selection stage requires the repository Python interpreter"
        )
    return {
        "AST_import_count": len(imports),
        "forbidden_import_intersection": [],
        "forbidden_modules_loaded_in_build_process": [],
        "float_or_complex_numeric_literal_count": 0,
        "explicit_scientific_source_reads": read_paths,
        "scientific_read_allowlist": allowlist,
        "observed_explicit_scientific_reads": expected_allowlist,
        "observed_reads_equal_allowlist": True,
        "runtime_import_loader_and_CAS_reads_are_outside_this_explicit_scientific_input_audit": True,
        "repository_python_verified": True,
        "benchmark_verifier_source_read_in_developer_shell": True,
        "benchmark_verifier_imported_by_production_stage": False,
        "external_target_module_value_or_artifact_read": False,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    required = {
        "schema_version",
        "stage_id",
        "scope",
        "source_pins",
        "selection_binding",
        "conventions_binding",
        "read_boundary",
        "complex_point_generation",
        "function_class_prelayer",
        "analytic_comparison_prelayer",
        "denominator_factor_registry",
        "physical_blocker",
        "artifact_plan",
        "claim_boundary",
    }
    if spec.get("schema_version") != 1 or spec.get("stage_id") != STAGE_ID or set(spec) != required:
        raise Phase3H1H4ValidationProtocolSelectionError("StageSpec identity/schema changed")
    binding = _mapping(spec["selection_binding"], "selection binding")
    if (
        binding.get("path") != SELECTION_PATH
        or binding.get("raw_sha256") != SELECTION_RAW_SHA256
        or binding.get("canonical_sha256") != SELECTION_CANONICAL_SHA256
    ):
        raise Phase3H1H4ValidationProtocolSelectionError("selection binding changed")
    conventions = _mapping(spec["conventions_binding"], "conventions binding")
    convention_path = ROOT / str(conventions["path"])
    raw = convention_path.read_bytes()
    parsed = yaml.safe_load(raw)
    if (
        sha256(raw).hexdigest() != conventions.get("raw_sha256")
        or canonical_json_hash(parsed) != conventions.get("canonical_sha256")
    ):
        raise Phase3H1H4ValidationProtocolSelectionError("conventions binding changed")
    registry = _mapping(spec["denominator_factor_registry"], "factor registry")
    factors = list(_sequence(registry["factors"], "factor records"))
    if (
        registry.get("frozen_alphabet_sha256") != DENOMINATOR_ALPHABET_SHA256
        or len(factors) != 19
        or [factor.get("factor_id") for factor in factors] != [f"f{i:02d}" for i in range(1, 20)]
        or registry.get("candidate_MI_vector_frozen") is not False
        or registry.get("residue_gate_executed") is not False
        or registry.get("kinematic_reduction_cancellation_verified") is not False
    ):
        raise Phase3H1H4ValidationProtocolSelectionError("19-factor residue gate changed")
    classes = {}
    for factor in factors:
        classes.setdefault(factor["factor_class"], []).append(factor["factor_id"])
    expected = {
        "dimension": ["f01", "f02", "f03", "f04"],
        "adjacent_physical": ["f05", "f11", "f16", "f18", "f19"],
        "nonadjacent_physical": ["f06", "f08", "f09", "f12", "f14"],
        "kinematic_reduction_candidate": ["f07", "f10", "f13", "f15", "f17"],
    }
    if classes != expected:
        raise Phase3H1H4ValidationProtocolSelectionError("factor taxonomy changed")
    blocker = _mapping(spec["physical_blocker"], "physical blocker")
    if (
        blocker.get("physical_requests") != 5
        or blocker.get("physical_materialized") != 0
        or blocker.get("unique_blocker_required") is not True
        or blocker.get("H3_H4_physical_region_finite_gate") is not False
    ):
        raise Phase3H1H4ValidationProtocolSelectionError("physical fail-closed boundary changed")
    boundary = _mapping(spec["claim_boundary"], "claim boundary")
    if boundary.get("status") != STATUS or any(
        boundary.get(key) is not False
        for key in (
            "amplitude_evaluated",
            "numerator_or_Q_lift_candidate_read",
            "external_target_read",
            "MI_vector_frozen",
            "spurious_pole_cancellation_verified",
            "H3_H4_physical_region_finite_gate",
        )
    ):
        raise Phase3H1H4ValidationProtocolSelectionError("claim boundary changed")
    _source_audit(spec)


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    source = Path(path)
    try:
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H4ValidationProtocolSelectionError(
            f"cannot read StageSpec {source}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H1H4ValidationProtocolSelectionError("StageSpec must be a mapping")
    validate_stage_spec(value)
    return value


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _selection_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    selection = _load_selection(ROOT / SELECTION_PATH)
    primes = _selected_primes(selection)
    seed_plan = _mapping(selection["seed_selection"], "seed selection")
    complex_records = list(
        _sequence(seed_plan["complex_generic_records"], "complex seed records")
    )
    physical_records = list(
        _sequence(seed_plan["physical_2to3_request_records"], "physical seed records")
    )
    if len(complex_records) != 5 or len(physical_records) != 5:
        raise Phase3H1H4ValidationProtocolSelectionError("request count changed")
    all_seeds = []
    for record in [*complex_records, *physical_records]:
        label = str(record["label"])
        digest = sha256(label.encode("utf-8"))
        first = int.from_bytes(digest.digest()[:8], "big")
        seed = first % 2_147_483_647
        if (
            digest.hexdigest() != record["label_sha256"]
            or first != record["first_64_bits_unsigned"]
            or seed != record["seed"]
        ):
            raise Phase3H1H4ValidationProtocolSelectionError("SHA seed derivation changed")
        all_seeds.append(seed)
    forbidden_seeds = {
        int(value)
        for values in _mapping(seed_plan["forbidden_numeric_role_sets"], "forbidden seeds").values()
        for value in _sequence(values, "forbidden seed role")
    }
    if len(set(all_seeds)) != 10 or set(all_seeds) & forbidden_seeds:
        raise Phase3H1H4ValidationProtocolSelectionError("seed disjointness changed")

    points = []
    raw_points = []
    for index, (record, prime) in enumerate(zip(complex_records, primes)):
        lambdas, tildes = _construct_point(record)
        raw_points.append((lambdas, tildes))
        points.append(
            _point_audit(
                f"complex_generic_{index}", lambdas, tildes, prime=prime
            )
        )
    parity_records = []
    for pair_index in range(2):
        lambdas, tildes = raw_points[pair_index]
        parity = _point_audit(
            f"complex_generic_{pair_index}_parity_conjugate",
            tildes,
            lambdas,
            prime=primes[pair_index],
            parity_of=f"complex_generic_{pair_index}",
        )
        original = points[pair_index]
        original_s = [row["s_ij"] for row in original["pair_letters"]]
        parity_s = [row["s_ij"] for row in parity["pair_letters"]]
        if (
            original_s != parity_s
            or Fraction(parity["tr5_spinor_convention"])
            != -Fraction(original["tr5_spinor_convention"])
            or parity["first_four_gram_determinant"]
            != original["first_four_gram_determinant"]
        ):
            raise Phase3H1H4ValidationProtocolSelectionError(
                "exact parity relation failed"
            )
        parity_records.append(parity)

    read_boundary = dict(spec["read_boundary"])
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "selection_contract": {
            "path": SELECTION_PATH,
            "raw_sha256": SELECTION_RAW_SHA256,
            "canonical_sha256": SELECTION_CANONICAL_SHA256,
            "frozen_before_point_construction": True,
            "result_dependent_reselection": False,
        },
        "source_and_read_audit": _source_audit(spec),
        "unread_boundary": {
            "benchmark_verifier_source_read_in_developer_shell": True,
            "external_target_module_read": False,
            "external_target_value_read": False,
            "external_target_artifact_read": False,
            "Q_lift_candidate_map_read": False,
            "Kira_module_or_output_read": False,
            "production_forbidden_import_prefix_count": len(
                read_boundary["forbidden_import_prefixes"]
            ),
        },
        "prime_seed_audit": {
            "primes": primes,
            "all_primes_prime_and_1_mod_8": True,
            "selected_primes_disjoint_from_reconstruction_validation_Kira_and_StageS": True,
            "complex_seeds": [record["seed"] for record in complex_records],
            "physical_request_seeds": [record["seed"] for record in physical_records],
            "all_ten_seeds_pairwise_distinct_and_role_disjoint": True,
            "maximum_generation_attempts_per_request": 1,
            "retry_replacement_or_adaptive_selection": False,
        },
        "helicity_scope": selection["request_matrix"]["helicity_order"],
        "complex_generic_quota": {
            "requested": 5,
            "materialized": 5,
            "coefficient_domain": "Q_subset_C",
            "real_Euclidean_claim": False,
            "physical_2to3_claim": False,
            "base_points": points,
            "base_points_sha256": canonical_json_hash(points),
        },
        "parity_quota": {
            "requested_pairs": 2,
            "materialized_pairs": 2,
            "evaluation_record_count": 2,
            "total_complex_evaluation_records_including_base_points": 7,
            "records": parity_records,
            "all_pair_invariants_and_Gram_preserved": True,
            "tr5_sign_flipped": True,
        },
        "physical_2to3_quota": {
            "requested": 5,
            "materialized": 0,
            "request_ids": [
                f"physical_2to3_request_{index}" for index in range(5)
            ],
            "request_seeds": [record["seed"] for record in physical_records],
            "complex_generic_points_count_toward_physical_quota": False,
            "H3_H4_physical_region_finite_gate": False,
        },
        "function_class_prelayer": spec["function_class_prelayer"],
        "analytic_comparison_prelayer": spec["analytic_comparison_prelayer"],
        "denominator_factor_registry": spec["denominator_factor_registry"],
        "amplitude_numerator_MI_or_external_target_evaluated": False,
        "claim_boundary": spec["claim_boundary"],
    }


def _blocker_payload(spec: Mapping[str, Any], selection_sha256: str) -> dict[str, Any]:
    blocker = dict(spec["physical_blocker"])
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "blocker_id": blocker["blocker_id"],
        "selection_certificate_sha256": selection_sha256,
        "physical_requests": 5,
        "physical_materialized": 0,
        "complex_generic_points_count_toward_physical_quota": False,
        "H3_H4_physical_region_finite_gate": False,
        "reasons": blocker["reasons"],
        "required_remediation": blocker["required_remediation"],
        "remediation_implemented_or_certified_here": False,
        "retry_replacement_or_fabricated_point_permitted": False,
        "unique_blocker_for_all_five_pre_registered_requests": True,
        "external_target_module_value_or_artifact_read": False,
        "claim_boundary": spec["claim_boundary"],
    }


def _compute_artifacts(spec: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    spec_hash = stage_spec_hash(spec)
    selection = make_artifact(
        artifact_type=SELECTION_TYPE,
        spec_hash=spec_hash,
        payload=_selection_payload(spec),
    )
    blocker = make_artifact(
        artifact_type=BLOCKER_TYPE,
        spec_hash=spec_hash,
        payload=_blocker_payload(spec, selection["content_hash"]),
        upstream_hashes=[selection["content_hash"]],
    )
    bundle = make_artifact(
        artifact_type=BUNDLE_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "selection_sha256": selection["content_hash"],
            "physical_blocker_sha256": blocker["content_hash"],
            "dependency_order": [selection["content_hash"], blocker["content_hash"]],
            "complex_generic_materialized": 5,
            "parity_record_count": 2,
            "physical_requests": 5,
            "physical_materialized": 0,
            "H3_H4_physical_region_finite_gate": False,
            "external_target_module_value_or_artifact_read": False,
            "claim_boundary": spec["claim_boundary"],
        },
        upstream_hashes=[selection["content_hash"], blocker["content_hash"]],
    )
    return selection, blocker, bundle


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
                raise Phase3H1H4ValidationProtocolSelectionError(
                    f"immutable CAS conflict at {target}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return target


def build_phase3_h1_h4_validation_protocol_selection(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    selection, blocker, bundle = _compute_artifacts(spec)
    root = Path(output_root)
    for artifact in (selection, blocker, bundle):
        _atomic_store(root, artifact)
    return {
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "selection_sha256": selection["content_hash"],
        "blocker_sha256": blocker["content_hash"],
        "bundle_sha256": bundle["content_hash"],
        "complex_generic_materialized": 5,
        "parity_record_count": 2,
        "physical_requests": 5,
        "physical_materialized": 0,
    }


def verify_phase3_h1_h4_validation_protocol_selection(
    bundle_sha256: str,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Phase3H1H4ValidationProtocolSelectionVerification:
    _require_hash(bundle_sha256, "bundle hash")
    spec = load_stage_spec(spec_path)
    root = Path(output_root)
    try:
        stored_bundle = read_artifact(
            root / BUNDLE_TYPE / f"{bundle_sha256}.json",
            expected_content_hash=bundle_sha256,
        )
        selection_hash = stored_bundle["payload"]["selection_sha256"]
        blocker_hash = stored_bundle["payload"]["physical_blocker_sha256"]
        stored_selection = read_artifact(
            root / SELECTION_TYPE / f"{selection_hash}.json",
            expected_content_hash=selection_hash,
        )
        stored_blocker = read_artifact(
            root / BLOCKER_TYPE / f"{blocker_hash}.json",
            expected_content_hash=blocker_hash,
        )
    except (ArtifactValidationError, OSError, KeyError) as exc:
        raise Phase3H1H4ValidationProtocolSelectionError(
            f"cannot read stored selection bundle: {exc}"
        ) from exc
    live_selection, live_blocker, live_bundle = _compute_artifacts(spec)
    for label, stored, live in (
        ("selection", stored_selection, live_selection),
        ("blocker", stored_blocker, live_blocker),
        ("bundle", stored_bundle, live_bundle),
    ):
        if canonical_json_bytes(stored) != canonical_json_bytes(live):
            raise Phase3H1H4ValidationProtocolSelectionError(
                f"stored {label} differs from strict live replay"
            )
    replay = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "bundle_sha256": bundle_sha256,
            "selection_sha256": selection_hash,
            "blocker_sha256": blocker_hash,
            "byte_identical_live_scientific_rebuild": True,
            "complex_generic_materialized": 5,
            "parity_record_count": 2,
            "physical_requests": 5,
            "physical_materialized": 0,
            "H3_H4_physical_region_finite_gate": False,
            "external_target_module_value_or_artifact_read": False,
        },
        upstream_hashes=[bundle_sha256, selection_hash, blocker_hash],
    )
    _atomic_store(root, replay)
    return Phase3H1H4ValidationProtocolSelectionVerification(
        bundle_sha256=bundle_sha256,
        selection_sha256=selection_hash,
        blocker_sha256=blocker_hash,
        clean_replay_sha256=replay["content_hash"],
        complex_generic_materialized=5,
        parity_record_count=2,
        physical_requests=5,
        physical_materialized=0,
        status=STATUS,
    )
