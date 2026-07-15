"""Answer-blind Stage-S four-dimensional scalarization inventory.

This stage reads the frozen residual-support descriptor dictionary in its
committed order, partitions every descriptor by the unresolved zero-tree
component, and compiles each raw tensor/route signature pair to an exact
``GF(1000273)[Y1,...,Y5]`` polynomial at one pre-registered positive-helicity
point.  It deliberately implements the small polynomial map here: importing
the legacy formula-shaped polynomial module would cross the known-formula
boundary.

Only canonical kernel direction zero is opened for the downstream diagnostic.
No IBP, scaleless rule, LSZ prescription, integration identity, validation row,
or known numerator is read or applied.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
from math import gcd
import os
from pathlib import Path
import tempfile
from typing import Any, Iterable, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from . import helicity_kinematics as helicity
from .stage04i.finite_field import FFOps, Vector


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/stage_s_4d_scalarization_inventory_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/stage-s-4d-scalarization-inventory"

STAGE_ID = "5pt-stage-s-4d-scalarization-inventory-v1"
STATUS = "S_4D_SCALARIZATION_INVENTORY_READY_IBP_AND_OFFSHELL_PENDING"
BLOCKED_STATUS = "S_4D_SCALARIZATION_FIXED_PROFILE_BLOCKED"

DESCRIPTOR_SCHEMA_ID = "FB-RSC-PHYSICAL-SOURCE-v1"
DESCRIPTOR_CHUNK_TYPE = "FullBasisPhysicalSourceDescriptorChunk"
DIRECTION_SUPPORT_CHUNK_TYPE = "FullBasisResidualDirectionSupportChunk"

PROFILE_TYPE = "StageS4DAllPlusProfile"
TENSOR_CHUNK_TYPE = "StageS4DTensorSignatureChunk"
TENSOR_DICTIONARY_TYPE = "StageS4DTensorSignatureDictionary"
ROUTE_DICTIONARY_TYPE = "StageS4DRouteSquareSignatureDictionary"
POLYNOMIAL_CHUNK_TYPE = "StageS4DScalarPolynomialCacheChunk"
POLYNOMIAL_CACHE_TYPE = "StageS4DScalarPolynomialCache"
DESCRIPTOR_INVENTORY_TYPE = "StageS4DDescriptorScalarizationInventory"
DIRECTION0_INVENTORY_TYPE = "StageS4DDirectionZeroScalarizationInventory"
CERTIFICATE_TYPE = "StageS4DScalarizationInventoryCertificate"
CLEAN_REPLAY_TYPE = "StageS4DScalarizationInventoryCleanReplay"
BLOCKER_TYPE = "StageS4DScalarizationInventoryBlocker"

DIRECT_STATUS = "DIRECT_4D_SCALARIZATION_AVAILABLE"
ZERO_TREE_BLOCKED_STATUS = "ZERO_TREE_REGULATED_OFFSHELL_LSZ_REQUIRED"

TENSOR_SIGNATURE_SCHEMA = "STAGE-S-4D-TENSOR-SIGNATURE-v1"
ROUTE_SIGNATURE_SCHEMA = "STAGE-S-4D-ROUTE-SQUARE-SIGNATURE-v1"
COMBINATION_SCHEMA = "STAGE-S-4D-TENSOR-ROUTE-COMBINATION-v1"

CATEGORIES = (
    "REGULAR",
    "FORMAL_EXTERNAL_GRAPH",
    "CONTACT_GENERATED_EXTERNAL_BUBBLE",
    "CONTACT_GENERATED_TADPOLE",
    "CONTACT_GENERATED_ZERO_DENOMINATOR",
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

Exponent = tuple[int, int, int, int, int]
Polynomial = tuple[tuple[Exponent, int], ...]
ZERO_EXPONENT: Exponent = (0, 0, 0, 0, 0)


class StageS4DScalarizationInventoryError(ValueError):
    """A Stage-S spec, lineage, polynomial, or CAS invariant failed."""


class _FixedProfileScientificBlocker(Exception):
    def __init__(self, reason_code: str, evidence: Mapping[str, Any]):
        super().__init__(reason_code)
        self.reason_code = reason_code
        self.evidence = dict(evidence)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise StageS4DScalarizationInventoryError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageS4DScalarizationInventoryError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise StageS4DScalarizationInventoryError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        type(value) is not str
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise StageS4DScalarizationInventoryError(
            f"{label} must be a lowercase SHA-256 digest"
        )
    return value


def _file_sha256(path: Path) -> str:
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise StageS4DScalarizationInventoryError(
            f"cannot hash pinned file {path}: {exc}"
        ) from exc


def _is_prime(value: int) -> bool:
    if type(value) is not int or value < 2:
        return False
    if value % 2 == 0:
        return value == 2
    divisor = 3
    while divisor * divisor <= value:
        if value % divisor == 0:
            return False
        divisor += 2
    return True


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("execution")
    return canonical_json_hash(scientific)


def _assert_production_source_boundary(spec: Mapping[str, Any]) -> None:
    pins = _mapping(spec["source_pins"], "source pins")
    source_path = ROOT / pins["module_path"]
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    imports: list[str] = []
    calls: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.append(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.append(node.func.attr)
    forbidden_imports = tuple(pins["forbidden_production_imports"])
    if any(
        module == forbidden or module.endswith(f".{forbidden.split('.')[-1]}")
        for module in imports
        for forbidden in forbidden_imports
    ):
        raise StageS4DScalarizationInventoryError(
            "production module crossed the known-formula/reduction import boundary"
        )
    forbidden_calls = {
        "solve_affine_mod",
        "solve_affine_multi_rhs_mod",
        "rational_reconstruct",
        "chinese_remainder",
        "verify_sealed_validation",
        "build_sealed_validation",
        "current_formula_master_polynomials",
        "run_kira",
        "run_fire",
    }
    if forbidden_calls.intersection(calls):
        raise StageS4DScalarizationInventoryError(
            "production module contains a forbidden solve/validation/reduction call"
        )


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_regular_map",
            "upstream_residual_support",
            "upstream_Q_Dspin_lift",
            "upstream_sealed_validation",
            "pre_registered_4D_all_plus_profile",
            "descriptor_partition",
            "signature_and_polynomial_inventory",
            "direction0_inventory",
            "artifact_plan",
            "execution",
            "claim_boundary",
        },
        "Stage-S scalarization StageSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != STAGE_ID:
        raise StageS4DScalarizationInventoryError("Stage-S identity changed")

    pins = _mapping(spec["source_pins"], "source pins")
    _exact_keys(
        pins,
        {
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "helicity_kinematics_path",
            "helicity_kinematics_sha256",
            "finite_field_path",
            "finite_field_sha256",
            "stage04i_package_path",
            "stage04i_package_sha256",
            "residual_support_module_path",
            "residual_support_module_sha256",
            "forbidden_production_imports",
        },
        "source pins",
    )
    for key in (
        "module",
        "script",
        "artifact_dag",
        "helicity_kinematics",
        "finite_field",
        "stage04i_package",
        "residual_support_module",
    ):
        relative = pins[f"{key}_path"]
        if (
            type(relative) is not str
            or Path(relative).is_absolute()
            or ".." in Path(relative).parts
            or _file_sha256(ROOT / relative) != pins[f"{key}_sha256"]
        ):
            raise StageS4DScalarizationInventoryError(f"source pin {key} changed")
    if list(pins["forbidden_production_imports"]) != [
        "autobcj_minireplay.integrand_polynomial",
        "autobcj_minireplay.current_formula",
        "autobcj_minireplay.full_q_space",
        "autobcj_minireplay.stage04i.analytic_triple",
        "autobcj_minireplay.legacy_q_data",
        "autobcj_minireplay.integrand_reduction_bridge",
        "autobcj_minireplay.all_plus_benchmark",
        "autobcj_minireplay.dynamic_kira",
    ]:
        raise StageS4DScalarizationInventoryError("forbidden import list changed")

    for label in (
        "upstream_regular_map",
        "upstream_residual_support",
        "upstream_Q_Dspin_lift",
        "upstream_sealed_validation",
    ):
        upstream = _mapping(spec[label], label)
        for key, value in upstream.items():
            if key.endswith("sha256"):
                _require_hash(value, f"{label}.{key}")
        path = upstream["stage_spec_path"]
        if (
            type(path) is not str
            or Path(path).is_absolute()
            or ".." in Path(path).parts
            or _file_sha256(ROOT / path) != upstream["stage_spec_raw_sha256"]
        ):
            raise StageS4DScalarizationInventoryError(
                f"{label} StageSpec raw pin changed"
            )

    residual = spec["upstream_residual_support"]
    if (
        residual["descriptor_ordered_chunk_count"] != 389
        or residual["direction0_support_ordered_chunk_count"] != 5
        or len(residual["direction0_support_chunk_sha256s"]) != 5
        or canonical_json_hash(residual["direction0_support_chunk_sha256s"])
        != residual["direction0_support_chunk_sha256s_sha256"]
    ):
        raise StageS4DScalarizationInventoryError("residual chunk closure changed")

    profile = _mapping(
        spec["pre_registered_4D_all_plus_profile"], "all-plus profile"
    )
    prime = profile["prime"]
    forbidden_primes = {
        *profile["forbidden_reconstruction_primes"],
        *profile["forbidden_structural_rank_audit_primes"],
        *profile["forbidden_sealed_validation_primes"],
    }
    if (
        profile["profile_id"]
        != "GF1000273_seed73100273_positive_all_plus_reference_plus_1"
        or prime != 1_000_273
        or not _is_prime(prime)
        or prime % 8 != 1
        or prime in forbidden_primes
        or profile["seed"] != 73_100_273
        or profile["spin_dimension"] != 4
        or profile["parity_sheet"] != "positive"
        or profile["helicities"] != [1, 1, 1, 1, 1]
        or profile["reference_leg_rule"] != "cyclic_next_leg"
        or profile["reference_leg_pairs_one_based"]
        != [[1, 2], [2, 3], [3, 4], [4, 5], [5, 1]]
        or profile["maximum_generation_attempts"] != 1
        or profile["expected_accepted_attempt"] != 1
        or profile["no_retry_or_adaptive_prime_seed_selection"] is not True
        or profile[
            "prime_and_seed_frozen_before_sealed_or_direction0_artifact_access"
        ]
        is not True
    ):
        raise StageS4DScalarizationInventoryError(
            "pre-registered all-plus profile changed"
        )

    partition = spec["descriptor_partition"]
    if (
        partition["descriptor_schema_id"] != DESCRIPTOR_SCHEMA_ID
        or partition["direct_status"] != DIRECT_STATUS
        or partition["blocked_status"] != ZERO_TREE_BLOCKED_STATUS
        or partition["direct_descriptor_count"] != 685_295
        or partition["blocked_descriptor_count"] != 906_315
        or partition["total_descriptor_count"] != 1_591_610
        or partition[
            "direct_if_and_only_if_unresolved_zero_tree_factor_subsets_is_empty"
        ]
        is not True
        or partition[
            "blocked_if_and_only_if_unresolved_zero_tree_factor_subsets_is_nonempty"
        ]
        is not True
    ):
        raise StageS4DScalarizationInventoryError("descriptor partition changed")

    inventory = spec["signature_and_polynomial_inventory"]
    if (
        inventory["tensor_signature_component_index"] != 4
        or inventory["route_square_signature_component_index"] != 3
        or inventory["complete_dictionary_tensor_signature_count"] != 24_040
        or inventory["complete_dictionary_route_square_signature_count"] != 181
        or inventory["complete_dictionary_unique_combination_count"] != 183_160
        or inventory["direct_only_tensor_signature_count_negative_control"]
        != 12_925
        or inventory["direct_only_route_square_signature_count_negative_control"]
        != 61
        or inventory["direct_only_combination_count_negative_control"] != 70_085
        or inventory[
            "complete_dictionary_unique_combination_scalar_polynomial_term_count"
        ]
        != 3_234_420
        or inventory["maximum_scalar_polynomial_term_count_per_combination"] != 126
        or inventory["scalar_polynomial_field"] != "GF(1000273)"
        or inventory["scalar_polynomial_variables"] != ["Y1", "Y2", "Y3", "Y4", "Y5"]
        or inventory[
            "signatures_deduplicated_by_raw_canonical_components_not_polynomial_values"
        ]
        is not True
        or inventory["independent_minimal_Y_polynomial_implementation_required"]
        is not True
    ):
        raise StageS4DScalarizationInventoryError(
            "signature/polynomial inventory changed"
        )

    direction = spec["direction0_inventory"]
    if (
        direction["only_direction_index_opened"] != 0
        or direction["affine_intercept_slope_and_other_206_kernel_directions_opened"]
        is not False
        or direction["category_expanded_support_record_count"] != 16_620
        or direction["directly_scalarizable_support_record_count"] != 7_660
        or direction["zero_tree_blocked_support_record_count"] != 8_960
        or direction["direct_unique_combination_count"] != 435
        or direction["direct_preaggregation_scalar_polynomial_term_update_count"]
        != 14_200
        or direction["aggregate_scalar_exponent_map_result_pre_registered"]
        is not False
        or direction["aggregate_scalar_exponent_map_expected_nonzero_record_count"]
        is not None
        or direction["aggregate_scalar_exponent_map_expected_sha256"] is not None
        or direction["no_IBP_scaleless_LSZ_or_integration_rule_applied"] is not True
    ):
        raise StageS4DScalarizationInventoryError("direction-zero contract changed")

    artifacts = spec["artifact_plan"]
    expected_types = {
        "profile_type": PROFILE_TYPE,
        "tensor_signature_chunk_type": TENSOR_CHUNK_TYPE,
        "tensor_signature_dictionary_type": TENSOR_DICTIONARY_TYPE,
        "route_square_signature_dictionary_type": ROUTE_DICTIONARY_TYPE,
        "scalar_polynomial_cache_chunk_type": POLYNOMIAL_CHUNK_TYPE,
        "scalar_polynomial_cache_type": POLYNOMIAL_CACHE_TYPE,
        "descriptor_inventory_type": DESCRIPTOR_INVENTORY_TYPE,
        "direction0_inventory_type": DIRECTION0_INVENTORY_TYPE,
        "certificate_type": CERTIFICATE_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "blocker_type": BLOCKER_TYPE,
    }
    if any(artifacts[key] != value for key, value in expected_types.items()):
        raise StageS4DScalarizationInventoryError("artifact type plan changed")
    if (
        artifacts["tensor_signature_chunk_record_count"] != 512
        or artifacts["scalar_polynomial_cache_chunk_record_count"] != 512
        or artifacts["content_addressed_create_once"] is not True
        or artifacts[
            "strict_clean_replay_rebuilds_from_live_pinned_descriptor_chunks"
        ]
        is not True
    ):
        raise StageS4DScalarizationInventoryError("artifact partition plan changed")

    claim = spec["claim_boundary"]
    if claim != {
        "status": STATUS,
        "S_layer_opened": True,
        "S_layer_complete": False,
        "complete_descriptor_scalarization_partition_frozen": True,
        "complete_unique_tensor_route_combination_cache_frozen": True,
        "direction0_direct_scalar_exponent_map_frozen": True,
        "all_207_directions_scalarized": False,
        "current_207_dimensional_kernel_eliminated": False,
        "integration_by_parts_consumed": False,
        "scaleless_integral_rule_consumed": False,
        "regulated_offshell_or_LSZ_resolution_complete": False,
        "integration_reduction_complete": False,
        "integration_zero_claim_made": False,
        "Jacobi_determined_claim_made": False,
        "canonical_gauge_fixed_claim_made": False,
        "validation_data_consumed_to_select_parameters": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }:
        raise StageS4DScalarizationInventoryError("claim boundary changed")
    if spec["execution"] != {
        "process_count": 1,
        "thread_count": 1,
        "execution_tuning_excluded_from_scientific_hash": True,
    }:
        raise StageS4DScalarizationInventoryError("execution contract changed")
    _assert_production_source_boundary(spec)


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    source = Path(path)
    try:
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageS4DScalarizationInventoryError(
            f"cannot read Stage-S StageSpec {source}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise StageS4DScalarizationInventoryError("Stage-S StageSpec must be an object")
    validate_stage_spec(value)
    return value


def _read_typed(
    root: Path,
    artifact_type: str,
    content_hash: str,
    *,
    expected_spec_hash: str | None = None,
) -> dict[str, Any]:
    _require_hash(content_hash, f"{artifact_type} hash")
    artifact = read_artifact(
        root / artifact_type / f"{content_hash}.json",
        expected_content_hash=content_hash,
    )
    if set(artifact) != STRICT_ENVELOPE_KEYS:
        raise StageS4DScalarizationInventoryError(
            f"{artifact_type} envelope fields changed"
        )
    if artifact["artifact_type"] != artifact_type:
        raise StageS4DScalarizationInventoryError(f"foreign {artifact_type} artifact")
    if expected_spec_hash is not None and artifact["spec_hash"] != expected_spec_hash:
        raise StageS4DScalarizationInventoryError(
            f"{artifact_type} belongs to another StageSpec"
        )
    return artifact


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    content_hash = verify_artifact(artifact)
    path = root / artifact["artifact_type"] / f"{content_hash}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = canonical_json_bytes(dict(artifact)) + b"\n"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            existing = read_artifact(path, expected_content_hash=content_hash)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise StageS4DScalarizationInventoryError(
                    f"immutable Stage-S CAS conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _store_or_verify(
    root: Path,
    artifact: Mapping[str, Any],
    *,
    spec_hash: str,
    store: bool,
    verify_existing: bool,
) -> None:
    if store and verify_existing:
        raise StageS4DScalarizationInventoryError(
            "cannot store and verify a component simultaneously"
        )
    if store:
        _atomic_store(root, artifact)
    elif verify_existing:
        existing = _read_typed(
            root,
            artifact["artifact_type"],
            artifact["content_hash"],
            expected_spec_hash=spec_hash,
        )
        if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
            raise StageS4DScalarizationInventoryError(
                "stored Stage-S component differs from live pinned rebuild"
            )


def _base_upstreams(spec: Mapping[str, Any]) -> list[str]:
    regular = spec["upstream_regular_map"]
    residual = spec["upstream_residual_support"]
    qlift = spec["upstream_Q_Dspin_lift"]
    sealed = spec["upstream_sealed_validation"]
    return [
        regular["certificate_sha256"],
        regular["clean_replay_sha256"],
        residual["certificate_sha256"],
        residual["clean_replay_sha256"],
        residual["descriptor_dictionary_sha256"],
        residual["direction0_sha256"],
        qlift["manifest_sha256"],
        qlift["clean_replay_sha256"],
        sealed["batch_sha256"],
        sealed["clean_replay_sha256"],
    ]


def _freeze_json(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


def _thaw_json(value: Any) -> Any:
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


def _poly_from_terms(prime: int, terms: Iterable[tuple[Exponent, int]]) -> Polynomial:
    combined: dict[Exponent, int] = {}
    for exponent, coefficient in terms:
        if (
            type(exponent) is not tuple
            or len(exponent) != 5
            or any(type(power) is not int or power < 0 for power in exponent)
        ):
            raise StageS4DScalarizationInventoryError(
                "scalar polynomial exponent changed"
            )
        value = (combined.get(exponent, 0) + int(coefficient)) % prime
        if value:
            combined[exponent] = value
        else:
            combined.pop(exponent, None)
    return tuple(sorted(combined.items()))


def _poly_constant(prime: int, value: int) -> Polynomial:
    value %= prime
    return () if value == 0 else ((ZERO_EXPONENT, value),)


def _poly_variable(index: int) -> Polynomial:
    if not 0 <= index < 5:
        raise StageS4DScalarizationInventoryError("Y-variable index escaped 0..4")
    exponent: Exponent = tuple(  # type: ignore[assignment]
        1 if position == index else 0 for position in range(5)
    )
    return ((exponent, 1),)


def _poly_add(prime: int, left: Polynomial, right: Polynomial) -> Polynomial:
    return _poly_from_terms(prime, (*left, *right))


def _poly_scale(prime: int, polynomial: Polynomial, coefficient: int) -> Polynomial:
    coefficient %= prime
    if coefficient == 0 or not polynomial:
        return ()
    return _poly_from_terms(
        prime,
        (
            (exponent, coefficient * value)
            for exponent, value in polynomial
        ),
    )


def _poly_multiply(prime: int, left: Polynomial, right: Polynomial) -> Polynomial:
    if not left or not right:
        return ()
    return _poly_from_terms(
        prime,
        (
            (
                tuple(
                    left_power + right_power
                    for left_power, right_power in zip(left_exponent, right_exponent)
                ),  # type: ignore[arg-type]
                left_coefficient * right_coefficient,
            )
            for left_exponent, left_coefficient in left
            for right_exponent, right_coefficient in right
        ),
    )


def _poly_product(prime: int, factors: Iterable[Polynomial]) -> Polynomial:
    result = _poly_constant(prime, 1)
    for factor in factors:
        result = _poly_multiply(prime, result, factor)
    return result


def _poly_payload(polynomial: Polynomial) -> list[list[Any]]:
    return [[list(exponent), coefficient] for exponent, coefficient in polynomial]


def _poly_from_payload(prime: int, payload: Any) -> Polynomial:
    records = _sequence(payload, "scalar polynomial terms")
    terms = []
    previous: Exponent | None = None
    for raw in records:
        record = _sequence(raw, "scalar polynomial term")
        if len(record) != 2:
            raise StageS4DScalarizationInventoryError(
                "scalar polynomial term must have exponent and coefficient"
            )
        raw_exponent = _sequence(record[0], "scalar polynomial exponent")
        if len(raw_exponent) != 5:
            raise StageS4DScalarizationInventoryError(
                "scalar polynomial exponent dimension changed"
            )
        exponent: Exponent = tuple(raw_exponent)  # type: ignore[assignment]
        coefficient = record[1]
        if (
            any(type(power) is not int or power < 0 for power in exponent)
            or type(coefficient) is not int
            or not 0 < coefficient < prime
            or (previous is not None and exponent <= previous)
        ):
            raise StageS4DScalarizationInventoryError(
                "scalar polynomial terms are not canonical"
            )
        terms.append((exponent, coefficient))
        previous = exponent
    polynomial = tuple(terms)
    if _poly_payload(polynomial) != list(records):
        raise StageS4DScalarizationInventoryError(
            "scalar polynomial payload is not canonical"
        )
    return polynomial


def _solve_square_mod(
    matrix: Sequence[Sequence[int]], target: Sequence[int], prime: int
) -> tuple[int, ...]:
    size = len(matrix)
    if size != 4 or len(target) != 4 or any(len(row) != 4 for row in matrix):
        raise StageS4DScalarizationInventoryError(
            "Stage-S external Gram solve must be exactly 4x4"
        )
    work = [
        [int(entry) % prime for entry in row] + [int(rhs) % prime]
        for row, rhs in zip(matrix, target)
    ]
    for column in range(size):
        pivot = next(
            (row for row in range(column, size) if work[row][column]), None
        )
        if pivot is None:
            raise _FixedProfileScientificBlocker(
                "FIXED_ALL_PLUS_EXTERNAL_GRAM_SINGULAR",
                {"pivot_column": column},
            )
        work[column], work[pivot] = work[pivot], work[column]
        inverse = pow(work[column][column], -1, prime)
        work[column] = [value * inverse % prime for value in work[column]]
        for row in range(size):
            if row == column or work[row][column] == 0:
                continue
            factor = work[row][column]
            work[row] = [
                (value - factor * pivot_value) % prime
                for value, pivot_value in zip(work[row], work[column])
            ]
    return tuple(work[row][-1] for row in range(size))


def _determinant_mod(matrix: Sequence[Sequence[int]], prime: int) -> int:
    size = len(matrix)
    if size == 0 or any(len(row) != size for row in matrix):
        raise StageS4DScalarizationInventoryError(
            "determinant requires a nonempty square matrix"
        )
    work = [[int(value) % prime for value in row] for row in matrix]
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
class _CanonicalYCoordinates:
    ops: FFOps
    momenta: tuple[Vector, ...]

    def __post_init__(self) -> None:
        if len(self.momenta) != 5 or any(len(value) != 4 for value in self.momenta):
            raise StageS4DScalarizationInventoryError(
                "canonical Y coordinates require five four-vectors"
            )
        if self.ops.add(*self.momenta) != self.ops.zero() or any(
            self.ops.dot(value, value) for value in self.momenta
        ):
            raise StageS4DScalarizationInventoryError(
                "canonical Y coordinates require conserved massless momenta"
            )
        _solve_square_mod(self.gram, (0, 0, 0, 0), self.ops.prime)
        for index, prefix in enumerate(self.prefixes):
            if self.route_square(prefix) != _poly_variable(index):
                raise StageS4DScalarizationInventoryError(
                    "independent canonical Y route identity failed"
                )

    @property
    def basis(self) -> tuple[Vector, ...]:
        return self.momenta[:4]

    @property
    def gram(self) -> tuple[tuple[int, ...], ...]:
        return tuple(
            tuple(self.ops.dot(left, right) for right in self.basis)
            for left in self.basis
        )

    @property
    def prefixes(self) -> tuple[Vector, ...]:
        running = self.ops.zero()
        result = []
        for momentum in self.momenta:
            result.append(running)
            running = self.ops.add(running, momentum)
        return tuple(result)

    def external_coordinates(self, vector: Vector) -> tuple[int, ...]:
        rhs = tuple(self.ops.dot(momentum, vector) for momentum in self.basis)
        coefficients = _solve_square_mod(self.gram, rhs, self.ops.prime)
        reconstructed = self.ops.lincomb(zip(coefficients, self.basis))
        if reconstructed != tuple(value % self.ops.prime for value in vector):
            raise _FixedProfileScientificBlocker(
                "FIXED_ALL_PLUS_VECTOR_LEFT_EXTERNAL_4D_SPAN",
                {"vector": list(vector)},
            )
        return coefficients

    def ell_dot(self, vector: Vector) -> Polynomial:
        prime = self.ops.prime
        total: Polynomial = ()
        coefficients = self.external_coordinates(vector)
        inverse_two = pow(2, -1, prime)
        for index, coefficient in enumerate(coefficients):
            before = self.prefixes[index]
            after = self.ops.add(before, self.momenta[index])
            constant = (
                self.ops.dot(after, after) - self.ops.dot(before, before)
            ) % prime
            difference = _poly_add(
                prime,
                _poly_variable(index + 1),
                _poly_scale(prime, _poly_variable(index), -1),
            )
            difference = _poly_add(
                prime, difference, _poly_constant(prime, -constant)
            )
            total = _poly_add(
                prime,
                total,
                _poly_scale(prime, difference, coefficient * inverse_two),
            )
        return total

    def route_dot(self, vector: Vector, shift: Vector) -> Polynomial:
        return _poly_add(
            self.ops.prime,
            self.ell_dot(vector),
            _poly_constant(self.ops.prime, self.ops.dot(shift, vector)),
        )

    def route_square(self, shift: Vector) -> Polynomial:
        prime = self.ops.prime
        return _poly_add(
            prime,
            _poly_add(
                prime,
                _poly_variable(0),
                _poly_scale(prime, self.ell_dot(shift), 2),
            ),
            _poly_constant(prime, self.ops.dot(shift, shift)),
        )


@dataclass(frozen=True, slots=True)
class _Profile:
    point_payload: Mapping[str, Any]
    ops: FFOps
    momenta: tuple[Vector, ...]
    polarizations: tuple[Vector, ...]
    coordinates: _CanonicalYCoordinates
    artifact: Mapping[str, Any]


def _build_profile(spec: Mapping[str, Any], spec_hash: str) -> _Profile:
    profile = spec["pre_registered_4D_all_plus_profile"]
    prime = profile["prime"]
    # This happens before any sealed batch or direction-support artifact is
    # opened.  max_attempts=1 is a fixed sample, not a bad-point search.
    try:
        point = helicity.generate_spinor_point(
            prime=prime,
            square_root_two=profile["canonical_square_root_two"],
            imaginary_unit=profile["canonical_imaginary_unit"],
            seed=profile["seed"],
            max_attempts=profile["maximum_generation_attempts"],
        )
    except Exception as exc:
        raise _FixedProfileScientificBlocker(
            "FIXED_ALL_PLUS_SPINOR_POINT_NOT_GENERIC",
            {"exception_type": type(exc).__name__, "exception": str(exc)},
        ) from exc
    point_payload = point.as_payload()
    momenta = point.momenta
    polarizations = tuple(
        helicity.helicity_polarization(point, leg, 1, (leg + 1) % 5)
        for leg in range(5)
    )
    ops = FFOps(prime, 4)
    coordinates = _CanonicalYCoordinates(ops, momenta)
    gram = [list(row) for row in coordinates.gram]
    gram_determinant = _determinant_mod(gram, prime)
    pair_dots = [
        ops.dot(momenta[left], momenta[right])
        for left in range(5)
        for right in range(left + 1, 5)
    ]
    expected_hashes = {
        "spinor_point_payload_sha256": canonical_json_hash(dict(point_payload)),
        "lambdas_sha256": canonical_json_hash(point_payload["lambdas"]),
        "tilde_lambdas_sha256": canonical_json_hash(point_payload["tilde_lambdas"]),
        "momenta_sha256": canonical_json_hash([list(value) for value in momenta]),
        "polarizations_sha256": canonical_json_hash(
            [list(value) for value in polarizations]
        ),
        "first_four_gram_matrix_sha256": canonical_json_hash(gram),
        "ten_pair_dot_products_sha256": canonical_json_hash(pair_dots),
    }
    if (
        point.attempt != profile["expected_accepted_attempt"]
        or point.parity_sheet != profile["parity_sheet"]
        or any(expected_hashes[key] != profile[key] for key in expected_hashes)
        or gram_determinant != profile["first_four_gram_determinant_mod_prime"]
        or gram_determinant == 0
        or any(value == 0 for value in pair_dots)
        or ops.add(*momenta) != ops.zero()
        or any(ops.dot(value, value) for value in momenta)
        or any(
            ops.dot(momentum, polarization)
            for momentum, polarization in zip(momenta, polarizations)
        )
        or any(ops.dot(value, value) for value in polarizations)
    ):
        raise _FixedProfileScientificBlocker(
            "FIXED_ALL_PLUS_PROFILE_COMMITMENT_OR_GENERICITY_FAILED",
            {
                "computed_hashes": expected_hashes,
                "first_four_gram_determinant_mod_prime": gram_determinant,
                "pair_dot_products": pair_dots,
            },
        )
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "profile_id": profile["profile_id"],
        "prime": prime,
        "seed": profile["seed"],
        "accepted_attempt": point.attempt,
        "parity_sheet": point.parity_sheet,
        "helicities": list(profile["helicities"]),
        "reference_leg_pairs_one_based": profile[
            "reference_leg_pairs_one_based"
        ],
        "spinor_point_payload": dict(point_payload),
        "spinor_point_payload_sha256": expected_hashes[
            "spinor_point_payload_sha256"
        ],
        "momenta": [list(value) for value in momenta],
        "momenta_sha256": expected_hashes["momenta_sha256"],
        "positive_helicity_polarizations": [
            list(value) for value in polarizations
        ],
        "positive_helicity_polarizations_sha256": expected_hashes[
            "polarizations_sha256"
        ],
        "first_four_gram_matrix": gram,
        "first_four_gram_matrix_sha256": expected_hashes[
            "first_four_gram_matrix_sha256"
        ],
        "first_four_gram_determinant_mod_prime": gram_determinant,
        "ten_pair_dot_products": pair_dots,
        "ten_pair_dot_products_sha256": expected_hashes[
            "ten_pair_dot_products_sha256"
        ],
        "all_momenta_massless_and_conserved": True,
        "all_polarizations_null_and_transverse": True,
        "all_pair_dot_products_nonzero": True,
        "profile_frozen_before_sealed_or_direction0_artifact_access": True,
        "no_retry_or_adaptive_prime_seed_selection": True,
        "known_numerator_formula_or_benchmark_consumed": False,
        "validation_data_consumed_to_select_profile": False,
    }
    artifact = make_artifact(
        artifact_type=PROFILE_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=_base_upstreams(spec),
    )
    return _Profile(point_payload, ops, momenta, polarizations, coordinates, artifact)


def _external_shift(profile: _Profile, coefficients: Sequence[int]) -> Vector:
    if len(coefficients) != 5 or any(type(value) is not int for value in coefficients):
        raise StageS4DScalarizationInventoryError(
            "external shift must have five integer coefficients"
        )
    return profile.ops.lincomb(
        (coefficient, profile.momenta[index])
        for index, coefficient in enumerate(coefficients)
    )


def _tensor_polynomial(profile: _Profile, signature: Any) -> Polynomial:
    factors = []
    for raw in signature:
        factor = tuple(raw)
        kind = factor[0]
        if kind == "E":
            value = profile.ops.dot(
                profile.polarizations[factor[1] - 1],
                profile.polarizations[factor[2] - 1],
            )
            factors.append(_poly_constant(profile.ops.prime, value))
        elif kind == "KDOT_E":
            value = profile.ops.dot(
                _external_shift(profile, factor[2]),
                profile.polarizations[factor[1] - 1],
            )
            factors.append(_poly_constant(profile.ops.prime, value))
        elif kind == "L":
            factors.append(
                profile.coordinates.route_dot(
                    profile.polarizations[factor[1] - 1],
                    _external_shift(profile, factor[2]),
                )
            )
        else:
            raise StageS4DScalarizationInventoryError(
                f"unknown tensor factor kind {kind!r}"
            )
    return _poly_product(profile.ops.prime, factors)


def _route_polynomial(profile: _Profile, signature: Any) -> Polynomial:
    return _poly_product(
        profile.ops.prime,
        (
            profile.coordinates.route_square(_external_shift(profile, shift))
            for shift in signature
        ),
    )


@dataclass(frozen=True, slots=True)
class _FrozenInputs:
    descriptor_dictionary: Mapping[str, Any]
    direction0: Mapping[str, Any]
    direction0_records: tuple[tuple[Any, ...], ...]
    direction0_aggregate_records: tuple[tuple[Any, ...], ...]


def _load_frozen_inputs(spec: Mapping[str, Any]) -> _FrozenInputs:
    regular = spec["upstream_regular_map"]
    residual = spec["upstream_residual_support"]
    qlift = spec["upstream_Q_Dspin_lift"]
    sealed = spec["upstream_sealed_validation"]

    regular_root = (ROOT / regular["artifact_root"]).resolve(strict=True)
    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    qlift_root = (ROOT / qlift["artifact_root"]).resolve(strict=True)
    sealed_root = (ROOT / sealed["artifact_root"]).resolve(strict=True)

    map_certificate = _read_typed(
        regular_root,
        regular["certificate_type"],
        regular["certificate_sha256"],
        expected_spec_hash=regular["stage_spec_sha256"],
    )
    map_clean = _read_typed(
        regular_root,
        regular["clean_replay_type"],
        regular["clean_replay_sha256"],
        expected_spec_hash=regular["stage_spec_sha256"],
    )
    map_payload = _mapping(map_certificate["payload"], "regular map certificate")
    map_clean_payload = _mapping(map_clean["payload"], "regular map clean replay")
    if (
        map_payload.get("status")
        != "STRUCTURAL_INTEGRAND_MAP_ONLY_AWAITING_Q_LIFT_AND_BLIND_REDUCTION"
        or map_payload.get("known_numerator_or_solved_formula_consumed") is not False
        or map_payload.get("naive_41_row_S_system_consumed") is not False
        or map_payload.get("current_207_dimensional_kernel_eliminated") is not False
        or map_clean_payload.get("certificate_sha256")
        != regular["certificate_sha256"]
        or map_clean_payload.get("integration_reduction_or_zero_claim_verified")
        is not False
        or map_clean["upstream_hashes"] != [regular["certificate_sha256"]]
    ):
        raise StageS4DScalarizationInventoryError("regular map lineage changed")

    residual_certificate = _read_typed(
        residual_root,
        residual["certificate_type"],
        residual["certificate_sha256"],
        expected_spec_hash=residual["stage_spec_sha256"],
    )
    residual_clean = _read_typed(
        residual_root,
        residual["clean_replay_type"],
        residual["clean_replay_sha256"],
        expected_spec_hash=residual["stage_spec_sha256"],
    )
    residual_payload = _mapping(
        residual_certificate["payload"], "residual-support certificate"
    )
    residual_clean_payload = _mapping(
        residual_clean["payload"], "residual-support clean replay"
    )
    if (
        residual_payload.get("status") != "S_BLIND_REDUCTION_PENDING"
        or residual_payload.get("map_certificate_sha256")
        != regular["certificate_sha256"]
        or residual_payload.get("map_clean_replay_sha256")
        != regular["clean_replay_sha256"]
        or residual_payload.get("Q_Dspin_lift_manifest_sha256")
        != qlift["manifest_sha256"]
        or residual_payload.get("Q_Dspin_lift_clean_replay_sha256")
        != qlift["clean_replay_sha256"]
        or residual_payload.get("physical_descriptor_dictionary_sha256")
        != residual["descriptor_dictionary_sha256"]
        or residual_payload.get("direction_artifact_count") != 207
        or residual_payload.get("particular_vectors_consumed_for_kernel_classification")
        is not False
        or residual_payload.get("canonical_support_image_rank_over_Q") != 207
        or residual_payload.get("canonical_support_image_kernel_dimension_over_Q")
        != 0
        or residual_payload.get("direction_artifact_sha256s", [None])[0]
        != residual["direction0_sha256"]
        or residual_clean_payload.get("certificate_sha256")
        != residual["certificate_sha256"]
        or residual_clean_payload.get("all_descriptor_and_direction_support_chunks_rebuilt_byte_identical")
        is not True
        or residual_clean_payload.get("integration_or_scaleless_claim_verified")
        is not False
        or residual_clean["upstream_hashes"] != [residual["certificate_sha256"]]
    ):
        raise StageS4DScalarizationInventoryError(
            "residual-support lineage or answer-blind boundary changed"
        )

    lift_manifest = _read_typed(
        qlift_root,
        qlift["manifest_type"],
        qlift["manifest_sha256"],
        expected_spec_hash=qlift["stage_spec_sha256"],
    )
    lift_clean = _read_typed(
        qlift_root,
        qlift["clean_replay_type"],
        qlift["clean_replay_sha256"],
        expected_spec_hash=qlift["stage_spec_sha256"],
    )
    lift_payload = _mapping(lift_manifest["payload"], "Q[Dspin] lift manifest")
    lift_clean_payload = _mapping(lift_clean["payload"], "Q[Dspin] clean replay")
    rational = _mapping(lift_payload.get("rational_reconstruction"), "Q rational family")
    vector_hashes = [
        rational.get("affine_intercept_vector_sha256"),
        rational.get("affine_slope_vector_sha256"),
        *list(rational.get("canonical_kernel_vector_sha256s", [])),
    ]
    if (
        lift_payload.get("status") != "Q_DS_AFFINE_CANONICAL_GAUGE_LIFT_S_PENDING"
        or len(vector_hashes) != 209
        or canonical_json_hash(vector_hashes)
        != qlift["rational_vector_sha256_list_sha256"]
        or len(rational.get("canonical_kernel_vector_sha256s", [])) != 207
        or lift_payload.get("claim_boundary", {}).get(
            "known_numerator_formula_or_benchmark_consumed"
        )
        is not False
        or lift_clean_payload.get("lift_manifest_sha256")
        != qlift["manifest_sha256"]
        or lift_clean_payload.get("all_sparse_rational_vectors_default_live_rebuilt")
        is not True
        or lift_clean_payload.get("known_numerator_formula_or_benchmark_consumed")
        is not False
        or qlift["manifest_sha256"] not in lift_clean["upstream_hashes"]
    ):
        raise StageS4DScalarizationInventoryError("Q[Dspin] lift lineage changed")

    # Only the sealed batch and its clean replay are opened.  No job, group,
    # row, seed, or target path is constructed anywhere in this module.
    sealed_batch = _read_typed(
        sealed_root,
        sealed["batch_type"],
        sealed["batch_sha256"],
        expected_spec_hash=sealed["stage_spec_sha256"],
    )
    sealed_clean = _read_typed(
        sealed_root,
        sealed["clean_replay_type"],
        sealed["clean_replay_sha256"],
        expected_spec_hash=sealed["stage_spec_sha256"],
    )
    batch_payload = _mapping(sealed_batch["payload"], "sealed batch")
    clean_payload = _mapping(sealed_clean["payload"], "sealed clean replay")
    if (
        batch_payload.get("status") != "SEALED_VALIDATION_MBTD_PASSED_S_PENDING"
        or batch_payload.get("canonical_rational_candidate_sha256")
        != sealed["canonical_rational_candidate_sha256"]
        or batch_payload.get("Q_lift_manifest_sha256") != qlift["manifest_sha256"]
        or batch_payload.get("Q_lift_clean_replay_sha256")
        != qlift["clean_replay_sha256"]
        or batch_payload.get("job_count") != 8
        or batch_payload.get("fresh_sample_group_count") != 208
        or batch_payload.get("logical_RHS_evaluation_count") != 624
        or batch_payload.get("kernel_check_count") != 43_056
        or batch_payload.get("D_spin_12_fresh_holdout_group_count") != 104
        or batch_payload.get("all_8_jobs_passed") is not True
        or batch_payload.get("claim_boundary", {}).get(
            "validation_rows_participated_in_solve_CRT_gauge_pivot_or_bound_selection"
        )
        is not False
        or batch_payload.get("claim_boundary", {}).get(
            "known_numerator_formula_or_benchmark_consumed"
        )
        is not False
        or clean_payload.get("sealed_batch_manifest_sha256")
        != sealed["batch_sha256"]
        or clean_payload.get("stored_batch_exactly_equal_to_live_scientific_rebuild")
        is not True
        or clean_payload.get("known_numerator_formula_or_benchmark_consumed")
        is not False
        or sealed["batch_sha256"] not in sealed_clean["upstream_hashes"]
    ):
        raise StageS4DScalarizationInventoryError(
            "sealed validation root lineage changed"
        )

    descriptor_dictionary = _read_typed(
        residual_root,
        residual["descriptor_dictionary_type"],
        residual["descriptor_dictionary_sha256"],
        expected_spec_hash=residual["stage_spec_sha256"],
    )
    descriptor_payload = _mapping(
        descriptor_dictionary["payload"], "descriptor dictionary"
    )
    if (
        descriptor_payload.get("descriptor_schema_id") != DESCRIPTOR_SCHEMA_ID
        or descriptor_payload.get("physical_source_descriptor_count") != 1_591_610
        or descriptor_payload.get("ordered_chunk_count") != 389
        or descriptor_payload.get("ordered_chunk_commitments_sha256")
        != residual["descriptor_ordered_chunk_commitments_sha256"]
        or descriptor_payload.get("all_descriptor_records_replayable_from_ordered_chunks")
        is not True
        or descriptor_payload.get("integration_or_scaleless_quotient_applied")
        is not False
    ):
        raise StageS4DScalarizationInventoryError(
            "descriptor dictionary root changed"
        )

    direction0 = _read_typed(
        residual_root,
        residual["direction0_type"],
        residual["direction0_sha256"],
        expected_spec_hash=residual["stage_spec_sha256"],
    )
    records, aggregate_records = _load_direction0_support(
        spec, residual_root, direction0
    )
    return _FrozenInputs(
        descriptor_dictionary=descriptor_dictionary,
        direction0=direction0,
        direction0_records=tuple(tuple(record) for record in records),
        direction0_aggregate_records=tuple(
            tuple(record) for record in aggregate_records
        ),
    )


def _load_direction0_support(
    spec: Mapping[str, Any],
    residual_root: Path,
    direction0: Mapping[str, Any],
) -> tuple[list[list[Any]], list[list[Any]]]:
    residual = spec["upstream_residual_support"]
    payload = _mapping(direction0["payload"], "direction-zero payload")
    chunk_root = _mapping(
        payload.get("category_expanded_support_ordered_chunks"),
        "direction-zero chunk root",
    )
    commitments = list(
        _sequence(chunk_root.get("ordered_chunk_commitments"), "direction chunks")
    )
    expected_hashes = residual["direction0_support_chunk_sha256s"]
    if (
        payload.get("direction_index") != 0
        or payload.get("status") != "S_BLIND_REDUCTION_PENDING"
        or payload.get("particular_vector_consumed") is not False
        or payload.get("IBP_scaleless_or_integration_rule_consumed") is not False
        or payload.get("direction_integrates_to_zero_claim") is not False
        or payload.get("current_207_dimensional_kernel_eliminated") is not False
        or payload.get("category_expanded_support_record_count") != 16_620
        or chunk_root.get("ordered_chunk_count") != 5
        or chunk_root.get("ordered_chunk_commitments_sha256")
        != residual["direction0_support_ordered_chunk_commitments_sha256"]
        or [record.get("chunk_sha256") for record in commitments] != expected_hashes
    ):
        raise StageS4DScalarizationInventoryError(
            "direction-zero root or chunk order changed"
        )
    records: list[list[Any]] = []
    for chunk_index, commitment in enumerate(commitments):
        _exact_keys(
            _mapping(commitment, "direction chunk commitment"),
            {
                "chunk_index",
                "record_offset",
                "record_count",
                "records_sha256",
                "chunk_sha256",
            },
            "direction chunk commitment",
        )
        chunk = _read_typed(
            residual_root,
            DIRECTION_SUPPORT_CHUNK_TYPE,
            commitment["chunk_sha256"],
            expected_spec_hash=residual["stage_spec_sha256"],
        )
        chunk_payload = _mapping(chunk["payload"], "direction support chunk")
        chunk_records = list(_sequence(chunk_payload.get("records"), "support records"))
        if (
            commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != len(records)
            or commitment["record_count"] != len(chunk_records)
            or commitment["records_sha256"] != canonical_json_hash(chunk_records)
            or chunk_payload.get("chunk_index") != chunk_index
            or chunk_payload.get("record_offset") != len(records)
            or chunk_payload.get("record_count") != len(chunk_records)
            or chunk_payload.get("records_sha256") != canonical_json_hash(chunk_records)
            or chunk_payload.get("direction_index") != 0
            or chunk_payload.get("support_kind")
            != "CATEGORY_EXPANDED_PHYSICAL_SUPPORT"
        ):
            raise StageS4DScalarizationInventoryError(
                "direction-zero support chunk partition changed"
            )
        records.extend(chunk_records)
    previous: tuple[int, str] | None = None
    aggregate: dict[str, Fraction] = {}
    category_records: dict[int, list[list[Any]]] = {index: [] for index in range(5)}
    for raw in records:
        record = list(_sequence(raw, "direction-zero support record"))
        if len(record) != 4:
            raise StageS4DScalarizationInventoryError(
                "direction-zero support record width changed"
            )
        category, descriptor_hash, numerator, denominator = record
        _require_hash(descriptor_hash, "direction-zero descriptor")
        key = (category, descriptor_hash)
        if (
            type(category) is not int
            or not 0 <= category < 5
            or type(numerator) is not int
            or numerator == 0
            or type(denominator) is not int
            or denominator <= 0
            or gcd(abs(numerator), denominator) != 1
            or (previous is not None and key <= previous)
        ):
            raise StageS4DScalarizationInventoryError(
                "direction-zero support record is not canonical"
            )
        category_records[category].append([descriptor_hash, numerator, denominator])
        value = aggregate.get(descriptor_hash, Fraction(0)) + Fraction(
            numerator, denominator
        )
        if value:
            aggregate[descriptor_hash] = value
        else:
            aggregate.pop(descriptor_hash, None)
        previous = key
    aggregate_records = [
        [descriptor_hash, value.numerator, value.denominator]
        for descriptor_hash, value in sorted(aggregate.items())
    ]
    summaries = payload.get("category_support")
    if (
        len(records) != 16_620
        or canonical_json_hash(records)
        != payload.get("category_expanded_support_sha256")
        or len(aggregate_records)
        != payload.get("nonzero_aggregate_physical_support_count")
        or canonical_json_hash(aggregate_records)
        != payload.get("aggregate_physical_support_sha256")
        or len(summaries) != 5
    ):
        raise StageS4DScalarizationInventoryError(
            "direction-zero complete or aggregate support changed"
        )
    offset = 0
    for category, summary in enumerate(summaries):
        expected = category_records[category]
        if (
            summary["category"] != CATEGORIES[category]
            or summary["contiguous_category_expanded_support_start"] != offset
            or summary["contiguous_category_expanded_support_count"] != len(expected)
            or summary["nonzero_physical_descriptor_count"] != len(expected)
            or summary["aggregate_category_support_sha256"]
            != canonical_json_hash(expected)
        ):
            raise StageS4DScalarizationInventoryError(
                "direction-zero category support changed"
            )
        offset += len(expected)
    return records, aggregate_records


def _validate_descriptor_components(components: Any) -> list[Any]:
    values = list(_sequence(components, "physical descriptor components"))
    if len(values) != 6:
        raise StageS4DScalarizationInventoryError(
            "physical descriptor must have six components"
        )
    powers, inverse_trees, zero_trees, route_squares, tensors, s_factors = values
    if (
        not isinstance(powers, list)
        or len(powers) != 5
        or any(type(value) is not int for value in powers)
    ):
        raise StageS4DScalarizationInventoryError(
            "descriptor denominator powers changed"
        )
    for label, factors, allowed_lengths in (
        ("nonzero tree", inverse_trees, {2}),
        ("zero tree", zero_trees, {0, 1}),
    ):
        if not isinstance(factors, list) or factors != sorted(factors):
            raise StageS4DScalarizationInventoryError(
                f"descriptor {label} factors are not ordered"
            )
        for factor in factors:
            if (
                not isinstance(factor, list)
                or len(factor) not in allowed_lengths
                or factor != sorted(set(factor))
                or any(type(value) is not int or not 1 <= value <= 5 for value in factor)
            ):
                raise StageS4DScalarizationInventoryError(
                    f"descriptor {label} factor changed"
                )
    if not isinstance(route_squares, list) or route_squares != sorted(route_squares):
        raise StageS4DScalarizationInventoryError(
            "route-square signature is not canonical"
        )
    for shift in route_squares:
        if (
            not isinstance(shift, list)
            or len(shift) != 5
            or shift[-1] != 0
            or any(type(value) is not int for value in shift)
        ):
            raise StageS4DScalarizationInventoryError(
                "route-square shift changed"
            )
    if not isinstance(tensors, list) or tensors != sorted(tensors):
        raise StageS4DScalarizationInventoryError(
            "tensor signature is not canonical"
        )
    for factor in tensors:
        if not isinstance(factor, list) or not factor:
            raise StageS4DScalarizationInventoryError("tensor factor changed")
        kind = factor[0]
        if kind == "E":
            valid = (
                len(factor) == 3
                and all(type(value) is int and 1 <= value <= 5 for value in factor[1:])
                and factor[1] <= factor[2]
            )
        elif kind in {"L", "KDOT_E"}:
            valid = (
                len(factor) == 3
                and type(factor[1]) is int
                and 1 <= factor[1] <= 5
                and isinstance(factor[2], list)
                and len(factor[2]) == 5
                and factor[2][factor[1] - 1] == 0
                and (kind == "L" or any(factor[2]))
                and all(type(value) is int for value in factor[2])
            )
        else:
            valid = False
        if not valid:
            raise StageS4DScalarizationInventoryError("tensor factor changed")
    if not isinstance(s_factors, list) or s_factors != sorted(s_factors):
        raise StageS4DScalarizationInventoryError(
            "physical-s signature is not canonical"
        )
    for factor in s_factors:
        if (
            not isinstance(factor, list)
            or len(factor) != 3
            or any(type(value) is not int for value in factor)
            or not 1 <= factor[0] < factor[1] <= 5
            or factor[2] == 0
        ):
            raise StageS4DScalarizationInventoryError(
                "physical-s factor changed"
            )
    return values


def _signature_hash(schema: str, signature: Any) -> str:
    return canonical_json_hash([schema, signature])


def _combination_hash(tensor_hash: str, route_hash: str) -> str:
    return canonical_json_hash([COMBINATION_SCHEMA, tensor_hash, route_hash])


@dataclass(slots=True)
class _DescriptorScan:
    descriptor_chunk_hashes: list[str]
    descriptor_chunk_commitments: list[dict[str, Any]]
    tensor_signatures: dict[str, Any]
    route_signatures: dict[str, Any]
    combinations: dict[str, tuple[str, str]]
    direct_tensor_hashes: set[str]
    direct_route_hashes: set[str]
    direct_combination_hashes: set[str]
    direction_components: dict[str, list[Any]]
    direct_count: int
    blocked_count: int


def _scan_descriptor_dictionary(
    spec: Mapping[str, Any], frozen: _FrozenInputs
) -> _DescriptorScan:
    residual = spec["upstream_residual_support"]
    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    payload = _mapping(
        frozen.descriptor_dictionary["payload"], "descriptor dictionary"
    )
    commitments = list(
        _sequence(payload.get("ordered_chunk_commitments"), "descriptor chunks")
    )
    if (
        len(commitments) != 389
        or canonical_json_hash(commitments)
        != residual["descriptor_ordered_chunk_commitments_sha256"]
    ):
        raise StageS4DScalarizationInventoryError(
            "descriptor ordered chunk commitment changed"
        )
    direction_hashes = {record[1] for record in frozen.direction0_records}
    descriptor_chunk_hashes: list[str] = []
    derived_commitments: list[dict[str, Any]] = []
    tensor_signatures: dict[str, Any] = {}
    route_signatures: dict[str, Any] = {}
    combinations: dict[str, tuple[str, str]] = {}
    direct_tensor_hashes: set[str] = set()
    direct_route_hashes: set[str] = set()
    direct_combination_hashes: set[str] = set()
    direction_components: dict[str, list[Any]] = {}
    direct_count = 0
    blocked_count = 0
    record_offset = 0
    previous_hash: str | None = None
    for chunk_index, raw_commitment in enumerate(commitments):
        commitment = _mapping(raw_commitment, "descriptor chunk commitment")
        _exact_keys(
            commitment,
            {
                "chunk_index",
                "record_offset",
                "record_count",
                "first_physical_source_descriptor_sha256",
                "last_physical_source_descriptor_sha256",
                "records_sha256",
                "chunk_sha256",
            },
            "descriptor chunk commitment",
        )
        chunk_hash = commitment["chunk_sha256"]
        chunk = _read_typed(
            residual_root,
            DESCRIPTOR_CHUNK_TYPE,
            chunk_hash,
            expected_spec_hash=residual["stage_spec_sha256"],
        )
        chunk_payload = _mapping(chunk["payload"], "descriptor chunk")
        records = list(_sequence(chunk_payload.get("records"), "descriptor records"))
        if (
            chunk["upstream_hashes"]
            != [spec["upstream_regular_map"]["certificate_sha256"]]
            or commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != record_offset
            or commitment["record_count"] != len(records)
            or commitment["records_sha256"] != canonical_json_hash(records)
            or chunk_payload.get("descriptor_schema_id") != DESCRIPTOR_SCHEMA_ID
            or chunk_payload.get("chunk_index") != chunk_index
            or chunk_payload.get("record_offset") != record_offset
            or chunk_payload.get("record_count") != len(records)
            or chunk_payload.get("records_sha256") != canonical_json_hash(records)
            or not records
            or records[0][0]
            != commitment["first_physical_source_descriptor_sha256"]
            or records[-1][0]
            != commitment["last_physical_source_descriptor_sha256"]
            or chunk_payload.get("first_physical_source_descriptor_sha256")
            != records[0][0]
            or chunk_payload.get("last_physical_source_descriptor_sha256")
            != records[-1][0]
        ):
            raise StageS4DScalarizationInventoryError(
                "descriptor chunk partition or lineage changed"
            )
        derived_records: list[list[Any]] = []
        chunk_direct = 0
        chunk_blocked = 0
        for raw_record in records:
            record = list(_sequence(raw_record, "descriptor record"))
            if len(record) != 2:
                raise StageS4DScalarizationInventoryError(
                    "descriptor record width changed"
                )
            descriptor_hash = _require_hash(record[0], "physical descriptor")
            components = _validate_descriptor_components(record[1])
            if (
                (previous_hash is not None and descriptor_hash <= previous_hash)
                or descriptor_hash
                != sha256(
                    canonical_json_bytes([DESCRIPTOR_SCHEMA_ID, components])
                ).hexdigest()
            ):
                raise StageS4DScalarizationInventoryError(
                    "descriptor order/hash preimage changed"
                )
            tensor_raw = components[4]
            route_raw = components[3]
            tensor_hash = _signature_hash(TENSOR_SIGNATURE_SCHEMA, tensor_raw)
            route_hash = _signature_hash(ROUTE_SIGNATURE_SCHEMA, route_raw)
            combo_hash = _combination_hash(tensor_hash, route_hash)
            frozen_tensor = _freeze_json(tensor_raw)
            frozen_route = _freeze_json(route_raw)
            if tensor_hash in tensor_signatures:
                if tensor_signatures[tensor_hash] != frozen_tensor:
                    raise StageS4DScalarizationInventoryError(
                        "tensor signature SHA-256 collision"
                    )
            else:
                tensor_signatures[tensor_hash] = frozen_tensor
            if route_hash in route_signatures:
                if route_signatures[route_hash] != frozen_route:
                    raise StageS4DScalarizationInventoryError(
                        "route signature SHA-256 collision"
                    )
            else:
                route_signatures[route_hash] = frozen_route
            pair = (tensor_hash, route_hash)
            if combo_hash in combinations:
                if combinations[combo_hash] != pair:
                    raise StageS4DScalarizationInventoryError(
                        "tensor/route combination SHA-256 collision"
                    )
            else:
                combinations[combo_hash] = pair
            zero_trees = components[2]
            if zero_trees:
                status = ZERO_TREE_BLOCKED_STATUS
                blocked_count += 1
                chunk_blocked += 1
            else:
                status = DIRECT_STATUS
                direct_count += 1
                chunk_direct += 1
                direct_tensor_hashes.add(tensor_hash)
                direct_route_hashes.add(route_hash)
                direct_combination_hashes.add(combo_hash)
            derived_records.append(
                [
                    descriptor_hash,
                    status,
                    zero_trees,
                    tensor_hash,
                    route_hash,
                    combo_hash,
                ]
            )
            if descriptor_hash in direction_hashes:
                direction_components[descriptor_hash] = components
            previous_hash = descriptor_hash
        derived_commitments.append(
            {
                "chunk_index": chunk_index,
                "record_offset": record_offset,
                "record_count": len(records),
                "first_physical_source_descriptor_sha256": records[0][0],
                "last_physical_source_descriptor_sha256": records[-1][0],
                "upstream_descriptor_chunk_sha256": chunk_hash,
                "direct_descriptor_count": chunk_direct,
                "zero_tree_blocked_descriptor_count": chunk_blocked,
                "derived_scalarization_records_sha256": canonical_json_hash(
                    derived_records
                ),
            }
        )
        descriptor_chunk_hashes.append(chunk_hash)
        record_offset += len(records)
    expected = spec["signature_and_polynomial_inventory"]
    partition = spec["descriptor_partition"]
    if (
        record_offset != partition["total_descriptor_count"]
        or direct_count != partition["direct_descriptor_count"]
        or blocked_count != partition["blocked_descriptor_count"]
        or direct_count + blocked_count != record_offset
        or len(tensor_signatures)
        != expected["complete_dictionary_tensor_signature_count"]
        or len(route_signatures)
        != expected["complete_dictionary_route_square_signature_count"]
        or len(combinations)
        != expected["complete_dictionary_unique_combination_count"]
        or len(direct_tensor_hashes)
        != expected["direct_only_tensor_signature_count_negative_control"]
        or len(direct_route_hashes)
        != expected["direct_only_route_square_signature_count_negative_control"]
        or len(direct_combination_hashes)
        != expected["direct_only_combination_count_negative_control"]
        or set(direction_components) != direction_hashes
    ):
        raise StageS4DScalarizationInventoryError(
            "complete descriptor partition/signature inventory changed"
        )
    return _DescriptorScan(
        descriptor_chunk_hashes=descriptor_chunk_hashes,
        descriptor_chunk_commitments=derived_commitments,
        tensor_signatures=tensor_signatures,
        route_signatures=route_signatures,
        combinations=combinations,
        direct_tensor_hashes=direct_tensor_hashes,
        direct_route_hashes=direct_route_hashes,
        direct_combination_hashes=direct_combination_hashes,
        direction_components=direction_components,
        direct_count=direct_count,
        blocked_count=blocked_count,
    )


@dataclass(frozen=True, slots=True)
class _CompiledCache:
    tensor_dictionary: Mapping[str, Any]
    route_dictionary: Mapping[str, Any]
    polynomial_cache: Mapping[str, Any]
    tensor_polynomials: Mapping[str, Polynomial]
    route_polynomials: Mapping[str, Polynomial]
    polynomial_chunk_hashes: tuple[str, ...]


def _compile_signature_and_polynomial_cache(
    spec: Mapping[str, Any],
    spec_hash: str,
    artifact_root: Path,
    profile: _Profile,
    scan: _DescriptorScan,
    *,
    store: bool,
    verify_existing: bool,
) -> _CompiledCache:
    base = _base_upstreams(spec)
    profile_hash = profile.artifact["content_hash"]
    tensor_records = []
    tensor_polynomials: dict[str, Polynomial] = {}
    tensor_zero_count = 0
    tensor_term_total = 0
    tensor_max_terms = 0
    for signature_hash in sorted(scan.tensor_signatures):
        signature = scan.tensor_signatures[signature_hash]
        polynomial = _tensor_polynomial(profile, signature)
        tensor_polynomials[signature_hash] = polynomial
        tensor_zero_count += not polynomial
        tensor_term_total += len(polynomial)
        tensor_max_terms = max(tensor_max_terms, len(polynomial))
        tensor_records.append(
            [signature_hash, _thaw_json(signature), _poly_payload(polynomial)]
        )
    tensor_chunk_size = spec["artifact_plan"][
        "tensor_signature_chunk_record_count"
    ]
    tensor_commitments = []
    tensor_chunk_hashes = []
    for chunk_index, offset in enumerate(
        range(0, len(tensor_records), tensor_chunk_size)
    ):
        records = tensor_records[offset : offset + tensor_chunk_size]
        payload = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "signature_schema_id": TENSOR_SIGNATURE_SCHEMA,
            "record_format": [
                "tensor_signature_sha256",
                "raw_canonical_tensor_factor_multiset",
                "scalar_polynomial_terms",
            ],
            "scalar_polynomial_term_format": [
                "powers_Y1_to_Y5",
                "coefficient_mod_1000273",
            ],
            "chunk_index": chunk_index,
            "record_offset": offset,
            "record_count": len(records),
            "first_tensor_signature_sha256": records[0][0],
            "last_tensor_signature_sha256": records[-1][0],
            "records": records,
            "records_sha256": canonical_json_hash(records),
        }
        artifact = make_artifact(
            artifact_type=TENSOR_CHUNK_TYPE,
            spec_hash=spec_hash,
            payload=payload,
            upstream_hashes=[*base, profile_hash],
        )
        _store_or_verify(
            artifact_root,
            artifact,
            spec_hash=spec_hash,
            store=store,
            verify_existing=verify_existing,
        )
        tensor_chunk_hashes.append(artifact["content_hash"])
        tensor_commitments.append(
            {
                "chunk_index": chunk_index,
                "record_offset": offset,
                "record_count": len(records),
                "first_tensor_signature_sha256": records[0][0],
                "last_tensor_signature_sha256": records[-1][0],
                "records_sha256": payload["records_sha256"],
                "chunk_sha256": artifact["content_hash"],
            }
        )
    tensor_hashes = sorted(scan.tensor_signatures)
    tensor_dictionary_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "signature_schema_id": TENSOR_SIGNATURE_SCHEMA,
        "tensor_signature_count": len(tensor_records),
        "ordered_tensor_signature_sha256s_sha256": canonical_json_hash(
            tensor_hashes
        ),
        "ordered_chunk_count": len(tensor_commitments),
        "ordered_chunk_record_limit": tensor_chunk_size,
        "ordered_chunk_commitments": tensor_commitments,
        "ordered_chunk_commitments_sha256": canonical_json_hash(
            tensor_commitments
        ),
        "tensor_signature_scalar_polynomial_term_count": tensor_term_total,
        "maximum_tensor_signature_scalar_polynomial_term_count": tensor_max_terms,
        "zero_tensor_signature_scalar_polynomial_count": tensor_zero_count,
        "raw_signatures_not_polynomial_values_define_identity": True,
        "all_tensor_signatures_replayable_from_ordered_chunks": True,
    }
    tensor_dictionary = make_artifact(
        artifact_type=TENSOR_DICTIONARY_TYPE,
        spec_hash=spec_hash,
        payload=tensor_dictionary_payload,
        upstream_hashes=[*base, profile_hash, *tensor_chunk_hashes],
    )
    _store_or_verify(
        artifact_root,
        tensor_dictionary,
        spec_hash=spec_hash,
        store=store,
        verify_existing=verify_existing,
    )

    route_records = []
    route_polynomials: dict[str, Polynomial] = {}
    route_zero_count = 0
    route_term_total = 0
    route_max_terms = 0
    for signature_hash in sorted(scan.route_signatures):
        signature = scan.route_signatures[signature_hash]
        polynomial = _route_polynomial(profile, signature)
        route_polynomials[signature_hash] = polynomial
        route_zero_count += not polynomial
        route_term_total += len(polynomial)
        route_max_terms = max(route_max_terms, len(polynomial))
        route_records.append(
            [signature_hash, _thaw_json(signature), _poly_payload(polynomial)]
        )
    route_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "signature_schema_id": ROUTE_SIGNATURE_SCHEMA,
        "record_format": [
            "route_square_signature_sha256",
            "raw_canonical_route_square_shift_multiset",
            "scalar_polynomial_terms",
        ],
        "scalar_polynomial_term_format": [
            "powers_Y1_to_Y5",
            "coefficient_mod_1000273",
        ],
        "route_square_signature_count": len(route_records),
        "ordered_route_square_signature_sha256s_sha256": canonical_json_hash(
            sorted(scan.route_signatures)
        ),
        "records": route_records,
        "records_sha256": canonical_json_hash(route_records),
        "route_square_signature_scalar_polynomial_term_count": route_term_total,
        "maximum_route_square_signature_scalar_polynomial_term_count": route_max_terms,
        "zero_route_square_signature_scalar_polynomial_count": route_zero_count,
        "raw_signatures_not_polynomial_values_define_identity": True,
    }
    route_dictionary = make_artifact(
        artifact_type=ROUTE_DICTIONARY_TYPE,
        spec_hash=spec_hash,
        payload=route_payload,
        upstream_hashes=[*base, profile_hash],
    )
    _store_or_verify(
        artifact_root,
        route_dictionary,
        spec_hash=spec_hash,
        store=store,
        verify_existing=verify_existing,
    )

    expected = spec["signature_and_polynomial_inventory"]
    if (
        tensor_zero_count != expected["zero_tensor_signature_polynomial_count"]
        or route_zero_count
        != expected["zero_route_square_signature_polynomial_count"]
    ):
        raise _FixedProfileScientificBlocker(
            "FIXED_ALL_PLUS_PRIMITIVE_SIGNATURE_POLYNOMIAL_VANISHED",
            {
                "zero_tensor_signature_polynomial_count": tensor_zero_count,
                "zero_route_square_signature_polynomial_count": route_zero_count,
            },
        )

    combo_chunk_size = spec["artifact_plan"][
        "scalar_polynomial_cache_chunk_record_count"
    ]
    combo_commitments = []
    combo_chunk_hashes = []
    combo_records: list[list[Any]] = []
    combo_offset = 0
    combo_term_total = 0
    combo_max_terms = 0
    combo_zero_count = 0
    degree_histogram: Counter[int] = Counter()

    def flush_combo_chunk() -> None:
        nonlocal combo_records, combo_offset
        if not combo_records:
            return
        chunk_index = len(combo_commitments)
        payload = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "combination_schema_id": COMBINATION_SCHEMA,
            "record_format": [
                "combination_sha256",
                "tensor_signature_sha256",
                "route_square_signature_sha256",
                "scalar_polynomial_terms",
            ],
            "scalar_polynomial_term_format": [
                "powers_Y1_to_Y5",
                "coefficient_mod_1000273",
            ],
            "chunk_index": chunk_index,
            "record_offset": combo_offset,
            "record_count": len(combo_records),
            "first_combination_sha256": combo_records[0][0],
            "last_combination_sha256": combo_records[-1][0],
            "records": combo_records,
            "records_sha256": canonical_json_hash(combo_records),
            "scalar_polynomial_term_count": sum(
                len(record[3]) for record in combo_records
            ),
        }
        artifact = make_artifact(
            artifact_type=POLYNOMIAL_CHUNK_TYPE,
            spec_hash=spec_hash,
            payload=payload,
            upstream_hashes=[
                *base,
                profile_hash,
                tensor_dictionary["content_hash"],
                route_dictionary["content_hash"],
            ],
        )
        _store_or_verify(
            artifact_root,
            artifact,
            spec_hash=spec_hash,
            store=store,
            verify_existing=verify_existing,
        )
        combo_chunk_hashes.append(artifact["content_hash"])
        combo_commitments.append(
            {
                "chunk_index": chunk_index,
                "record_offset": combo_offset,
                "record_count": len(combo_records),
                "first_combination_sha256": combo_records[0][0],
                "last_combination_sha256": combo_records[-1][0],
                "records_sha256": payload["records_sha256"],
                "scalar_polynomial_term_count": payload[
                    "scalar_polynomial_term_count"
                ],
                "chunk_sha256": artifact["content_hash"],
            }
        )
        combo_offset += len(combo_records)
        combo_records = []

    for combination_hash in sorted(scan.combinations):
        tensor_hash, route_hash = scan.combinations[combination_hash]
        polynomial = _poly_multiply(
            profile.ops.prime,
            tensor_polynomials[tensor_hash],
            route_polynomials[route_hash],
        )
        term_count = len(polynomial)
        combo_zero_count += not polynomial
        combo_term_total += term_count
        combo_max_terms = max(combo_max_terms, term_count)
        degree = max((sum(exponent) for exponent, _ in polynomial), default=-1)
        degree_histogram[degree] += 1
        combo_records.append(
            [
                combination_hash,
                tensor_hash,
                route_hash,
                _poly_payload(polynomial),
            ]
        )
        if len(combo_records) == combo_chunk_size:
            flush_combo_chunk()
    flush_combo_chunk()
    if (
        combo_offset != expected["complete_dictionary_unique_combination_count"]
        or combo_term_total
        != expected[
            "complete_dictionary_unique_combination_scalar_polynomial_term_count"
        ]
        or combo_max_terms
        != expected["maximum_scalar_polynomial_term_count_per_combination"]
        or combo_zero_count != expected["zero_combination_scalar_polynomial_count"]
    ):
        raise _FixedProfileScientificBlocker(
            "FIXED_ALL_PLUS_COMBINATION_POLYNOMIAL_INVENTORY_CHANGED",
            {
                "combination_count": combo_offset,
                "scalar_polynomial_term_count": combo_term_total,
                "maximum_term_count": combo_max_terms,
                "zero_polynomial_count": combo_zero_count,
            },
        )
    combination_records = [
        [combination_hash, *scan.combinations[combination_hash]]
        for combination_hash in sorted(scan.combinations)
    ]
    cache_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "profile_sha256": profile_hash,
        "tensor_signature_dictionary_sha256": tensor_dictionary["content_hash"],
        "route_square_signature_dictionary_sha256": route_dictionary["content_hash"],
        "combination_schema_id": COMBINATION_SCHEMA,
        "combination_preimage_order": [
            "tensor_signature_sha256",
            "route_square_signature_sha256",
        ],
        "unique_combination_count": combo_offset,
        "ordered_combination_records_sha256": canonical_json_hash(
            combination_records
        ),
        "ordered_chunk_count": len(combo_commitments),
        "ordered_chunk_record_limit": combo_chunk_size,
        "ordered_chunk_commitments": combo_commitments,
        "ordered_chunk_commitments_sha256": canonical_json_hash(
            combo_commitments
        ),
        "complete_dictionary_unique_combination_scalar_polynomial_term_count": combo_term_total,
        "maximum_scalar_polynomial_term_count_per_combination": combo_max_terms,
        "zero_combination_scalar_polynomial_count": combo_zero_count,
        "scalar_polynomial_degree_histogram": {
            str(key): value for key, value in sorted(degree_histogram.items())
        },
        "all_polynomials_exactly_replayable_from_ordered_chunks": True,
        "identity_is_raw_signature_pair_not_polynomial_value": True,
        "known_numerator_formula_or_benchmark_consumed": False,
    }
    polynomial_cache = make_artifact(
        artifact_type=POLYNOMIAL_CACHE_TYPE,
        spec_hash=spec_hash,
        payload=cache_payload,
        upstream_hashes=[
            *base,
            profile_hash,
            tensor_dictionary["content_hash"],
            route_dictionary["content_hash"],
            *combo_chunk_hashes,
        ],
    )
    _store_or_verify(
        artifact_root,
        polynomial_cache,
        spec_hash=spec_hash,
        store=store,
        verify_existing=verify_existing,
    )
    return _CompiledCache(
        tensor_dictionary=tensor_dictionary,
        route_dictionary=route_dictionary,
        polynomial_cache=polynomial_cache,
        tensor_polynomials=tensor_polynomials,
        route_polynomials=route_polynomials,
        polynomial_chunk_hashes=tuple(combo_chunk_hashes),
    )


def _build_descriptor_inventory(
    spec: Mapping[str, Any],
    spec_hash: str,
    artifact_root: Path,
    profile: _Profile,
    scan: _DescriptorScan,
    compiled: _CompiledCache,
    *,
    store: bool,
    verify_existing: bool,
) -> dict[str, Any]:
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "descriptor_schema_id": DESCRIPTOR_SCHEMA_ID,
        "upstream_descriptor_dictionary_sha256": spec[
            "upstream_residual_support"
        ]["descriptor_dictionary_sha256"],
        "profile_sha256": profile.artifact["content_hash"],
        "tensor_signature_dictionary_sha256": compiled.tensor_dictionary[
            "content_hash"
        ],
        "route_square_signature_dictionary_sha256": compiled.route_dictionary[
            "content_hash"
        ],
        "scalar_polynomial_cache_sha256": compiled.polynomial_cache[
            "content_hash"
        ],
        "derived_descriptor_record_format": [
            "physical_source_descriptor_sha256",
            "scalarization_status",
            "unresolved_zero_tree_factor_subsets",
            "tensor_signature_sha256",
            "route_square_signature_sha256",
            "combination_sha256",
        ],
        "descriptor_count": scan.direct_count + scan.blocked_count,
        "direct_4D_scalarization_available_descriptor_count": scan.direct_count,
        "zero_tree_regulated_offshell_LSZ_required_descriptor_count": scan.blocked_count,
        "direct_status": DIRECT_STATUS,
        "blocked_status": ZERO_TREE_BLOCKED_STATUS,
        "direct_if_and_only_if_zero_tree_component_empty": True,
        "blocked_zero_tree_witness_retained_in_derived_record_hashes": True,
        "ordered_upstream_descriptor_chunk_count": len(
            scan.descriptor_chunk_commitments
        ),
        "ordered_upstream_descriptor_chunk_sha256s_sha256": canonical_json_hash(
            scan.descriptor_chunk_hashes
        ),
        "ordered_derived_chunk_commitments": scan.descriptor_chunk_commitments,
        "ordered_derived_chunk_commitments_sha256": canonical_json_hash(
            scan.descriptor_chunk_commitments
        ),
        "complete_dictionary_tensor_signature_count": len(
            scan.tensor_signatures
        ),
        "complete_dictionary_route_square_signature_count": len(
            scan.route_signatures
        ),
        "complete_dictionary_unique_combination_count": len(scan.combinations),
        "direct_only_tensor_signature_count_negative_control": len(
            scan.direct_tensor_hashes
        ),
        "direct_only_route_square_signature_count_negative_control": len(
            scan.direct_route_hashes
        ),
        "direct_only_combination_count_negative_control": len(
            scan.direct_combination_hashes
        ),
        "all_1591610_descriptor_hash_preimages_and_components_live_validated": True,
        "descriptor_chunks_consumed_only_in_frozen_manifest_order": True,
        "unreferenced_CAS_files_ignored": True,
        "blocked_descriptors_called_zero_scaleless_or_IBP_reducible": False,
        "direct_descriptors_claimed_IBP_reduced_or_integration_nonzero": False,
    }
    artifact = make_artifact(
        artifact_type=DESCRIPTOR_INVENTORY_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            *_base_upstreams(spec),
            profile.artifact["content_hash"],
            compiled.tensor_dictionary["content_hash"],
            compiled.route_dictionary["content_hash"],
            compiled.polynomial_cache["content_hash"],
            *scan.descriptor_chunk_hashes,
        ],
    )
    _store_or_verify(
        artifact_root,
        artifact,
        spec_hash=spec_hash,
        store=store,
        verify_existing=verify_existing,
    )
    return artifact


def _external_scalar_prefactor(
    profile: _Profile, components: Sequence[Any], descriptor_hash: str
) -> int:
    prime = profile.ops.prime
    value = 1
    for pair in components[1]:
        coefficients = [1 if index + 1 in pair else 0 for index in range(5)]
        momentum = _external_shift(profile, coefficients)
        denominator = profile.ops.dot(momentum, momentum)
        if denominator == 0:
            raise _FixedProfileScientificBlocker(
                "FIXED_ALL_PLUS_DIRECT_TREE_INVERSE_VANISHED",
                {
                    "physical_source_descriptor_sha256": descriptor_hash,
                    "tree_subset": pair,
                },
            )
        value = value * pow(denominator, -1, prime) % prime
    for left, right, exponent in components[5]:
        momentum = profile.ops.add(
            profile.momenta[left - 1], profile.momenta[right - 1]
        )
        invariant = profile.ops.dot(momentum, momentum)
        if invariant == 0:
            raise _FixedProfileScientificBlocker(
                "FIXED_ALL_PLUS_PHYSICAL_S_FACTOR_VANISHED",
                {
                    "physical_source_descriptor_sha256": descriptor_hash,
                    "physical_legs": [left, right],
                },
            )
        value = value * pow(invariant, exponent, prime) % prime
    return value


def _build_direction0_inventory(
    spec: Mapping[str, Any],
    spec_hash: str,
    artifact_root: Path,
    profile: _Profile,
    frozen: _FrozenInputs,
    scan: _DescriptorScan,
    compiled: _CompiledCache,
    descriptor_inventory: Mapping[str, Any],
    *,
    store: bool,
    verify_existing: bool,
) -> dict[str, Any]:
    direction_contract = spec["direction0_inventory"]
    category_counts = {
        category: {"total": 0, "direct": 0, "zero_tree_blocked": 0}
        for category in CATEGORIES
    }
    blocked_records = []
    category_direct_records = []
    for raw_record in frozen.direction0_records:
        category_index, descriptor_hash, numerator, denominator = raw_record
        components = scan.direction_components[descriptor_hash]
        direct = not components[2]
        summary = category_counts[CATEGORIES[category_index]]
        summary["total"] += 1
        summary["direct" if direct else "zero_tree_blocked"] += 1
        if direct:
            category_direct_records.append(
                [category_index, descriptor_hash, numerator, denominator]
            )
        else:
            blocked_records.append(
                [
                    category_index,
                    descriptor_hash,
                    numerator,
                    denominator,
                    components[2],
                    ZERO_TREE_BLOCKED_STATUS,
                ]
            )
    direct_count = len(category_direct_records)
    blocked_count = len(blocked_records)
    direct_combo_hashes: set[str] = set()
    direct_scalarization_records = []
    scalar_exponents: dict[Exponent, int] = {}
    update_count = 0
    prime = profile.ops.prime
    for raw_record in frozen.direction0_aggregate_records:
        descriptor_hash, numerator, denominator = raw_record
        components = scan.direction_components[descriptor_hash]
        if components[2]:
            continue
        tensor_hash = _signature_hash(TENSOR_SIGNATURE_SCHEMA, components[4])
        route_hash = _signature_hash(ROUTE_SIGNATURE_SCHEMA, components[3])
        combo_hash = _combination_hash(tensor_hash, route_hash)
        direct_combo_hashes.add(combo_hash)
        polynomial = _poly_multiply(
            prime,
            compiled.tensor_polynomials[tensor_hash],
            compiled.route_polynomials[route_hash],
        )
        denominator_mod = denominator % prime
        if denominator_mod == 0:
            raise _FixedProfileScientificBlocker(
                "DIRECTION0_RATIONAL_SUPPORT_DENOMINATOR_VANISHED_MOD_FIXED_PRIME",
                {
                    "physical_source_descriptor_sha256": descriptor_hash,
                    "denominator": denominator,
                },
            )
        rational_mod = numerator % prime * pow(denominator_mod, -1, prime) % prime
        external_prefactor = _external_scalar_prefactor(
            profile, components, descriptor_hash
        )
        scalar_coefficient = rational_mod * external_prefactor % prime
        direct_scalarization_records.append(
            [
                descriptor_hash,
                numerator,
                denominator,
                combo_hash,
                external_prefactor,
                scalar_coefficient,
                canonical_json_hash(_poly_payload(polynomial)),
                len(polynomial),
            ]
        )
        for exponent, coefficient in polynomial:
            scalar_exponent: Exponent = tuple(  # type: ignore[assignment]
                power - numerator_power
                for power, numerator_power in zip(components[0], exponent)
            )
            updated = (
                scalar_exponents.get(scalar_exponent, 0)
                + scalar_coefficient * coefficient
            ) % prime
            if updated:
                scalar_exponents[scalar_exponent] = updated
            else:
                scalar_exponents.pop(scalar_exponent, None)
            update_count += 1
    scalar_exponent_records = [
        [list(exponent), coefficient]
        for exponent, coefficient in sorted(scalar_exponents.items())
    ]
    if (
        len(frozen.direction0_records)
        != direction_contract["category_expanded_support_record_count"]
        or direct_count
        != direction_contract["directly_scalarizable_support_record_count"]
        or blocked_count
        != direction_contract["zero_tree_blocked_support_record_count"]
        or len(direct_combo_hashes)
        != direction_contract["direct_unique_combination_count"]
        or update_count
        != direction_contract[
            "direct_preaggregation_scalar_polynomial_term_update_count"
        ]
    ):
        raise StageS4DScalarizationInventoryError(
            "direction-zero pre-registered support inventory changed"
        )
    category_partition = [
        {"category": category, **category_counts[category]}
        for category in CATEGORIES
    ]
    residual = spec["upstream_residual_support"]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "direction_index": 0,
        "upstream_direction0_sha256": residual["direction0_sha256"],
        "upstream_direction0_support_chunk_sha256s": residual[
            "direction0_support_chunk_sha256s"
        ],
        "upstream_direction0_support_chunk_sha256s_sha256": residual[
            "direction0_support_chunk_sha256s_sha256"
        ],
        "descriptor_inventory_sha256": descriptor_inventory["content_hash"],
        "scalar_polynomial_cache_sha256": compiled.polynomial_cache[
            "content_hash"
        ],
        "category_expanded_support_record_count": len(
            frozen.direction0_records
        ),
        "category_partition": category_partition,
        "category_partition_sha256": canonical_json_hash(category_partition),
        "directly_scalarizable_support_record_count": direct_count,
        "zero_tree_blocked_support_record_count": blocked_count,
        "zero_tree_blocked_support_records_sha256": canonical_json_hash(
            blocked_records
        ),
        "zero_tree_blocked_support_record_format": [
            "category_index",
            "physical_source_descriptor_sha256",
            "reduced_numerator",
            "positive_denominator",
            "unresolved_zero_tree_factor_subsets",
            "status",
        ],
        "blocked_support_not_emitted_as_scalar_integrals": True,
        "blocked_support_not_called_zero_scaleless_or_IBP_reducible": True,
        "direct_unique_combination_count": len(direct_combo_hashes),
        "direct_unique_combination_sha256s_sha256": canonical_json_hash(
            sorted(direct_combo_hashes)
        ),
        "direct_descriptor_scalarization_record_count": len(
            direct_scalarization_records
        ),
        "direct_descriptor_scalarization_records_sha256": canonical_json_hash(
            direct_scalarization_records
        ),
        "direct_descriptor_scalarization_record_format": [
            "physical_source_descriptor_sha256",
            "exact_support_numerator",
            "exact_support_denominator",
            "combination_sha256",
            "external_scalar_prefactor_mod_prime",
            "combined_support_prefactor_mod_prime",
            "scalar_polynomial_terms_sha256",
            "scalar_polynomial_term_count",
        ],
        "preaggregation_scalar_polynomial_term_update_count": update_count,
        "scalar_exponent_record_format": [
            "integral_denominator_exponents_a1_to_a5",
            "coefficient_mod_1000273",
        ],
        "scalar_exponent_nonzero_record_count": len(scalar_exponent_records),
        "scalar_exponent_records": scalar_exponent_records,
        "scalar_exponent_records_sha256": canonical_json_hash(
            scalar_exponent_records
        ),
        "scalar_exponent_map_is_nonzero": bool(scalar_exponent_records),
        "scalar_exponent_map_interpretation": (
            "fixed-profile integrand-level direct-part diagnostic only"
        ),
        "scalar_integral_exponent_is_denominator_power_minus_polynomial_exponent": True,
        "exact_rational_support_coefficients_mapped_to_fixed_prime": True,
        "external_nonzero_tree_inverse_and_physical_s_factors_evaluated_at_fixed_profile": True,
        "affine_intercept_slope_or_other_kernel_direction_opened": False,
        "IBP_scaleless_LSZ_or_integration_rule_consumed": False,
        "integration_zero_or_nonzero_claim_made": False,
        "current_207_dimensional_kernel_eliminated": False,
    }
    artifact = make_artifact(
        artifact_type=DIRECTION0_INVENTORY_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            *_base_upstreams(spec),
            profile.artifact["content_hash"],
            descriptor_inventory["content_hash"],
            compiled.polynomial_cache["content_hash"],
            residual["direction0_sha256"],
            *residual["direction0_support_chunk_sha256s"],
        ],
    )
    _store_or_verify(
        artifact_root,
        artifact,
        spec_hash=spec_hash,
        store=store,
        verify_existing=verify_existing,
    )
    return artifact


@dataclass(frozen=True, slots=True)
class _ComputedInventory:
    profile: Mapping[str, Any]
    tensor_dictionary: Mapping[str, Any]
    route_dictionary: Mapping[str, Any]
    polynomial_cache: Mapping[str, Any]
    descriptor_inventory: Mapping[str, Any]
    direction0_inventory: Mapping[str, Any]
    certificate: Mapping[str, Any]


def _compute_inventory(
    spec: Mapping[str, Any],
    *,
    artifact_root: Path,
    store: bool,
    verify_existing: bool,
) -> _ComputedInventory:
    spec_hash = stage_spec_hash(spec)
    profile = _build_profile(spec, spec_hash)
    _store_or_verify(
        artifact_root,
        profile.artifact,
        spec_hash=spec_hash,
        store=store,
        verify_existing=verify_existing,
    )
    # The profile and every scalarization rule are frozen before these roots,
    # especially the sealed batch and direction-zero support, are opened.
    frozen = _load_frozen_inputs(spec)
    scan = _scan_descriptor_dictionary(spec, frozen)
    compiled = _compile_signature_and_polynomial_cache(
        spec,
        spec_hash,
        artifact_root,
        profile,
        scan,
        store=store,
        verify_existing=verify_existing,
    )
    descriptor_inventory = _build_descriptor_inventory(
        spec,
        spec_hash,
        artifact_root,
        profile,
        scan,
        compiled,
        store=store,
        verify_existing=verify_existing,
    )
    direction0_inventory = _build_direction0_inventory(
        spec,
        spec_hash,
        artifact_root,
        profile,
        frozen,
        scan,
        compiled,
        descriptor_inventory,
        store=store,
        verify_existing=verify_existing,
    )
    cache_payload = compiled.polynomial_cache["payload"]
    descriptor_payload = descriptor_inventory["payload"]
    direction_payload = direction0_inventory["payload"]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "regular_map_certificate_sha256": spec["upstream_regular_map"][
            "certificate_sha256"
        ],
        "regular_map_clean_replay_sha256": spec["upstream_regular_map"][
            "clean_replay_sha256"
        ],
        "residual_support_certificate_sha256": spec[
            "upstream_residual_support"
        ]["certificate_sha256"],
        "residual_support_clean_replay_sha256": spec[
            "upstream_residual_support"
        ]["clean_replay_sha256"],
        "Q_Dspin_lift_manifest_sha256": spec["upstream_Q_Dspin_lift"][
            "manifest_sha256"
        ],
        "Q_Dspin_lift_clean_replay_sha256": spec[
            "upstream_Q_Dspin_lift"
        ]["clean_replay_sha256"],
        "sealed_validation_batch_sha256": spec["upstream_sealed_validation"][
            "batch_sha256"
        ],
        "sealed_validation_clean_replay_sha256": spec[
            "upstream_sealed_validation"
        ]["clean_replay_sha256"],
        "all_plus_profile_sha256": profile.artifact["content_hash"],
        "tensor_signature_dictionary_sha256": compiled.tensor_dictionary[
            "content_hash"
        ],
        "route_square_signature_dictionary_sha256": compiled.route_dictionary[
            "content_hash"
        ],
        "scalar_polynomial_cache_sha256": compiled.polynomial_cache[
            "content_hash"
        ],
        "descriptor_scalarization_inventory_sha256": descriptor_inventory[
            "content_hash"
        ],
        "direction0_scalarization_inventory_sha256": direction0_inventory[
            "content_hash"
        ],
        "descriptor_count": descriptor_payload["descriptor_count"],
        "direct_4D_scalarization_available_descriptor_count": descriptor_payload[
            "direct_4D_scalarization_available_descriptor_count"
        ],
        "zero_tree_regulated_offshell_LSZ_required_descriptor_count": descriptor_payload[
            "zero_tree_regulated_offshell_LSZ_required_descriptor_count"
        ],
        "tensor_signature_count": descriptor_payload[
            "complete_dictionary_tensor_signature_count"
        ],
        "route_square_signature_count": descriptor_payload[
            "complete_dictionary_route_square_signature_count"
        ],
        "unique_tensor_route_combination_count": cache_payload[
            "unique_combination_count"
        ],
        "unique_combination_scalar_polynomial_term_count": cache_payload[
            "complete_dictionary_unique_combination_scalar_polynomial_term_count"
        ],
        "maximum_scalar_polynomial_term_count_per_combination": cache_payload[
            "maximum_scalar_polynomial_term_count_per_combination"
        ],
        "direction0_category_expanded_support_record_count": direction_payload[
            "category_expanded_support_record_count"
        ],
        "direction0_directly_scalarizable_support_record_count": direction_payload[
            "directly_scalarizable_support_record_count"
        ],
        "direction0_zero_tree_blocked_support_record_count": direction_payload[
            "zero_tree_blocked_support_record_count"
        ],
        "direction0_scalar_exponent_nonzero_record_count": direction_payload[
            "scalar_exponent_nonzero_record_count"
        ],
        "direction0_scalar_exponent_records_sha256": direction_payload[
            "scalar_exponent_records_sha256"
        ],
        "direction0_scalar_exponent_map_is_nonzero": direction_payload[
            "scalar_exponent_map_is_nonzero"
        ],
        "complete_descriptor_partition_and_combo_cache_frozen": True,
        "direction0_only_scalarized": True,
        "blocked_zero_tree_descriptors_retained_not_dropped": True,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            *_base_upstreams(spec),
            profile.artifact["content_hash"],
            compiled.tensor_dictionary["content_hash"],
            compiled.route_dictionary["content_hash"],
            compiled.polynomial_cache["content_hash"],
            descriptor_inventory["content_hash"],
            direction0_inventory["content_hash"],
        ],
    )
    _store_or_verify(
        artifact_root,
        certificate,
        spec_hash=spec_hash,
        store=store,
        verify_existing=verify_existing,
    )
    return _ComputedInventory(
        profile=profile.artifact,
        tensor_dictionary=compiled.tensor_dictionary,
        route_dictionary=compiled.route_dictionary,
        polynomial_cache=compiled.polynomial_cache,
        descriptor_inventory=descriptor_inventory,
        direction0_inventory=direction0_inventory,
        certificate=certificate,
    )


def _blocker_artifact(
    spec: Mapping[str, Any], spec_hash: str, blocker: _FixedProfileScientificBlocker
) -> dict[str, Any]:
    return make_artifact(
        artifact_type=BLOCKER_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": BLOCKED_STATUS,
            "reason_code": blocker.reason_code,
            "reason_evidence": blocker.evidence,
            "fixed_prime": spec["pre_registered_4D_all_plus_profile"]["prime"],
            "fixed_seed": spec["pre_registered_4D_all_plus_profile"]["seed"],
            "retry_or_adaptive_prime_seed_selection_permitted": False,
            "S_layer_complete": False,
            "current_207_dimensional_kernel_eliminated": False,
            "IBP_scaleless_or_LSZ_claim_made": False,
            "known_numerator_formula_or_benchmark_consumed": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=_base_upstreams(spec),
    )


def _resolve_public_paths(
    spec_path: str | Path, artifact_root: str | Path
) -> tuple[Path, Path, Path]:
    cwd = Path.cwd().resolve(strict=False)
    resolved_spec = Path(spec_path).resolve(strict=True)
    resolved_artifact_root = Path(artifact_root).resolve(strict=False)
    return cwd, resolved_spec, resolved_artifact_root


def build_stage_s_4d_scalarization_inventory(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Build create-once inventory components and immediately clean-replay them."""

    frozen_cwd, resolved_spec, resolved_artifact_root = _resolve_public_paths(
        spec_path, artifact_root
    )
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    spec_hash = stage_spec_hash(spec)
    try:
        computed = _compute_inventory(
            spec,
            artifact_root=resolved_artifact_root,
            store=True,
            verify_existing=False,
        )
    except _FixedProfileScientificBlocker as blocker:
        artifact = _blocker_artifact(spec, spec_hash, blocker)
        _atomic_store(resolved_artifact_root, artifact)
        return {
            "ok": False,
            "status": BLOCKED_STATUS,
            "reason_code": blocker.reason_code,
            "blocker_sha256": artifact["content_hash"],
            "scientific_full_numerator_certificate": False,
        }
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.resolve(strict=True) != resolved_spec
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise StageS4DScalarizationInventoryError(
            "CWD or StageSpec changed during Stage-S build"
        )
    replay = replay_stage_s_4d_scalarization_inventory(
        computed.certificate["content_hash"],
        spec_path=resolved_spec,
        artifact_root=resolved_artifact_root,
    )
    direction = computed.direction0_inventory["payload"]
    return {
        "ok": True,
        "status": STATUS,
        "certificate_sha256": computed.certificate["content_hash"],
        "clean_replay_sha256": replay["clean_replay_sha256"],
        "descriptor_count": 1_591_610,
        "direct_descriptor_count": 685_295,
        "zero_tree_blocked_descriptor_count": 906_315,
        "tensor_signature_count": 24_040,
        "route_square_signature_count": 181,
        "unique_combination_count": 183_160,
        "scalar_polynomial_term_count": 3_234_420,
        "maximum_terms_per_combination": 126,
        "direction0_scalar_exponent_nonzero_record_count": direction[
            "scalar_exponent_nonzero_record_count"
        ],
        "direction0_scalar_exponent_records_sha256": direction[
            "scalar_exponent_records_sha256"
        ],
        "scientific_full_numerator_certificate": False,
    }


def replay_stage_s_4d_scalarization_inventory(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Live rebuild all roots from the pinned 389 chunks, then emit clean replay."""

    certificate_sha256 = _require_hash(
        certificate_sha256, "Stage-S certificate"
    )
    frozen_cwd, resolved_spec, resolved_artifact_root = _resolve_public_paths(
        spec_path, artifact_root
    )
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    spec_hash = stage_spec_hash(spec)
    expected = _compute_inventory(
        spec,
        artifact_root=resolved_artifact_root,
        store=False,
        verify_existing=True,
    )
    if certificate_sha256 != expected.certificate["content_hash"]:
        raise StageS4DScalarizationInventoryError(
            "requested certificate differs from live pinned rebuild"
        )
    stored = _read_typed(
        resolved_artifact_root,
        CERTIFICATE_TYPE,
        certificate_sha256,
        expected_spec_hash=spec_hash,
    )
    if canonical_json_bytes(stored) != canonical_json_bytes(
        dict(expected.certificate)
    ):
        raise StageS4DScalarizationInventoryError(
            "stored Stage-S certificate differs from live rebuild"
        )
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.resolve(strict=True) != resolved_spec
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise StageS4DScalarizationInventoryError(
            "CWD or StageSpec changed during Stage-S clean replay"
        )
    direction = expected.direction0_inventory["payload"]
    replay_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "profile_rebuilt_byte_identical": True,
        "all_389_live_pinned_descriptor_chunks_replayed": True,
        "all_1591610_descriptor_hash_preimages_and_partition_records_rebuilt": True,
        "all_24040_tensor_and_181_route_signatures_rebuilt": True,
        "all_183160_combination_polynomials_rebuilt": True,
        "all_3234420_scalar_polynomial_terms_rebuilt": True,
        "all_signature_and_polynomial_cache_chunks_rebuilt_byte_identical": True,
        "direction0_complete_support_and_scalar_exponent_map_rebuilt": True,
        "direction0_scalar_exponent_nonzero_record_count": direction[
            "scalar_exponent_nonzero_record_count"
        ],
        "direction0_scalar_exponent_records_sha256": direction[
            "scalar_exponent_records_sha256"
        ],
        "stored_certificate_exactly_equal_to_live_scientific_rebuild": True,
        "IBP_scaleless_LSZ_or_integration_rule_consumed": False,
        "all_207_directions_scalarized": False,
        "current_207_dimensional_kernel_eliminated": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    replay_artifact = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=replay_payload,
        upstream_hashes=[certificate_sha256, *_base_upstreams(spec)],
    )
    _atomic_store(resolved_artifact_root, replay_artifact)
    return {
        "ok": True,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": replay_artifact["content_hash"],
        "descriptor_count": 1_591_610,
        "unique_combination_count": 183_160,
        "scalar_polynomial_term_count": 3_234_420,
        "direction0_scalar_exponent_nonzero_record_count": direction[
            "scalar_exponent_nonzero_record_count"
        ],
        "direction0_scalar_exponent_records_sha256": direction[
            "scalar_exponent_records_sha256"
        ],
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "BLOCKED_STATUS",
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "STATUS",
    "StageS4DScalarizationInventoryError",
    "build_stage_s_4d_scalarization_inventory",
    "load_stage_spec",
    "replay_stage_s_4d_scalarization_inventory",
    "stage_spec_hash",
    "validate_stage_spec",
]
