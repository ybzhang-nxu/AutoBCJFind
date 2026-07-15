"""Answer-blind direct scalar maps for all 207 residual directions.

The reduction boundary is deliberately closed in this module.  A fixed
four-dimensional profile and every scalar-polynomial rule are frozen before
the residual directions are opened.  All 207 direct images are then built in
one sparse batch.  Zero-tree descriptors remain a separate, committed
off-shell/LSZ obligation and never enter a scalar map.

The pre-registered 472-exponent dictionary is generated from a small integer
power-counting contract.  It is used only after every map has been built, as a
coverage negative control.  No integration-reduction backend, table, project,
configuration, raw output, or Python module is opened here.
"""

from __future__ import annotations

import ast
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from math import gcd
import multiprocessing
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
from . import stage_s_4d_scalarization_inventory as stage_s


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/stage_s_all207_direct_scalar_map_batch_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/stage-s-all207-direct-scalar-map-batch"
DEFAULT_STAGE_S_ARTIFACT_ROOT = stage_s.DEFAULT_ARTIFACT_ROOT

STAGE_ID = "5pt-stage-s-all207-direct-scalar-map-batch-v1"
STATUS = (
    "S_ALL207_DIRECT_SCALAR_MAP_BATCH_READY_REDUCTION_UNOPENED_"
    "OFFSHELL_LSZ_PENDING"
)

DESCRIPTOR_KERNEL_TYPE = "StageSAll207DescriptorKernelInventory"
DIRECTION_MAP_TYPE = "StageSAll207DirectScalarMap"
BATCH_TYPE = "StageSAll207DirectScalarMapBatch"
CLEAN_REPLAY_TYPE = "StageSAll207DirectScalarMapBatchCleanReplay"
BLOCKER_TYPE = "StageSAll207DirectScalarMapBatchBlocker"

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}
_HASH_CHARS = frozenset("0123456789abcdef")
_ALLOWED_ADJACENT_PAIRS = frozenset(((0, 1), (1, 2), (2, 3), (3, 4), (0, 4)))

Exponent = tuple[int, int, int, int, int]
Polynomial = tuple[tuple[Exponent, int], ...]


class StageSAll207DirectScalarMapBatchError(ValueError):
    """A StageSpec, lineage, sparse-map, or trust-boundary invariant failed."""


class _ScientificBlocker(Exception):
    def __init__(self, reason_code: str, evidence: Mapping[str, Any]):
        super().__init__(reason_code)
        self.reason_code = reason_code
        self.evidence = dict(evidence)

    def __reduce__(self) -> Any:
        return (type(self), (self.reason_code, self.evidence))


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise StageSAll207DirectScalarMapBatchError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSAll207DirectScalarMapBatchError(f"{label} must be an array")
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in _HASH_CHARS for character in value)
    ):
        raise StageSAll207DirectScalarMapBatchError(f"{label} is not a SHA-256")
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise StageSAll207DirectScalarMapBatchError(
            f"cannot read source pin {relative_path}: {exc}"
        ) from exc


def _imported_modules(source: str) -> set[str]:
    tree = ast.parse(source)
    output: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            output.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            output.add(node.module)
    return output


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("execution", None)
    return canonical_json_hash(scientific)


def _expected_claim_boundary() -> dict[str, Any]:
    return {
        "status": STATUS,
        "S_layer_opened": True,
        "S_layer_complete": False,
        "all_207_direct_fixed_profile_scalar_maps_complete": True,
        "all_207_coefficient_independent_conservative_supports_complete": True,
        "pre_registered_472_coverage_compared_after_maps_are_built": True,
        "integration_reduction_backend_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "scaleless_theorem_applied_only_to_conservative_support_classification": True,
        "zero_tree_blocked_support_resolved": False,
        "regulated_offshell_or_LSZ_resolution_complete": False,
        "current_207_dimensional_kernel_eliminated": False,
        "integration_quotiented": False,
        "generic_profile_or_helicity_inventory_complete": False,
        "validation_data_consumed_to_select_profile_or_map": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    if spec.get("schema_version") != 1 or spec.get("stage_id") != STAGE_ID:
        raise StageSAll207DirectScalarMapBatchError("StageSpec identity changed")
    required = {
        "schema_version",
        "stage_id",
        "scope",
        "source_pins",
        "upstream_stage_s_4D",
        "upstream_residual_support",
        "pre_registered_472_structural_inventory",
        "coefficient_independent_conservative_support",
        "direction0_anchor",
        "artifact_plan",
        "execution",
        "claim_boundary",
    }
    if set(spec) != required:
        raise StageSAll207DirectScalarMapBatchError("StageSpec top-level schema changed")

    pins = _mapping(spec["source_pins"], "source_pins")
    for path_key, hash_key in (
        ("module_path", "module_sha256"),
        ("script_path", "script_sha256"),
        ("artifact_dag_path", "artifact_dag_sha256"),
        ("stage_s_module_path", "stage_s_module_sha256"),
        ("residual_support_module_path", "residual_support_module_sha256"),
    ):
        path = pins.get(path_key)
        expected = _require_hash(pins.get(hash_key), hash_key)
        if not isinstance(path, str) or _source_sha256(path) != expected:
            raise StageSAll207DirectScalarMapBatchError(
                f"source pin {path_key}/{hash_key} changed"
            )
    module_source = (ROOT / str(pins["module_path"])).read_text(encoding="utf-8")
    imported = _imported_modules(module_source)
    forbidden = set(_sequence(pins["forbidden_production_imports"], "forbidden imports"))
    if imported & forbidden:
        raise StageSAll207DirectScalarMapBatchError(
            f"forbidden production imports: {sorted(imported & forbidden)}"
        )

    upstream = _mapping(spec["upstream_stage_s_4D"], "upstream_stage_s_4D")
    if (
        upstream.get("stage_spec_sha256")
        != "5d746f899c53523b95ebd681b3659f2eeb215d0caf3a8bdfb22dcdea24ee61dc"
        or upstream.get("certificate_sha256")
        != "83fb160552e259a585cd6c537c0438ef419045fdac02303020f607d72f49fdb6"
        or upstream.get("clean_replay_sha256")
        != "1bf1874bb766c6668ae9590fc8da1e94ed06e5efc6f5ff5c516ad6d9d924fe36"
        or upstream.get("profile_sha256")
        != "354a4a75acc27d7457f75864a31bad8ece60b8a1d4cfcf753e542f0c6bc0f985"
        or upstream.get("descriptor_inventory_sha256")
        != "fe77175945952e162ecfba6c15a11e0e8740e5d4321f07fa67229faf168597a4"
        or upstream.get("scalar_polynomial_cache_sha256")
        != "60b189600f281114e8e00008988652aa35edf3dc6c1b1d501eff37317b795e03"
        or upstream.get("direction0_inventory_sha256")
        != "b148105194be1e156179c526caf928b64339cb0a0318d4fb4336c056c28df488"
        or upstream.get("required_status") != stage_s.STATUS
        or upstream.get("fixed_profile_prime") != 1_000_273
        or upstream.get("complete_descriptor_count") != 1_591_610
        or upstream.get("direct_descriptor_count") != 685_295
        or upstream.get("zero_tree_blocked_descriptor_count") != 906_315
        or upstream.get("direct_combination_count") != 70_085
    ):
        raise StageSAll207DirectScalarMapBatchError("Stage-S upstream contract changed")

    residual = _mapping(spec["upstream_residual_support"], "upstream residual")
    if (
        residual.get("stage_spec_sha256")
        != "33713119e0bbbb720cdd57b2b968317b206eef4201f7fe80bde71630f626e1ec"
        or residual.get("certificate_sha256")
        != "2db8f03778463d471e8d2661ad734c214f2b4d3d48c7a7086802b893215369c5"
        or residual.get("clean_replay_sha256")
        != "62c0df3e21061be88cae90d640bf0d0cf5ed2830c6100fb4045d5cce1394c43c"
        or residual.get("descriptor_dictionary_sha256")
        != "d1bec8584a866250309ce031cdaa7cc6363ea12ad026dc95f346df0d8e6c1c8e"
        or residual.get("descriptor_ordered_chunk_count") != 389
        or residual.get("direction_count") != 207
        or residual.get("direction_support_ordered_chunk_count") != 12_008
        or residual.get("category_expanded_support_record_total") != 48_717_945
        or residual.get("required_status") != "S_BLIND_REDUCTION_PENDING"
    ):
        raise StageSAll207DirectScalarMapBatchError("residual-support contract changed")

    inventory = _mapping(
        spec["pre_registered_472_structural_inventory"], "472 inventory"
    )
    if (
        inventory.get("component_minimum") != -4
        or inventory.get("component_maximum") != 1
        or inventory.get("positive_entry_value") != 1
        or inventory.get("ordered_exponent_count") != 472
        or inventory.get("ordered_exponents_sha256")
        != "dcb8c1107b66b06cf4c22d822d4c86fa231d3cbce9ee62366696f3975cbf7111"
        or inventory.get("route_scaleless_exponent_count") != 296
        or inventory.get("route_scaleless_exponents_sha256")
        != "53e7edb2ca5adda2aff43bb4ac7a77dc30fdafbd7854fdff26af32c23adb9ef3"
        or inventory.get(
            "conservative_or_actual_maps_may_not_be_selected_filtered_or_modified_by_this_inventory"
        )
        is not True
        or inventory.get("no_reduction_table_artifact_or_backend_path_is_opened")
        is not True
    ):
        raise StageSAll207DirectScalarMapBatchError("472 inventory contract changed")

    conservative = _mapping(
        spec["coefficient_independent_conservative_support"],
        "conservative support",
    )
    if (
        conservative.get("maximum_affine_factor_count") != 4
        or conservative.get("maximum_overapprox_record_count_per_class") != 126
        or conservative.get("descriptor_coefficients_and_fixed_profile_polynomial_coefficients_ignored")
        is not True
        or conservative.get("descriptor_to_descriptor_cancellation_ignored")
        is not True
        or conservative.get("nonadjacent_two_denominator_bubble_is_negative_control")
        is not True
    ):
        raise StageSAll207DirectScalarMapBatchError(
            "coefficient-independent conservative contract changed"
        )

    anchor = _mapping(spec["direction0_anchor"], "direction0 anchor")
    if (
        anchor.get("upstream_direction_sha256")
        != "33f48882a781cb41e85cb25969d06bed59e6238d4b152be70cac0594e57d3309"
        or anchor.get("direct_support_record_count") != 7_660
        or anchor.get("zero_tree_blocked_support_record_count") != 8_960
        or canonical_json_hash(anchor.get("direct_scalar_exponent_records"))
        != anchor.get("direct_scalar_exponent_records_sha256")
        or anchor.get("direct_scalar_exponent_records_sha256")
        != "f17d1eece8dc009fec787857440301474cf4a00cfa6529d62b93c2efec9ce1d2"
        or anchor.get("blocked_support_records_sha256")
        != "0732965a2518f9e3485282cfc90aec7c75d5e62c50e48b2e08ee88bf2997a4d8"
    ):
        raise StageSAll207DirectScalarMapBatchError("direction-zero anchor changed")

    artifacts = _mapping(spec["artifact_plan"], "artifact plan")
    if (
        artifacts.get("descriptor_kernel_inventory_type") != DESCRIPTOR_KERNEL_TYPE
        or artifacts.get("direction_scalar_map_type") != DIRECTION_MAP_TYPE
        or artifacts.get("batch_type") != BATCH_TYPE
        or artifacts.get("clean_replay_type") != CLEAN_REPLAY_TYPE
        or artifacts.get("blocker_type") != BLOCKER_TYPE
        or artifacts.get("direction_artifact_count") != 207
        or artifacts.get("content_addressed_create_once") is not True
        or artifacts.get(
            "strict_clean_replay_rescans_all_389_descriptor_chunks_and_all_12008_support_chunks"
        )
        is not True
        or artifacts.get("blocked_support_is_committed_but_never_emitted_as_scalar_integrals")
        is not True
    ):
        raise StageSAll207DirectScalarMapBatchError("artifact plan changed")

    execution = _mapping(spec["execution"], "execution")
    if (
        execution.get("process_start_method") != "fork"
        or not 1 <= execution.get("direction_worker_count", 0) <= 64
        or execution.get("child_thread_count") != 1
        or execution.get("deterministic_ordered_results") is not True
        or execution.get("execution_tuning_excluded_from_scientific_hash") is not True
    ):
        raise StageSAll207DirectScalarMapBatchError("execution contract changed")
    if dict(spec["claim_boundary"]) != _expected_claim_boundary():
        raise StageSAll207DirectScalarMapBatchError("claim boundary changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    source = Path(path)
    try:
        parsed = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAll207DirectScalarMapBatchError(
            f"cannot read StageSpec {source}: {exc}"
        ) from exc
    if not isinstance(parsed, dict):
        raise StageSAll207DirectScalarMapBatchError("StageSpec must be an object")
    validate_stage_spec(parsed)
    return parsed


def _read_typed(
    root: Path,
    artifact_type: str,
    content_hash: str,
    expected_spec_hash: str,
) -> dict[str, Any]:
    artifact = read_artifact(
        root / artifact_type / f"{_require_hash(content_hash, artifact_type)}.json",
        expected_content_hash=content_hash,
    )
    if (
        set(artifact) != STRICT_ENVELOPE_KEYS
        or artifact["artifact_type"] != artifact_type
        or artifact["spec_hash"] != expected_spec_hash
    ):
        raise StageSAll207DirectScalarMapBatchError(
            f"foreign or malformed {artifact_type} artifact"
        )
    return artifact


def _freeze(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, _freeze(item)) for key, item in value.items()))
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _compositions_at_most(total: int, width: int = 5) -> tuple[Exponent, ...]:
    output: list[Exponent] = []

    def visit(prefix: tuple[int, ...], remaining_width: int, remaining: int) -> None:
        if remaining_width == 1:
            for value in range(remaining + 1):
                output.append((*prefix, value))  # type: ignore[arg-type]
            return
        for value in range(remaining + 1):
            visit((*prefix, value), remaining_width - 1, remaining - value)

    visit((), width, total)
    return tuple(sorted(set(output)))


def conservative_exponent_support(
    denominator_powers: Sequence[int], affine_factor_count: int
) -> tuple[Exponent, ...]:
    if (
        len(denominator_powers) != 5
        or any(type(value) is not int for value in denominator_powers)
        or type(affine_factor_count) is not int
        or not 0 <= affine_factor_count <= 4
    ):
        raise StageSAll207DirectScalarMapBatchError(
            "invalid conservative exponent class"
        )
    powers = tuple(denominator_powers)
    return tuple(
        sorted(
            {
                tuple(power - degree for power, degree in zip(powers, exponent))
                for exponent in _compositions_at_most(affine_factor_count)
            }
        )
    )  # type: ignore[return-value]


def route_scaleless_class(exponent: Sequence[int]) -> str | None:
    if len(exponent) != 5 or any(type(value) is not int for value in exponent):
        raise StageSAll207DirectScalarMapBatchError("invalid scalar exponent")
    positive = tuple(index for index, value in enumerate(exponent) if value > 0)
    if not positive:
        return "POLYNOMIAL_NO_LOOP_DENOMINATOR_SCALELESS"
    if len(positive) == 1:
        return "MASSLESS_TADPOLE_AFTER_LOOP_SHIFT_SCALELESS"
    if len(positive) == 2 and tuple(sorted(positive)) in _ALLOWED_ADJACENT_PAIRS:
        return "ADJACENT_MASSLESS_EXTERNAL_BUBBLE_AFTER_LOOP_SHIFT_SCALELESS"
    return None


def generate_pre_registered_472_inventory(
    contract: Mapping[str, Any],
) -> tuple[Exponent, ...]:
    minimum = contract["component_minimum"]
    maximum = contract["component_maximum"]
    bounds = _mapping(
        contract["negative_power_sum_bounds_by_positive_denominator_count"],
        "472 bounds",
    )
    allowed_pairs = {
        tuple(sorted(pair))
        for pair in contract["adjacent_positive_denominator_pairs_zero_based"]
    }
    records: list[Exponent] = []
    for exponent in product(range(minimum, maximum + 1), repeat=5):
        if any(value > 0 and value != contract["positive_entry_value"] for value in exponent):
            continue
        positive = tuple(index for index, value in enumerate(exponent) if value > 0)
        negative_sum = sum(-value for value in exponent if value < 0)
        positive_count = len(positive)
        if positive_count == 2:
            label = "2_adjacent" if tuple(sorted(positive)) in allowed_pairs else "2_nonadjacent"
        else:
            label = str(positive_count)
        bound = bounds.get(label)
        if bound is None and label.isdigit():
            bound = bounds.get(int(label))
        if type(bound) is not int:
            raise StageSAll207DirectScalarMapBatchError(
                f"missing integer 472 bound for {label}"
            )
        if negative_sum <= bound:
            records.append(exponent)  # type: ignore[arg-type]
    output = tuple(sorted(records))
    payload = [list(record) for record in output]
    scaleless = [
        list(record) for record in output if route_scaleless_class(record) is not None
    ]
    if (
        len(output) != contract["ordered_exponent_count"]
        or canonical_json_hash(payload) != contract["ordered_exponents_sha256"]
        or len(scaleless) != contract["route_scaleless_exponent_count"]
        or canonical_json_hash(scaleless)
        != contract["route_scaleless_exponents_sha256"]
    ):
        raise StageSAll207DirectScalarMapBatchError(
            "pre-registered 472 structural inventory changed"
        )
    return output


class _CanonicalListHasher:
    """Incrementally reproduce canonical_json_hash(list(records))."""

    def __init__(self) -> None:
        self._digest = sha256()
        self._digest.update(b"[")
        self._count = 0
        self._finished = False

    def add(self, record: Any) -> None:
        if self._finished:
            raise StageSAll207DirectScalarMapBatchError("hash stream already closed")
        if self._count:
            self._digest.update(b",")
        self._digest.update(canonical_json_bytes(record))
        self._count += 1

    def finish(self) -> str:
        if not self._finished:
            self._digest.update(b"]")
            self._finished = True
        return self._digest.hexdigest()

    @property
    def count(self) -> int:
        return self._count


@dataclass(slots=True)
class _DescriptorBuild:
    descriptor_lookup: dict[str, tuple[Any, ...]]
    kernel_keys: tuple[tuple[Exponent, str], ...]
    conservative_classes: tuple[tuple[Exponent, int], ...]
    combination_polynomials: dict[str, Polynomial]
    descriptor_chunk_hashes: tuple[str, ...]
    derived_chunk_commitments: tuple[dict[str, Any], ...]
    complete_conservative_union: tuple[Exponent, ...]
    direct_count: int
    blocked_count: int
    external_prefactor_class_count: int


@dataclass(frozen=True, slots=True)
class _FrozenRoots:
    stage_spec: Mapping[str, Any]
    stage_hash: str
    profile: Any
    frozen_stage_inputs: Any
    descriptor_inventory: Mapping[str, Any]
    polynomial_cache: Mapping[str, Any]
    residual_certificate: Mapping[str, Any]
    direction_hashes: tuple[str, ...]


def _load_frozen_roots(
    spec: Mapping[str, Any], stage_s_artifact_root: Path
) -> _FrozenRoots:
    upstream = spec["upstream_stage_s_4D"]
    residual = spec["upstream_residual_support"]
    stage_spec_path = (ROOT / upstream["stage_spec_path"]).resolve(strict=True)
    if sha256(stage_spec_path.read_bytes()).hexdigest() != upstream["stage_spec_raw_sha256"]:
        raise StageSAll207DirectScalarMapBatchError("Stage-S raw StageSpec changed")
    stage_spec = stage_s.load_stage_spec(stage_spec_path)
    stage_hash = stage_s.stage_spec_hash(stage_spec)
    if stage_hash != upstream["stage_spec_sha256"]:
        raise StageSAll207DirectScalarMapBatchError("Stage-S scientific hash changed")

    profile = stage_s._build_profile(stage_spec, stage_hash)
    if profile.artifact["content_hash"] != upstream["profile_sha256"]:
        raise StageSAll207DirectScalarMapBatchError("fixed profile live rebuild changed")
    frozen = stage_s._load_frozen_inputs(stage_spec)

    certificate = _read_typed(
        stage_s_artifact_root,
        upstream["certificate_type"],
        upstream["certificate_sha256"],
        stage_hash,
    )
    clean = _read_typed(
        stage_s_artifact_root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        stage_hash,
    )
    stored_profile = _read_typed(
        stage_s_artifact_root,
        upstream["profile_type"],
        upstream["profile_sha256"],
        stage_hash,
    )
    descriptor_inventory = _read_typed(
        stage_s_artifact_root,
        upstream["descriptor_inventory_type"],
        upstream["descriptor_inventory_sha256"],
        stage_hash,
    )
    polynomial_cache = _read_typed(
        stage_s_artifact_root,
        upstream["scalar_polynomial_cache_type"],
        upstream["scalar_polynomial_cache_sha256"],
        stage_hash,
    )
    direction0_inventory = _read_typed(
        stage_s_artifact_root,
        upstream["direction0_inventory_type"],
        upstream["direction0_inventory_sha256"],
        stage_hash,
    )
    if canonical_json_bytes(stored_profile) != canonical_json_bytes(profile.artifact):
        raise StageSAll207DirectScalarMapBatchError("stored profile differs from live rebuild")
    certificate_payload = _mapping(certificate["payload"], "Stage-S certificate")
    clean_payload = _mapping(clean["payload"], "Stage-S clean replay")
    if (
        certificate_payload.get("status") != upstream["required_status"]
        or certificate_payload.get("all_plus_profile_sha256") != upstream["profile_sha256"]
        or certificate_payload.get("descriptor_scalarization_inventory_sha256")
        != upstream["descriptor_inventory_sha256"]
        or certificate_payload.get("scalar_polynomial_cache_sha256")
        != upstream["scalar_polynomial_cache_sha256"]
        or certificate_payload.get("direction0_scalarization_inventory_sha256")
        != upstream["direction0_inventory_sha256"]
        or clean_payload.get("certificate_sha256") != upstream["certificate_sha256"]
        or clean_payload.get("stored_certificate_exactly_equal_to_live_scientific_rebuild")
        is not True
        or clean["upstream_hashes"].count(upstream["certificate_sha256"]) != 1
        or direction0_inventory["payload"].get("IBP_scaleless_LSZ_or_integration_rule_consumed")
        is not False
    ):
        raise StageSAll207DirectScalarMapBatchError("Stage-S root lineage changed")

    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    residual_certificate = _read_typed(
        residual_root,
        residual["certificate_type"],
        residual["certificate_sha256"],
        residual["stage_spec_sha256"],
    )
    residual_clean = _read_typed(
        residual_root,
        residual["clean_replay_type"],
        residual["clean_replay_sha256"],
        residual["stage_spec_sha256"],
    )
    payload = _mapping(residual_certificate["payload"], "residual certificate")
    direction_hashes = tuple(payload.get("direction_artifact_sha256s", ()))
    if (
        payload.get("status") != residual["required_status"]
        or len(direction_hashes) != residual["direction_count"]
        or canonical_json_hash(list(direction_hashes))
        != residual["direction_artifact_sha256s_sha256"]
        or payload.get("direction_support_ordered_chunk_count")
        != residual["direction_support_ordered_chunk_count"]
        or payload.get("direction_support_chunk_sha256s_sha256")
        != residual["direction_support_chunk_sha256s_sha256"]
        or payload.get("category_expanded_support_record_total")
        != residual["category_expanded_support_record_total"]
        or payload.get("physical_descriptor_dictionary_sha256")
        != residual["descriptor_dictionary_sha256"]
        or payload.get("canonical_support_image_rank_over_Q") != 207
        or payload.get("canonical_support_image_kernel_dimension_over_Q") != 0
        or residual_clean["payload"].get("certificate_sha256")
        != residual["certificate_sha256"]
        or residual_clean["payload"].get(
            "all_descriptor_and_direction_support_chunks_rebuilt_byte_identical"
        )
        is not True
    ):
        raise StageSAll207DirectScalarMapBatchError("residual root lineage changed")
    return _FrozenRoots(
        stage_spec=stage_spec,
        stage_hash=stage_hash,
        profile=profile,
        frozen_stage_inputs=frozen,
        descriptor_inventory=descriptor_inventory,
        polynomial_cache=polynomial_cache,
        residual_certificate=residual_certificate,
        direction_hashes=direction_hashes,
    )


def _scan_descriptor_dictionary_once(
    spec: Mapping[str, Any], roots: _FrozenRoots
) -> _DescriptorBuild:
    """Build the descriptor LUT once, before any of the 207 roots are opened."""

    stage_spec = roots.stage_spec
    residual = stage_spec["upstream_residual_support"]
    regular = stage_spec["upstream_regular_map"]
    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    dictionary_payload = _mapping(
        roots.frozen_stage_inputs.descriptor_dictionary["payload"],
        "descriptor dictionary",
    )
    commitments = list(
        _sequence(
            dictionary_payload.get("ordered_chunk_commitments"),
            "descriptor chunk commitments",
        )
    )
    if (
        len(commitments) != residual["descriptor_ordered_chunk_count"]
        or canonical_json_hash(commitments)
        != residual["descriptor_ordered_chunk_commitments_sha256"]
    ):
        raise StageSAll207DirectScalarMapBatchError(
            "descriptor dictionary commitment changed"
        )

    descriptor_lookup: dict[str, tuple[Any, ...]] = {}
    kernel_key_to_id: dict[tuple[Exponent, str], int] = {}
    kernel_keys: list[tuple[Exponent, str]] = []
    conservative_key_to_id: dict[tuple[Exponent, int], int] = {}
    conservative_classes: list[tuple[Exponent, int]] = []
    tensor_signatures: dict[str, Any] = {}
    route_signatures: dict[str, Any] = {}
    combinations: dict[str, tuple[str, str]] = {}
    direct_tensor_hashes: set[str] = set()
    direct_route_hashes: set[str] = set()
    direct_combo_hashes: set[str] = set()
    external_prefactor_cache: dict[tuple[Any, Any], int] = {}
    descriptor_chunk_hashes: list[str] = []
    derived_commitments: list[dict[str, Any]] = []
    direct_count = 0
    blocked_count = 0
    record_offset = 0
    previous_hash: str | None = None

    for chunk_index, raw_commitment in enumerate(commitments):
        commitment = _mapping(raw_commitment, "descriptor chunk commitment")
        chunk_hash = _require_hash(commitment.get("chunk_sha256"), "descriptor chunk")
        chunk = _read_typed(
            residual_root,
            stage_s.DESCRIPTOR_CHUNK_TYPE,
            chunk_hash,
            residual["stage_spec_sha256"],
        )
        payload = _mapping(chunk["payload"], "descriptor chunk payload")
        records = list(_sequence(payload.get("records"), "descriptor records"))
        if (
            chunk["upstream_hashes"] != [regular["certificate_sha256"]]
            or commitment.get("chunk_index") != chunk_index
            or commitment.get("record_offset") != record_offset
            or commitment.get("record_count") != len(records)
            or commitment.get("records_sha256") != canonical_json_hash(records)
            or payload.get("descriptor_schema_id") != stage_s.DESCRIPTOR_SCHEMA_ID
            or payload.get("chunk_index") != chunk_index
            or payload.get("record_offset") != record_offset
            or payload.get("record_count") != len(records)
            or payload.get("records_sha256") != canonical_json_hash(records)
            or not records
            or records[0][0] != commitment.get("first_physical_source_descriptor_sha256")
            or records[-1][0] != commitment.get("last_physical_source_descriptor_sha256")
            or payload.get("first_physical_source_descriptor_sha256") != records[0][0]
            or payload.get("last_physical_source_descriptor_sha256") != records[-1][0]
        ):
            raise StageSAll207DirectScalarMapBatchError(
                "descriptor chunk partition or lineage changed"
            )

        chunk_direct = 0
        chunk_blocked = 0
        derived_records: list[list[Any]] = []
        for raw_record in records:
            record = list(_sequence(raw_record, "descriptor record"))
            if len(record) != 2:
                raise StageSAll207DirectScalarMapBatchError(
                    "descriptor record width changed"
                )
            descriptor_hash = _require_hash(record[0], "physical descriptor")
            components = stage_s._validate_descriptor_components(record[1])
            if (
                (previous_hash is not None and descriptor_hash <= previous_hash)
                or descriptor_hash
                != sha256(
                    canonical_json_bytes([stage_s.DESCRIPTOR_SCHEMA_ID, components])
                ).hexdigest()
                or descriptor_hash in descriptor_lookup
            ):
                raise StageSAll207DirectScalarMapBatchError(
                    "descriptor order/hash preimage changed"
                )
            tensor_hash = stage_s._signature_hash(
                stage_s.TENSOR_SIGNATURE_SCHEMA, components[4]
            )
            route_hash = stage_s._signature_hash(
                stage_s.ROUTE_SIGNATURE_SCHEMA, components[3]
            )
            combo_hash = stage_s._combination_hash(tensor_hash, route_hash)
            frozen_tensor = _freeze(components[4])
            frozen_route = _freeze(components[3])
            if tensor_hash in tensor_signatures and tensor_signatures[tensor_hash] != frozen_tensor:
                raise StageSAll207DirectScalarMapBatchError("tensor hash collision")
            if route_hash in route_signatures and route_signatures[route_hash] != frozen_route:
                raise StageSAll207DirectScalarMapBatchError("route hash collision")
            tensor_signatures.setdefault(tensor_hash, frozen_tensor)
            route_signatures.setdefault(route_hash, frozen_route)
            pair = (tensor_hash, route_hash)
            if combo_hash in combinations and combinations[combo_hash] != pair:
                raise StageSAll207DirectScalarMapBatchError("combination hash collision")
            combinations.setdefault(combo_hash, pair)

            zero_trees = components[2]
            if zero_trees:
                descriptor_lookup[descriptor_hash] = (0, _freeze(zero_trees))
                status = stage_s.ZERO_TREE_BLOCKED_STATUS
                blocked_count += 1
                chunk_blocked += 1
            else:
                powers: Exponent = tuple(components[0])  # type: ignore[assignment]
                kernel_key = (powers, combo_hash)
                kernel_id = kernel_key_to_id.get(kernel_key)
                if kernel_id is None:
                    kernel_id = len(kernel_keys)
                    kernel_key_to_id[kernel_key] = kernel_id
                    kernel_keys.append(kernel_key)
                affine_count = len(components[3]) + sum(
                    factor[0] == "L" for factor in components[4]
                )
                if not 0 <= affine_count <= spec[
                    "coefficient_independent_conservative_support"
                ]["maximum_affine_factor_count"]:
                    raise StageSAll207DirectScalarMapBatchError(
                        "descriptor affine-factor bound changed"
                    )
                conservative_key = (powers, affine_count)
                class_id = conservative_key_to_id.get(conservative_key)
                if class_id is None:
                    class_id = len(conservative_classes)
                    conservative_key_to_id[conservative_key] = class_id
                    conservative_classes.append(conservative_key)
                prefactor_key = (_freeze(components[1]), _freeze(components[5]))
                prefactor = external_prefactor_cache.get(prefactor_key)
                if prefactor is None:
                    prefactor = stage_s._external_scalar_prefactor(
                        roots.profile, components, descriptor_hash
                    )
                    if prefactor == 0:
                        raise _ScientificBlocker(
                            "DIRECT_EXTERNAL_PREFACTOR_VANISHED_AT_FIXED_PROFILE",
                            {"physical_source_descriptor_sha256": descriptor_hash},
                        )
                    external_prefactor_cache[prefactor_key] = prefactor
                descriptor_lookup[descriptor_hash] = (
                    1,
                    kernel_id,
                    prefactor,
                    class_id,
                )
                status = stage_s.DIRECT_STATUS
                direct_count += 1
                chunk_direct += 1
                direct_tensor_hashes.add(tensor_hash)
                direct_route_hashes.add(route_hash)
                direct_combo_hashes.add(combo_hash)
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

    expected = spec["upstream_stage_s_4D"]
    descriptor_payload = _mapping(
        roots.descriptor_inventory["payload"], "stored descriptor inventory"
    )
    if (
        record_offset != expected["complete_descriptor_count"]
        or len(descriptor_lookup) != record_offset
        or direct_count != expected["direct_descriptor_count"]
        or blocked_count != expected["zero_tree_blocked_descriptor_count"]
        or len(tensor_signatures) != expected["complete_tensor_signature_count"]
        or len(route_signatures) != expected["complete_route_signature_count"]
        or len(combinations) != expected["complete_combination_count"]
        or len(direct_tensor_hashes) != expected["direct_tensor_signature_count"]
        or len(direct_route_hashes) != expected["direct_route_signature_count"]
        or len(direct_combo_hashes) != expected["direct_combination_count"]
        or derived_commitments
        != descriptor_payload.get("ordered_derived_chunk_commitments")
        or canonical_json_hash(derived_commitments)
        != descriptor_payload.get("ordered_derived_chunk_commitments_sha256")
    ):
        raise StageSAll207DirectScalarMapBatchError(
            "complete descriptor scan differs from Stage-S inventory"
        )

    tensor_polynomials: dict[str, Polynomial] = {}
    for tensor_hash in sorted(direct_tensor_hashes):
        polynomial = stage_s._tensor_polynomial(
            roots.profile, tensor_signatures[tensor_hash]
        )
        if not polynomial:
            raise _ScientificBlocker(
                "DIRECT_TENSOR_POLYNOMIAL_VANISHED_AT_FIXED_PROFILE",
                {"tensor_signature_sha256": tensor_hash},
            )
        tensor_polynomials[tensor_hash] = polynomial
    route_polynomials: dict[str, Polynomial] = {}
    for route_hash in sorted(direct_route_hashes):
        polynomial = stage_s._route_polynomial(
            roots.profile, route_signatures[route_hash]
        )
        if not polynomial:
            raise _ScientificBlocker(
                "DIRECT_ROUTE_POLYNOMIAL_VANISHED_AT_FIXED_PROFILE",
                {"route_signature_sha256": route_hash},
            )
        route_polynomials[route_hash] = polynomial
    combination_polynomials: dict[str, Polynomial] = {}
    for combo_hash in sorted(direct_combo_hashes):
        tensor_hash, route_hash = combinations[combo_hash]
        polynomial = stage_s._poly_multiply(
            roots.profile.ops.prime,
            tensor_polynomials[tensor_hash],
            route_polynomials[route_hash],
        )
        if not polynomial:
            raise _ScientificBlocker(
                "DIRECT_COMBINATION_POLYNOMIAL_VANISHED_AT_FIXED_PROFILE",
                {"combination_sha256": combo_hash},
            )
        combination_polynomials[combo_hash] = polynomial
    if len(combination_polynomials) != expected["direct_combination_count"]:
        raise StageSAll207DirectScalarMapBatchError(
            "direct combination polynomial cache changed"
        )

    complete_union: set[Exponent] = set()
    for powers, affine_count in conservative_classes:
        complete_union.update(conservative_exponent_support(powers, affine_count))
    return _DescriptorBuild(
        descriptor_lookup=descriptor_lookup,
        kernel_keys=tuple(kernel_keys),
        conservative_classes=tuple(conservative_classes),
        combination_polynomials=combination_polynomials,
        descriptor_chunk_hashes=tuple(descriptor_chunk_hashes),
        derived_chunk_commitments=tuple(derived_commitments),
        complete_conservative_union=tuple(sorted(complete_union)),
        direct_count=direct_count,
        blocked_count=blocked_count,
        external_prefactor_class_count=len(external_prefactor_cache),
    )


_WORKER_DESCRIPTOR_LOOKUP: dict[str, tuple[Any, ...]] | None = None
_WORKER_KERNEL_KEYS: tuple[tuple[Exponent, str], ...] | None = None
_WORKER_CONSERVATIVE_CLASSES: tuple[tuple[Exponent, int], ...] | None = None
_WORKER_COMBINATION_POLYNOMIALS: dict[str, Polynomial] | None = None
_WORKER_RESIDUAL_ROOT: Path | None = None
_WORKER_RESIDUAL_SPEC_HASH: str | None = None
_WORKER_DIRECTION_TYPE: str | None = None
_WORKER_SUPPORT_CHUNK_TYPE: str | None = None
_WORKER_PRIME: int | None = None
_WORKER_SPEC_HASH: str | None = None
_WORKER_BASE_UPSTREAMS: tuple[str, ...] | None = None
_WORKER_PRE_REGISTERED: frozenset[Exponent] | None = None
_WORKER_DIRECTION0_ANCHOR: Mapping[str, Any] | None = None


def _set_worker_state(
    *,
    descriptor: _DescriptorBuild,
    residual_root: Path,
    residual_spec_hash: str,
    direction_type: str,
    support_chunk_type: str,
    prime: int,
    spec_hash: str,
    base_upstreams: Sequence[str],
    pre_registered: Sequence[Exponent],
    direction0_anchor: Mapping[str, Any],
) -> None:
    global _WORKER_DESCRIPTOR_LOOKUP
    global _WORKER_KERNEL_KEYS
    global _WORKER_CONSERVATIVE_CLASSES
    global _WORKER_COMBINATION_POLYNOMIALS
    global _WORKER_RESIDUAL_ROOT
    global _WORKER_RESIDUAL_SPEC_HASH
    global _WORKER_DIRECTION_TYPE
    global _WORKER_SUPPORT_CHUNK_TYPE
    global _WORKER_PRIME
    global _WORKER_SPEC_HASH
    global _WORKER_BASE_UPSTREAMS
    global _WORKER_PRE_REGISTERED
    global _WORKER_DIRECTION0_ANCHOR
    _WORKER_DESCRIPTOR_LOOKUP = descriptor.descriptor_lookup
    _WORKER_KERNEL_KEYS = descriptor.kernel_keys
    _WORKER_CONSERVATIVE_CLASSES = descriptor.conservative_classes
    _WORKER_COMBINATION_POLYNOMIALS = descriptor.combination_polynomials
    _WORKER_RESIDUAL_ROOT = residual_root
    _WORKER_RESIDUAL_SPEC_HASH = residual_spec_hash
    _WORKER_DIRECTION_TYPE = direction_type
    _WORKER_SUPPORT_CHUNK_TYPE = support_chunk_type
    _WORKER_PRIME = prime
    _WORKER_SPEC_HASH = spec_hash
    _WORKER_BASE_UPSTREAMS = tuple(base_upstreams)
    _WORKER_PRE_REGISTERED = frozenset(pre_registered)
    _WORKER_DIRECTION0_ANCHOR = dict(direction0_anchor)


def _worker_state() -> tuple[Any, ...]:
    values = (
        _WORKER_DESCRIPTOR_LOOKUP,
        _WORKER_KERNEL_KEYS,
        _WORKER_CONSERVATIVE_CLASSES,
        _WORKER_COMBINATION_POLYNOMIALS,
        _WORKER_RESIDUAL_ROOT,
        _WORKER_RESIDUAL_SPEC_HASH,
        _WORKER_DIRECTION_TYPE,
        _WORKER_SUPPORT_CHUNK_TYPE,
        _WORKER_PRIME,
        _WORKER_SPEC_HASH,
        _WORKER_BASE_UPSTREAMS,
        _WORKER_PRE_REGISTERED,
        _WORKER_DIRECTION0_ANCHOR,
    )
    if any(value is None for value in values):
        raise StageSAll207DirectScalarMapBatchError(
            "direction worker was not initialized before fork"
        )
    return values


def _route_partition(exponents: Iterable[Exponent]) -> dict[str, Any]:
    records = sorted(set(exponents))
    scaleless: list[Exponent] = []
    non_scaleless: list[Exponent] = []
    classes: Counter[str] = Counter()
    for exponent in records:
        label = route_scaleless_class(exponent)
        if label is None:
            non_scaleless.append(exponent)
        else:
            scaleless.append(exponent)
            classes[label] += 1
    return {
        "record_count": len(records),
        "records_sha256": canonical_json_hash([list(value) for value in records]),
        "route_scaleless_record_count": len(scaleless),
        "route_scaleless_records_sha256": canonical_json_hash(
            [list(value) for value in scaleless]
        ),
        "conservative_non_scaleless_possible_record_count": len(non_scaleless),
        "conservative_non_scaleless_possible_records_sha256": canonical_json_hash(
            [list(value) for value in non_scaleless]
        ),
        "route_scaleless_class_counts": dict(sorted(classes.items())),
        "records": [list(value) for value in records],
        "first_conservative_non_scaleless_possible_exponent": (
            list(non_scaleless[0]) if non_scaleless else None
        ),
    }


def _expand_grouped_kernel_weights(
    grouped: Mapping[int, int],
    kernel_keys: Sequence[tuple[Exponent, str]],
    combination_polynomials: Mapping[str, Polynomial],
    prime: int,
) -> tuple[list[list[Any]], int]:
    scalar_map: dict[Exponent, int] = {}
    update_count = 0
    for kernel_id, scalar in sorted(grouped.items()):
        if type(kernel_id) is not int or not 0 <= kernel_id < len(kernel_keys):
            raise StageSAll207DirectScalarMapBatchError("invalid grouped kernel id")
        if type(scalar) is not int or not 0 < scalar < prime:
            raise StageSAll207DirectScalarMapBatchError(
                "invalid grouped kernel coefficient"
            )
        powers, combo_hash = kernel_keys[kernel_id]
        polynomial = combination_polynomials.get(combo_hash)
        if polynomial is None:
            raise StageSAll207DirectScalarMapBatchError(
                "grouped kernel lacks a polynomial"
            )
        for polynomial_exponent, coefficient in polynomial:
            exponent: Exponent = tuple(
                power - numerator_power
                for power, numerator_power in zip(powers, polynomial_exponent)
            )  # type: ignore[assignment]
            updated = (scalar_map.get(exponent, 0) + scalar * coefficient) % prime
            if updated:
                scalar_map[exponent] = updated
            else:
                scalar_map.pop(exponent, None)
            update_count += 1
    return (
        [
            [list(exponent), coefficient]
            for exponent, coefficient in sorted(scalar_map.items())
        ],
        update_count,
    )


def _build_direction_map_task(task: tuple[int, str]) -> dict[str, Any]:
    (
        descriptor_lookup,
        kernel_keys,
        conservative_classes,
        combination_polynomials,
        residual_root,
        residual_spec_hash,
        direction_type,
        support_chunk_type,
        prime,
        spec_hash,
        base_upstreams,
        pre_registered,
        direction0_anchor,
    ) = _worker_state()
    direction_index, direction_hash = task
    direction = _read_typed(
        residual_root,
        direction_type,
        direction_hash,
        residual_spec_hash,
    )
    payload = _mapping(direction["payload"], "direction payload")
    chunk_root = _mapping(
        payload.get("category_expanded_support_ordered_chunks"),
        "direction support chunk root",
    )
    commitments = list(
        _sequence(chunk_root.get("ordered_chunk_commitments"), "support commitments")
    )
    summaries = list(_sequence(payload.get("category_support"), "category summaries"))
    if (
        payload.get("direction_index") != direction_index
        or payload.get("status") != "S_BLIND_REDUCTION_PENDING"
        or payload.get("direction_classification") != "MIXED"
        or payload.get("particular_vector_consumed") is not False
        or payload.get("IBP_scaleless_or_integration_rule_consumed") is not False
        or payload.get("direction_integrates_to_zero_claim") is not False
        or payload.get("current_207_dimensional_kernel_eliminated") is not False
        or chunk_root.get("ordered_chunk_count") != len(commitments)
        or chunk_root.get("ordered_chunk_record_limit") != 4096
        or canonical_json_hash(commitments)
        != chunk_root.get("ordered_chunk_commitments_sha256")
        or payload.get("category_expanded_support_record_count")
        != payload.get("nonzero_aggregate_physical_support_count")
        or len(summaries) != len(stage_s.CATEGORIES)
    ):
        raise StageSAll207DirectScalarMapBatchError(
            f"direction {direction_index} root changed"
        )

    full_support_hasher = _CanonicalListHasher()
    category_hashers = [_CanonicalListHasher() for _ in stage_s.CATEGORIES]
    direct_input_hasher = _CanonicalListHasher()
    blocked_hasher = _CanonicalListHasher()
    category_counts = {
        category: {"total": 0, "direct": 0, "zero_tree_blocked": 0}
        for category in stage_s.CATEGORIES
    }
    aggregate_records: list[list[Any]] = []
    grouped: dict[int, int] = {}
    conservative_class_ids: set[int] = set()
    inverse_cache: dict[int, int] = {}
    support_chunk_hashes: list[str] = []
    previous: tuple[int, str] | None = None
    offset = 0
    direct_count = 0
    blocked_count = 0

    for chunk_index, raw_commitment in enumerate(commitments):
        commitment = _mapping(raw_commitment, "support chunk commitment")
        chunk_hash = _require_hash(commitment.get("chunk_sha256"), "support chunk")
        chunk = _read_typed(
            residual_root,
            support_chunk_type,
            chunk_hash,
            residual_spec_hash,
        )
        chunk_payload = _mapping(chunk["payload"], "support chunk payload")
        records = list(_sequence(chunk_payload.get("records"), "support records"))
        if (
            commitment.get("chunk_index") != chunk_index
            or commitment.get("record_offset") != offset
            or commitment.get("record_count") != len(records)
            or commitment.get("records_sha256") != canonical_json_hash(records)
            or chunk_payload.get("direction_index") != direction_index
            or chunk_payload.get("support_kind")
            != "CATEGORY_EXPANDED_PHYSICAL_SUPPORT"
            or chunk_payload.get("chunk_index") != chunk_index
            or chunk_payload.get("record_offset") != offset
            or chunk_payload.get("record_count") != len(records)
            or chunk_payload.get("records_sha256") != canonical_json_hash(records)
        ):
            raise StageSAll207DirectScalarMapBatchError(
                f"direction {direction_index} support chunk changed"
            )
        for raw_record in records:
            record = list(_sequence(raw_record, "support record"))
            if len(record) != 4:
                raise StageSAll207DirectScalarMapBatchError(
                    "support record width changed"
                )
            category, descriptor_hash, numerator, denominator = record
            descriptor_hash = _require_hash(descriptor_hash, "support descriptor")
            key = (category, descriptor_hash)
            if (
                type(category) is not int
                or not 0 <= category < len(stage_s.CATEGORIES)
                or type(numerator) is not int
                or numerator == 0
                or type(denominator) is not int
                or denominator <= 0
                or gcd(abs(numerator), denominator) != 1
                or (previous is not None and key <= previous)
            ):
                raise StageSAll207DirectScalarMapBatchError(
                    f"direction {direction_index} support record is not canonical"
                )
            metadata = descriptor_lookup.get(descriptor_hash)
            if metadata is None:
                raise StageSAll207DirectScalarMapBatchError(
                    f"direction {direction_index} references an unknown descriptor"
                )
            full_support_hasher.add(record)
            category_hashers[category].add([descriptor_hash, numerator, denominator])
            aggregate_records.append([descriptor_hash, numerator, denominator])
            category_name = stage_s.CATEGORIES[category]
            category_counts[category_name]["total"] += 1
            if metadata[0] == 0:
                zero_trees = _thaw(metadata[1])
                blocked_hasher.add(
                    [
                        category,
                        descriptor_hash,
                        numerator,
                        denominator,
                        zero_trees,
                        stage_s.ZERO_TREE_BLOCKED_STATUS,
                    ]
                )
                category_counts[category_name]["zero_tree_blocked"] += 1
                blocked_count += 1
            else:
                _tag, kernel_id, prefactor, class_id = metadata
                denominator_mod = denominator % prime
                if denominator_mod == 0:
                    raise _ScientificBlocker(
                        "DIRECT_SUPPORT_DENOMINATOR_VANISHED_AT_FIXED_PRIME",
                        {
                            "direction_index": direction_index,
                            "physical_source_descriptor_sha256": descriptor_hash,
                            "denominator": denominator,
                        },
                    )
                inverse = inverse_cache.get(denominator_mod)
                if inverse is None:
                    inverse = pow(denominator_mod, -1, prime)
                    inverse_cache[denominator_mod] = inverse
                scalar = numerator % prime * inverse % prime * prefactor % prime
                updated = (grouped.get(kernel_id, 0) + scalar) % prime
                if updated:
                    grouped[kernel_id] = updated
                else:
                    grouped.pop(kernel_id, None)
                conservative_class_ids.add(class_id)
                powers, combo_hash = kernel_keys[kernel_id]
                direct_input_hasher.add(
                    [
                        category,
                        descriptor_hash,
                        numerator,
                        denominator,
                        list(powers),
                        combo_hash,
                        prefactor,
                    ]
                )
                category_counts[category_name]["direct"] += 1
                direct_count += 1
            previous = key
        offset += len(records)
        support_chunk_hashes.append(chunk_hash)

    aggregate_records.sort(key=lambda record: record[0])
    if any(
        left[0] >= right[0]
        for left, right in zip(aggregate_records, aggregate_records[1:])
    ):
        raise StageSAll207DirectScalarMapBatchError(
            f"direction {direction_index} repeats a descriptor across categories"
        )
    if (
        offset != payload["category_expanded_support_record_count"]
        or full_support_hasher.finish() != payload["category_expanded_support_sha256"]
        or len(aggregate_records) != payload["nonzero_aggregate_physical_support_count"]
        or canonical_json_hash(aggregate_records)
        != payload["aggregate_physical_support_sha256"]
        or direct_count + blocked_count != offset
    ):
        raise StageSAll207DirectScalarMapBatchError(
            f"direction {direction_index} complete support changed"
        )
    category_partition = []
    summary_offset = 0
    for category_index, raw_summary in enumerate(summaries):
        summary = _mapping(raw_summary, "category summary")
        category_name = stage_s.CATEGORIES[category_index]
        counts = category_counts[category_name]
        if (
            summary.get("category") != category_name
            or summary.get("contiguous_category_expanded_support_start")
            != summary_offset
            or summary.get("contiguous_category_expanded_support_count")
            != counts["total"]
            or summary.get("nonzero_physical_descriptor_count") != counts["total"]
            or summary.get("aggregate_category_support_sha256")
            != category_hashers[category_index].finish()
        ):
            raise StageSAll207DirectScalarMapBatchError(
                f"direction {direction_index} category partition changed"
            )
        category_partition.append({"category": category_name, **counts})
        summary_offset += counts["total"]

    scalar_records, grouped_update_count = _expand_grouped_kernel_weights(
        grouped, kernel_keys, combination_polynomials, prime
    )

    conservative_union: set[Exponent] = set()
    conservative_class_records = []
    for class_id in sorted(conservative_class_ids):
        powers, affine_count = conservative_classes[class_id]
        support = conservative_exponent_support(powers, affine_count)
        conservative_union.update(support)
        conservative_class_records.append(
            [list(powers), affine_count, len(support), canonical_json_hash([list(x) for x in support])]
        )
    conservative_partition = _route_partition(conservative_union)
    actual_exponents = tuple(tuple(record[0]) for record in scalar_records)
    actual_outside = tuple(sorted(set(actual_exponents) - pre_registered))
    conservative_outside = tuple(sorted(conservative_union - pre_registered))

    if direction_index == 0:
        if (
            direction_hash != direction0_anchor["upstream_direction_sha256"]
            or offset != direction0_anchor["category_expanded_support_record_count"]
            or direct_count != direction0_anchor["direct_support_record_count"]
            or blocked_count
            != direction0_anchor["zero_tree_blocked_support_record_count"]
            or scalar_records != direction0_anchor["direct_scalar_exponent_records"]
            or canonical_json_hash(scalar_records)
            != direction0_anchor["direct_scalar_exponent_records_sha256"]
            or blocked_hasher.finish()
            != direction0_anchor["blocked_support_records_sha256"]
        ):
            raise StageSAll207DirectScalarMapBatchError(
                "direction-zero actual map or blocked anchor changed"
            )
        blocked_hash = direction0_anchor["blocked_support_records_sha256"]
    else:
        blocked_hash = blocked_hasher.finish()

    map_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "direction_index": direction_index,
        "upstream_direction_sha256": direction_hash,
        "upstream_support_chunk_count": len(support_chunk_hashes),
        "upstream_support_chunk_sha256s": support_chunk_hashes,
        "upstream_support_chunk_sha256s_sha256": canonical_json_hash(
            support_chunk_hashes
        ),
        "category_expanded_support_record_count": offset,
        "category_partition": category_partition,
        "category_partition_sha256": canonical_json_hash(category_partition),
        "direct_support_record_count": direct_count,
        "zero_tree_blocked_support_record_count": blocked_count,
        "zero_tree_blocked_support_records_sha256": blocked_hash,
        "zero_tree_blocked_support_record_format": [
            "category_index",
            "physical_source_descriptor_sha256",
            "exact_support_numerator",
            "positive_support_denominator",
            "unresolved_zero_tree_factor_subsets",
            "status",
        ],
        "blocked_support_not_emitted_as_scalar_integrals": True,
        "blocked_support_not_called_zero_or_integration_reducible": True,
        "direct_descriptor_input_records_sha256": direct_input_hasher.finish(),
        "direct_grouped_kernel_nonzero_count": len(grouped),
        "direct_grouped_kernel_weights_sha256": canonical_json_hash(
            [[kernel_id, coefficient] for kernel_id, coefficient in sorted(grouped.items())]
        ),
        "grouped_scalar_polynomial_term_update_count": grouped_update_count,
        "scalar_exponent_record_format": [
            "integral_denominator_exponents_a1_to_a5",
            "coefficient_mod_1000273",
        ],
        "scalar_exponent_nonzero_record_count": len(scalar_records),
        "scalar_exponent_records": scalar_records,
        "scalar_exponent_records_sha256": canonical_json_hash(scalar_records),
        "scalar_exponent_map_is_nonzero": bool(scalar_records),
        "coefficient_independent_conservative_class_count": len(
            conservative_class_records
        ),
        "coefficient_independent_conservative_class_records_sha256": canonical_json_hash(
            conservative_class_records
        ),
        "coefficient_independent_conservative_exponent_record_count": conservative_partition[
            "record_count"
        ],
        "coefficient_independent_conservative_exponent_records": conservative_partition[
            "records"
        ],
        "coefficient_independent_conservative_exponent_records_sha256": conservative_partition[
            "records_sha256"
        ],
        "conservative_route_scaleless_record_count": conservative_partition[
            "route_scaleless_record_count"
        ],
        "conservative_route_scaleless_records_sha256": conservative_partition[
            "route_scaleless_records_sha256"
        ],
        "conservative_non_scaleless_possible_record_count": conservative_partition[
            "conservative_non_scaleless_possible_record_count"
        ],
        "conservative_non_scaleless_possible_records_sha256": conservative_partition[
            "conservative_non_scaleless_possible_records_sha256"
        ],
        "first_conservative_non_scaleless_possible_exponent": conservative_partition[
            "first_conservative_non_scaleless_possible_exponent"
        ],
        "route_scaleless_class_counts": conservative_partition[
            "route_scaleless_class_counts"
        ],
        "actual_map_outside_pre_registered_472_count": len(actual_outside),
        "actual_map_outside_pre_registered_472_sha256": canonical_json_hash(
            [list(value) for value in actual_outside]
        ),
        "conservative_support_outside_pre_registered_472_count": len(
            conservative_outside
        ),
        "conservative_support_outside_pre_registered_472_sha256": canonical_json_hash(
            [list(value) for value in conservative_outside]
        ),
        "actual_map_was_built_before_472_coverage_comparison": True,
        "pre_registered_inventory_selected_filtered_or_modified_map": False,
        "fixed_profile_scope_only": True,
        "generic_profile_or_helicity_claim": False,
        "integration_reduction_backend_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "current_207_dimensional_kernel_eliminated": False,
    }
    artifact = make_artifact(
        artifact_type=DIRECTION_MAP_TYPE,
        spec_hash=spec_hash,
        payload=map_payload,
        upstream_hashes=[
            *base_upstreams,
            direction_hash,
            *support_chunk_hashes,
        ],
    )
    return {
        "direction_index": direction_index,
        "artifact": artifact,
        "support_chunk_hashes": support_chunk_hashes,
        "actual_exponents": [list(value) for value in actual_exponents],
        "conservative_exponents": conservative_partition["records"],
        "direct_support_record_count": direct_count,
        "blocked_support_record_count": blocked_count,
        "grouped_kernel_count": len(grouped),
        "grouped_update_count": grouped_update_count,
    }


@dataclass(frozen=True, slots=True)
class _ComputedBatch:
    descriptor_inventory: Mapping[str, Any]
    direction_maps: tuple[Mapping[str, Any], ...]
    batch: Mapping[str, Any]


def _base_upstreams(spec: Mapping[str, Any]) -> list[str]:
    stage = spec["upstream_stage_s_4D"]
    residual = spec["upstream_residual_support"]
    return [
        stage["certificate_sha256"],
        stage["clean_replay_sha256"],
        stage["profile_sha256"],
        stage["descriptor_inventory_sha256"],
        stage["scalar_polynomial_cache_sha256"],
        residual["certificate_sha256"],
        residual["clean_replay_sha256"],
        residual["descriptor_dictionary_sha256"],
    ]


def _compute_batch(
    spec: Mapping[str, Any],
    *,
    stage_s_artifact_root: Path,
    worker_count: int,
) -> _ComputedBatch:
    spec_hash = stage_spec_hash(spec)
    pre_registered = generate_pre_registered_472_inventory(
        spec["pre_registered_472_structural_inventory"]
    )
    # The structural dictionary is now frozen in memory.  It is not consulted
    # by the profile, descriptor scan, polynomial compilation, or sparse maps.
    roots = _load_frozen_roots(spec, stage_s_artifact_root)
    descriptor = _scan_descriptor_dictionary_once(spec, roots)

    pre_registered_set = frozenset(pre_registered)
    complete_partition = _route_partition(descriptor.complete_conservative_union)
    complete_outside = tuple(
        sorted(set(descriptor.complete_conservative_union) - pre_registered_set)
    )
    stored_cache_payload = _mapping(
        roots.polynomial_cache["payload"], "stored scalar polynomial cache"
    )
    descriptor_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "upstream_descriptor_dictionary_sha256": spec[
            "upstream_residual_support"
        ]["descriptor_dictionary_sha256"],
        "upstream_descriptor_chunk_count": len(descriptor.descriptor_chunk_hashes),
        "upstream_descriptor_chunk_sha256s_sha256": canonical_json_hash(
            list(descriptor.descriptor_chunk_hashes)
        ),
        "derived_descriptor_chunk_commitment_count": len(
            descriptor.derived_chunk_commitments
        ),
        "derived_descriptor_chunk_commitments_sha256": canonical_json_hash(
            list(descriptor.derived_chunk_commitments)
        ),
        "complete_descriptor_count": descriptor.direct_count + descriptor.blocked_count,
        "direct_descriptor_count": descriptor.direct_count,
        "zero_tree_blocked_descriptor_count": descriptor.blocked_count,
        "descriptor_lookup_record_count": len(descriptor.descriptor_lookup),
        "direct_scalar_kernel_key_count": len(descriptor.kernel_keys),
        "direct_scalar_kernel_keys_sha256": canonical_json_hash(
            [[list(powers), combo_hash] for powers, combo_hash in descriptor.kernel_keys]
        ),
        "coefficient_independent_conservative_class_count": len(
            descriptor.conservative_classes
        ),
        "coefficient_independent_conservative_classes_sha256": canonical_json_hash(
            [
                [list(powers), affine_count]
                for powers, affine_count in descriptor.conservative_classes
            ]
        ),
        "external_scalar_prefactor_class_count": descriptor.external_prefactor_class_count,
        "direct_combination_polynomial_count": len(
            descriptor.combination_polynomials
        ),
        "upstream_complete_combination_polynomial_count": stored_cache_payload[
            "unique_combination_count"
        ],
        "complete_direct_descriptor_conservative_exponent_record_count": complete_partition[
            "record_count"
        ],
        "complete_direct_descriptor_conservative_exponent_records": complete_partition[
            "records"
        ],
        "complete_direct_descriptor_conservative_exponent_records_sha256": complete_partition[
            "records_sha256"
        ],
        "complete_direct_descriptor_route_scaleless_record_count": complete_partition[
            "route_scaleless_record_count"
        ],
        "complete_direct_descriptor_route_scaleless_records_sha256": complete_partition[
            "route_scaleless_records_sha256"
        ],
        "complete_direct_descriptor_non_scaleless_possible_record_count": complete_partition[
            "conservative_non_scaleless_possible_record_count"
        ],
        "complete_direct_descriptor_non_scaleless_possible_records_sha256": complete_partition[
            "conservative_non_scaleless_possible_records_sha256"
        ],
        "complete_direct_descriptor_outside_pre_registered_472_count": len(
            complete_outside
        ),
        "complete_direct_descriptor_outside_pre_registered_472_sha256": canonical_json_hash(
            [list(value) for value in complete_outside]
        ),
        "coefficient_independent_support_uses_only_raw_factor_kinds_and_degrees": True,
        "fixed_profile_polynomial_coefficients_used_in_conservative_support": False,
        "pre_registered_inventory_selected_filtered_or_modified_descriptor_scan": False,
        "integration_reduction_backend_opened": False,
        "IBP_or_reduction_table_consumed": False,
    }
    descriptor_artifact = make_artifact(
        artifact_type=DESCRIPTOR_KERNEL_TYPE,
        spec_hash=spec_hash,
        payload=descriptor_payload,
        upstream_hashes=[
            *_base_upstreams(spec),
            *descriptor.descriptor_chunk_hashes,
        ],
    )

    residual = spec["upstream_residual_support"]
    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    _set_worker_state(
        descriptor=descriptor,
        residual_root=residual_root,
        residual_spec_hash=residual["stage_spec_sha256"],
        direction_type=residual["direction_type"],
        support_chunk_type=residual["direction_support_chunk_type"],
        prime=roots.profile.ops.prime,
        spec_hash=spec_hash,
        base_upstreams=[*_base_upstreams(spec), descriptor_artifact["content_hash"]],
        pre_registered=pre_registered,
        direction0_anchor=spec["direction0_anchor"],
    )
    tasks = list(enumerate(roots.direction_hashes))
    worker_count = min(max(1, worker_count), len(tasks), os.cpu_count() or 1)
    if worker_count == 1:
        results = [_build_direction_map_task(task) for task in tasks]
    else:
        context = multiprocessing.get_context("fork")
        with ProcessPoolExecutor(
            max_workers=worker_count,
            mp_context=context,
        ) as executor:
            results = list(executor.map(_build_direction_map_task, tasks, chunksize=1))
    results.sort(key=lambda result: result["direction_index"])
    if [result["direction_index"] for result in results] != list(range(207)):
        raise StageSAll207DirectScalarMapBatchError(
            "direction worker results are incomplete or unordered"
        )

    direction_artifacts = tuple(result["artifact"] for result in results)
    direction_hashes = [artifact["content_hash"] for artifact in direction_artifacts]
    support_chunk_hashes = [
        content_hash
        for result in results
        for content_hash in result["support_chunk_hashes"]
    ]
    residual_payload = roots.residual_certificate["payload"]
    if (
        len(support_chunk_hashes) != residual["direction_support_ordered_chunk_count"]
        or canonical_json_hash(support_chunk_hashes)
        != residual["direction_support_chunk_sha256s_sha256"]
        or canonical_json_hash(support_chunk_hashes)
        != residual_payload["direction_support_chunk_sha256s_sha256"]
    ):
        raise StageSAll207DirectScalarMapBatchError(
            "global ordered support-chunk closure changed"
        )

    actual_union: set[Exponent] = set()
    conservative_union: set[Exponent] = set()
    for result in results:
        actual_union.update(tuple(value) for value in result["actual_exponents"])
        conservative_union.update(
            tuple(value) for value in result["conservative_exponents"]
        )
    actual_records = [list(value) for value in sorted(actual_union)]
    conservative_records = [list(value) for value in sorted(conservative_union)]
    actual_outside = sorted(actual_union - pre_registered_set)
    conservative_outside = sorted(conservative_union - pre_registered_set)
    conservative_global_partition = _route_partition(conservative_union)
    directions_with_actual_outside = [
        result["direction_index"]
        for result in results
        if result["artifact"]["payload"][
            "actual_map_outside_pre_registered_472_count"
        ]
    ]
    directions_with_conservative_non_scaleless = [
        result["direction_index"]
        for result in results
        if result["artifact"]["payload"][
            "conservative_non_scaleless_possible_record_count"
        ]
    ]
    total_support = sum(
        result["direct_support_record_count"]
        + result["blocked_support_record_count"]
        for result in results
    )
    total_direct = sum(result["direct_support_record_count"] for result in results)
    total_blocked = sum(result["blocked_support_record_count"] for result in results)
    batch_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "stage_s_certificate_sha256": spec["upstream_stage_s_4D"][
            "certificate_sha256"
        ],
        "stage_s_clean_replay_sha256": spec["upstream_stage_s_4D"][
            "clean_replay_sha256"
        ],
        "fixed_profile_sha256": spec["upstream_stage_s_4D"]["profile_sha256"],
        "fixed_profile_prime": roots.profile.ops.prime,
        "descriptor_kernel_inventory_sha256": descriptor_artifact["content_hash"],
        "residual_support_certificate_sha256": residual["certificate_sha256"],
        "direction_count": len(direction_artifacts),
        "direction_scalar_map_sha256s": direction_hashes,
        "direction_scalar_map_sha256s_sha256": canonical_json_hash(direction_hashes),
        "ordered_upstream_direction_sha256s_sha256": canonical_json_hash(
            list(roots.direction_hashes)
        ),
        "ordered_support_chunk_count": len(support_chunk_hashes),
        "ordered_support_chunk_sha256s_sha256": canonical_json_hash(
            support_chunk_hashes
        ),
        "category_expanded_support_record_total": total_support,
        "direct_support_record_total": total_direct,
        "zero_tree_blocked_support_record_total": total_blocked,
        "blocked_support_never_entered_any_scalar_map": True,
        "actual_scalar_exponent_union_count": len(actual_records),
        "actual_scalar_exponent_union_records": actual_records,
        "actual_scalar_exponent_union_sha256": canonical_json_hash(actual_records),
        "actual_scalar_exponent_union_outside_pre_registered_472_count": len(
            actual_outside
        ),
        "actual_scalar_exponent_union_outside_pre_registered_472_sha256": canonical_json_hash(
            [list(value) for value in actual_outside]
        ),
        "direction_count_with_actual_exponents_outside_pre_registered_472": len(
            directions_with_actual_outside
        ),
        "directions_with_actual_exponents_outside_pre_registered_472_sha256": canonical_json_hash(
            directions_with_actual_outside
        ),
        "coefficient_independent_conservative_union_count": len(
            conservative_records
        ),
        "coefficient_independent_conservative_union_records": conservative_records,
        "coefficient_independent_conservative_union_sha256": canonical_json_hash(
            conservative_records
        ),
        "conservative_union_outside_pre_registered_472_count": len(
            conservative_outside
        ),
        "conservative_union_outside_pre_registered_472_sha256": canonical_json_hash(
            [list(value) for value in conservative_outside]
        ),
        "conservative_route_scaleless_record_count": conservative_global_partition[
            "route_scaleless_record_count"
        ],
        "conservative_non_scaleless_possible_record_count": conservative_global_partition[
            "conservative_non_scaleless_possible_record_count"
        ],
        "conservative_non_scaleless_possible_records_sha256": conservative_global_partition[
            "conservative_non_scaleless_possible_records_sha256"
        ],
        "direction_count_requiring_multiple_pre_registered_profiles_or_symbolic_proof": len(
            directions_with_conservative_non_scaleless
        ),
        "directions_requiring_multiple_pre_registered_profiles_or_symbolic_proof_sha256": canonical_json_hash(
            directions_with_conservative_non_scaleless
        ),
        "pre_registered_472_exponent_count": len(pre_registered),
        "pre_registered_472_exponents_sha256": canonical_json_hash(
            [list(value) for value in pre_registered]
        ),
        "all_maps_built_before_pre_registered_472_coverage_comparison": True,
        "pre_registered_inventory_selected_filtered_or_modified_any_map": False,
        "direction0_actual_map_sha256": direction_artifacts[0]["payload"][
            "scalar_exponent_records_sha256"
        ],
        "direction0_blocked_support_sha256": direction_artifacts[0]["payload"][
            "zero_tree_blocked_support_records_sha256"
        ],
        "integration_reduction_backend_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    if total_support != residual["category_expanded_support_record_total"]:
        raise StageSAll207DirectScalarMapBatchError(
            "all-direction support total changed"
        )
    batch = make_artifact(
        artifact_type=BATCH_TYPE,
        spec_hash=spec_hash,
        payload=batch_payload,
        upstream_hashes=[
            *_base_upstreams(spec),
            descriptor_artifact["content_hash"],
            *direction_hashes,
        ],
    )
    return _ComputedBatch(
        descriptor_inventory=descriptor_artifact,
        direction_maps=direction_artifacts,
        batch=batch,
    )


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
                raise StageSAll207DirectScalarMapBatchError(
                    f"immutable CAS conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _store_computed(root: Path, computed: _ComputedBatch) -> None:
    _atomic_store(root, computed.descriptor_inventory)
    for artifact in computed.direction_maps:
        _atomic_store(root, artifact)
    _atomic_store(root, computed.batch)


def _verify_stored(root: Path, computed: _ComputedBatch, spec_hash: str) -> None:
    artifacts = [
        computed.descriptor_inventory,
        *computed.direction_maps,
        computed.batch,
    ]
    for expected in artifacts:
        stored = _read_typed(
            root,
            expected["artifact_type"],
            expected["content_hash"],
            spec_hash,
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(expected)):
            raise StageSAll207DirectScalarMapBatchError(
                "stored component differs from live all-207 rebuild"
            )


def _resolve_public_paths(
    spec_path: str | Path,
    artifact_root: str | Path,
    stage_s_artifact_root: str | Path,
) -> tuple[Path, Path, Path, Path]:
    cwd = Path.cwd().resolve(strict=False)
    resolved_spec = Path(spec_path).resolve(strict=True)
    resolved_output = Path(artifact_root).resolve(strict=False)
    resolved_stage_s = Path(stage_s_artifact_root).resolve(strict=True)
    return cwd, resolved_spec, resolved_output, resolved_stage_s


def build_stage_s_all207_direct_scalar_map_batch(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    stage_s_artifact_root: str | Path = DEFAULT_STAGE_S_ARTIFACT_ROOT,
    worker_count: int | None = None,
) -> dict[str, Any]:
    """Build every direct map, store create-once artifacts, then clean-replay."""

    cwd, resolved_spec, resolved_output, resolved_stage_s = _resolve_public_paths(
        spec_path, artifact_root, stage_s_artifact_root
    )
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    workers = (
        spec["execution"]["direction_worker_count"]
        if worker_count is None
        else worker_count
    )
    computed = _compute_batch(
        spec,
        stage_s_artifact_root=resolved_stage_s,
        worker_count=workers,
    )
    if (
        Path.cwd().resolve(strict=False) != cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise StageSAll207DirectScalarMapBatchError(
            "CWD or StageSpec changed during all-207 build"
        )
    _store_computed(resolved_output, computed)
    replay = replay_stage_s_all207_direct_scalar_map_batch(
        computed.batch["content_hash"],
        spec_path=resolved_spec,
        artifact_root=resolved_output,
        stage_s_artifact_root=resolved_stage_s,
        worker_count=workers,
    )
    payload = computed.batch["payload"]
    return {
        "ok": True,
        "status": STATUS,
        "batch_sha256": computed.batch["content_hash"],
        "clean_replay_sha256": replay["clean_replay_sha256"],
        "direction_count": payload["direction_count"],
        "support_record_total": payload["category_expanded_support_record_total"],
        "direct_support_record_total": payload["direct_support_record_total"],
        "zero_tree_blocked_support_record_total": payload[
            "zero_tree_blocked_support_record_total"
        ],
        "actual_scalar_exponent_union_count": payload[
            "actual_scalar_exponent_union_count"
        ],
        "actual_outside_pre_registered_472_count": payload[
            "actual_scalar_exponent_union_outside_pre_registered_472_count"
        ],
        "conservative_union_count": payload[
            "coefficient_independent_conservative_union_count"
        ],
        "conservative_non_scaleless_possible_record_count": payload[
            "conservative_non_scaleless_possible_record_count"
        ],
        "integration_reduction_backend_opened": False,
        "scientific_full_numerator_certificate": False,
    }


def replay_stage_s_all207_direct_scalar_map_batch(
    batch_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    stage_s_artifact_root: str | Path = DEFAULT_STAGE_S_ARTIFACT_ROOT,
    worker_count: int | None = None,
) -> dict[str, Any]:
    """Rescan all 389+12,008 chunks and require byte-identical components."""

    batch_sha256 = _require_hash(batch_sha256, "batch")
    cwd, resolved_spec, resolved_output, resolved_stage_s = _resolve_public_paths(
        spec_path, artifact_root, stage_s_artifact_root
    )
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    spec_hash = stage_spec_hash(spec)
    workers = (
        spec["execution"]["direction_worker_count"]
        if worker_count is None
        else worker_count
    )
    expected = _compute_batch(
        spec,
        stage_s_artifact_root=resolved_stage_s,
        worker_count=workers,
    )
    if expected.batch["content_hash"] != batch_sha256:
        raise StageSAll207DirectScalarMapBatchError(
            "requested batch differs from live pinned rebuild"
        )
    _verify_stored(resolved_output, expected, spec_hash)
    if (
        Path.cwd().resolve(strict=False) != cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise StageSAll207DirectScalarMapBatchError(
            "CWD or StageSpec changed during all-207 clean replay"
        )
    payload = expected.batch["payload"]
    replay_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "batch_sha256": batch_sha256,
        "all_389_descriptor_chunks_live_replayed": True,
        "all_1591610_descriptor_hash_preimages_and_kernel_keys_rebuilt": True,
        "all_207_direction_roots_live_replayed": True,
        "all_12008_direction_support_chunks_live_replayed": True,
        "all_48717945_support_records_reclassified": True,
        "all_207_scalar_maps_rebuilt_byte_identical": True,
        "all_207_coefficient_independent_conservative_supports_rebuilt": True,
        "direction0_actual_map_and_blocked_anchor_reproduced": True,
        "pre_registered_472_coverage_recomputed_after_maps": True,
        "actual_scalar_exponent_union_sha256": payload[
            "actual_scalar_exponent_union_sha256"
        ],
        "coefficient_independent_conservative_union_sha256": payload[
            "coefficient_independent_conservative_union_sha256"
        ],
        "integration_reduction_backend_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "zero_tree_blocked_support_resolved": False,
        "current_207_dimensional_kernel_eliminated": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    replay = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=replay_payload,
        upstream_hashes=[batch_sha256, *_base_upstreams(spec)],
    )
    _atomic_store(resolved_output, replay)
    return {
        "ok": True,
        "status": STATUS,
        "batch_sha256": batch_sha256,
        "clean_replay_sha256": replay["content_hash"],
        "direction_count": 207,
        "support_record_total": payload["category_expanded_support_record_total"],
        "integration_reduction_backend_opened": False,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "BATCH_TYPE",
    "BLOCKER_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DEFAULT_STAGE_S_ARTIFACT_ROOT",
    "DESCRIPTOR_KERNEL_TYPE",
    "DIRECTION_MAP_TYPE",
    "STATUS",
    "StageSAll207DirectScalarMapBatchError",
    "build_stage_s_all207_direct_scalar_map_batch",
    "conservative_exponent_support",
    "generate_pre_registered_472_inventory",
    "load_stage_spec",
    "replay_stage_s_all207_direct_scalar_map_batch",
    "route_scaleless_class",
    "stage_spec_hash",
]
