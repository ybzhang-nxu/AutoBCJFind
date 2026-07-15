"""Exact generic Stage-S residual theorem for the five-point problem.

The scientific core works in ``ZZ[s12,s23,s34,s45,s51]``.  It clears every
tree and four-dimensional Gram denominator before testing a coefficient and
then separates the 243 multilinear transverse-polarization monomials.  No
finite-field point, random point, reduction table, or integration backend is
part of the theorem.

This module deliberately consumes only the frozen residual-support,
descriptor, direct-support, and P_LSZ lineages.  The public build entry point
defaults to ``store=False``; a no-store all-direction replay is required before
any certificate may be promoted to content-addressed storage.
"""

from __future__ import annotations

from array import array
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from importlib.metadata import version as distribution_version
import ast
from copy import deepcopy
import gc
import inspect
import json
from math import comb, factorial
import multiprocessing
import os
from pathlib import Path
import queue
import resource
import tempfile
import time
import traceback
from typing import Any, Iterable, Mapping, Sequence

import yaml

try:
    from flint import fmpz_mpoly_ctx, fmpz_poly
except ImportError as exc:  # pragma: no cover - exercised by fail-closed CLI
    raise RuntimeError(
        "stage_s_generic_residual_theorem requires python-flint 0.8.x"
    ) from exc

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/stage_s_generic_residual_theorem_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/stage-s-generic-residual-theorem"

STAGE_ID = "5pt-stage-s-generic-residual-theorem-v1"
STATUS = "S_GENERIC_RESIDUAL_THEOREM_CERTIFIED"

DESCRIPTOR_SCHEMA_ID = "FB-RSC-PHYSICAL-SOURCE-v1"
DESCRIPTOR_CHUNK_TYPE = "FullBasisPhysicalSourceDescriptorChunk"
DIRECTION_TYPE = "FullBasisResidualDirectionClassification"
SUPPORT_CHUNK_TYPE = "FullBasisResidualDirectionSupportChunk"
DIRECT_MAP_TYPE = "StageSAll207DirectScalarMap"
GENERIC_DIRECTION_LEDGER_TYPE = "StageSGenericResidualDirectionProofLedger"
GENERIC_CERTIFICATE_TYPE = "StageSGenericResidualTheoremCertificate"
GENERIC_CLEAN_REPLAY_TYPE = "StageSGenericResidualTheoremCleanReplay"

PAIR_ORDER: tuple[tuple[int, int], ...] = tuple(
    (left, right) for left in range(5) for right in range(left + 1, 5)
)
PAIR_INDEX = {pair: index for index, pair in enumerate(PAIR_ORDER)}
ADJACENT_PAIRS = frozenset({(0, 1), (1, 2), (2, 3), (3, 4), (0, 4)})
ZERO_EXPONENT = (0, 0, 0, 0, 0)
POLARIZATION_MONOMIAL_COUNT = 3**5


class StageSGenericResidualTheoremError(RuntimeError):
    """Fail-closed input, structural, or exact-coefficient error."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects duplicate keys at every mapping depth."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in mapping
        except TypeError as exc:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                "found an unhashable mapping key",
                key_node.start_mark,
            ) from exc
        if duplicate:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key {key!r}",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


@dataclass(frozen=True, slots=True)
class DescriptorMeta:
    powers: tuple[int, int, int, int, int]
    prefactor_exponents: tuple[int, ...]
    tensor_signature: tuple[Any, ...]
    route_signature: tuple[tuple[int, ...], ...]
    e_count: int
    l_count: int

    @property
    def route_count(self) -> int:
        return len(self.route_signature)

    @property
    def affine_count(self) -> int:
        return self.l_count + self.route_count

    @property
    def determinant_power(self) -> int:
        return self.e_count + self.l_count


@dataclass(frozen=True, slots=True)
class WeightedDescriptor:
    meta: DescriptorMeta
    integer_weight: int
    descriptor_sha256: str = ""


@dataclass(frozen=True, slots=True)
class RowProof:
    exponent: tuple[int, int, int, int, int]
    input_descriptor_count: int
    route_scalar_update_count: int
    nonzero_tensor_beta_group_count: int
    scalar_polynomial_term_count: int
    determinant_clear_power: int
    pair_denominator_clear_exponents: tuple[int, ...]
    homogeneous_degree: int
    independent_unisolvent_node_bound: int
    polarization_monomial_count: int
    coefficient_update_count: int
    nonzero_polarization_coefficient_count: int
    zero_stream_sha256: str
    input_commitment_sha256: str
    scalar_group_commitment_sha256: str


@dataclass(frozen=True, slots=True)
class FrozenInputs:
    descriptor_lookup: Mapping[str, DescriptorMeta]
    batch: Mapping[str, Any]
    direction_map_sha256s: tuple[str, ...]
    lsz_certificate: Mapping[str, Any]
    lsz_clean_replay: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class DirectionWeightMetadata:
    direction_index: int
    direction_map_sha256: str
    upstream_direction_sha256: str
    integer_row_normalization_scale: int
    direct_support_record_count: int
    blocked_support_record_count: int
    category_expanded_support_record_count: int
    non_scaleless_rows: tuple[tuple[int, int, int, int, int], ...]


@dataclass(frozen=True, slots=True)
class All207WeightStore:
    """Compact descriptor-major characteristic-zero weights for all directions."""

    descriptor_digests: tuple[str, ...]
    descriptor_metas: tuple[DescriptorMeta, ...]
    descriptor_lane_offsets: array
    direction_lanes: array
    integer_weights: array
    zero_lane_descriptor_count: int
    directions: tuple[DirectionWeightMetadata, ...]
    descriptor_indices_by_powers: Mapping[tuple[int, ...], array]
    global_non_scaleless_rows: tuple[tuple[int, int, int, int, int], ...]


@dataclass(frozen=True, slots=True)
class _GlobalZZScalarRowState:
    row_index: int
    exponent: tuple[int, int, int, int, int]
    active_direction_indices: tuple[int, ...]
    descriptor_row_incidence_count: int
    nonzero_lane_candidate_count: int
    determinant_clear_power: int
    pair_clear: tuple[int, ...]
    homogeneous_degree: int
    homogeneous_monomials: tuple[tuple[int, ...], ...]
    homogeneous_rank_by_code: Mapping[int, int]
    structural_weight_group_count: int
    scalar_group_update_count: int
    scalar_vector_update_count: int
    scalar_vector_term_count: int
    scalar_groups: Mapping[tuple[tuple[Any, ...], tuple[int, ...]], Mapping[int, Any]]
    input_commitment_sha256: str
    scalar_group_commitment_sha256: str


def _freeze(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, _freeze(item)) for key, item in value.items()))
    return value


def _jsonable(value: Any) -> Any:
    if isinstance(value, tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(char not in "0123456789abcdef" for char in value)
    ):
        raise StageSGenericResidualTheoremError(f"invalid {label} hash")
    return value


def _read_typed(root: Path, artifact_type: str, digest: str, spec_hash: str) -> dict[str, Any]:
    path = root / artifact_type / f"{digest}.json"
    artifact = read_artifact(path, expected_content_hash=digest)
    if (
        artifact.get("artifact_type") != artifact_type
        or artifact.get("spec_hash") != spec_hash
    ):
        raise StageSGenericResidualTheoremError(
            f"typed artifact lineage changed for {artifact_type}"
        )
    return artifact


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _source_audit(spec: Mapping[str, Any]) -> None:
    pins = spec["source_pins"]
    module_path = (ROOT / pins["module_path"]).resolve(strict=True)
    if module_path != Path(__file__).resolve():
        raise StageSGenericResidualTheoremError("module source pin path changed")
    expected = pins.get("module_sha256")
    if expected not in (None, "DRAFT") and _sha256_file(module_path) != expected:
        raise StageSGenericResidualTheoremError("module source pin changed")
    script_path = (ROOT / pins["script_path"]).resolve(strict=True)
    expected_script = pins.get("script_sha256")
    if (
        expected_script not in (None, "DRAFT")
        and _sha256_file(script_path) != expected_script
    ):
        raise StageSGenericResidualTheoremError("script source pin changed")
    artifact_dag_path = (ROOT / pins["artifact_dag_path"]).resolve(strict=True)
    if _sha256_file(artifact_dag_path) != pins["artifact_dag_sha256"]:
        raise StageSGenericResidualTheoremError("artifact DAG source pin changed")
    for path_key, hash_key, label in (
        ("test_path", "test_sha256", "focused test"),
        ("documentation_path", "documentation_sha256", "documentation"),
    ):
        pinned_path = (ROOT / pins[path_key]).resolve(strict=True)
        pinned_hash = pins.get(hash_key)
        if pinned_hash not in (None, "DRAFT") and _sha256_file(pinned_path) != pinned_hash:
            raise StageSGenericResidualTheoremError(f"{label} source pin changed")
    source = inspect.getsource(inspect.getmodule(_source_audit))
    _audit_import_tree(source, pins["forbidden_source_tokens"])
    _audit_import_tree(
        script_path.read_text(encoding="utf-8"),
        pins["forbidden_source_tokens"],
    )
    required_flint = pins["required_python_flint_major_minor"] + "."
    if not distribution_version("python-flint").startswith(required_flint):
        raise StageSGenericResidualTheoremError("python-flint version pin changed")


def _audit_import_tree(source: str, forbidden_modules: Sequence[str]) -> None:
    """Reject exact, child, and relative/suffix imports across the blind boundary."""

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise StageSGenericResidualTheoremError("source AST is invalid") from exc
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imported.add(module)
            for alias in node.names:
                imported.add(f"{module}.{alias.name}".strip("."))
                imported.add(alias.name)
    for forbidden in forbidden_modules:
        if not isinstance(forbidden, str) or not forbidden:
            raise StageSGenericResidualTheoremError("invalid forbidden import contract")
        suffix = forbidden.rsplit(".", 1)[-1]
        for module in imported:
            if (
                module == forbidden
                or module.startswith(forbidden + ".")
                or module == suffix
                or module.endswith("." + suffix)
            ):
                raise StageSGenericResidualTheoremError(
                    f"forbidden production import present: {module}"
                )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self claims, implementation pins, and performance-only tuning."""

    scientific = deepcopy(dict(spec))
    scientific.pop("stage_spec_raw_sha256", None)
    scientific.pop("stage_spec_sha256", None)
    scientific.pop("answer_blind_pre_promotion_qualification", None)
    scientific.pop("formal_promotion_registry", None)
    pins = dict(scientific.get("source_pins", {}))
    retained_pins = {
        key: pins[key]
        for key in ("required_python_flint_major_minor", "forbidden_source_tokens")
        if key in pins
    }
    scientific["source_pins"] = retained_pins
    execution = dict(scientific.get("execution", {}))
    for key in (
        "process_start_method",
        "worker_count",
        "scalar_row_supervisor_count",
        "polarization_worker_count_per_active_row",
        "input_load_worker_count",
        "worker_count_is_performance_only",
        "child_thread_count",
        "deterministic_schedule",
        "second_row_start_minimum_MemAvailable_GiB",
        "hard_throttle_below_MemAvailable_GiB",
        "system_swap_delta_tolerance_kib",
        "hard_throttle_above_system_swap_delta_tolerance",
        "hard_throttle_on_positive_process_tree_swap",
    ):
        execution.pop(key, None)
    scientific["execution"] = execution
    return scientific


def _validate_stage_spec_contract(spec: Mapping[str, Any]) -> None:
    execution = spec.get("execution")
    if not isinstance(execution, Mapping) or (
        execution.get("second_row_start_minimum_MemAvailable_GiB") != 70
        or execution.get("hard_throttle_below_MemAvailable_GiB") != 20
        or execution.get("system_swap_delta_tolerance_kib")
        != _SYSTEM_SWAP_DELTA_TOLERANCE_KIB
        or execution.get("hard_throttle_above_system_swap_delta_tolerance")
        is not True
        or execution.get("hard_throttle_on_positive_process_tree_swap") is not True
    ):
        raise StageSGenericResidualTheoremError(
            "StageSpec scheduler resource contract changed"
        )
    degree_contract = spec.get("common_denominator_and_degree_contract")
    if not isinstance(degree_contract, Mapping) or (
        degree_contract.get("registered_homogeneous_degree_minimum") != 6
        or degree_contract.get("registered_homogeneous_degree_maximum") != 17
        or degree_contract.get("observed_all207_main_degree_minimum") != 12
        or degree_contract.get("observed_all207_main_degree_maximum") != 17
        or degree_contract.get("any_degree_mismatch_is_fatal") is not True
    ):
        raise StageSGenericResidualTheoremError(
            "StageSpec homogeneous degree range contract changed"
        )
    identity = spec.get("deterministic_identity_reconstruction")
    if not isinstance(identity, Mapping) or (
        identity.get("primary")
        != "exact_five_variable_ZZ_polynomial_with_external_207_component_coefficient_vectors"
        or identity.get("direction_lane_is_not_a_polynomial_variable") is not True
        or identity.get("polynomial_variable_count") != 5
        or identity.get("coefficient_vector_width") != 207
        or identity.get("primary_sparse_chain_newton_nodes_actually_evaluated") != 0
        or identity.get("no_finite_field_or_Schwartz_Zippel_claim") is not True
    ):
        raise StageSGenericResidualTheoremError(
            "StageSpec exact coefficient-vector contract changed"
        )
    expected_node_counts = {
        str(degree): comb(degree + 4, 4) for degree in range(6, 18)
    }
    if (
        identity.get("newton_dimension_after_dehomogenization") != 4
        or identity.get("registered_degrees_and_node_counts")
        != expected_node_counts
    ):
        raise StageSGenericResidualTheoremError(
            "StageSpec characteristic-zero node registry changed"
        )
    cross_checks = spec.get("cross_checks")
    selected_sparse_rows = [
        {
            "direction_index": 12,
            "row_position": 7,
            "scalar_exponent": [-2, 1, 1, 1, 1],
            "homogeneous_degree": 6,
            "input_descriptor_count": 12,
        },
        {
            "direction_index": 17,
            "row_position": 1,
            "scalar_exponent": [-3, 0, 1, 1, 1],
            "homogeneous_degree": 10,
            "input_descriptor_count": 124,
        },
    ]
    if (
        not isinstance(cross_checks, Mapping)
        or cross_checks.get("explicit_sparse_representative_degrees")
        != [6, 7, 8, 9, 10, 12, 17]
        or cross_checks.get("pre_registered_sparse_direction_row_crosschecks")
        != selected_sparse_rows
        or cross_checks.get("sparse_row_selection_used_zero_results") is not False
        or cross_checks.get("registered_sparse_direction_row_proof_sha256s")
        != {
            "direction_12_row_7": (
                "05fbaf369c3254539ac4231f806b22f43c9bb39808a426a296b9fac2b15b03a4"
            ),
            "direction_17_row_1": (
                "932f4e84c97da656835afce7e630181cb764b852ff7ab64c39811368a0543c88"
            ),
        }
        or cross_checks.get(
            "representative_Newton_evaluation_is_an_independent_secondary_chain"
        )
        is not True
    ):
        raise StageSGenericResidualTheoremError(
            "StageSpec explicit sparse cross-check registry changed"
        )
    artifact_plan = spec.get("artifact_plan")
    if artifact_plan != {
        "direction_ledger_type": GENERIC_DIRECTION_LEDGER_TYPE,
        "certificate_type": GENERIC_CERTIFICATE_TYPE,
        "clean_replay_type": GENERIC_CLEAN_REPLAY_TYPE,
        "direction_ledger_count": 207,
        "formal_build_order": "direction_ledgers_then_certificate_root_last",
        "formal_replay_order": (
            "strict_compare_207_ledgers_and_certificate_then_clean_root_last"
        ),
        "content_addressed_create_once": True,
    }:
        raise StageSGenericResidualTheoremError("StageSpec artifact plan changed")
    execution = spec.get("execution")
    if not isinstance(execution, Mapping) or (
        execution.get("default_store") is not False
        or execution.get("CLI_discovery_action") != "--discover-no-store"
        or execution.get("CLI_formal_build_action") != "--build-formal"
        or execution.get("CLI_formal_replay_action") != "--replay-formal"
        or execution.get("programmatic_formal_write_authorization_default")
        is not False
    ):
        raise StageSGenericResidualTheoremError(
            "StageSpec CLI authorization boundary changed"
        )
    composition = spec.get("downstream_coordinate_composition_interface")
    if not isinstance(composition, Mapping) or dict(composition) != {
        "coordinate_bridge_certificate_sha256": (
            "ca2111403204cd8d2eae924c9a85ff4488514ad3e9b0cafa55648d5c86a61c46"
        ),
        "coordinate_bridge_clean_replay_sha256": (
            "ad70cd34a844feab3f2dc3b2c21db2cba77a286e0b8963845b7f88d92163af0d"
        ),
        "coordinate_bridge_is_not_consumed_by_this_theorem": True,
        "required_generic_direction_ledger_fields": [
            "direction_index",
            "direction_map_sha256",
            "upstream_direction_sha256",
            "ordered_direction_row_proofs",
            "ordered_direction_row_proof_sha256s",
            "direction_ledger_sha256",
        ],
    }:
        raise StageSGenericResidualTheoremError(
            "StageSpec coordinate composition interface changed"
        )
    promotion = spec.get("formal_promotion_registry")
    promoted_build_keys = (
        "final_live_proof_capability_sha256",
        "final_all207_global_proof_root_sha256",
        "direction_ledger_artifact_root_sha256",
        "certificate_sha256",
    )
    if not isinstance(promotion, Mapping) or type(
        promotion.get("promotion_authorized")
    ) is not bool:
        raise StageSGenericResidualTheoremError(
            "StageSpec formal promotion registry changed"
        )
    if promotion["promotion_authorized"] is False:
        if any(
            promotion.get(key) != "DRAFT_UNAUTHORIZED"
            for key in (*promoted_build_keys, "clean_replay_sha256")
        ):
            raise StageSGenericResidualTheoremError(
                "unauthorized formal registry contains a promoted root"
            )
    else:
        for key in promoted_build_keys:
            _require_hash(promotion.get(key), f"formal registry {key}")
        clean_root = promotion.get("clean_replay_sha256")
        if clean_root != "DRAFT_PENDING_REPLAY":
            _require_hash(clean_root, "formal registry clean_replay_sha256")


def load_spec(path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    raw = path.read_bytes()
    raw_hash = sha256(raw).hexdigest()
    try:
        spec = yaml.load(raw, Loader=_UniqueKeySafeLoader)
    except yaml.YAMLError as exc:
        raise StageSGenericResidualTheoremError(
            "invalid or duplicate-key StageSpec YAML"
        ) from exc
    if not isinstance(spec, dict) or spec.get("stage_id") != STAGE_ID:
        raise StageSGenericResidualTheoremError("wrong or invalid StageSpec")
    expected_raw = spec.get("stage_spec_raw_sha256")
    if expected_raw not in (None, "DRAFT", raw_hash):
        raise StageSGenericResidualTheoremError("StageSpec raw hash changed")
    spec_hash = canonical_json_hash(_scientific_spec_view(spec))
    expected_scientific = spec.get("stage_spec_sha256")
    if expected_scientific not in (None, "DRAFT", spec_hash):
        raise StageSGenericResidualTheoremError("StageSpec scientific hash changed")
    _validate_stage_spec_contract(spec)
    _source_audit(spec)
    return spec, raw_hash, spec_hash


def route_scaleless_class(exponent: Sequence[int]) -> str | None:
    if len(exponent) != 5 or any(type(value) is not int for value in exponent):
        raise StageSGenericResidualTheoremError("invalid scalar exponent")
    positive = tuple(index for index, value in enumerate(exponent) if value > 0)
    if not positive:
        return "POLYNOMIAL_NO_LOOP_DENOMINATOR_SCALELESS"
    if len(positive) == 1:
        return "MASSLESS_TADPOLE_AFTER_LOOP_SHIFT_SCALELESS"
    if len(positive) == 2 and tuple(sorted(positive)) in ADJACENT_PAIRS:
        return "ADJACENT_MASSLESS_EXTERNAL_BUBBLE_AFTER_LOOP_SHIFT_SCALELESS"
    return None


def _compositions_at_most(total: int) -> tuple[tuple[int, ...], ...]:
    if not 0 <= total <= 4:
        raise StageSGenericResidualTheoremError("affine degree left frozen range")
    output: list[tuple[int, ...]] = []

    def visit(position: int, remaining: int, prefix: list[int]) -> None:
        if position == 4:
            for value in range(remaining + 1):
                output.append(tuple(prefix + [value]))
            return
        for value in range(remaining + 1):
            visit(position + 1, remaining - value, prefix + [value])

    visit(0, total, [])
    return tuple(output)


COMPOSITIONS = tuple(_compositions_at_most(degree) for degree in range(5))


def _newton_simplex(dimension: int, degree: int) -> tuple[tuple[int, ...], ...]:
    output: list[tuple[int, ...]] = []

    def exact(total: int, position: int, prefix: list[int]) -> None:
        if position == dimension - 1:
            output.append(tuple(prefix + [total]))
            return
        for value in range(total + 1):
            exact(total - value, position + 1, prefix + [value])

    for total in range(degree + 1):
        exact(total, 0, [])
    if len(output) != comb(degree + dimension, dimension):
        raise StageSGenericResidualTheoremError("Newton simplex count mismatch")
    return tuple(output)


def pre_registered_newton_nodes(max_degree: int = 17) -> dict[int, tuple[tuple[int, ...], ...]]:
    if not 6 <= max_degree <= 17:
        raise StageSGenericResidualTheoremError("Newton maximum degree changed")
    return {degree: _newton_simplex(4, degree) for degree in range(6, max_degree + 1)}


def _det3(matrix: Sequence[Sequence[Any]]) -> Any:
    return (
        matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1])
        - matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0])
        + matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0])
    )


class CovariantPolynomialRing:
    """Frozen five-invariant ring and four-dimensional Gram identities."""

    def __init__(self) -> None:
        self.context = fmpz_mpoly_ctx.get(("s12", "s23", "s34", "s45", "s51"))
        s12, s23, s34, s45, s51 = self.context.gens()[:5]
        self.zero = self.context.constant(0)
        self.one = self.context.constant(1)
        # PAIR_ORDER = 12,13,14,15,23,24,25,34,35,45.
        self.pair_forms = (
            s12,
            s45 - s12 - s23,
            s23 - s45 - s51,
            s51,
            s23,
            s51 - s23 - s34,
            s34 - s51 - s12,
            s34,
            s12 - s34 - s45,
            s45,
        )
        self.gram = tuple(
            tuple(
                self.zero
                if row == column
                else self.pair_forms[PAIR_INDEX[tuple(sorted((row, column)))]]
                for column in range(4)
            )
            for row in range(4)
        )
        adjugate: list[list[Any]] = [[self.zero for _ in range(4)] for _ in range(4)]
        for row in range(4):
            for column in range(4):
                minor = [
                    [
                        self.gram[source_row][source_column]
                        for source_column in range(4)
                        if source_column != row
                    ]
                    for source_row in range(4)
                    if source_row != column
                ]
                value = _det3(minor)
                adjugate[row][column] = -value if (row + column) % 2 else value
        self.adjugate = tuple(tuple(row) for row in adjugate)
        self.determinant = sum(
            (self.gram[0][column] * self.adjugate[column][0] for column in range(4)),
            self.zero,
        )
        if self.determinant.is_zero() or self.determinant.total_degree() != 4:
            raise StageSGenericResidualTheoremError("Gram determinant contract failed")
        # u[leg][basis][slot] gives k_basis.e_leg in three transverse variables.
        u: list[list[list[int]]] = []
        for leg in range(5):
            values = [[0, 0, 0] for _ in range(4)]
            if leg < 4:
                slot = 0
                for basis in range(4):
                    if basis != leg:
                        values[basis][slot] = 1
                        slot += 1
            else:
                values[0][0] = values[1][1] = values[2][2] = 1
                values[3] = [-1, -1, -1]
            u.append(values)
        self.u = tuple(tuple(tuple(row) for row in leg) for leg in u)
        self._e_cache: dict[tuple[int, int], tuple[tuple[Any, ...], ...]] = {}
        self._k_cache: dict[tuple[int, tuple[int, ...]], tuple[int, int, int]] = {}
        self._l_cache: dict[
            tuple[int, tuple[int, ...]], dict[tuple[int, ...], tuple[Any, Any, Any]]
        ] = {}
        self._route_cache: dict[
            tuple[tuple[int, ...], ...], dict[tuple[int, ...], Any]
        ] = {}
        self._slot_tensor_cache: dict[
            tuple[tuple[Any, ...], int, tuple[int, ...]],
            dict[tuple[int, ...], Any],
        ] = {}

    def route_polynomial(self, signature: tuple[tuple[int, ...], ...]) -> dict[tuple[int, ...], Any]:
        cached = self._route_cache.get(signature)
        if cached is not None:
            return cached
        polynomial = {ZERO_EXPONENT: self.one}
        for shift in signature:
            if len(shift) != 5:
                raise StageSGenericResidualTheoremError("route shift width changed")
            basis = [shift[index] - shift[4] for index in range(4)]
            constants = Counter(
                {
                    (left, right): shift[left] * shift[right]
                    for left in range(5)
                    for right in range(left + 1, 5)
                }
            )
            constants[(0, 1)] += -basis[1] + basis[2]
            constants[(3, 4)] += -basis[2] + basis[3]
            factor = {
                ZERO_EXPONENT: sum(
                    (
                        coefficient * self.pair_forms[PAIR_INDEX[pair]]
                        for pair, coefficient in constants.items()
                        if coefficient
                    ),
                    self.zero,
                )
            }
            y_coefficients = (
                1 - basis[0],
                basis[0] - basis[1],
                basis[1] - basis[2],
                basis[2] - basis[3],
                basis[3],
            )
            for index, coefficient in enumerate(y_coefficients):
                if coefficient:
                    exponent = [0] * 5
                    exponent[index] = 1
                    factor[tuple(exponent)] = self.context.constant(coefficient)
            updated: dict[tuple[int, ...], Any] = {}
            for left_exponent, left_value in polynomial.items():
                for right_exponent, right_value in factor.items():
                    exponent = tuple(
                        left + right
                        for left, right in zip(left_exponent, right_exponent)
                    )
                    updated[exponent] = updated.get(exponent, self.zero) + left_value * right_value
            polynomial = {
                exponent: value for exponent, value in updated.items() if not value.is_zero()
            }
        self._route_cache[signature] = polynomial
        return polynomial

    def e_factor(self, left: int, right: int) -> tuple[tuple[Any, ...], ...]:
        key = tuple(sorted((left, right)))
        cached = self._e_cache.get(key)
        if cached is not None:
            return cached
        values: list[list[Any]] = [[self.zero for _ in range(3)] for _ in range(3)]
        for left_slot in range(3):
            for right_slot in range(3):
                value = self.zero
                for left_basis in range(4):
                    left_coefficient = self.u[left][left_basis][left_slot]
                    if not left_coefficient:
                        continue
                    for right_basis in range(4):
                        right_coefficient = self.u[right][right_basis][right_slot]
                        if right_coefficient:
                            value += (
                                2
                                * left_coefficient
                                * right_coefficient
                                * self.adjugate[left_basis][right_basis]
                            )
                values[left_slot][right_slot] = value
        output = tuple(tuple(row) for row in values)
        self._e_cache[key] = output
        return output

    def k_factor(self, leg: int, shift: tuple[int, ...]) -> tuple[int, int, int]:
        key = (leg, shift)
        cached = self._k_cache.get(key)
        if cached is not None:
            return cached
        basis = [shift[index] - shift[4] for index in range(4)]
        output = tuple(
            sum(basis[index] * self.u[leg][index][slot] for index in range(4))
            for slot in range(3)
        )
        self._k_cache[key] = output
        return output

    def l_factor(
        self, leg: int, shift: tuple[int, ...]
    ) -> dict[tuple[int, ...], tuple[Any, Any, Any]]:
        key = (leg, shift)
        cached = self._l_cache.get(key)
        if cached is not None:
            return cached
        adj_u = tuple(
            tuple(
                sum(
                    (
                        self.adjugate[row][basis] * self.u[leg][basis][slot]
                        for basis in range(4)
                        if self.u[leg][basis][slot]
                    ),
                    self.zero,
                )
                for slot in range(3)
            )
            for row in range(4)
        )
        k_value = self.k_factor(leg, shift)
        prefix_differences = (
            self.zero,
            self.pair_forms[PAIR_INDEX[(0, 1)]],
            self.pair_forms[PAIR_INDEX[(3, 4)]]
            - self.pair_forms[PAIR_INDEX[(0, 1)]],
            -self.pair_forms[PAIR_INDEX[(3, 4)]],
        )
        constant = tuple(
            self.determinant * k_value[slot]
            - sum(
                (
                    adj_u[row][slot] * prefix_differences[row]
                    for row in range(4)
                ),
                self.zero,
            )
            for slot in range(3)
        )
        y_values = (
            tuple(-adj_u[0][slot] for slot in range(3)),
            tuple(adj_u[0][slot] - adj_u[1][slot] for slot in range(3)),
            tuple(adj_u[1][slot] - adj_u[2][slot] for slot in range(3)),
            tuple(adj_u[2][slot] - adj_u[3][slot] for slot in range(3)),
            tuple(adj_u[3][slot] for slot in range(3)),
        )
        output = {ZERO_EXPONENT: constant}
        for index, values in enumerate(y_values):
            exponent = [0] * 5
            exponent[index] = 1
            output[tuple(exponent)] = values
        self._l_cache[key] = output
        return output

    def tensor_coefficient(
        self,
        signature: tuple[Any, ...],
        beta: tuple[int, ...],
        determinant_clear_power: int,
    ) -> dict[int, Any]:
        state: dict[tuple[tuple[int, ...], tuple[int, ...]], Any] = {
            (ZERO_EXPONENT, (-1, -1, -1, -1, -1)): self.one
        }
        determinant_power = 0
        for factor in signature:
            kind = factor[0]
            choices: list[tuple[tuple[int, ...], tuple[tuple[int, int], ...], Any]] = []
            if kind == "E":
                left, right = factor[1] - 1, factor[2] - 1
                determinant_power += 1
                matrix = self.e_factor(left, right)
                for left_slot in range(3):
                    for right_slot in range(3):
                        value = matrix[left_slot][right_slot]
                        if not value.is_zero():
                            choices.append(
                                (
                                    ZERO_EXPONENT,
                                    ((left, left_slot), (right, right_slot)),
                                    value,
                                )
                            )
            elif kind == "KDOT_E":
                leg, shift = factor[1] - 1, tuple(factor[2])
                for slot, value in enumerate(self.k_factor(leg, shift)):
                    if value:
                        choices.append((ZERO_EXPONENT, ((leg, slot),), self.context.constant(value)))
            elif kind == "L":
                leg, shift = factor[1] - 1, tuple(factor[2])
                determinant_power += 1
                for exponent, values in self.l_factor(leg, shift).items():
                    for slot, value in enumerate(values):
                        if not value.is_zero():
                            choices.append((exponent, ((leg, slot),), value))
            else:
                raise StageSGenericResidualTheoremError(f"unknown tensor factor {kind!r}")
            updated: dict[tuple[tuple[int, ...], tuple[int, ...]], Any] = {}
            for (old_exponent, old_slots), old_value in state.items():
                for exponent, assignments, value in choices:
                    new_exponent = tuple(
                        left + right for left, right in zip(old_exponent, exponent)
                    )
                    if any(new_exponent[index] > beta[index] for index in range(5)):
                        continue
                    slots = list(old_slots)
                    valid = True
                    for leg, slot in assignments:
                        if slots[leg] != -1:
                            valid = False
                            break
                        slots[leg] = slot
                    if not valid:
                        raise StageSGenericResidualTheoremError(
                            "tensor signature is not multilinear in five distinct legs"
                        )
                    key = (new_exponent, tuple(slots))
                    updated[key] = updated.get(key, self.zero) + old_value * value
            state = {key: value for key, value in updated.items() if not value.is_zero()}
        if not 1 <= determinant_power <= determinant_clear_power <= 4:
            raise StageSGenericResidualTheoremError("Gram clear power contract failed")
        padding = self.determinant ** (determinant_clear_power - determinant_power)
        output: dict[int, Any] = {}
        for (exponent, slots), value in state.items():
            if exponent != beta:
                continue
            if min(slots) < 0:
                raise StageSGenericResidualTheoremError("incomplete polarization assignment")
            index = 0
            for slot in slots:
                index = 3 * index + slot
            output[index] = output.get(index, self.zero) + value * padding
        return {index: value for index, value in output.items() if not value.is_zero()}

    def tensor_coefficient_for_slots(
        self,
        signature: tuple[Any, ...],
        beta: tuple[int, ...],
        determinant_clear_power: int,
        slots: tuple[int, int, int, int, int],
    ) -> Any:
        """Return one polarization-monomial coefficient without building 243 peers."""

        if len(slots) != 5 or any(not 0 <= slot < 3 for slot in slots):
            raise StageSGenericResidualTheoremError("invalid polarization slots")
        return self.tensor_coefficients_for_slots_all_beta(
            signature, determinant_clear_power, slots
        ).get(beta, self.zero)

    def tensor_coefficients_for_slots_all_beta(
        self,
        signature: tuple[Any, ...],
        determinant_clear_power: int,
        slots: tuple[int, int, int, int, int],
    ) -> dict[tuple[int, ...], Any]:
        """Build every L/route-beta coefficient once for one signature and slot."""

        if len(slots) != 5 or any(not 0 <= slot < 3 for slot in slots):
            raise StageSGenericResidualTheoremError("invalid polarization slots")
        cache_key = (signature, determinant_clear_power, slots)
        cached = self._slot_tensor_cache.get(cache_key)
        if cached is not None:
            return cached
        constant = self.one
        l_polynomial: dict[tuple[int, ...], Any] = {ZERO_EXPONENT: self.one}
        determinant_power = 0
        seen_legs: list[int] = []
        for factor in signature:
            kind = factor[0]
            if kind == "E":
                left, right = factor[1] - 1, factor[2] - 1
                seen_legs.extend((left, right))
                determinant_power += 1
                constant *= self.e_factor(left, right)[slots[left]][slots[right]]
            elif kind == "KDOT_E":
                leg, shift = factor[1] - 1, tuple(factor[2])
                seen_legs.append(leg)
                constant *= self.k_factor(leg, shift)[slots[leg]]
            elif kind == "L":
                leg, shift = factor[1] - 1, tuple(factor[2])
                seen_legs.append(leg)
                determinant_power += 1
                factor_polynomial = {
                    exponent: values[slots[leg]]
                    for exponent, values in self.l_factor(leg, shift).items()
                    if not values[slots[leg]].is_zero()
                }
                updated: dict[tuple[int, ...], Any] = {}
                for old_exponent, old_value in l_polynomial.items():
                    for exponent, value in factor_polynomial.items():
                        new_exponent = tuple(
                            left + right
                            for left, right in zip(old_exponent, exponent)
                        )
                        updated[new_exponent] = (
                            updated.get(new_exponent, self.zero) + old_value * value
                        )
                l_polynomial = {
                    exponent: value
                    for exponent, value in updated.items()
                    if not value.is_zero()
                }
            else:
                raise StageSGenericResidualTheoremError(f"unknown tensor factor {kind!r}")
            if constant.is_zero():
                self._slot_tensor_cache[cache_key] = {}
                return self._slot_tensor_cache[cache_key]
        if tuple(sorted(seen_legs)) != (0, 1, 2, 3, 4):
            raise StageSGenericResidualTheoremError(
                "tensor signature is not multilinear in five distinct legs"
            )
        if not 1 <= determinant_power <= determinant_clear_power <= 4:
            raise StageSGenericResidualTheoremError("Gram clear power contract failed")
        padding = self.determinant ** (
            determinant_clear_power - determinant_power
        )
        output = {
            beta: constant * coefficient * padding
            for beta, coefficient in l_polynomial.items()
            if not coefficient.is_zero()
        }
        output = {
            beta: coefficient
            for beta, coefficient in output.items()
            if not coefficient.is_zero()
        }
        self._slot_tensor_cache[cache_key] = output
        return output


def _prefactor_exponents(components: Sequence[Any]) -> tuple[int, ...]:
    exponents = [0] * len(PAIR_ORDER)
    for subset in components[1]:
        if len(subset) != 2:
            raise StageSGenericResidualTheoremError("tree factor is not a two-leg invariant")
        pair = tuple(index - 1 for index in subset)
        exponents[PAIR_INDEX[pair]] -= 1
    for left, right, exponent in components[5]:
        if exponent != 1:
            raise StageSGenericResidualTheoremError("physical-s exponent left frozen +1")
        exponents[PAIR_INDEX[(left - 1, right - 1)]] += exponent
    return tuple(exponents)


def descriptor_meta(components: Sequence[Any]) -> DescriptorMeta:
    if len(components) != 6 or components[2]:
        raise StageSGenericResidualTheoremError("descriptor is not direct six-component data")
    powers = tuple(components[0])
    if len(powers) != 5 or any(type(value) is not int for value in powers):
        raise StageSGenericResidualTheoremError("descriptor denominator powers changed")
    tensor = tuple(
        tuple(factor)
        if factor[0] == "E"
        else (factor[0], factor[1], tuple(factor[2]))
        for factor in components[4]
    )
    legs: list[int] = []
    e_count = l_count = 0
    for factor in tensor:
        if factor[0] == "E":
            e_count += 1
            legs.extend((factor[1], factor[2]))
        elif factor[0] in ("KDOT_E", "L"):
            l_count += factor[0] == "L"
            legs.append(factor[1])
        else:
            raise StageSGenericResidualTheoremError("unknown tensor factor kind")
    route = tuple(tuple(shift) for shift in components[3])
    if (
        tuple(sorted(legs)) != (1, 2, 3, 4, 5)
        or not 1 <= e_count + l_count <= 4
        or l_count + len(route) > 4
        or len(route) > 2
    ):
        raise StageSGenericResidualTheoremError("direct tensor/affine structural envelope changed")
    return DescriptorMeta(
        powers=powers,  # type: ignore[arg-type]
        prefactor_exponents=_prefactor_exponents(components),
        tensor_signature=tensor,
        route_signature=route,
        e_count=e_count,
        l_count=l_count,
    )


def _candidate_alpha(meta: DescriptorMeta, exponent: Sequence[int]) -> tuple[int, ...] | None:
    alpha = tuple(left - right for left, right in zip(meta.powers, exponent))
    if min(alpha) < 0 or sum(alpha) > meta.affine_count:
        return None
    return alpha


def _polynomial_terms(polynomial: Any) -> list[list[Any]]:
    return [
        [[int(value) for value in monomial], int(coefficient)]
        for monomial, coefficient in sorted(polynomial.to_dict().items())
        if coefficient
    ]


def _require_exact_homogeneous_degree(polynomial: Any, degree: int, label: str) -> None:
    if polynomial.is_zero():
        return
    terms = polynomial.to_dict()
    if not terms or any(sum(monomial) != degree for monomial in terms):
        raise StageSGenericResidualTheoremError(
            f"{label} is not exactly homogeneous of live degree {degree}"
        )


def prove_row_exact(
    ring: CovariantPolynomialRing,
    records: Sequence[WeightedDescriptor],
    exponent: tuple[int, int, int, int, int],
    registered_nodes: Mapping[int, Sequence[tuple[int, ...]]],
) -> RowProof:
    candidates: list[tuple[WeightedDescriptor, tuple[int, ...]]] = []
    for record in records:
        alpha = _candidate_alpha(record.meta, exponent)
        if alpha is not None:
            candidates.append((record, alpha))
    if not candidates:
        raise StageSGenericResidualTheoremError("registered conservative row has no descriptor")
    determinant_clear_power = max(
        record.meta.determinant_power for record, _ in candidates
    )
    pair_clear = tuple(
        max(
            0,
            max(-record.meta.prefactor_exponents[index] for record, _ in candidates),
        )
        for index in range(len(PAIR_ORDER))
    )
    if any(value < 0 or value > 3 for value in pair_clear):
        raise StageSGenericResidualTheoremError("pair denominator clear power changed")
    degrees = set()
    for record, alpha in candidates:
        meta = record.meta
        degree = (
            3 * meta.determinant_power
            + meta.affine_count
            - sum(alpha)
            + 4 * (determinant_clear_power - meta.determinant_power)
            + sum(
                exponent_value + clear_value
                for exponent_value, clear_value in zip(
                    meta.prefactor_exponents, pair_clear
                )
            )
        )
        degrees.add(degree)
    if len(degrees) != 1:
        raise StageSGenericResidualTheoremError(
            "cleared row terms are not exactly homogeneous of one live degree"
        )
    homogeneous_degree = degrees.pop()
    if homogeneous_degree not in registered_nodes:
        raise StageSGenericResidualTheoremError("homogeneous degree left registered range")
    input_commitment = canonical_json_hash(
        [
            [
                record.descriptor_sha256,
                record.integer_weight,
                list(record.meta.powers),
                list(record.meta.prefactor_exponents),
                _jsonable(record.meta.tensor_signature),
                _jsonable(record.meta.route_signature),
                list(alpha),
            ]
            for record, alpha in candidates
        ]
    )

    prefactor_cache: dict[tuple[int, ...], Any] = {}
    scalar_groups: dict[tuple[tuple[Any, ...], tuple[int, ...]], Any] = {}
    route_update_count = 0
    for record, alpha in candidates:
        meta = record.meta
        prefactor = prefactor_cache.get(meta.prefactor_exponents)
        if prefactor is None:
            prefactor = ring.one
            for index, value in enumerate(meta.prefactor_exponents):
                power = value + pair_clear[index]
                if power < 0:
                    raise StageSGenericResidualTheoremError("uncleared pair denominator")
                if power:
                    prefactor *= ring.pair_forms[index] ** power
            prefactor_cache[meta.prefactor_exponents] = prefactor
        for route_exponent, route_value in ring.route_polynomial(meta.route_signature).items():
            beta = tuple(
                total - route for total, route in zip(alpha, route_exponent)
            )
            if min(beta) < 0 or sum(beta) > meta.l_count:
                continue
            key = (meta.tensor_signature, beta)
            value = record.integer_weight * prefactor * route_value
            scalar_groups[key] = scalar_groups.get(key, ring.zero) + value
            route_update_count += 1
    scalar_groups = {
        key: value for key, value in scalar_groups.items() if not value.is_zero()
    }
    for (tensor_signature, beta), scalar_value in scalar_groups.items():
        meta_example = next(
            record.meta
            for record, _ in candidates
            if record.meta.tensor_signature == tensor_signature
        )
        scalar_degree = homogeneous_degree - (
            3 * meta_example.determinant_power
            + meta_example.l_count
            - sum(beta)
            + 4 * (determinant_clear_power - meta_example.determinant_power)
        )
        _require_exact_homogeneous_degree(
            scalar_value, scalar_degree, "aggregated scalar group"
        )
    scalar_term_count = sum(len(value.to_dict()) for value in scalar_groups.values())
    scalar_group_commitment = canonical_json_hash(
        [
            [_jsonable(tensor_signature), list(beta), _polynomial_terms(value)]
            for (tensor_signature, beta), value in sorted(
                scalar_groups.items(), key=lambda item: repr(item[0])
            )
        ]
    )

    coefficient_updates = 0
    ordered_scalar_groups = tuple(
        sorted(scalar_groups.items(), key=lambda item: repr(item[0]))
    )
    for polarization_index in range(POLARIZATION_MONOMIAL_COUNT):
        work = polarization_index
        reverse_slots = []
        for _ in range(5):
            reverse_slots.append(work % 3)
            work //= 3
        slots = tuple(reversed(reverse_slots))
        coefficient = ring.zero
        for (tensor_signature, beta), scalar_value in ordered_scalar_groups:
            tensor_value = ring.tensor_coefficient_for_slots(
                tensor_signature,
                beta,
                determinant_clear_power,
                slots,  # type: ignore[arg-type]
            )
            if not tensor_value.is_zero():
                term = scalar_value * tensor_value
                _require_exact_homogeneous_degree(
                    term, homogeneous_degree, "scalar-times-tensor contribution"
                )
                coefficient += term
                coefficient_updates += 1
        if not coefficient.is_zero():
            raise StageSGenericResidualTheoremError(
                "exact generic coefficient did not vanish: "
                f"row={exponent}, polarization={polarization_index}, "
                f"term_count={len(coefficient.to_dict())}"
            )
    node_count = len(registered_nodes[homogeneous_degree])
    expected_nodes = comb(homogeneous_degree + 4, 4)
    if node_count != expected_nodes:
        raise StageSGenericResidualTheoremError("registered homogeneous node count changed")
    canonical_coefficient_zero_sequence_sha256 = canonical_json_hash(
        [[index, 0] for index in range(POLARIZATION_MONOMIAL_COUNT)]
    )
    zero_stream = {
        "exponent": list(exponent),
        "homogeneous_degree": homogeneous_degree,
        "dehomogenized_variable": "s51",
        "independent_unisolvent_node_bound": node_count,
        "polarization_monomial_count": POLARIZATION_MONOMIAL_COUNT,
        "all_explicit_sparse_coefficients_zero": True,
        "canonical_coefficient_zero_sequence_sha256": (
            canonical_coefficient_zero_sequence_sha256
        ),
        "input_commitment_sha256": input_commitment,
        "scalar_group_commitment_sha256": scalar_group_commitment,
    }
    return RowProof(
        exponent=exponent,
        input_descriptor_count=len(candidates),
        route_scalar_update_count=route_update_count,
        nonzero_tensor_beta_group_count=len(scalar_groups),
        scalar_polynomial_term_count=scalar_term_count,
        determinant_clear_power=determinant_clear_power,
        pair_denominator_clear_exponents=pair_clear,
        homogeneous_degree=homogeneous_degree,
        independent_unisolvent_node_bound=node_count,
        polarization_monomial_count=POLARIZATION_MONOMIAL_COUNT,
        coefficient_update_count=coefficient_updates,
        nonzero_polarization_coefficient_count=0,
        zero_stream_sha256=canonical_json_hash(zero_stream),
        input_commitment_sha256=input_commitment,
        scalar_group_commitment_sha256=scalar_group_commitment,
    )


def row_proof_payload(proof: RowProof) -> dict[str, Any]:
    return {
        "scalar_exponent": list(proof.exponent),
        "input_descriptor_count": proof.input_descriptor_count,
        "route_scalar_update_count": proof.route_scalar_update_count,
        "nonzero_tensor_beta_group_count": proof.nonzero_tensor_beta_group_count,
        "scalar_polynomial_term_count": proof.scalar_polynomial_term_count,
        "determinant_clear_power": proof.determinant_clear_power,
        "pair_denominator_clear_exponents": list(proof.pair_denominator_clear_exponents),
        "homogeneous_degree": proof.homogeneous_degree,
        "independent_unisolvent_node_bound": proof.independent_unisolvent_node_bound,
        "newton_nodes_actually_evaluated_by_primary_sparse_chain": 0,
        "polarization_monomial_count": proof.polarization_monomial_count,
        "coefficient_update_count": proof.coefficient_update_count,
        "nonzero_polarization_coefficient_count": 0,
        "zero_stream_sha256": proof.zero_stream_sha256,
        "input_commitment_sha256": proof.input_commitment_sha256,
        "scalar_group_commitment_sha256": proof.scalar_group_commitment_sha256,
    }


def _global_row_candidates(
    store: All207WeightStore, exponent: tuple[int, ...]
) -> tuple[list[tuple[int, tuple[int, ...]]], int, tuple[int, ...], int]:
    candidates: list[tuple[int, tuple[int, ...]]] = []
    for powers, indices in store.descriptor_indices_by_powers.items():
        alpha = tuple(left - right for left, right in zip(powers, exponent))
        if min(alpha) < 0:
            continue
        alpha_degree = sum(alpha)
        for index in indices:
            if alpha_degree <= store.descriptor_metas[index].affine_count:
                candidates.append((index, alpha))
    if not candidates:
        raise StageSGenericResidualTheoremError("global row has no descriptor")
    candidates.sort(key=lambda item: item[0])
    determinant_clear_power = max(
        store.descriptor_metas[index].determinant_power for index, _ in candidates
    )
    pair_clear = tuple(
        max(
            0,
            max(
                -store.descriptor_metas[index].prefactor_exponents[pair_index]
                for index, _ in candidates
            ),
        )
        for pair_index in range(len(PAIR_ORDER))
    )
    degrees = {
        3 * meta.determinant_power
        + meta.affine_count
        - sum(alpha)
        + 4 * (determinant_clear_power - meta.determinant_power)
        + sum(
            value + clear
            for value, clear in zip(meta.prefactor_exponents, pair_clear)
        )
        for index, alpha in candidates
        for meta in (store.descriptor_metas[index],)
    }
    if len(degrees) != 1:
        raise StageSGenericResidualTheoremError(
            "global row terms are not exactly homogeneous"
        )
    degree = degrees.pop()
    if not 12 <= degree <= 17:
        raise StageSGenericResidualTheoremError("global row degree left main range")
    return candidates, determinant_clear_power, pair_clear, degree




_MONOMIAL_CODE_BASE = 18
_MONOMIAL_CODE_WEIGHTS = tuple(
    _MONOMIAL_CODE_BASE**index for index in range(5)
)


def _monomial_code(monomial: Sequence[int]) -> int:
    if (
        len(monomial) != 5
        or any(type(value) is not int or not 0 <= value < _MONOMIAL_CODE_BASE for value in monomial)
    ):
        raise StageSGenericResidualTheoremError("invalid registered monomial")
    return sum(
        value * weight
        for value, weight in zip(monomial, _MONOMIAL_CODE_WEIGHTS)
    )


def _monomial_from_code(code: int) -> tuple[int, int, int, int, int]:
    values = []
    for _ in range(5):
        values.append(code % _MONOMIAL_CODE_BASE)
        code //= _MONOMIAL_CODE_BASE
    if code:
        raise StageSGenericResidualTheoremError("monomial code overflow")
    return tuple(values)  # type: ignore[return-value]


def _homogeneous_monomial_rank(degree: int) -> tuple[tuple[int, ...], dict[int, int]]:
    monomials: list[tuple[int, ...]] = []

    def visit(position: int, remaining: int, prefix: list[int]) -> None:
        if position == 4:
            monomials.append(tuple(prefix + [remaining]))
            return
        for value in range(remaining + 1):
            visit(position + 1, remaining - value, prefix + [value])

    visit(0, degree, [])
    if len(monomials) != comb(degree + 4, 4):
        raise StageSGenericResidualTheoremError("homogeneous monomial rank changed")
    return tuple(monomials), {
        _monomial_code(monomial): index
        for index, monomial in enumerate(monomials)
    }


def _vector_nonzero_entries(
    vector: Any, direction_start: int, direction_stop: int
) -> list[list[int]]:
    return [
        [direction_start + offset, int(vector[offset])]
        for offset in range(direction_stop - direction_start)
        if vector[offset]
    ]


_GLOBAL_ZZ_SCALAR_ROW_STATE: _GlobalZZScalarRowState | None = None


def _build_all207_global_scalar_row_state(
    store: All207WeightStore,
    row_index: int,
) -> _GlobalZZScalarRowState:
    """Build one exact five-variable polynomial row with 207 ZZ coefficients."""

    if not 0 <= row_index < len(store.global_non_scaleless_rows):
        raise StageSGenericResidualTheoremError("global ZZ row out of range")
    direction_start = 0
    direction_stop = 207
    exponent = store.global_non_scaleless_rows[row_index]
    candidates, determinant_clear_power, pair_clear, homogeneous_degree = (
        _global_row_candidates(store, exponent)
    )
    expected_active_directions = tuple(
        metadata.direction_index
        for metadata in store.directions
        if direction_start <= metadata.direction_index < direction_stop
        and exponent in metadata.non_scaleless_rows
    )
    if not expected_active_directions:
        raise StageSGenericResidualTheoremError("global ZZ row block is inactive")
    width = 207
    structural_weights: dict[tuple[Any, ...], Any] = {}
    block_input_records = []
    observed_active_directions: set[int] = set()
    nonzero_lane_candidate_count = 0
    for index, alpha in candidates:
        coefficients = [0] * width
        start = store.descriptor_lane_offsets[index]
        stop = store.descriptor_lane_offsets[index + 1]
        for position in range(start, stop):
            direction_index = int(store.direction_lanes[position])
            if direction_start <= direction_index < direction_stop:
                coefficients[direction_index - direction_start] = int(
                    store.integer_weights[position]
                )
                observed_active_directions.add(direction_index)
        if not any(coefficients):
            continue
        nonzero_lane_candidate_count += 1
        vector = fmpz_poly(coefficients)
        meta = store.descriptor_metas[index]
        key = (
            meta.prefactor_exponents,
            meta.tensor_signature,
            meta.route_signature,
            alpha,
        )
        previous = structural_weights.get(key)
        structural_weights[key] = vector if previous is None else previous + vector
        block_input_records.append(
            [store.descriptor_digests[index], list(alpha), coefficients]
        )
    structural_weights = {
        key: vector
        for key, vector in structural_weights.items()
        if not vector.is_zero()
    }
    if tuple(sorted(observed_active_directions)) != expected_active_directions:
        raise StageSGenericResidualTheoremError(
            "global ZZ row direction incidence changed"
        )
    block_input_commitment_sha256 = canonical_json_hash(block_input_records)
    del block_input_records

    ring = CovariantPolynomialRing()
    prefactor_cache: dict[tuple[int, ...], Any] = {}
    scalar_groups: dict[
        tuple[tuple[Any, ...], tuple[int, ...]], dict[int, Any]
    ] = {}
    scalar_update_count = 0
    scalar_vector_update_count = 0
    for (
        prefactor_exponents,
        tensor_signature,
        route_signature,
        alpha,
    ), weight_vector in structural_weights.items():
        prefactor = prefactor_cache.get(prefactor_exponents)
        if prefactor is None:
            prefactor = ring.one
            for pair_index, exponent_value in enumerate(prefactor_exponents):
                power = exponent_value + pair_clear[pair_index]
                if power < 0:
                    raise StageSGenericResidualTheoremError(
                        "global ZZ pair denominator was not cleared"
                    )
                if power:
                    prefactor *= ring.pair_forms[pair_index] ** power
            prefactor_cache[prefactor_exponents] = prefactor
        for route_exponent, route_value in ring.route_polynomial(
            route_signature
        ).items():
            beta = tuple(
                total - route
                for total, route in zip(alpha, route_exponent)
            )
            if min(beta) < 0:
                continue
            scalar_polynomial = prefactor * route_value
            if scalar_polynomial.is_zero():
                continue
            group = scalar_groups.setdefault((tensor_signature, beta), {})
            for monomial, coefficient in scalar_polynomial.to_dict().items():
                monomial_tuple = tuple(int(value) for value in monomial)
                code = _monomial_code(monomial_tuple)
                contribution = weight_vector * int(coefficient)
                previous = group.get(code)
                group[code] = contribution if previous is None else previous + contribution
                scalar_vector_update_count += 1
            scalar_update_count += 1
    scalar_groups = {
        key: {
            code: vector
            for code, vector in polynomial.items()
            if not vector.is_zero()
        }
        for key, polynomial in scalar_groups.items()
    }
    scalar_groups = {
        key: polynomial
        for key, polynomial in scalar_groups.items()
        if polynomial
    }
    scalar_group_payload = []
    scalar_vector_term_count = 0
    for (tensor_signature, beta), polynomial in sorted(
        scalar_groups.items(), key=lambda item: repr(item[0])
    ):
        determinant_power = sum(
            factor[0] in ("E", "L") for factor in tensor_signature
        )
        l_count = sum(factor[0] == "L" for factor in tensor_signature)
        scalar_degree = homogeneous_degree - (
            3 * determinant_power
            + l_count
            - sum(beta)
            + 4 * (determinant_clear_power - determinant_power)
        )
        terms = []
        for code, vector in sorted(polynomial.items()):
            monomial = _monomial_from_code(code)
            if sum(monomial) != scalar_degree:
                raise StageSGenericResidualTheoremError(
                    "global ZZ scalar group degree changed"
                )
            entries = _vector_nonzero_entries(
                vector, direction_start, direction_stop
            )
            if not entries:
                raise StageSGenericResidualTheoremError(
                    "zero vector survived scalar normalization"
                )
            terms.append([list(monomial), entries])
            scalar_vector_term_count += 1
        scalar_group_payload.append(
            [_jsonable(tensor_signature), list(beta), terms]
        )
    scalar_group_lane_commitment_sha256 = canonical_json_hash(
        scalar_group_payload
    )
    structural_weight_group_count = len(structural_weights)
    del scalar_group_payload, structural_weights

    monomials, rank_by_code = _homogeneous_monomial_rank(homogeneous_degree)
    return _GlobalZZScalarRowState(
        row_index=row_index,
        exponent=exponent,
        active_direction_indices=expected_active_directions,
        descriptor_row_incidence_count=len(candidates),
        nonzero_lane_candidate_count=nonzero_lane_candidate_count,
        determinant_clear_power=determinant_clear_power,
        pair_clear=pair_clear,
        homogeneous_degree=homogeneous_degree,
        homogeneous_monomials=monomials,
        homogeneous_rank_by_code=rank_by_code,
        structural_weight_group_count=structural_weight_group_count,
        scalar_group_update_count=scalar_update_count,
        scalar_vector_update_count=scalar_vector_update_count,
        scalar_vector_term_count=scalar_vector_term_count,
        scalar_groups=scalar_groups,
        input_commitment_sha256=block_input_commitment_sha256,
        scalar_group_commitment_sha256=scalar_group_lane_commitment_sha256,
    )




def _polarization_slots(index: int) -> tuple[int, int, int, int, int]:
    if not 0 <= index < POLARIZATION_MONOMIAL_COUNT:
        raise StageSGenericResidualTheoremError("polarization index out of range")
    work = index
    reverse_slots = []
    for _ in range(5):
        reverse_slots.append(work % 3)
        work //= 3
    return tuple(reversed(reverse_slots))  # type: ignore[return-value]


def _prove_global_zz_polarization_chunk(
    polarization_indices: tuple[int, ...],
) -> list[dict[str, Any]]:
    state = _GLOBAL_ZZ_SCALAR_ROW_STATE
    if state is None:
        raise StageSGenericResidualTheoremError(
            "global ZZ scalar state was not initialized"
        )
    ring = CovariantPolynomialRing()
    proofs = []
    monomial_order_sha256 = canonical_json_hash(
        [list(monomial) for monomial in state.homogeneous_monomials]
    )
    for polarization_index in polarization_indices:
        slots = _polarization_slots(polarization_index)
        accumulator: list[Any | None] = [None] * len(
            state.homogeneous_monomials
        )
        tensor_group_update_count = 0
        convolution_update_count = 0
        for (tensor_signature, beta), scalar_polynomial in state.scalar_groups.items():
            tensor_polynomial = ring.tensor_coefficient_for_slots(
                tensor_signature,
                beta,
                state.determinant_clear_power,
                slots,
            )
            if tensor_polynomial.is_zero():
                continue
            tensor_group_update_count += 1
            tensor_terms = tuple(
                (
                    _monomial_code(tuple(int(value) for value in monomial)),
                    int(coefficient),
                )
                for monomial, coefficient in tensor_polynomial.to_dict().items()
                if coefficient
            )
            for scalar_code, vector in scalar_polynomial.items():
                for tensor_code, coefficient in tensor_terms:
                    rank = state.homogeneous_rank_by_code.get(
                        scalar_code + tensor_code
                    )
                    if rank is None:
                        raise StageSGenericResidualTheoremError(
                            "forked slot convolution left homogeneous rank"
                        )
                    contribution = vector * coefficient
                    previous = accumulator[rank]
                    accumulator[rank] = (
                        contribution
                        if previous is None
                        else previous + contribution
                    )
                    convolution_update_count += 1
        expanded_rank_vector_count = sum(
            vector is not None for vector in accumulator
        )
        for rank, vector in enumerate(accumulator):
            if vector is not None and not vector.is_zero():
                entries = _vector_nonzero_entries(vector, 0, 207)
                raise StageSGenericResidualTheoremError(
                    "forked all-207 coefficient did not vanish: "
                    f"row={state.exponent}, polarization={polarization_index}, "
                    f"monomial={state.homogeneous_monomials[rank]}, "
                    f"entries={entries[:4]}"
                )
        zero_stream = {
            "polarization_index": polarization_index,
            "homogeneous_degree": state.homogeneous_degree,
            "homogeneous_monomial_order_sha256": monomial_order_sha256,
            "homogeneous_monomial_rank_count": len(
                state.homogeneous_monomials
            ),
            "direction_lane_count": 207,
            "all_rank_lane_components_zero": True,
        }
        proof_core = {
            **zero_stream,
            "tensor_group_update_count": tensor_group_update_count,
            "coefficient_convolution_update_count": convolution_update_count,
            "expanded_rank_vector_count": expanded_rank_vector_count,
            "canonical_zero_stream_sha256": canonical_json_hash(zero_stream),
        }
        proofs.append(
            {
                **proof_core,
                "polarization_proof_sha256": canonical_json_hash(proof_core),
            }
        )
        ring._slot_tensor_cache.clear()
        del accumulator
    return proofs


def prove_all207_global_vector_row_parallel(
    store: All207WeightStore,
    row_index: int,
    *,
    worker_count: int = 48,
) -> dict[str, Any]:
    """Fork-share one 207-lane scalar row and prove all 243 coefficients."""

    if type(worker_count) is not int or not 1 <= worker_count <= 96:
        raise StageSGenericResidualTheoremError("invalid polarization worker count")
    global _GLOBAL_ZZ_SCALAR_ROW_STATE
    if _GLOBAL_ZZ_SCALAR_ROW_STATE is not None:
        raise StageSGenericResidualTheoremError("nested global ZZ row proof")
    state = _build_all207_global_scalar_row_state(store, row_index)
    _GLOBAL_ZZ_SCALAR_ROW_STATE = state
    actual_workers = min(worker_count, POLARIZATION_MONOMIAL_COUNT)
    chunks = tuple(
        tuple(range(worker_index, POLARIZATION_MONOMIAL_COUNT, actual_workers))
        for worker_index in range(actual_workers)
    )
    try:
        if actual_workers == 1:
            nested = [_prove_global_zz_polarization_chunk(chunks[0])]
        else:
            context = multiprocessing.get_context("fork")
            with ProcessPoolExecutor(
                max_workers=actual_workers, mp_context=context
            ) as executor:
                nested = list(
                    executor.map(
                        _prove_global_zz_polarization_chunk,
                        chunks,
                        chunksize=1,
                    )
                )
        slot_proofs = sorted(
            (proof for batch in nested for proof in batch),
            key=lambda proof: proof["polarization_index"],
        )
    finally:
        _GLOBAL_ZZ_SCALAR_ROW_STATE = None
    if tuple(proof["polarization_index"] for proof in slot_proofs) != tuple(
        range(POLARIZATION_MONOMIAL_COUNT)
    ):
        raise StageSGenericResidualTheoremError(
            "polarization proof partition changed"
        )
    proof_core = {
        "global_row_index": state.row_index,
        "scalar_exponent": list(state.exponent),
        "active_direction_indices": list(state.active_direction_indices),
        "active_direction_count": len(state.active_direction_indices),
        "descriptor_row_incidence_count": state.descriptor_row_incidence_count,
        "nonzero_lane_descriptor_row_incidence_count": (
            state.nonzero_lane_candidate_count
        ),
        "determinant_clear_power": state.determinant_clear_power,
        "pair_denominator_clear_exponents": list(state.pair_clear),
        "homogeneous_degree": state.homogeneous_degree,
        "homogeneous_monomial_rank_count": len(state.homogeneous_monomials),
        "structural_weight_group_count": state.structural_weight_group_count,
        "scalar_group_update_count": state.scalar_group_update_count,
        "scalar_vector_update_count": state.scalar_vector_update_count,
        "nonzero_scalar_tensor_beta_group_count": len(state.scalar_groups),
        "scalar_vector_polynomial_term_count": state.scalar_vector_term_count,
        "polarization_monomial_count": POLARIZATION_MONOMIAL_COUNT,
        "polarization_worker_count": actual_workers,
        "polarization_proofs_sha256": canonical_json_hash(slot_proofs),
        "tensor_group_update_count": sum(
            proof["tensor_group_update_count"] for proof in slot_proofs
        ),
        "coefficient_convolution_update_count": sum(
            proof["coefficient_convolution_update_count"]
            for proof in slot_proofs
        ),
        "expanded_rank_vector_count": sum(
            proof["expanded_rank_vector_count"] for proof in slot_proofs
        ),
        "all_243_times_207_ZZ_polynomial_components_zero": True,
        "input_descriptor_lane_commitment_sha256": (
            state.input_commitment_sha256
        ),
        "scalar_group_lane_commitment_sha256": (
            state.scalar_group_commitment_sha256
        ),
        "newton_nodes_actually_evaluated": 0,
        "finite_PIT_used": False,
        "direction_lane_was_never_a_multivariate_polynomial_variable": True,
    }
    return {
        **proof_core,
        "global_row_proof_sha256": canonical_json_hash(proof_core),
    }


_PREDICTED_MICROSECONDS_PER_SCALAR_TERM = {
    12: 120_909,
    13: 17_146,
    14: 4_681,
    15: 3_822,
    16: 4_363,
    17: 4_735,
}
_PREDICTED_CONVOLUTION_RATE = {
    12: (455_898, 12),
    13: (11_394_492, 264),
    14: (104_212_373, 4_416),
    15: (754_757_671, 22_747),
    16: (2_871_879_607, 61_012),
    17: (3_506_197_980, 58_971),
}


def profile_all207_scalar_rows(store: All207WeightStore) -> list[dict[str, Any]]:
    """Deterministic no-store cost profile used only for scheduling."""

    profile = []
    for row_index in range(len(store.global_non_scaleless_rows)):
        state = _build_all207_global_scalar_row_state(store, row_index)
        degree = state.homogeneous_degree
        terms = state.scalar_vector_term_count
        numerator, denominator = _PREDICTED_CONVOLUTION_RATE[degree]
        predicted_convolution_updates = (
            terms * numerator + denominator - 1
        ) // denominator
        predicted_wall_milliseconds = max(
            1_000,
            (
                terms * _PREDICTED_MICROSECONDS_PER_SCALAR_TERM[degree]
                + 999
            )
            // 1_000,
        )
        profile.append(
            {
                "global_row_index": row_index,
                "scalar_exponent": list(state.exponent),
                "homogeneous_degree": degree,
                "descriptor_row_incidence_count": state.descriptor_row_incidence_count,
                "active_direction_count": len(state.active_direction_indices),
                "nonzero_scalar_tensor_beta_group_count": len(state.scalar_groups),
                "scalar_vector_polynomial_term_count": terms,
                "predicted_convolution_updates": predicted_convolution_updates,
                "predicted_wall_milliseconds": predicted_wall_milliseconds,
            }
        )
    if (
        len(profile) != 350
        or sum(item["descriptor_row_incidence_count"] for item in profile)
        != 2_613_750
    ):
        raise StageSGenericResidualTheoremError("scalar cost profile changed")
    return profile


def make_all207_lpt_schedule(
    profile: Sequence[Mapping[str, Any]], *, lane_count: int = 2
) -> dict[str, Any]:
    """Freeze a deterministic longest-processing-time schedule."""

    if lane_count != 2 or len(profile) != 350:
        raise StageSGenericResidualTheoremError("LPT schedule width changed")
    ordered = sorted(
        profile,
        key=lambda item: (
            -item["predicted_wall_milliseconds"],
            -item["predicted_convolution_updates"],
            item["global_row_index"],
        ),
    )
    lane_loads = [0] * lane_count
    lane_rows: list[list[int]] = [[] for _ in range(lane_count)]
    table = []
    for rank, item in enumerate(ordered):
        lane = min(range(lane_count), key=lambda index: (lane_loads[index], index))
        lane_position = len(lane_rows[lane])
        row_index = item["global_row_index"]
        lane_rows[lane].append(row_index)
        lane_loads[lane] += item["predicted_wall_milliseconds"]
        table.append(
            {
                "lpt_rank": rank,
                "global_row_index": row_index,
                "lane_index": lane,
                "lane_position": lane_position,
                "predicted_wall_milliseconds": item[
                    "predicted_wall_milliseconds"
                ],
                "predicted_convolution_updates": item[
                    "predicted_convolution_updates"
                ],
            }
        )
    schedule_core = {
        "schema_version": 1,
        "algorithm": "deterministic_two_lane_LPT",
        "lane_count": lane_count,
        "polarization_workers_per_active_row": 48,
        "predicted_microseconds_per_scalar_term": {
            str(key): value
            for key, value in sorted(
                _PREDICTED_MICROSECONDS_PER_SCALAR_TERM.items()
            )
        },
        "predicted_convolution_rate_numerator_denominator": {
            str(key): list(value)
            for key, value in sorted(_PREDICTED_CONVOLUTION_RATE.items())
        },
        "lane_predicted_wall_milliseconds": lane_loads,
        "lane_global_row_indices": lane_rows,
        "ordered_LPT_table": table,
    }
    return {
        **schedule_core,
        "schedule_sha256": canonical_json_hash(schedule_core),
    }


_ALL207_SCHEDULER_STORE: All207WeightStore | None = None


def _all207_row_supervisor(
    lane_index: int,
    task_queue: Any,
    result_queue: Any,
) -> None:
    store = _ALL207_SCHEDULER_STORE
    if store is None:
        result_queue.put(
            {
                "event": "fatal",
                "lane_index": lane_index,
                "error": "scheduler store was not initialized",
            }
        )
        return
    while True:
        row_index = task_queue.get()
        if row_index is None:
            return
        result_queue.put(
            {
                "event": "started",
                "lane_index": lane_index,
                "global_row_index": row_index,
                "supervisor_pid": os.getpid(),
            }
        )
        started = time.monotonic()
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        try:
            proof = prove_all207_global_vector_row_parallel(
                store, row_index, worker_count=48
            )
        except BaseException as exc:
            result_queue.put(
                {
                    "event": "fatal",
                    "lane_index": lane_index,
                    "global_row_index": row_index,
                    "error": repr(exc),
                    "traceback": traceback.format_exc(),
                }
            )
            return
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        result_queue.put(
            {
                "event": "completed",
                "lane_index": lane_index,
                "global_row_index": row_index,
                "wall_seconds": round(time.monotonic() - started, 6),
                "children_user_seconds": round(
                    after.ru_utime - before.ru_utime, 6
                ),
                "children_system_seconds": round(
                    after.ru_stime - before.ru_stime, 6
                ),
                "proof": proof,
            }
        )
        gc.collect()


def _proc_meminfo_kib() -> tuple[int, int]:
    values = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, raw = line.split(":", 1)
        values[key] = int(raw.split()[0])
    return values["MemAvailable"], values["SwapTotal"] - values["SwapFree"]


_SYSTEM_SWAP_DELTA_TOLERANCE_KIB = 1024


def _swap_delta_exceeds_tolerance(
    current_swap_used_kib: int, baseline_swap_used_kib: int
) -> bool:
    """Ignore sub-MiB system accounting noise but fail closed above it."""

    return (
        current_swap_used_kib - baseline_swap_used_kib
        > _SYSTEM_SWAP_DELTA_TOLERANCE_KIB
    )


def _process_tree_usage_kib(root_pid: int) -> tuple[int, int]:
    parents: dict[int, int] = {}
    for path in Path("/proc").iterdir():
        if not path.name.isdigit():
            continue
        try:
            fields = (path / "stat").read_text().split()
            parents[int(path.name)] = int(fields[3])
        except (FileNotFoundError, ProcessLookupError, PermissionError, ValueError):
            continue
    members = {root_pid}
    changed = True
    while changed:
        changed = False
        for pid, parent in parents.items():
            if parent in members and pid not in members:
                members.add(pid)
                changed = True
    rss = swap = 0
    for pid in members:
        try:
            for line in Path(f"/proc/{pid}/status").read_text().splitlines():
                if line.startswith("VmRSS:"):
                    rss += int(line.split()[1])
                elif line.startswith("VmSwap:"):
                    swap += int(line.split()[1])
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return rss, swap


def build_all207_direction_ledgers(
    store: All207WeightStore, row_proofs: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    proof_by_exponent = {
        tuple(proof["scalar_exponent"]): proof for proof in row_proofs
    }
    ledgers = []
    incidence_count = 0
    for metadata in store.directions:
        row_entries = []
        for row_position, exponent in enumerate(metadata.non_scaleless_rows):
            proof = proof_by_exponent.get(exponent)
            if proof is None:
                raise StageSGenericResidualTheoremError(
                    "direction ledger row proof missing"
                )
            core = {
                "direction_index": metadata.direction_index,
                "direction_map_sha256": metadata.direction_map_sha256,
                "upstream_direction_sha256": metadata.upstream_direction_sha256,
                "direction_row_position": row_position,
                "scalar_exponent": list(exponent),
                "global_row_index": proof["global_row_index"],
                "global_row_proof_sha256": proof["global_row_proof_sha256"],
                "coefficient_lane_index": metadata.direction_index,
                "all_243_ZZ_polynomial_coefficients_zero": True,
            }
            row_entries.append(
                {**core, "direction_row_proof_sha256": canonical_json_hash(core)}
            )
        incidence_count += len(row_entries)
        ledger_core = {
            "direction_index": metadata.direction_index,
            "direction_map_sha256": metadata.direction_map_sha256,
            "upstream_direction_sha256": metadata.upstream_direction_sha256,
            "non_scaleless_row_count": len(row_entries),
            "ordered_direction_row_proofs": row_entries,
            "ordered_direction_row_proof_sha256s": [
                item["direction_row_proof_sha256"] for item in row_entries
            ],
            "all_direction_rows_zero": True,
        }
        ledgers.append(
            {**ledger_core, "direction_ledger_sha256": canonical_json_hash(ledger_core)}
        )
    if len(ledgers) != 207 or incidence_count != 35_620:
        raise StageSGenericResidualTheoremError("direction ledger incidence changed")
    return ledgers


def _validated_global_row_proof_hash(
    proof: Mapping[str, Any], row_index: int
) -> str:
    if not isinstance(proof, dict):
        raise StageSGenericResidualTheoremError("live row proof is not an object")
    core = dict(proof)
    claimed = _require_hash(
        core.pop("global_row_proof_sha256", None), "global row proof"
    )
    if (
        proof.get("global_row_index") != row_index
        or canonical_json_hash(core) != claimed
        or proof.get("all_243_times_207_ZZ_polynomial_components_zero") is not True
        or proof.get("newton_nodes_actually_evaluated") != 0
        or proof.get("finite_PIT_used") is not False
    ):
        raise StageSGenericResidualTheoremError(
            "live row proof failed exact hash/zero validation"
        )
    return claimed


def _validate_direction_ledger_payload(
    metadata: DirectionWeightMetadata, ledger: Mapping[str, Any]
) -> None:
    if not isinstance(ledger, dict):
        raise StageSGenericResidualTheoremError("direction ledger is not an object")
    core = dict(ledger)
    claimed = _require_hash(
        core.pop("direction_ledger_sha256", None), "direction ledger"
    )
    entries = ledger.get("ordered_direction_row_proofs")
    hashes = ledger.get("ordered_direction_row_proof_sha256s")
    if not isinstance(entries, list) or not isinstance(hashes, list):
        raise StageSGenericResidualTheoremError("direction ledger rows changed")
    if (
        ledger.get("direction_index") != metadata.direction_index
        or ledger.get("direction_map_sha256") != metadata.direction_map_sha256
        or ledger.get("upstream_direction_sha256")
        != metadata.upstream_direction_sha256
        or ledger.get("non_scaleless_row_count") != len(metadata.non_scaleless_rows)
        or len(entries) != len(metadata.non_scaleless_rows)
        or len(hashes) != len(entries)
        or ledger.get("all_direction_rows_zero") is not True
        or canonical_json_hash(core) != claimed
    ):
        raise StageSGenericResidualTheoremError(
            "direction ledger failed lineage/root validation"
        )
    for row_position, (exponent, entry, entry_hash) in enumerate(
        zip(metadata.non_scaleless_rows, entries, hashes)
    ):
        if not isinstance(entry, dict):
            raise StageSGenericResidualTheoremError(
                "direction ledger row is not an object"
            )
        entry_core = dict(entry)
        claimed_entry = _require_hash(
            entry_core.pop("direction_row_proof_sha256", None),
            "direction row proof",
        )
        if (
            entry_hash != claimed_entry
            or canonical_json_hash(entry_core) != claimed_entry
            or entry.get("direction_index") != metadata.direction_index
            or entry.get("direction_row_position") != row_position
            or entry.get("scalar_exponent") != list(exponent)
            or entry.get("coefficient_lane_index") != metadata.direction_index
            or entry.get("all_243_ZZ_polynomial_coefficients_zero") is not True
        ):
            raise StageSGenericResidualTheoremError(
                "direction ledger row failed exact hash/position validation"
            )


def _all207_proof_root_core(
    row_proofs: Sequence[Mapping[str, Any]],
    ledgers: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    return {
        "global_row_count": 350,
        "active_direction_row_incidence_count": 35_620,
        "descriptor_row_incidence_count": 2_613_750,
        "ordered_global_row_proof_sha256s": [
            proof["global_row_proof_sha256"] for proof in row_proofs
        ],
        "ordered_direction_ledger_sha256s": [
            ledger["direction_ledger_sha256"] for ledger in ledgers
        ],
        "all_350_times_243_times_207_ZZ_polynomial_components_zero": True,
        "newton_nodes_actually_evaluated": 0,
        "finite_PIT_used": False,
    }


def prove_all207_global_rows_no_store(
    store: All207WeightStore,
    *,
    emit_progress: bool = False,
) -> dict[str, Any]:
    """Profile, LPT-schedule, and prove all 350 rows without artifact writes."""

    profile_started = time.monotonic()
    profile = profile_all207_scalar_rows(store)
    profile_wall_seconds = round(time.monotonic() - profile_started, 6)
    schedule = make_all207_lpt_schedule(profile)
    if emit_progress:
        print(
            json.dumps(
                {
                    "event": "schedule_ready",
                    "profile_wall_seconds": profile_wall_seconds,
                    "schedule_sha256": schedule["schedule_sha256"],
                    "lane_predicted_wall_milliseconds": schedule[
                        "lane_predicted_wall_milliseconds"
                    ],
                },
                sort_keys=True,
            ),
            flush=True,
        )
    profile_by_row = {item["global_row_index"]: item for item in profile}
    table_by_row = {
        item["global_row_index"]: item for item in schedule["ordered_LPT_table"]
    }
    lane_rows = schedule["lane_global_row_indices"]
    context = multiprocessing.get_context("fork")
    task_queues = [context.Queue(maxsize=1) for _ in range(2)]
    result_queue = context.Queue()
    global _ALL207_SCHEDULER_STORE
    _ALL207_SCHEDULER_STORE = store
    supervisors = [
        context.Process(
            target=_all207_row_supervisor,
            args=(lane, task_queues[lane], result_queue),
        )
        for lane in range(2)
    ]
    for process in supervisors:
        process.start()
    positions = [0, 0]
    active: list[int | None] = [None, None]
    completed: dict[int, dict[str, Any]] = {}
    performance: dict[int, dict[str, Any]] = {}
    tree_peak_rss = [0, 0]
    tree_peak_swap = [0, 0]
    available_minimum = 1 << 62
    baseline_available, baseline_swap = _proc_meminfo_kib()
    throttled = False
    gate_events = []

    def dispatch(lane: int) -> bool:
        nonlocal throttled
        if active[lane] is not None or positions[lane] >= len(lane_rows[lane]):
            return False
        other_active = active[1 - lane] is not None
        available, swap_used = _proc_meminfo_kib()
        if other_active and available < 70 * 1024 * 1024:
            gate_events.append(
                {
                    "event": "second_row_start_deferred",
                    "lane_index": lane,
                    "MemAvailable_kib": available,
                }
            )
            return False
        if throttled and other_active:
            return False
        if _swap_delta_exceeds_tolerance(swap_used, baseline_swap):
            throttled = True
            gate_events.append(
                {
                    "event": "swap_delta_throttle",
                    "system_swap_delta_kib": swap_used - baseline_swap,
                    "system_swap_delta_tolerance_kib": (
                        _SYSTEM_SWAP_DELTA_TOLERANCE_KIB
                    ),
                }
            )
            if other_active:
                return False
        row_index = lane_rows[lane][positions[lane]]
        positions[lane] += 1
        active[lane] = row_index
        tree_peak_rss[lane] = 0
        tree_peak_swap[lane] = 0
        task_queues[lane].put(row_index)
        return True

    dispatch(0)
    dispatch(1)
    try:
        while len(completed) < 350:
            available, swap_used = _proc_meminfo_kib()
            available_minimum = min(available_minimum, available)
            if available < 20 * 1024 * 1024 or _swap_delta_exceeds_tolerance(
                swap_used, baseline_swap
            ):
                if not throttled:
                    gate_events.append(
                        {
                            "event": "hard_resource_throttle",
                            "MemAvailable_kib": available,
                            "system_swap_delta_kib": swap_used - baseline_swap,
                            "system_swap_delta_tolerance_kib": (
                                _SYSTEM_SWAP_DELTA_TOLERANCE_KIB
                            ),
                        }
                    )
                throttled = True
            for lane, process in enumerate(supervisors):
                if active[lane] is None:
                    continue
                rss, swap = _process_tree_usage_kib(process.pid)
                tree_peak_rss[lane] = max(tree_peak_rss[lane], rss)
                tree_peak_swap[lane] = max(tree_peak_swap[lane], swap)
                if swap:
                    throttled = True
            try:
                event = result_queue.get(timeout=5)
            except queue.Empty:
                continue
            if event["event"] == "fatal":
                raise StageSGenericResidualTheoremError(
                    "row supervisor failed: " + json.dumps(event, sort_keys=True)
                )
            if event["event"] == "started":
                if emit_progress:
                    print(json.dumps(event, sort_keys=True), flush=True)
                continue
            if event["event"] != "completed":
                raise StageSGenericResidualTheoremError(
                    "unknown scheduler event"
                )
            lane = event["lane_index"]
            row_index = event["global_row_index"]
            if active[lane] != row_index or row_index in completed:
                raise StageSGenericResidualTheoremError(
                    "scheduler completion order changed"
                )
            proof = event.pop("proof")
            completed[row_index] = proof
            prediction = profile_by_row[row_index]
            performance[row_index] = {
                "global_row_index": row_index,
                "lane_index": lane,
                "lpt_rank": table_by_row[row_index]["lpt_rank"],
                "predicted_wall_milliseconds": prediction[
                    "predicted_wall_milliseconds"
                ],
                "actual_wall_seconds": event["wall_seconds"],
                "predicted_convolution_updates": prediction[
                    "predicted_convolution_updates"
                ],
                "actual_convolution_updates": proof[
                    "coefficient_convolution_update_count"
                ],
                "children_user_seconds": event["children_user_seconds"],
                "children_system_seconds": event["children_system_seconds"],
                "process_tree_summed_RSS_peak_kib": tree_peak_rss[lane],
                "process_tree_swap_peak_kib": tree_peak_swap[lane],
            }
            active[lane] = None
            if emit_progress:
                print(
                    json.dumps(
                        {
                            "event": "completed",
                            "completed_count": len(completed),
                            **performance[row_index],
                            "global_row_proof_sha256": proof[
                                "global_row_proof_sha256"
                            ],
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )
            dispatch(lane)
            dispatch(1 - lane)
    finally:
        for task_queue in task_queues:
            try:
                task_queue.put_nowait(None)
            except queue.Full:
                pass
        for process in supervisors:
            process.join(timeout=10)
            if process.is_alive():
                process.terminate()
                process.join()
        _ALL207_SCHEDULER_STORE = None
    row_proofs = [completed[index] for index in range(350)]
    if (
        sum(proof["descriptor_row_incidence_count"] for proof in row_proofs)
        != 2_613_750
        or sum(proof["active_direction_count"] for proof in row_proofs)
        != 35_620
        or not all(
            proof["all_243_times_207_ZZ_polynomial_components_zero"]
            for proof in row_proofs
        )
    ):
        raise StageSGenericResidualTheoremError("all-350 proof totals changed")
    ledgers = build_all207_direction_ledgers(store, row_proofs)
    proof_root_core = _all207_proof_root_core(row_proofs, ledgers)
    return {
        **proof_root_core,
        "all207_global_proof_root_sha256": canonical_json_hash(proof_root_core),
        "schedule_sha256": schedule["schedule_sha256"],
        "schedule": schedule,
        "global_row_proofs": row_proofs,
        "direction_ledgers": ledgers,
        "profile_wall_seconds": profile_wall_seconds,
        "performance_rows": [performance[index] for index in range(350)],
        "MemAvailable_initial_kib": baseline_available,
        "MemAvailable_minimum_kib": available_minimum,
        "system_swap_initial_kib": baseline_swap,
        "system_swap_final_kib": _proc_meminfo_kib()[1],
        "system_swap_delta_tolerance_kib": _SYSTEM_SWAP_DELTA_TOLERANCE_KIB,
        "resource_gate_events": gate_events,
        "formal_CAS_written": False,
    }


def validate_all207_live_proof_capability(
    spec: Mapping[str, Any],
    frozen: FrozenInputs,
    weight_store: All207WeightStore,
    result: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate a live proof result before any formal artifact is constructed."""

    row_proofs = result.get("global_row_proofs")
    supplied_ledgers = result.get("direction_ledgers")
    if not isinstance(row_proofs, list) or len(row_proofs) != 350:
        raise StageSGenericResidualTheoremError("live capability row proofs changed")
    if not isinstance(supplied_ledgers, list) or len(supplied_ledgers) != 207:
        raise StageSGenericResidualTheoremError("live capability ledgers changed")
    for row_index, proof in enumerate(row_proofs):
        _validated_global_row_proof_hash(proof, row_index)
        if proof.get("scalar_exponent") != list(
            weight_store.global_non_scaleless_rows[row_index]
        ):
            raise StageSGenericResidualTheoremError(
                "live row proof exponent order changed"
            )
    if (
        sum(proof["descriptor_row_incidence_count"] for proof in row_proofs)
        != 2_613_750
        or sum(proof["active_direction_count"] for proof in row_proofs)
        != 35_620
    ):
        raise StageSGenericResidualTheoremError("live row proof totals changed")
    rebuilt_ledgers = build_all207_direction_ledgers(weight_store, row_proofs)
    for metadata, ledger in zip(weight_store.directions, rebuilt_ledgers):
        _validate_direction_ledger_payload(metadata, ledger)
    if canonical_json_bytes(rebuilt_ledgers) != canonical_json_bytes(supplied_ledgers):
        raise StageSGenericResidualTheoremError(
            "live direction ledgers differ from frozen row mapping"
        )
    proof_root_core = _all207_proof_root_core(row_proofs, rebuilt_ledgers)
    proof_root = canonical_json_hash(proof_root_core)
    if result.get("all207_global_proof_root_sha256") != proof_root:
        raise StageSGenericResidualTheoremError("live global proof root changed")
    schedule = result.get("schedule")
    if not isinstance(schedule, dict):
        raise StageSGenericResidualTheoremError("live schedule is missing")
    schedule_core = dict(schedule)
    schedule_hash = _require_hash(
        schedule_core.pop("schedule_sha256", None), "live schedule"
    )
    if (
        canonical_json_hash(schedule_core) != schedule_hash
        or result.get("schedule_sha256") != schedule_hash
        or result.get("formal_CAS_written") is not False
    ):
        raise StageSGenericResidualTheoremError("live schedule capability changed")
    lsz_certificate_hash, lsz_clean_hash = _validate_live_p_lsz_lineage(
        spec, frozen
    )
    route_scaleless_records = _route_scaleless_proof_records(spec, frozen)
    return _live_proof_capability_payload(
        proof_root,
        row_proofs,
        rebuilt_ledgers,
        schedule_hash,
        lsz_certificate_hash,
        lsz_clean_hash,
        route_scaleless_records,
    )


def _validate_live_p_lsz_lineage(
    spec: Mapping[str, Any], frozen: FrozenInputs
) -> tuple[str, str]:
    lsz_certificate_hash = frozen.lsz_certificate.get("content_hash")
    lsz_clean_hash = frozen.lsz_clean_replay.get("content_hash")
    if (
        lsz_certificate_hash != spec["upstream_P_LSZ"]["certificate_sha256"]
        or lsz_clean_hash != spec["upstream_P_LSZ"]["clean_replay_sha256"]
    ):
        raise StageSGenericResidualTheoremError("live P_LSZ lineage changed")
    return lsz_certificate_hash, lsz_clean_hash


def _live_proof_capability_payload(
    proof_root: str,
    row_proofs: Sequence[Mapping[str, Any]],
    rebuilt_ledgers: Sequence[Mapping[str, Any]],
    schedule_hash: str,
    lsz_certificate_hash: str,
    lsz_clean_hash: str,
    route_scaleless_records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    capability_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "all207_global_proof_root_sha256": proof_root,
        "global_row_proofs_sha256": canonical_json_hash(row_proofs),
        "direction_ledgers_sha256": canonical_json_hash(rebuilt_ledgers),
        "schedule_sha256": schedule_hash,
        "global_row_count": 350,
        "direction_count": 207,
        "active_direction_row_incidence_count": 35_620,
        "descriptor_row_incidence_count": 2_613_750,
        "P_LSZ_certificate_sha256": lsz_certificate_hash,
        "P_LSZ_clean_replay_sha256": lsz_clean_hash,
        "route_scaleless_proofs_sha256": canonical_json_hash(
            route_scaleless_records
        ),
        "all_non_scaleless_coefficients_zero": True,
        "newton_nodes_actually_evaluated": 0,
        "finite_PIT_used": False,
        "formal_CAS_written": False,
    }
    return {
        **capability_core,
        "live_proof_capability_sha256": canonical_json_hash(capability_core),
    }


def _route_scaleless_proof_records(
    spec: Mapping[str, Any], frozen: FrozenInputs
) -> list[dict[str, Any]]:
    records = frozen.batch.get("payload", {}).get(
        "coefficient_independent_conservative_union_records"
    )
    if not isinstance(records, list):
        raise StageSGenericResidualTheoremError(
            "Stage-A conservative union is missing"
        )
    route_proofs = []
    non_scaleless = []
    for union_position, raw_exponent in enumerate(records):
        if (
            not isinstance(raw_exponent, list)
            or len(raw_exponent) != 5
            or any(type(value) is not int for value in raw_exponent)
        ):
            raise StageSGenericResidualTheoremError(
                "Stage-A conservative exponent changed"
            )
        classification = route_scaleless_class(raw_exponent)
        if classification is None:
            non_scaleless.append(raw_exponent)
            continue
        core = {
            "conservative_union_position": union_position,
            "scalar_exponent": raw_exponent,
            "route_scaleless_class": classification,
            "positive_denominator_positions_zero_based": [
                index for index, value in enumerate(raw_exponent) if value > 0
            ],
            "negative_numerator_power": sum(
                -value for value in raw_exponent if value < 0
            ),
            "massless_external_kinematics": True,
            "dimensional_regularization_conclusion": "SCALELESS_ZERO",
        }
        route_proofs.append(
            {**core, "route_scaleless_proof_sha256": canonical_json_hash(core)}
        )
    stage_a = spec["upstream_stage_a"]
    class_counts = Counter(
        record["route_scaleless_class"] for record in route_proofs
    )
    if (
        len(records) != stage_a["conservative_union_count"]
        or len(route_proofs) != stage_a["route_scaleless_union_count"]
        or len(non_scaleless) != stage_a["non_scaleless_possible_union_count"]
        or canonical_json_hash(non_scaleless)
        != stage_a["non_scaleless_possible_records_sha256"]
        or canonical_json_hash(route_proofs)
        != stage_a["route_scaleless_proof_records_sha256"]
        or dict(sorted(class_counts.items()))
        != stage_a["route_scaleless_class_counts"]
    ):
        raise StageSGenericResidualTheoremError(
            "Stage-A route/non-scaleless partition changed"
        )
    return route_proofs


def build_stage_s_generic_residual_artifacts(
    spec: Mapping[str, Any],
    spec_hash: str,
    frozen: FrozenInputs,
    weight_store: All207WeightStore,
    result: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Build the 207 ledgers and root certificate from one live capability."""

    _require_hash(spec_hash, "StageSpec scientific")
    capability = validate_all207_live_proof_capability(
        spec, frozen, weight_store, result
    )
    ledgers = result["direction_ledgers"]
    direction_artifacts = []
    for metadata, ledger in zip(weight_store.directions, ledgers):
        _validate_direction_ledger_payload(metadata, ledger)
        if (
            ledger["direction_index"] != metadata.direction_index
            or ledger["direction_map_sha256"] != metadata.direction_map_sha256
            or ledger["upstream_direction_sha256"]
            != metadata.upstream_direction_sha256
        ):
            raise StageSGenericResidualTheoremError(
                "formal direction ledger lineage changed"
            )
        payload = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "live_proof_capability_sha256": capability[
                "live_proof_capability_sha256"
            ],
            "all207_global_proof_root_sha256": capability[
                "all207_global_proof_root_sha256"
            ],
            **ledger,
            "coefficient_domain": "ZZ",
            "kinematic_polynomial_variable_order": [
                "s12",
                "s23",
                "s34",
                "s45",
                "s51",
            ],
            "direction_is_an_external_coefficient_lane": True,
            "finite_PIT_used": False,
        }
        direction_artifacts.append(
            make_artifact(
                artifact_type=GENERIC_DIRECTION_LEDGER_TYPE,
                spec_hash=spec_hash,
                payload=payload,
                upstream_hashes=[
                    metadata.direction_map_sha256,
                    metadata.upstream_direction_sha256,
                ],
            )
        )
    direction_hashes = [
        artifact["content_hash"] for artifact in direction_artifacts
    ]
    if len(direction_hashes) != 207:
        raise StageSGenericResidualTheoremError(
            "formal direction artifact count changed"
        )
    route_scaleless_records = _route_scaleless_proof_records(spec, frozen)
    if canonical_json_hash(route_scaleless_records) != capability[
        "route_scaleless_proofs_sha256"
    ]:
        raise StageSGenericResidualTheoremError(
            "formal route-scaleless proof root changed"
        )
    composition = spec["downstream_coordinate_composition_interface"]
    certificate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "live_proof_capability_sha256": capability[
            "live_proof_capability_sha256"
        ],
        "all207_global_proof_root_sha256": capability[
            "all207_global_proof_root_sha256"
        ],
        "global_row_proofs_sha256": capability["global_row_proofs_sha256"],
        "direction_ledgers_sha256": capability["direction_ledgers_sha256"],
        "direction_ledger_artifact_count": 207,
        "ordered_direction_ledger_artifact_sha256s": direction_hashes,
        "direction_ledger_artifact_root_sha256": canonical_json_hash(
            direction_hashes
        ),
        "global_row_count": 350,
        "direction_count": 207,
        "active_direction_row_incidence_count": 35_620,
        "descriptor_row_incidence_count": 2_613_750,
        "route_scaleless_union_count": 296,
        "ordered_route_scaleless_proofs": route_scaleless_records,
        "route_scaleless_proofs_sha256": capability[
            "route_scaleless_proofs_sha256"
        ],
        "route_scaleless_class_counts": dict(
            sorted(
                Counter(
                    record["route_scaleless_class"]
                    for record in route_scaleless_records
                ).items()
            )
        ),
        "non_scaleless_union_count": 350,
        "nonzero_generic_residual_coefficient_count": 0,
        "P_LSZ_certificate_sha256": capability["P_LSZ_certificate_sha256"],
        "P_LSZ_clean_replay_sha256": capability["P_LSZ_clean_replay_sha256"],
        "all_direct_non_scaleless_coefficients_zero_over_ZZ": True,
        "all_remaining_direct_rows_are_registered_route_scaleless": True,
        "all_blocked_support_is_bound_to_upstream_P_LSZ": True,
        "newton_nodes_actually_evaluated_by_primary_chain": 0,
        "finite_PIT_used": False,
        "integration_reduction_backend_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "fixed_profile_or_helicity_point_consumed": False,
        "downstream_coordinate_composition_interface": {
            "coordinate_bridge_certificate_sha256": composition[
                "coordinate_bridge_certificate_sha256"
            ],
            "coordinate_bridge_clean_replay_sha256": composition[
                "coordinate_bridge_clean_replay_sha256"
            ],
            "required_generic_direction_ledger_fields": list(
                composition["required_generic_direction_ledger_fields"]
            ),
            "coordinate_bridge_consumed_for_this_proof": False,
        },
    }
    certificate = make_artifact(
        artifact_type=GENERIC_CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            spec["upstream_stage_a"]["batch_sha256"],
            spec["upstream_stage_a"]["clean_replay_sha256"],
            spec["upstream_residual_support"]["certificate_sha256"],
            spec["upstream_residual_support"]["clean_replay_sha256"],
            capability["P_LSZ_certificate_sha256"],
            capability["P_LSZ_clean_replay_sha256"],
            *direction_hashes,
        ],
    )
    return direction_artifacts, certificate, capability


def _atomic_store_formal_artifact(root: Path, artifact: Mapping[str, Any]) -> Path:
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
                raise StageSGenericResidualTheoremError(
                    f"immutable formal artifact conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def promote_stage_s_generic_residual_theorem(
    spec: Mapping[str, Any],
    spec_hash: str,
    frozen: FrozenInputs,
    weight_store: All207WeightStore,
    result: Mapping[str, Any],
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    formal_write_authorized: bool = False,
) -> dict[str, Any]:
    """Promote one already-complete live proof; this performs no recomputation."""

    if formal_write_authorized is not True:
        raise StageSGenericResidualTheoremError(
            "formal build requires an explicit write authorization"
        )
    direction_artifacts, certificate, capability = (
        build_stage_s_generic_residual_artifacts(
            spec, spec_hash, frozen, weight_store, result
        )
    )
    root = artifact_root.resolve(strict=False)
    for artifact in direction_artifacts:
        _atomic_store_formal_artifact(root, artifact)
    _atomic_store_formal_artifact(root, certificate)
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "live_proof_capability_sha256": capability[
            "live_proof_capability_sha256"
        ],
        "all207_global_proof_root_sha256": capability[
            "all207_global_proof_root_sha256"
        ],
        "direction_ledger_count": len(direction_artifacts),
        "direction_ledger_artifact_root_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in direction_artifacts]
        ),
        "certificate_sha256": certificate["content_hash"],
        "formal_CAS_written": True,
    }


def _validate_registered_formal_build_roots(
    promotion: Mapping[str, Any],
    capability: Mapping[str, Any],
    direction_artifacts: Sequence[Mapping[str, Any]],
    certificate: Mapping[str, Any],
) -> list[str]:
    """Require every registered build root to match the fresh reconstruction."""

    if promotion.get("promotion_authorized") is not True:
        raise StageSGenericResidualTheoremError(
            "formal replay build roots are not authorized by StageSpec"
        )
    direction_hashes = [
        _require_hash(artifact.get("content_hash"), "direction artifact")
        for artifact in direction_artifacts
    ]
    if len(direction_hashes) != 207 or len(set(direction_hashes)) != 207:
        raise StageSGenericResidualTheoremError(
            "fresh formal direction artifact inventory changed"
        )
    observed = {
        "final_live_proof_capability_sha256": _require_hash(
            capability.get("live_proof_capability_sha256"),
            "fresh live proof capability",
        ),
        "final_all207_global_proof_root_sha256": _require_hash(
            capability.get("all207_global_proof_root_sha256"),
            "fresh all-207 global proof root",
        ),
        "direction_ledger_artifact_root_sha256": canonical_json_hash(
            direction_hashes
        ),
        "certificate_sha256": _require_hash(
            certificate.get("content_hash"), "fresh formal certificate"
        ),
    }
    for key, fresh_hash in observed.items():
        registered_hash = _require_hash(
            promotion.get(key), f"formal registry {key}"
        )
        if registered_hash != fresh_hash:
            raise StageSGenericResidualTheoremError(
                f"formal registry {key} differs from fresh reconstruction"
            )
    return direction_hashes


def _validate_registered_clean_replay_root(
    promotion: Mapping[str, Any],
    root: Path,
    clean: Mapping[str, Any],
) -> str:
    """Validate the append-once or already-registered clean-root state."""

    clean_hash = _require_hash(clean.get("content_hash"), "fresh clean replay")
    registered = promotion.get("clean_replay_sha256")
    if registered == "DRAFT_PENDING_REPLAY":
        clean_directory = root / GENERIC_CLEAN_REPLAY_TYPE
        try:
            existing = list(clean_directory.iterdir()) if clean_directory.exists() else []
        except OSError as exc:
            raise StageSGenericResidualTheoremError(
                "cannot inspect clean-replay artifact inventory"
            ) from exc
        if existing:
            raise StageSGenericResidualTheoremError(
                "DRAFT_PENDING_REPLAY is allowed only before the first clean append"
            )
    else:
        registered_hash = _require_hash(
            registered, "formal registry clean_replay_sha256"
        )
        if registered_hash != clean_hash:
            raise StageSGenericResidualTheoremError(
                "registered clean replay differs from fresh reconstruction"
            )
    return clean_hash


def replay_and_promote_stage_s_generic_residual_theorem(
    spec: Mapping[str, Any],
    spec_hash: str,
    frozen: FrozenInputs,
    weight_store: All207WeightStore,
    result: Mapping[str, Any],
    certificate_sha256: str,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    formal_write_authorized: bool = False,
) -> dict[str, Any]:
    """Strictly compare a fresh live proof, then store the clean root last."""

    if formal_write_authorized is not True:
        raise StageSGenericResidualTheoremError(
            "formal replay requires an explicit write authorization"
        )
    certificate_sha256 = _require_hash(certificate_sha256, "certificate")
    promotion = spec["formal_promotion_registry"]
    if (
        promotion["promotion_authorized"] is not True
        or promotion["certificate_sha256"] != certificate_sha256
    ):
        raise StageSGenericResidualTheoremError(
            "formal replay certificate is not authorized by StageSpec"
        )
    direction_artifacts, certificate, capability = (
        build_stage_s_generic_residual_artifacts(
            spec, spec_hash, frozen, weight_store, result
        )
    )
    if certificate["content_hash"] != certificate_sha256:
        raise StageSGenericResidualTheoremError(
            "fresh live proof differs from requested formal certificate"
        )
    direction_hashes = _validate_registered_formal_build_roots(
        promotion, capability, direction_artifacts, certificate
    )
    root = artifact_root.resolve(strict=True)
    for artifact in [*direction_artifacts, certificate]:
        stored = _read_typed(
            root,
            artifact["artifact_type"],
            artifact["content_hash"],
            spec_hash,
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(artifact):
            raise StageSGenericResidualTheoremError(
                "fresh live proof is not byte-identical to formal CAS"
            )
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "fresh_live_proof_capability_sha256": capability[
            "live_proof_capability_sha256"
        ],
        "fresh_all207_global_proof_root_sha256": capability[
            "all207_global_proof_root_sha256"
        ],
        "all_350_global_rows_recomputed_exactly": True,
        "all_207_direction_ledgers_rebuilt_byte_identical": True,
        "certificate_rebuilt_byte_identical": True,
        "P_LSZ_certificate_and_clean_replay_live_reopened": True,
        "all_350_times_243_times_207_ZZ_polynomial_components_zero": True,
        "newton_nodes_actually_evaluated_by_primary_chain": 0,
        "finite_PIT_used": False,
        "formal_CAS_root_written_last": True,
    }
    clean = make_artifact(
        artifact_type=GENERIC_CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=clean_payload,
        upstream_hashes=[certificate_sha256, *direction_hashes],
    )
    _validate_registered_clean_replay_root(promotion, root, clean)
    _atomic_store_formal_artifact(root, clean)
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "direction_ledger_count": 207,
        "fresh_all207_global_proof_root_sha256": capability[
            "all207_global_proof_root_sha256"
        ],
        "formal_CAS_written": True,
    }


def _validate_descriptor_record(raw_record: Any) -> tuple[str, Sequence[Any]]:
    if not isinstance(raw_record, list) or len(raw_record) != 2:
        raise StageSGenericResidualTheoremError("descriptor record width changed")
    digest = _require_hash(raw_record[0], "physical descriptor")
    components = raw_record[1]
    if not isinstance(components, list) or len(components) != 6:
        raise StageSGenericResidualTheoremError("descriptor components changed")
    if sha256(canonical_json_bytes([DESCRIPTOR_SCHEMA_ID, components])).hexdigest() != digest:
        raise StageSGenericResidualTheoremError("descriptor hash preimage changed")
    return digest, components


def _scan_descriptor_chunk_task(args: tuple[Any, ...]) -> tuple[Any, ...]:
    (
        residual_root_text,
        chunk_type,
        residual_spec_hash,
        chunk_index,
        commitment,
    ) = args
    residual_root = Path(residual_root_text)
    digest = _require_hash(commitment["chunk_sha256"], "descriptor chunk")
    chunk = _read_typed(residual_root, chunk_type, digest, residual_spec_hash)
    payload = chunk["payload"]
    records = payload["records"]
    if (
        commitment["chunk_index"] != chunk_index
        or commitment["record_count"] != len(records)
        or commitment["records_sha256"] != canonical_json_hash(records)
        or payload["records_sha256"] != commitment["records_sha256"]
        or payload["record_offset"] != commitment["record_offset"]
    ):
        raise StageSGenericResidualTheoremError("descriptor chunk partition changed")
    direct: list[tuple[str, DescriptorMeta]] = []
    blocked_count = 0
    previous_digest: str | None = None
    for raw_record in records:
        physical_digest, components = _validate_descriptor_record(raw_record)
        if previous_digest is not None and physical_digest <= previous_digest:
            raise StageSGenericResidualTheoremError("descriptor order changed within chunk")
        previous_digest = physical_digest
        if components[2]:
            blocked_count += 1
        else:
            direct.append((physical_digest, descriptor_meta(components)))
    return (
        chunk_index,
        commitment["record_offset"],
        len(records),
        records[0][0],
        records[-1][0],
        tuple(direct),
        blocked_count,
    )


def load_frozen_inputs(
    spec: Mapping[str, Any], *, worker_count: int = 24
) -> FrozenInputs:
    """Live-rescan all descriptor chunks and pin Stage-A plus P_LSZ lineages."""

    residual = spec["upstream_residual_support"]
    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    residual_spec_hash = residual["stage_spec_sha256"]
    dictionary = _read_typed(
        residual_root,
        residual["descriptor_dictionary_type"],
        residual["descriptor_dictionary_sha256"],
        residual_spec_hash,
    )
    dictionary_payload = dictionary["payload"]
    commitments = dictionary_payload["ordered_chunk_commitments"]
    if (
        len(commitments) != residual["descriptor_chunk_count"]
        or canonical_json_hash(commitments)
        != residual["descriptor_chunk_commitments_sha256"]
    ):
        raise StageSGenericResidualTheoremError("descriptor commitments changed")
    if type(worker_count) is not int or not 1 <= worker_count <= 64:
        raise StageSGenericResidualTheoremError("invalid descriptor worker count")
    tasks = [
        (
            str(residual_root),
            residual["descriptor_chunk_type"],
            residual_spec_hash,
            chunk_index,
            commitment,
        )
        for chunk_index, commitment in enumerate(commitments)
    ]
    if worker_count == 1:
        scanned = [_scan_descriptor_chunk_task(task) for task in tasks]
    else:
        with ProcessPoolExecutor(max_workers=worker_count) as executor:
            scanned = list(executor.map(_scan_descriptor_chunk_task, tasks, chunksize=1))
    descriptor_lookup: dict[str, DescriptorMeta] = {}
    direct_count = blocked_count = record_offset = 0
    previous_digest: str | None = None
    for expected_index, result in enumerate(scanned):
        (
            chunk_index,
            chunk_offset,
            record_count,
            first_digest,
            last_digest,
            direct,
            chunk_blocked,
        ) = result
        commitment = commitments[expected_index]
        if (
            chunk_index != expected_index
            or chunk_offset != record_offset
            or record_count != commitment["record_count"]
            or first_digest != commitment["first_physical_source_descriptor_sha256"]
            or last_digest != commitment["last_physical_source_descriptor_sha256"]
            or (previous_digest is not None and first_digest <= previous_digest)
        ):
            raise StageSGenericResidualTheoremError("descriptor chunk partition changed")
        for physical_digest, meta in direct:
            descriptor_lookup[physical_digest] = meta
        direct_count += len(direct)
        blocked_count += chunk_blocked
        record_offset += record_count
        previous_digest = last_digest
    del scanned
    stage_a = spec["upstream_stage_a"]
    if (
        direct_count != stage_a["complete_direct_descriptor_count"]
        or blocked_count != spec["upstream_P_LSZ"]["blocked_descriptor_count"]
        or record_offset != direct_count + blocked_count
    ):
        raise StageSGenericResidualTheoremError("descriptor partition count changed")

    stage_a_root = (ROOT / stage_a["artifact_root"]).resolve(strict=True)
    batch = _read_typed(
        stage_a_root,
        stage_a["batch_type"],
        stage_a["batch_sha256"],
        stage_a["stage_spec_sha256"],
    )
    direction_map_sha256s = tuple(batch["payload"]["direction_scalar_map_sha256s"])
    if len(direction_map_sha256s) != stage_a["direction_count"]:
        raise StageSGenericResidualTheoremError("Stage-A direction count changed")

    lsz = spec["upstream_P_LSZ"]
    lsz_root = (ROOT / lsz["artifact_root"]).resolve(strict=True)
    lsz_spec = yaml.safe_load((ROOT / lsz["stage_spec_path"]).read_text())
    lsz_spec_hash = canonical_json_hash(lsz_spec)
    lsz_certificate = _read_typed(
        lsz_root, lsz["certificate_type"], lsz["certificate_sha256"], lsz_spec_hash
    )
    lsz_clean = _read_typed(
        lsz_root,
        lsz["clean_replay_type"],
        lsz["clean_replay_sha256"],
        lsz_spec_hash,
    )
    if (
        lsz_certificate["payload"].get("blocked_descriptor_count")
        != lsz["blocked_descriptor_count"]
        or lsz_certificate["payload"].get("projection_helicity_scope")
        != "helicity_independent_residual_direction_difference"
    ):
        raise StageSGenericResidualTheoremError("P_LSZ coverage contract changed")
    return FrozenInputs(
        descriptor_lookup=descriptor_lookup,
        batch=batch,
        direction_map_sha256s=direction_map_sha256s,
        lsz_certificate=lsz_certificate,
        lsz_clean_replay=lsz_clean,
    )


_ALL207_DESCRIPTOR_INDEX: Mapping[str, int] | None = None
_ALL207_LOAD_SPEC: Mapping[str, Any] | None = None
_ALL207_DIRECTION_MAP_HASHES: tuple[str, ...] | None = None


def _normalized_integer_weight(numerator: Any, denominator: Any, scale: int) -> int:
    if (
        type(numerator) is not int
        or type(denominator) is not int
        or denominator <= 0
    ):
        raise StageSGenericResidualTheoremError("invalid rational support weight")
    scaled = numerator * scale
    if not scaled or scaled % denominator:
        raise StageSGenericResidualTheoremError(
            "support weight did not normalize to a nonzero integer"
        )
    return scaled // denominator


def _load_all207_direction_weight_task(
    direction_index: int,
) -> tuple[DirectionWeightMetadata, array, array]:
    descriptor_index = _ALL207_DESCRIPTOR_INDEX
    spec = _ALL207_LOAD_SPEC
    map_hashes = _ALL207_DIRECTION_MAP_HASHES
    if descriptor_index is None or spec is None or map_hashes is None:
        raise StageSGenericResidualTheoremError(
            "all-207 direction worker was not initialized"
        )
    stage_a = spec["upstream_stage_a"]
    stage_a_root = (ROOT / stage_a["artifact_root"]).resolve(strict=True)
    map_digest = map_hashes[direction_index]
    direction_map = _read_typed(
        stage_a_root,
        stage_a["direction_map_type"],
        map_digest,
        stage_a["stage_spec_sha256"],
    )
    map_payload = direction_map["payload"]
    if map_payload["direction_index"] != direction_index:
        raise StageSGenericResidualTheoremError("direction map index changed")

    residual = spec["upstream_residual_support"]
    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    upstream_digest = _require_hash(
        map_payload["upstream_direction_sha256"], "upstream direction"
    )
    direction = _read_typed(
        residual_root,
        residual["direction_type"],
        upstream_digest,
        residual["stage_spec_sha256"],
    )
    direction_payload = direction["payload"]
    if direction_payload["direction_index"] != direction_index:
        raise StageSGenericResidualTheoremError("upstream direction index changed")
    scale = direction_payload.get("integer_row_normalization_scale")
    if type(scale) is not int or scale <= 0:
        raise StageSGenericResidualTheoremError("direction integer scale changed")
    commitments = direction_payload["category_expanded_support_ordered_chunks"][
        "ordered_chunk_commitments"
    ]

    descriptor_indices = array("I")
    integer_weights = array("q")
    seen_direct: set[int] = set()
    direct_count = blocked_count = record_offset = 0
    for chunk_index, commitment in enumerate(commitments):
        chunk = _read_typed(
            residual_root,
            residual["support_chunk_type"],
            commitment["chunk_sha256"],
            residual["stage_spec_sha256"],
        )
        payload = chunk["payload"]
        records = payload["records"]
        records_hash = canonical_json_hash(records)
        if (
            payload["direction_index"] != direction_index
            or commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != record_offset
            or commitment["record_count"] != len(records)
            or commitment["records_sha256"] != records_hash
            or payload.get("records_sha256") != records_hash
        ):
            raise StageSGenericResidualTheoremError("support chunk partition changed")
        for raw_record in records:
            if not isinstance(raw_record, list) or len(raw_record) != 4:
                raise StageSGenericResidualTheoremError("support record width changed")
            category, physical_digest, numerator, denominator = raw_record
            physical_digest = _require_hash(physical_digest, "physical descriptor")
            index = descriptor_index.get(physical_digest)
            if category == 1:
                if index is not None:
                    raise StageSGenericResidualTheoremError(
                        "P_LSZ-blocked support entered the direct descriptor set"
                    )
                blocked_count += 1
                continue
            if type(category) is not int or category not in (0, 2, 3, 4):
                raise StageSGenericResidualTheoremError("support category changed")
            if index is None:
                raise StageSGenericResidualTheoremError(
                    "direct support descriptor missing"
                )
            if index in seen_direct:
                raise StageSGenericResidualTheoremError(
                    "duplicate direct support descriptor"
                )
            seen_direct.add(index)
            descriptor_indices.append(index)
            integer_weights.append(
                _normalized_integer_weight(numerator, denominator, scale)
            )
            direct_count += 1
        record_offset += len(records)
    if (
        direct_count != map_payload["direct_support_record_count"]
        or blocked_count != map_payload["zero_tree_blocked_support_record_count"]
        or record_offset != map_payload["category_expanded_support_record_count"]
        or len(descriptor_indices) != direct_count
        or len(integer_weights) != direct_count
    ):
        raise StageSGenericResidualTheoremError("direction support counts changed")
    rows = tuple(
        tuple(exponent)
        for exponent in map_payload[
            "coefficient_independent_conservative_exponent_records"
        ]
        if route_scaleless_class(exponent) is None
    )
    if (
        len(rows) != map_payload["conservative_non_scaleless_possible_record_count"]
        or any(len(row) != 5 for row in rows)
    ):
        raise StageSGenericResidualTheoremError("non-scaleless row partition changed")
    metadata = DirectionWeightMetadata(
        direction_index=direction_index,
        direction_map_sha256=map_digest,
        upstream_direction_sha256=upstream_digest,
        integer_row_normalization_scale=scale,
        direct_support_record_count=direct_count,
        blocked_support_record_count=blocked_count,
        category_expanded_support_record_count=record_offset,
        non_scaleless_rows=rows,  # type: ignore[arg-type]
    )
    return metadata, descriptor_indices, integer_weights


def load_all207_weight_store(
    spec: Mapping[str, Any],
    frozen: FrozenInputs,
    *,
    worker_count: int = 24,
) -> All207WeightStore:
    """Live-read all support chunks and invert exact weights descriptor-major."""

    stage_a = spec["upstream_stage_a"]
    direction_count = stage_a["direction_count"]
    if (
        type(worker_count) is not int
        or not 1 <= worker_count <= 64
        or direction_count != 207
        or len(frozen.direction_map_sha256s) != direction_count
    ):
        raise StageSGenericResidualTheoremError("invalid all-207 load contract")
    descriptor_items = tuple(sorted(frozen.descriptor_lookup.items()))
    if len(descriptor_items) != stage_a["complete_direct_descriptor_count"]:
        raise StageSGenericResidualTheoremError("direct descriptor count changed")
    descriptor_digests = tuple(item[0] for item in descriptor_items)
    descriptor_metas = tuple(item[1] for item in descriptor_items)
    descriptor_index = {
        digest: index for index, digest in enumerate(descriptor_digests)
    }

    global _ALL207_DESCRIPTOR_INDEX, _ALL207_LOAD_SPEC, _ALL207_DIRECTION_MAP_HASHES
    _ALL207_DESCRIPTOR_INDEX = descriptor_index
    _ALL207_LOAD_SPEC = spec
    _ALL207_DIRECTION_MAP_HASHES = frozen.direction_map_sha256s
    try:
        if worker_count == 1:
            loaded = [
                _load_all207_direction_weight_task(index)
                for index in range(direction_count)
            ]
        else:
            context = multiprocessing.get_context("fork")
            with ProcessPoolExecutor(
                max_workers=worker_count, mp_context=context
            ) as executor:
                loaded = list(
                    executor.map(
                        _load_all207_direction_weight_task,
                        range(direction_count),
                        chunksize=1,
                    )
                )
    finally:
        _ALL207_DESCRIPTOR_INDEX = None
        _ALL207_LOAD_SPEC = None
        _ALL207_DIRECTION_MAP_HASHES = None

    directions = tuple(item[0] for item in loaded)
    if tuple(item.direction_index for item in directions) != tuple(
        range(direction_count)
    ):
        raise StageSGenericResidualTheoremError("direction load order changed")
    direct_total = sum(item.direct_support_record_count for item in directions)
    blocked_total = sum(item.blocked_support_record_count for item in directions)
    expanded_total = sum(
        item.category_expanded_support_record_count for item in directions
    )
    residual = spec["upstream_residual_support"]
    if (
        direct_total != residual["direct_support_record_total"]
        or blocked_total != residual["blocked_support_record_total"]
        or expanded_total != direct_total + blocked_total
    ):
        raise StageSGenericResidualTheoremError("all-207 support totals changed")

    descriptor_count = len(descriptor_digests)
    lane_counts = array("I", [0]) * descriptor_count
    for _, indices, _ in loaded:
        for index in indices:
            lane_counts[index] += 1
    offsets = array("I", [0])
    running = 0
    for count in lane_counts:
        running += count
        offsets.append(running)
    if running != direct_total or running >= 2**32:
        raise StageSGenericResidualTheoremError("descriptor lane total changed")
    lanes = array("B", [0]) * running
    weights = array("q", [0]) * running
    cursors = array("I", offsets[:-1])
    for direction_index, (_, indices, direction_weights) in enumerate(loaded):
        for index, weight in zip(indices, direction_weights):
            position = cursors[index]
            lanes[position] = direction_index
            weights[position] = weight
            cursors[index] += 1
    if any(cursors[index] != offsets[index + 1] for index in range(descriptor_count)):
        raise StageSGenericResidualTheoremError("descriptor lane inversion failed")
    zero_lane_descriptor_count = sum(
        offsets[index] == offsets[index + 1] for index in range(descriptor_count)
    )
    del loaded, lane_counts, cursors, descriptor_index

    rows = tuple(
        tuple(exponent)
        for exponent in frozen.batch["payload"][
            "coefficient_independent_conservative_union_records"
        ]
        if route_scaleless_class(exponent) is None
    )
    active_rows = sum(len(item.non_scaleless_rows) for item in directions)
    if (
        len(rows) != stage_a["non_scaleless_possible_union_count"]
        or canonical_json_hash([list(row) for row in rows])
        != stage_a["non_scaleless_possible_records_sha256"]
        or active_rows != stage_a["non_scaleless_direction_row_incidence_count"]
    ):
        raise StageSGenericResidualTheoremError("all-207 row inventory changed")
    indices_by_powers: dict[tuple[int, ...], array] = defaultdict(
        lambda: array("I")
    )
    for index, meta in enumerate(descriptor_metas):
        indices_by_powers[meta.powers].append(index)
    return All207WeightStore(
        descriptor_digests=descriptor_digests,
        descriptor_metas=descriptor_metas,
        descriptor_lane_offsets=offsets,
        direction_lanes=lanes,
        integer_weights=weights,
        zero_lane_descriptor_count=zero_lane_descriptor_count,
        directions=directions,
        descriptor_indices_by_powers=dict(indices_by_powers),
        global_non_scaleless_rows=rows,  # type: ignore[arg-type]
    )


def load_direction_records(
    spec: Mapping[str, Any], frozen: FrozenInputs, direction_index: int
) -> tuple[tuple[WeightedDescriptor, ...], tuple[tuple[int, ...], ...], dict[str, Any]]:
    stage_a = spec["upstream_stage_a"]
    if not 0 <= direction_index < len(frozen.direction_map_sha256s):
        raise StageSGenericResidualTheoremError("direction index out of range")
    stage_a_root = (ROOT / stage_a["artifact_root"]).resolve(strict=True)
    map_digest = frozen.direction_map_sha256s[direction_index]
    direction_map = _read_typed(
        stage_a_root,
        stage_a["direction_map_type"],
        map_digest,
        stage_a["stage_spec_sha256"],
    )
    map_payload = direction_map["payload"]
    if map_payload["direction_index"] != direction_index:
        raise StageSGenericResidualTheoremError("direction map index changed")
    residual = spec["upstream_residual_support"]
    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    direction = _read_typed(
        residual_root,
        residual["direction_type"],
        map_payload["upstream_direction_sha256"],
        residual["stage_spec_sha256"],
    )
    direction_payload = direction["payload"]
    scale = direction_payload.get("integer_row_normalization_scale")
    if type(scale) is not int or scale <= 0:
        raise StageSGenericResidualTheoremError("direction integer scale changed")
    commitments = direction_payload["category_expanded_support_ordered_chunks"][
        "ordered_chunk_commitments"
    ]
    weights: dict[str, int] = {}
    direct_count = blocked_count = record_offset = 0
    for chunk_index, commitment in enumerate(commitments):
        chunk = _read_typed(
            residual_root,
            residual["support_chunk_type"],
            commitment["chunk_sha256"],
            residual["stage_spec_sha256"],
        )
        payload = chunk["payload"]
        records = payload["records"]
        if (
            payload["direction_index"] != direction_index
            or commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != record_offset
            or commitment["record_count"] != len(records)
            or commitment["records_sha256"] != canonical_json_hash(records)
        ):
            raise StageSGenericResidualTheoremError("support chunk partition changed")
        for category, physical_digest, numerator, denominator in records:
            if category == 1:
                if physical_digest in frozen.descriptor_lookup:
                    raise StageSGenericResidualTheoremError(
                        "P_LSZ-blocked support entered the direct descriptor set"
                    )
                blocked_count += 1
                continue
            meta = frozen.descriptor_lookup.get(physical_digest)
            if meta is None:
                raise StageSGenericResidualTheoremError("direct support descriptor missing")
            value = Fraction(numerator, denominator) * scale
            if value.denominator != 1 or not value.numerator:
                raise StageSGenericResidualTheoremError(
                    "support weight did not normalize to a nonzero integer"
                )
            if physical_digest in weights:
                raise StageSGenericResidualTheoremError("duplicate direct support descriptor")
            weights[physical_digest] = value.numerator
            direct_count += 1
        record_offset += len(records)
    if (
        direct_count != map_payload["direct_support_record_count"]
        or blocked_count != map_payload["zero_tree_blocked_support_record_count"]
        or record_offset != map_payload["category_expanded_support_record_count"]
    ):
        raise StageSGenericResidualTheoremError("direction support counts changed")
    records = tuple(
        WeightedDescriptor(frozen.descriptor_lookup[digest], weight, digest)
        for digest, weight in sorted(weights.items())
    )
    rows = tuple(
        tuple(exponent)
        for exponent in map_payload["coefficient_independent_conservative_exponent_records"]
        if route_scaleless_class(exponent) is None
    )
    if len(rows) != map_payload["conservative_non_scaleless_possible_record_count"]:
        raise StageSGenericResidualTheoremError("non-scaleless row partition changed")
    return records, rows, direction_map


def prove_direction_explicit_sparse_crosscheck(
    spec: Mapping[str, Any],
    frozen: FrozenInputs,
    direction_index: int,
    *,
    row_limit: int | None = None,
    row_position: int | None = None,
) -> dict[str, Any]:
    records, rows, direction_map = load_direction_records(spec, frozen, direction_index)
    if row_limit is not None and row_position is not None:
        raise StageSGenericResidualTheoremError(
            "row limit and row position are mutually exclusive"
        )
    selected_positions = list(range(len(rows)))
    if row_limit is not None:
        if not 1 <= row_limit <= len(rows):
            raise StageSGenericResidualTheoremError("invalid row limit")
        selected_positions = selected_positions[:row_limit]
        rows = rows[:row_limit]
    elif row_position is not None:
        if not 0 <= row_position < len(rows):
            raise StageSGenericResidualTheoremError("invalid row position")
        selected_positions = [row_position]
        rows = (rows[row_position],)
    registered_nodes = pre_registered_newton_nodes()
    ring = CovariantPolynomialRing()
    proofs = [prove_row_exact(ring, records, row, registered_nodes) for row in rows]
    payloads = [row_proof_payload(proof) for proof in proofs]
    return {
        "direction_index": direction_index,
        "direction_map_sha256": direction_map["content_hash"],
        "upstream_direction_sha256": direction_map["payload"][
            "upstream_direction_sha256"
        ],
        "direct_support_record_count": len(records),
        "non_scaleless_row_count": len(rows),
        "selected_direction_row_positions": selected_positions,
        "explicit_sparse_ZZ_row_proofs": payloads,
        "explicit_sparse_ZZ_row_proofs_sha256": canonical_json_hash(payloads),
        "all_explicit_sparse_coefficients_zero": True,
        "newton_nodes_actually_evaluated": 0,
    }


def _five_pair_values(node: tuple[int, int, int, int, int]) -> tuple[int, ...]:
    s12, s23, s34, s45, s51 = node
    return (
        s12,
        s45 - s12 - s23,
        s23 - s45 - s51,
        s51,
        s23,
        s51 - s23 - s34,
        s34 - s51 - s12,
        s34,
        s12 - s34 - s45,
        s45,
    )


def _integer_adjugate(pair_values: Sequence[int]) -> tuple[tuple[int, ...], ...]:
    gram = tuple(
        tuple(
            0
            if row == column
            else pair_values[PAIR_INDEX[tuple(sorted((row, column)))]]
            for column in range(4)
        )
        for row in range(4)
    )
    output = []
    for row in range(4):
        values = []
        for column in range(4):
            minor = [
                [
                    gram[source_row][source_column]
                    for source_column in range(4)
                    if source_column != row
                ]
                for source_row in range(4)
                if source_row != column
            ]
            value = _det3(minor)
            values.append(-value if (row + column) % 2 else value)
        output.append(tuple(values))
    return tuple(output)


def _integer_transverse_u() -> tuple[tuple[tuple[int, ...], ...], ...]:
    output = []
    for leg in range(5):
        values = [[0, 0, 0] for _ in range(4)]
        if leg < 4:
            slot = 0
            for basis in range(4):
                if basis != leg:
                    values[basis][slot] = 1
                    slot += 1
        else:
            values[0][0] = values[1][1] = values[2][2] = 1
            values[3] = [-1, -1, -1]
        output.append(tuple(tuple(row) for row in values))
    return tuple(output)


INTEGER_U = _integer_transverse_u()
DIRECTION0_FIVE_VARIABLE_NODES = {
    degree: _newton_simplex(5, degree) for degree in (7, 8, 9)
}


def _direction0_route_representation(
    route: tuple[tuple[int, ...], ...], alpha: tuple[int, ...]
) -> tuple[tuple[tuple[int, int], ...], int] | None:
    if not route:
        return ((), 1) if sum(alpha) == 0 else None
    if len(route) != 1:
        raise StageSGenericResidualTheoremError("direction-zero route rank changed")
    shift = route[0]
    basis = [shift[index] - shift[4] for index in range(4)]
    if sum(alpha) == 1:
        values = (
            1 - basis[0],
            basis[0] - basis[1],
            basis[1] - basis[2],
            basis[2] - basis[3],
            basis[3],
        )
        value = values[alpha.index(1)]
        return ((), value) if value else None
    if sum(alpha) != 0:
        return None
    linear = Counter(
        {
            PAIR_INDEX[(left, right)]: shift[left] * shift[right]
            for left in range(5)
            for right in range(left + 1, 5)
        }
    )
    linear[PAIR_INDEX[(0, 1)]] += -basis[1] + basis[2]
    linear[PAIR_INDEX[(3, 4)]] += -basis[2] + basis[3]
    output = tuple(sorted((index, value) for index, value in linear.items() if value))
    return (output, 0) if output else None


def _evaluate_route_representation(
    representation: tuple[tuple[tuple[int, int], ...], int], pair_values: Sequence[int]
) -> int:
    linear, constant = representation
    if not linear:
        return constant
    return sum(coefficient * pair_values[index] for index, coefficient in linear)


def _direction0_tensor_add(
    output: list[int],
    tensor_signature: tuple[Any, ...],
    scalar: int,
    adjugate: Sequence[Sequence[int]],
) -> None:
    e_factors = []
    k_factor = None
    for factor in tensor_signature:
        if factor[0] == "E":
            e_factors.append((factor[1] - 1, factor[2] - 1))
        elif factor[0] == "KDOT_E":
            leg = factor[1] - 1
            shift = factor[2]
            basis = [shift[index] - shift[4] for index in range(4)]
            values = tuple(
                sum(
                    basis[index] * INTEGER_U[leg][index][slot]
                    for index in range(4)
                )
                for slot in range(3)
            )
            k_factor = (leg, values)
        else:
            raise StageSGenericResidualTheoremError("direction-zero tensor kind changed")
    if len(e_factors) != 2 or k_factor is None:
        raise StageSGenericResidualTheoremError("direction-zero E2K tensor shape changed")

    def e_values(left: int, right: int) -> tuple[tuple[int, int, int], ...]:
        values = []
        for left_slot in range(3):
            for right_slot in range(3):
                value = 0
                for left_basis in range(4):
                    left_coefficient = INTEGER_U[left][left_basis][left_slot]
                    if not left_coefficient:
                        continue
                    for right_basis in range(4):
                        right_coefficient = INTEGER_U[right][right_basis][right_slot]
                        if right_coefficient:
                            value += (
                                2
                                * left_coefficient
                                * right_coefficient
                                * adjugate[left_basis][right_basis]
                            )
                if value:
                    values.append((left_slot, right_slot, value))
        return tuple(values)

    left_e, right_e = e_factors
    for left_slot, right_slot, left_value in e_values(*left_e):
        for other_left_slot, other_right_slot, right_value in e_values(*right_e):
            for k_slot, k_value in enumerate(k_factor[1]):
                if not k_value:
                    continue
                slots = [-1] * 5
                slots[left_e[0]] = left_slot
                slots[left_e[1]] = right_slot
                slots[right_e[0]] = other_left_slot
                slots[right_e[1]] = other_right_slot
                slots[k_factor[0]] = k_slot
                if min(slots) < 0:
                    raise StageSGenericResidualTheoremError(
                        "direction-zero polarization assignment incomplete"
                    )
                index = 0
                for slot in slots:
                    index = 3 * index + slot
                output[index] += scalar * left_value * right_value * k_value


def _direction0_newton_row(
    records: Sequence[WeightedDescriptor], exponent: tuple[int, ...]
) -> dict[str, Any]:
    candidates: list[
        tuple[
            WeightedDescriptor,
            tuple[int, ...],
            tuple[tuple[tuple[int, int], ...], int],
        ]
    ] = []
    for record in records:
        meta = record.meta
        if meta.l_count or meta.e_count != 2 or meta.route_count > 1:
            raise StageSGenericResidualTheoremError("direction-zero structure changed")
        alpha = _candidate_alpha(meta, exponent)
        if alpha is None:
            continue
        route = _direction0_route_representation(meta.route_signature, alpha)
        if route is not None:
            candidates.append((record, alpha, route))
    if not candidates:
        raise StageSGenericResidualTheoremError("direction-zero row has no live candidate")
    pair_clear = tuple(
        max(
            0,
            max(-record.meta.prefactor_exponents[index] for record, _, _ in candidates),
        )
        for index in range(10)
    )
    degrees = {
        6
        + (1 if route[0] else 0)
        + sum(
            value + clear
            for value, clear in zip(record.meta.prefactor_exponents, pair_clear)
        )
        for record, _, route in candidates
    }
    if len(degrees) != 1:
        raise StageSGenericResidualTheoremError(
            "direction-zero Newton row is not exactly homogeneous"
        )
    degree = degrees.pop()
    if degree not in (7, 8, 9):
        raise StageSGenericResidualTheoremError("direction-zero Newton degree changed")
    groups: Counter[tuple[Any, ...]] = Counter()
    for record, _, route in candidates:
        groups[(record.meta.prefactor_exponents, record.meta.tensor_signature, route)] += (
            record.integer_weight
        )
    groups = Counter({key: value for key, value in groups.items() if value})
    nodes = DIRECTION0_FIVE_VARIABLE_NODES[degree]
    for node_index, node in enumerate(nodes):
        pair_values = _five_pair_values(node)  # type: ignore[arg-type]
        adjugate = _integer_adjugate(pair_values)
        tensor_weights: Counter[tuple[Any, ...]] = Counter()
        for (prefactor, tensor_signature, route), weight in groups.items():
            value = weight * _evaluate_route_representation(route, pair_values)
            if not value:
                continue
            for index, exponent_value in enumerate(prefactor):
                power = exponent_value + pair_clear[index]
                if power < 0:
                    raise StageSGenericResidualTheoremError(
                        "direction-zero denominator was not cleared"
                    )
                if power:
                    value *= pair_values[index] ** power
            if value:
                tensor_weights[tensor_signature] += value
        output = [0] * POLARIZATION_MONOMIAL_COUNT
        for tensor_signature, scalar in tensor_weights.items():
            if scalar:
                _direction0_tensor_add(output, tensor_signature, scalar, adjugate)
        if any(output):
            first = next(index for index, value in enumerate(output) if value)
            raise StageSGenericResidualTheoremError(
                "direction-zero deterministic Newton witness: "
                f"row={exponent}, node_index={node_index}, polarization={first}"
            )
    return {
        "scalar_exponent": list(exponent),
        "homogeneous_degree": degree,
        "five_variable_newton_node_count": len(nodes),
        "polarization_monomial_count": POLARIZATION_MONOMIAL_COUNT,
        "all_integer_evaluations_zero": True,
        "zero_stream_sha256": canonical_json_hash(
            {
                "scalar_exponent": list(exponent),
                "degree": degree,
                "ordered_nodes_sha256": canonical_json_hash([list(node) for node in nodes]),
                "node_count": len(nodes),
                "polarization_monomial_count": POLARIZATION_MONOMIAL_COUNT,
                "canonical_zero_sequence_sha256": canonical_json_hash(
                    [[index, 0] for index in range(POLARIZATION_MONOMIAL_COUNT)]
                ),
            }
        ),
    }


_DIRECTION0_CROSS_RECORDS: Sequence[WeightedDescriptor] | None = None


def _direction0_newton_worker(exponent: tuple[int, ...]) -> dict[str, Any]:
    if _DIRECTION0_CROSS_RECORDS is None:
        raise StageSGenericResidualTheoremError("direction-zero worker was not initialized")
    return _direction0_newton_row(_DIRECTION0_CROSS_RECORDS, exponent)


def prove_direction0_five_variable_newton_crosscheck(
    spec: Mapping[str, Any], frozen: FrozenInputs, *, worker_count: int = 24
) -> dict[str, Any]:
    records, rows, direction_map = load_direction_records(spec, frozen, 0)
    if len(rows) != spec["cross_checks"]["direction0_non_scaleless_row_count"]:
        raise StageSGenericResidualTheoremError("direction-zero row count changed")
    global _DIRECTION0_CROSS_RECORDS
    _DIRECTION0_CROSS_RECORDS = records
    try:
        if worker_count == 1:
            proofs = [_direction0_newton_worker(row) for row in rows]
        else:
            with ProcessPoolExecutor(max_workers=worker_count) as executor:
                proofs = list(executor.map(_direction0_newton_worker, rows, chunksize=1))
    finally:
        _DIRECTION0_CROSS_RECORDS = None
    degree_counts = Counter(proof["homogeneous_degree"] for proof in proofs)
    expected = {
        int(key): value
        for key, value in spec["cross_checks"][
            "direction0_five_variable_degree_counts"
        ].items()
    }
    if dict(sorted(degree_counts.items())) != expected:
        raise StageSGenericResidualTheoremError("direction-zero degree histogram changed")
    return {
        "direction_index": 0,
        "direction_map_sha256": direction_map["content_hash"],
        "row_count": len(proofs),
        "degree_counts": {
            str(key): value for key, value in sorted(degree_counts.items())
        },
        "actual_integer_newton_node_total": sum(
            proof["five_variable_newton_node_count"] for proof in proofs
        ),
        "actual_integer_polarization_evaluation_total": sum(
            proof["five_variable_newton_node_count"]
            * proof["polarization_monomial_count"]
            for proof in proofs
        ),
        "row_proofs_sha256": canonical_json_hash(proofs),
        "all_integer_evaluations_zero": True,
    }


__all__ = [
    "All207WeightStore",
    "CovariantPolynomialRing",
    "DEFAULT_ARTIFACT_ROOT",
    "DescriptorMeta",
    "DirectionWeightMetadata",
    "FrozenInputs",
    "GENERIC_CERTIFICATE_TYPE",
    "GENERIC_CLEAN_REPLAY_TYPE",
    "GENERIC_DIRECTION_LEDGER_TYPE",
    "RowProof",
    "StageSGenericResidualTheoremError",
    "WeightedDescriptor",
    "build_all207_direction_ledgers",
    "build_stage_s_generic_residual_artifacts",
    "descriptor_meta",
    "load_all207_weight_store",
    "load_direction_records",
    "load_frozen_inputs",
    "load_spec",
    "pre_registered_newton_nodes",
    "profile_all207_scalar_rows",
    "promote_stage_s_generic_residual_theorem",
    "prove_all207_global_rows_no_store",
    "prove_all207_global_vector_row_parallel",
    "prove_row_exact",
    "prove_direction_explicit_sparse_crosscheck",
    "prove_direction0_five_variable_newton_crosscheck",
    "replay_and_promote_stage_s_generic_residual_theorem",
    "route_scaleless_class",
    "row_proof_payload",
    "validate_all207_live_proof_capability",
]
