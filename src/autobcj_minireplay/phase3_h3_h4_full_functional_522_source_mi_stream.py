"""Full four-profile H3/H4 functional affine-u 522-source stream.

This module is the production successor of the pointwise H3/H4 source stages
and of the functional-residue readiness stage.  It evaluates every one of the
31 regular ``R_12345`` graphs at the exact endpoints ``u=0,1``, retains the
result as an exact affine function, validates the complete graph stream at
independent finite-field holdouts ``u=2,3``, and contracts only the 226
ordinary source rows with the promoted 522-to-11MI table.

The 296 route-scaleless source exponents and the 25 external ``P_LSZ`` graph
kernel elements are deliberately different typed namespaces.  The former are
bound to an independent dimensional-regularisation witness.  The latter are
removed in graph space before helicity scalarisation and never enter the 522
source inventory.  Neither class is silently called an ordinary zero.

No target formula or finite-candidate manifest is imported.  Production is
guarded by a 96-GiB memory gate and a process-overlap gate.  The formal writer
is deterministic, create-once, and manifest-last; a fresh heavy replay must
reproduce the build without changing the prefix before appending one clean
root.
"""

from __future__ import annotations

import ast
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path, PurePosixPath
import resource
import stat as stat_module
import sys
from time import perf_counter, time_ns
from typing import Any, Callable, Mapping, Sequence

from flint import fmpq_mpoly, fmpq_mpoly_ctx
import yaml

from . import amplitude_profile_integrand_family as numeric_family
from . import phase3_h1_h2_current_formula_streaming as source_core
from . import phase3_h3_h4_affine_u_hv_source_mi_stream as affine_core
from . import phase3_h3_h4_functional_affine_u_residue_spurious as readiness
from .all_plus_nlo_smoke import MASTER_IDS
from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from .graph_color_registry import build_graph_color_registry
from .integrand_polynomial import FFPolynomial, divide_by_squarefree_denominators


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_full_functional_522_source_mi_stream_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-h3-h4-full-functional-522-source-mi-stream"
)

STAGE_ID = "5pt-phase3-h3-h4-full-functional-522-source-mi-stream-v1"
DRAFT_STATUS = "PHASE3_H3_H4_FULL_FUNCTIONAL_522_STREAM_CODE_READY_PRODUCTION_PENDING"
BUILT_STATUS = "PHASE3_H3_H4_FULL_FUNCTIONAL_522_STREAM_BUILT_REPLAY_PENDING"
REGISTERED_STATUS = "PHASE3_H3_H4_FULL_FUNCTIONAL_522_STREAM_REGISTERED"

PROFILE_ORDER = tuple(readiness.PROFILE_HELICITIES)
PROFILE_COUNT = 4
GRAPH_COUNT = 31
SOURCE_COUNT = 522
SCALELESS_SOURCE_COUNT = 296
ORDINARY_SOURCE_COUNT = 226
MASTER_COUNT = 11
FORMAL_P_LSZ_GRAPH_COUNT = 25
REGULAR_GRAPH_COUNT = 31
FIT_STATE_COUNTS = (0, 1)
HOLDOUT_STATE_COUNTS = (2, 3)
MIN_AVAILABLE_MEMORY_BYTES = 96 * 1024**3
MAX_SWAP_USED_BYTES = 1024**2

LANE_ASSIGNMENT: OrderedDict[str, tuple[str, str]] = OrderedDict(
    (
        ("lane_h3_positive_h4_parity", ("H3_positive", "H4_parity_swap")),
        ("lane_h3_parity_h4_positive", ("H3_parity_swap", "H4_positive")),
    )
)

COMBINED_EXPONENTS_SHA256 = (
    "de8bb8abb19fde775973be5e1ff1885443d71f40569705a4362055506f4e379a"
)
SCALELESS_EXPONENTS_SHA256 = (
    "53e7edb2ca5adda2aff43bb4ac7a77dc30fdafbd7854fdff26af32c23adb9ef3"
)
ORDINARY_EXPONENTS_SHA256 = (
    "ab0df3792da916847161382b962fd079dd2b551ce0bd203e2c926f8cd5a526b6"
)
FORMAL_GRAPH_IDS_SHA256 = (
    "8914e234aac5b8f7878432411112dbcc9693abd22f5479b5ddd5bd72cfe34cdf"
)
REGULAR_GRAPH_IDS_SHA256 = (
    "bdf5450bdf80f625d4ee9d13c76333b22375c3d1989eb480d8062a7a91cc8bd6"
)

CONTRACT_TYPE = "Phase3H3H4FullFunctional522Contract"
PARTITION_TYPE = "Phase3H3H4FullFunctional522PartitionWitness"
GRAPH_CHUNK_TYPE = "Phase3H3H4FullFunctionalGraphSourceChunk"
PROFILE_SOURCE_TYPE = "Phase3H3H4FullFunctionalProfileSource"
PROFILE_MI_TYPE = "Phase3H3H4FullFunctionalProfileMI"
PROFILE_VALIDATION_TYPE = "Phase3H3H4FullFunctionalProfileValidation"
LANE_RECEIPT_TYPE = "Phase3H3H4FullFunctionalLaneReceipt"
BUILD_EXECUTION_IDENTITY_TYPE = (
    "Phase3H3H4FullFunctional522BuildExecutionIdentity"
)
MANIFEST_TYPE = "Phase3H3H4FullFunctional522Manifest"
CLEAN_TYPE = "Phase3H3H4FullFunctional522CleanReplay"

SCIENTIFIC_MEMBER_COUNT = 140
BUILD_MEMBER_COUNT = SCIENTIFIC_MEMBER_COUNT + 1
BUILD_PREFIX_OBJECT_COUNT = BUILD_MEMBER_COUNT + 1
REGISTERED_OBJECT_COUNT = BUILD_PREFIX_OBJECT_COUNT + 1

_FORMAL_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}
_ENTRY_MODULE = (
    "autobcj_minireplay.phase3_h3_h4_full_functional_522_source_mi_stream"
)
_ENTRY_CLI = "scripts/build_phase3_h3_h4_full_functional_522_source_mi_stream.py"

FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.mhv_universal_pole_target",
)
FORBIDDEN_SUPERSEDED_MANIFEST_PREFIX = "7e431c"
CONFLICT_PROCESS_TOKENS = (
    "build_phase3_h1_h2_current_formula_rational_function_theorem.py",
    "build_phase3_h1_h2_rational_function_formal_successor.py",
    "build_stage_s",
    "build_phase3_h3_h4_finite_candidate_assembly.py",
    "build_phase3_h3_h4_bdk_mixed_sign_path_target.py",
)


class Phase3H3H4FullFunctionalStreamError(RuntimeError):
    """A scientific, source-pin, runtime, or formal boundary changed."""


@dataclass(frozen=True, slots=True)
class ProcessExecutionIdentity:
    """Kernel and executable identity captured by the build/replay process."""

    pid: int
    boot_id: str
    process_start_ticks: int
    entry_module: str
    entry_cli: str
    operation: str
    observed_cmdline_raw_sha256: str
    observed_cmdline_size_bytes: int
    python_executable_path: str
    python_executable_raw_sha256: str
    python_executable_size_bytes: int


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    output: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in output:
            raise Phase3H3H4FullFunctionalStreamError(
                f"duplicate StageSpec YAML key rejected: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _raw_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _require_hash(value: Any, label: str) -> str:
    if not _is_sha256(value):
        raise Phase3H3H4FullFunctionalStreamError(
            f"{label} is not a lowercase SHA-256"
        )
    return str(value)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise Phase3H3H4FullFunctionalStreamError(f"{label} must be a mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if not isinstance(value, list):
        raise Phase3H3H4FullFunctionalStreamError(f"{label} must be a list")
    return value


def _poly_text(value: fmpq_mpoly) -> str:
    return str(value).replace("^", "**")


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize registration-only fields so build and replay share one hash."""

    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    registry = view["formal_registry"]
    registry["registration_state"] = "REGISTRATION_STATE_NORMALIZED"
    registry["build_authorized"] = False
    registry["replay_authorized"] = False
    registry["registered_manifest_sha256"] = "REGISTRATION_NORMALIZED"
    registry["registered_clean_sha256"] = "REGISTRATION_NORMALIZED"
    registry["registered_total_root_sha256"] = "REGISTRATION_NORMALIZED"
    claim = view["claim_boundary"]
    claim["status"] = "REGISTRATION_STATE_NORMALIZED"
    claim["full_four_profile_stream_built"] = False
    claim["fresh_replay_complete"] = False
    claim["registered_for_residue_and_gauge_consumers"] = False
    consumers = view["consumer_contract"]
    for consumer_id in (
        "functional_residue_stage",
        "gauge_hard_gate_stage",
        "adjacent_factorization_stage",
    ):
        consumers[consumer_id]["full_normal_polarization_stream_root_sha256"] = (
            "REGISTRATION_NORMALIZED"
        )
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def _validate_source_pins(pins: Mapping[str, Any]) -> None:
    required = {
        "module",
        "script",
        "test",
        "documentation",
        "artifact_dag",
        "source_core",
        "affine_core",
        "functional_readiness_module",
        "functional_readiness_spec",
        "validation_protocol_spec",
        "promoted_522_spec",
        "promoted_522_table",
        "route_scaleless_module",
        "route_scaleless_spec",
        "route_scaleless_witness",
        "P_LSZ_module",
        "P_LSZ_spec",
        "P_LSZ_graph_audit",
        "graph_color_assembly",
    }
    if set(pins) != required:
        raise Phase3H3H4FullFunctionalStreamError("source-pin registry changed")
    artifact_pins = {
        "promoted_522_table",
        "route_scaleless_witness",
        "P_LSZ_graph_audit",
        "graph_color_assembly",
    }
    for pin_id, raw_record in pins.items():
        record = _mapping(raw_record, f"source pin {pin_id}")
        expected_keys = {"path", "raw_sha256"}
        if pin_id in artifact_pins:
            expected_keys |= {"artifact_type", "content_sha256"}
        if set(record) != expected_keys:
            raise Phase3H3H4FullFunctionalStreamError(
                f"source pin schema changed: {pin_id}"
            )
        path = ROOT / str(record["path"])
        if not path.resolve(strict=True).is_relative_to(ROOT.resolve()):
            raise Phase3H3H4FullFunctionalStreamError("source pin escaped workspace")
        if _raw_sha256(path) != _require_hash(
            record["raw_sha256"], f"source pin {pin_id}"
        ):
            raise Phase3H3H4FullFunctionalStreamError(
                f"pinned source changed: {pin_id}"
            )
        if pin_id in artifact_pins:
            artifact = read_artifact(
                path,
                expected_content_hash=_require_hash(
                    record["content_sha256"], f"artifact pin {pin_id}"
                ),
            )
            if artifact["artifact_type"] != record["artifact_type"]:
                raise Phase3H3H4FullFunctionalStreamError(
                    f"pinned artifact type changed: {pin_id}"
                )


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    expected_top = {
        "schema_version",
        "stage_id",
        "status",
        "scope",
        "source_pins",
        "read_boundary",
        "profile_contract",
        "affine_u_contract",
        "promoted_522_partition",
        "P_LSZ_graph_namespace",
        "execution",
        "formal_protocol",
        "formal_registry",
        "consumer_contract",
        "claim_boundary",
    }
    if set(spec) != expected_top:
        raise Phase3H3H4FullFunctionalStreamError("StageSpec top-level schema changed")
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["status"] not in {DRAFT_STATUS, BUILT_STATUS, REGISTERED_STATUS}
        or spec["scope"]
        != "answer_blind_full_H3_H4_four_profile_31_graph_affine_u_522_source_to_11MI_stream"
    ):
        raise Phase3H3H4FullFunctionalStreamError("StageSpec identity changed")
    serialized = json.dumps(spec, sort_keys=True)
    if FORBIDDEN_SUPERSEDED_MANIFEST_PREFIX in serialized:
        raise Phase3H3H4FullFunctionalStreamError(
            "superseded finite-candidate manifest was pinned or consumed"
        )
    _validate_source_pins(_mapping(spec["source_pins"], "source pins"))

    boundary = _mapping(spec["read_boundary"], "read boundary")
    if dict(boundary) != {
        "external_target_imported": False,
        "external_target_value_or_artifact_read": False,
        "finite_candidate_manifest_consumed": False,
        "superseded_finite_candidate_manifest_forbidden": True,
        "master_integrals_evaluated": False,
    }:
        raise Phase3H3H4FullFunctionalStreamError("read boundary changed")

    profiles = _mapping(spec["profile_contract"], "profile contract")
    expected_profiles = [
        {
            "profile_id": profile_id,
            "helicities": list(readiness.PROFILE_HELICITIES[profile_id]),
            "parity_swap": profile_id.endswith("parity_swap"),
        }
        for profile_id in PROFILE_ORDER
    ]
    if (
        profiles.get("ordered_profiles") != expected_profiles
        or profiles.get("profile_count") != PROFILE_COUNT
        or profiles.get("regular_graph_count_per_profile") != GRAPH_COUNT
        or profiles.get("lane_assignment")
        != {key: list(value) for key, value in LANE_ASSIGNMENT.items()}
    ):
        raise Phase3H3H4FullFunctionalStreamError("profile/lane contract changed")

    affine = _mapping(spec["affine_u_contract"], "affine-u contract")
    checks = _sequence(affine.get("finite_field_checks"), "finite-field checks")
    if (
        affine.get("exact_fit_state_counts") != [0, 1]
        or affine.get("independent_holdout_state_counts") != [2, 3]
        or affine.get("source_form") != "A_s+u*B_s"
        or affine.get("MI_form") != "A_m(d,x,y,z,a,b)+u*B_m(d,x,y,z,a,b)"
        or affine.get("formal_u_degree_cap") != 1
        or [record.get("state_count") for record in checks] != [0, 1, 2, 3]
        or len({record.get("prime") for record in checks}) != 4
        or any(len(record.get("coordinates_x_y_z_a_b", [])) != 5 for record in checks)
    ):
        raise Phase3H3H4FullFunctionalStreamError("affine-u contract changed")
    protocol_pin = spec["source_pins"]["validation_protocol_spec"]
    protocol = yaml.load(
        (ROOT / protocol_pin["path"]).read_text(encoding="utf-8"),
        Loader=_UniqueKeyLoader,
    )
    if (
        not isinstance(protocol, Mapping)
        or protocol.get("prime_selection", {}).get("selected", [])[:4]
        != [record["prime"] for record in checks]
        or protocol.get("freeze_order", {}).get(
            "candidate_Q_lift_map_or_BDK_target_result_used_to_select_any_prime_seed_or_label"
        )
        is not False
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "answer-blind finite-field validation protocol changed"
        )

    partition = _mapping(spec["promoted_522_partition"], "522 partition")
    if dict(partition) != {
        "formal_source_count": SOURCE_COUNT,
        "route_scaleless_count": SCALELESS_SOURCE_COUNT,
        "ordinary_count": ORDINARY_SOURCE_COUNT,
        "canonical_shifted_master_count": MASTER_COUNT,
        "ordered_exponents_sha256": COMBINED_EXPONENTS_SHA256,
        "route_scaleless_exponents_sha256": SCALELESS_EXPONENTS_SHA256,
        "ordinary_exponents_sha256": ORDINARY_EXPONENTS_SHA256,
        "route_scaleless_rows_bound_to_independent_witness": True,
        "ordinary_rows_summed_through_Kira_before_any_zero_test": True,
    }:
        raise Phase3H3H4FullFunctionalStreamError("522 partition contract changed")

    p_lsz = _mapping(spec["P_LSZ_graph_namespace"], "P_LSZ graph namespace")
    if dict(p_lsz) != {
        "domain_graph_count": 56,
        "regular_graph_count": REGULAR_GRAPH_COUNT,
        "formal_external_graph_count": FORMAL_P_LSZ_GRAPH_COUNT,
        "graphs_per_external_leg": 5,
        "formal_graph_ids_sha256": FORMAL_GRAPH_IDS_SHA256,
        "regular_graph_ids_sha256": REGULAR_GRAPH_IDS_SHA256,
        "acts_before_helicity_scalarization": True,
        "formal_graphs_called_scaleless_or_IBP_zero": False,
        "strictly_separate_from_296_source_exponent_namespace": True,
    }:
        raise Phase3H3H4FullFunctionalStreamError("P_LSZ namespace changed")

    execution = _mapping(spec["execution"], "execution")
    if dict(execution) != {
        "production_lane_count": 2,
        "profiles_per_lane": 2,
        "minimum_MemAvailable_bytes": MIN_AVAILABLE_MEMORY_BYTES,
        "maximum_SwapUsed_bytes": MAX_SWAP_USED_BYTES,
        "exclusive_against_H1_and_StageS_heavy_jobs": True,
        "bounded_master_cache_entries_per_endpoint": 2,
        "manifest_root_last": True,
        "fresh_replay_required": True,
    }:
        raise Phase3H3H4FullFunctionalStreamError("execution contract changed")

    formal = _mapping(spec["formal_protocol"], "formal protocol")
    if dict(formal) != {
        "artifact_root": "artifacts/phase3-h3-h4-full-functional-522-source-mi-stream",
        "create_once": True,
        "atomic_publish_file_and_parent_fsync": True,
        "lossless_polynomial_serialization": True,
        "sparse_payload_plus_522_ordered_component_hashes_is_lossless": True,
        "canonical_compact_sorted_JSON_UTF8_single_LF": True,
        "manifest_member_raw_sha256_and_size_bound": True,
        "unhashed_artifact_metadata_forbidden": True,
        "strong_root_directory_file_tree_enumeration": True,
        "symlink_special_extra_directory_extra_file_pyc_forbidden": True,
        "build_execution_identity_content_hashed": True,
        "fresh_replay_requires_distinct_real_OS_process": True,
        "manifest_root_last": True,
        "fresh_replay_zero_write_before_clean": True,
        "clean_replay_root_last": True,
        "public_replay_strong_tree_snapshot_zero_write": True,
    }:
        raise Phase3H3H4FullFunctionalStreamError("formal protocol changed")

    registry = _mapping(spec["formal_registry"], "formal registry")
    if set(registry) != {
        "registration_state",
        "build_authorized",
        "replay_authorized",
        "registered_manifest_sha256",
        "registered_clean_sha256",
        "registered_total_root_sha256",
    }:
        raise Phase3H3H4FullFunctionalStreamError("formal registry schema changed")
    state = registry["registration_state"]
    if state == "DRAFT_PENDING_BUILD":
        if (
            registry["build_authorized"] is not True
            or registry["replay_authorized"] is not False
            or registry["registered_manifest_sha256"] != "DRAFT_PENDING_BUILD"
            or registry["registered_clean_sha256"] != "DRAFT_PENDING_REPLAY"
            or registry["registered_total_root_sha256"] != "DRAFT_PENDING_REPLAY"
        ):
            raise Phase3H3H4FullFunctionalStreamError("draft registry changed")
    elif state == "BUILD_REGISTERED_REPLAY_PENDING":
        if (
            registry["build_authorized"] is not False
            or registry["replay_authorized"] is not True
            or not _is_sha256(registry["registered_manifest_sha256"])
            or registry["registered_clean_sha256"] != "DRAFT_PENDING_REPLAY"
            or registry["registered_total_root_sha256"] != "DRAFT_PENDING_REPLAY"
        ):
            raise Phase3H3H4FullFunctionalStreamError("replay registry changed")
    elif state == "REGISTERED":
        if (
            registry["build_authorized"] is not False
            or registry["replay_authorized"] is not False
            or not all(
                _is_sha256(registry[key])
                for key in (
                    "registered_manifest_sha256",
                    "registered_clean_sha256",
                    "registered_total_root_sha256",
                )
            )
        ):
            raise Phase3H3H4FullFunctionalStreamError("registered registry changed")
    else:
        raise Phase3H3H4FullFunctionalStreamError("unknown registration state")

    consumers = _mapping(spec["consumer_contract"], "consumer contract")
    expected_consumer_root = (
        registry["registered_total_root_sha256"]
        if spec["status"] == REGISTERED_STATUS
        else "DRAFT_PENDING_REPLAY"
    )
    if dict(consumers) != {
        "functional_residue_stage": {
            "full_normal_polarization_stream_root_sha256": expected_consumer_root,
            "functional_residue_gate_still_required": True,
        },
        "gauge_hard_gate_stage": {
            "full_normal_polarization_stream_root_sha256": expected_consumer_root,
            "functional_gauge_replacement_streams_still_required": 40,
        },
        "adjacent_factorization_stage": {
            "full_normal_polarization_stream_root_sha256": expected_consumer_root,
            "four_point_or_splitting_target_theorem_still_required": True,
        },
        "finite_candidate_or_postfreeze_target_stage": {
            "consumed_by_this_stage": False,
        },
    }:
        raise Phase3H3H4FullFunctionalStreamError("consumer contract changed")

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    if set(claim) != {
        "status",
        "full_four_profile_stream_implemented",
        "full_four_profile_stream_built",
        "fresh_replay_complete",
        "registered_for_residue_and_gauge_consumers",
        "route_scaleless_296_bound_separately",
        "ordinary_226_reduced_to_11MI",
        "P_LSZ_25_external_graphs_bound_separately",
        "residue_gate_executed",
        "gauge_replacement_gate_executed",
        "adjacent_factorization_gate_executed",
        "external_target_read",
        "scientific_full_numerator_certificate",
    }:
        raise Phase3H3H4FullFunctionalStreamError("claim schema changed")
    if (
        claim["status"] != spec["status"]
        or claim["full_four_profile_stream_implemented"] is not True
        or claim["route_scaleless_296_bound_separately"] is not True
        or claim["ordinary_226_reduced_to_11MI"] is not True
        or claim["P_LSZ_25_external_graphs_bound_separately"] is not True
        or any(
            claim[key] is not False
            for key in (
                "residue_gate_executed",
                "gauge_replacement_gate_executed",
                "adjacent_factorization_gate_executed",
                "external_target_read",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3H3H4FullFunctionalStreamError("claim boundary changed")
    expected_flags = {
        DRAFT_STATUS: (False, False, False),
        BUILT_STATUS: (True, False, False),
        REGISTERED_STATUS: (True, True, True),
    }[spec["status"]]
    actual_flags = (
        claim["full_four_profile_stream_built"],
        claim["fresh_replay_complete"],
        claim["registered_for_residue_and_gauge_consumers"],
    )
    if actual_flags != expected_flags:
        raise Phase3H3H4FullFunctionalStreamError("status/claim mismatch")


def load_stage_spec(path: Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H3H4FullFunctionalStreamError(
            f"cannot load full-functional StageSpec: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H3H4FullFunctionalStreamError("StageSpec must be a mapping")
    validate_stage_spec(value)
    return value


def static_import_audit() -> dict[str, Any]:
    """Reject candidate/target leaks in the new module and CLI source."""

    spec = yaml.load(
        DEFAULT_SPEC_PATH.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader
    )
    paths = [
        ROOT / spec["source_pins"][name]["path"] for name in ("module", "script")
    ]
    imported: set[str] = set()
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
    bad = sorted(
        module
        for module in imported
        if any(token.rsplit(".", 1)[-1] in module for token in FORBIDDEN_TARGET_MODULES)
    )
    if bad:
        raise Phase3H3H4FullFunctionalStreamError(
            f"forbidden target import in production path: {bad}"
        )
    return {
        "audited_paths": [str(path.relative_to(ROOT)) for path in paths],
        "forbidden_target_imports": [],
        "finite_candidate_manifest_imported": False,
    }


@dataclass(frozen=True)
class RuntimeGate:
    mem_available_bytes: int
    swap_used_bytes: int
    conflicting_processes: tuple[tuple[int, str], ...]
    passed: bool

    def payload(self) -> dict[str, Any]:
        return {
            "mem_available_bytes": self.mem_available_bytes,
            "minimum_mem_available_bytes": MIN_AVAILABLE_MEMORY_BYTES,
            "swap_used_bytes": self.swap_used_bytes,
            "maximum_swap_used_bytes": MAX_SWAP_USED_BYTES,
            "conflicting_processes": [
                {"pid": pid, "command": command}
                for pid, command in self.conflicting_processes
            ],
            "exclusive_against_H1_and_StageS_heavy_jobs": True,
            "passed": self.passed,
        }


def _read_meminfo(path: Path = Path("/proc/meminfo")) -> tuple[int, int]:
    values: dict[str, int] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, raw = line.split(":", 1)
        fields = raw.split()
        if fields:
            values[key] = int(fields[0]) * 1024
    required = {"MemAvailable", "SwapTotal", "SwapFree"}
    if not required <= set(values):
        raise Phase3H3H4FullFunctionalStreamError("/proc/meminfo schema changed")
    return values["MemAvailable"], values["SwapTotal"] - values["SwapFree"]


def _conflicting_processes(proc_root: Path = Path("/proc")) -> tuple[tuple[int, str], ...]:
    own_pid = os.getpid()
    records = []
    for entry in proc_root.iterdir():
        if not entry.name.isdigit() or int(entry.name) == own_pid:
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                "utf-8", "replace"
            )
        except OSError:
            continue
        if command and any(token in command for token in CONFLICT_PROCESS_TOKENS):
            records.append((int(entry.name), command.strip()))
    return tuple(sorted(records))


def production_runtime_gate(
    *,
    meminfo_path: Path = Path("/proc/meminfo"),
    proc_root: Path = Path("/proc"),
) -> RuntimeGate:
    available, swap_used = _read_meminfo(meminfo_path)
    conflicts = _conflicting_processes(proc_root)
    result = RuntimeGate(
        mem_available_bytes=available,
        swap_used_bytes=swap_used,
        conflicting_processes=conflicts,
        passed=(
            available >= MIN_AVAILABLE_MEMORY_BYTES
            and swap_used <= MAX_SWAP_USED_BYTES
            and not conflicts
        ),
    )
    if not result.passed:
        raise Phase3H3H4FullFunctionalStreamError(
            "96-GiB/exclusive production runtime gate failed: "
            + json.dumps(result.payload(), sort_keys=True)
        )
    return result


def _read_pinned_artifact(
    spec: Mapping[str, Any], pin_id: str
) -> dict[str, Any]:
    pin = spec["source_pins"][pin_id]
    artifact = read_artifact(
        ROOT / pin["path"], expected_content_hash=pin["content_sha256"]
    )
    if artifact["artifact_type"] != pin["artifact_type"]:
        raise Phase3H3H4FullFunctionalStreamError(
            f"pinned artifact type changed: {pin_id}"
        )
    return artifact


def audit_promoted_partition(spec: Mapping[str, Any]) -> dict[str, Any]:
    table = _read_pinned_artifact(spec, "promoted_522_table")
    rows = table["payload"].get("rows")
    bases = table["payload"].get("bases")
    coverage = table["payload"].get("source_coverage")
    if not isinstance(rows, list) or len(rows) != SOURCE_COUNT:
        raise Phase3H3H4FullFunctionalStreamError("promoted table shape changed")
    if not isinstance(bases, Mapping) or not isinstance(coverage, Mapping):
        raise Phase3H3H4FullFunctionalStreamError("promoted table metadata changed")
    if (
        [row.get("source_ordinal") for row in rows] != list(range(SOURCE_COUNT))
        or len(bases.get("shifted_master_ids", [])) != MASTER_COUNT
        or list(bases["shifted_master_ids"]) != list(MASTER_IDS)
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "promoted row order or master basis changed"
        )
    indices = [list(row.get("indices", ())) for row in rows]
    scaleless = [row["indices"] for row in rows if row.get("symbolic_zero") is True]
    ordinary = [row["indices"] for row in rows if row.get("symbolic_zero") is False]
    if (
        any(len(item) != 5 for item in indices)
        or len({tuple(item) for item in indices}) != SOURCE_COUNT
        or len(scaleless) != SCALELESS_SOURCE_COUNT
        or len(ordinary) != ORDINARY_SOURCE_COUNT
        or canonical_json_hash(indices) != COMBINED_EXPONENTS_SHA256
        or canonical_json_hash(scaleless) != SCALELESS_EXPONENTS_SHA256
        or canonical_json_hash(ordinary) != ORDINARY_EXPONENTS_SHA256
        or coverage.get("source_count") != SOURCE_COUNT
        or coverage.get("symbolic_zero_count") != SCALELESS_SOURCE_COUNT
        or coverage.get("ordinary_nonzero_count") != ORDINARY_SOURCE_COUNT
    ):
        raise Phase3H3H4FullFunctionalStreamError("522=296+226 partition changed")
    for row in rows:
        terms = row.get("shifted_terms")
        if not isinstance(terms, list):
            raise Phase3H3H4FullFunctionalStreamError("shifted term schema changed")
        if row["symbolic_zero"] and terms:
            raise Phase3H3H4FullFunctionalStreamError(
                "route-scaleless row acquired an ordinary MI rule"
            )
        if not row["symbolic_zero"] and not terms:
            raise Phase3H3H4FullFunctionalStreamError(
                "ordinary row lost its shifted MI rule"
            )

    route = _read_pinned_artifact(spec, "route_scaleless_witness")
    route_payload = route["payload"]
    if (
        route_payload.get("actual_row_count") != SCALELESS_SOURCE_COUNT
        or route_payload.get("actual_rows_sha256") != SCALELESS_EXPONENTS_SHA256
        or route_payload.get("all_296_independently_dimreg_scaleless_zero") is not True
        or route_payload.get("formal_external_graphs_called_scaleless_or_IBP_zero")
        is not False
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "independent 296 route-scaleless witness changed"
        )
    core = {
        "promoted_table_sha256": table["content_hash"],
        "source_count": SOURCE_COUNT,
        "route_scaleless_count": SCALELESS_SOURCE_COUNT,
        "ordinary_count": ORDINARY_SOURCE_COUNT,
        "shifted_master_count": MASTER_COUNT,
        "ordered_exponents_sha256": COMBINED_EXPONENTS_SHA256,
        "route_scaleless_exponents_sha256": SCALELESS_EXPONENTS_SHA256,
        "ordinary_exponents_sha256": ORDINARY_EXPONENTS_SHA256,
        "independent_route_scaleless_witness_sha256": route["content_hash"],
        "ordinary_rows_summed_through_Kira": True,
    }
    return {**core, "partition_audit_sha256": canonical_json_hash(core)}


def audit_P_LSZ_graph_namespace(spec: Mapping[str, Any]) -> dict[str, Any]:
    graph = _read_pinned_artifact(spec, "P_LSZ_graph_audit")
    payload = graph["payload"]
    formal_records = payload.get("formal_graph_records")
    regular_records = payload.get("regular_graph_records")
    per_leg = payload.get("kernel_graphs_by_external_leg")
    if not all(isinstance(value, list) for value in (formal_records, regular_records, per_leg)):
        raise Phase3H3H4FullFunctionalStreamError("P_LSZ graph audit schema changed")
    formal_ids = sorted(record["graph_id"] for record in formal_records)
    regular_ids = sorted(record[0] for record in regular_records)
    if (
        payload.get("P_LSZ_domain_dimension") != 56
        or payload.get("P_LSZ_rank") != REGULAR_GRAPH_COUNT
        or payload.get("P_LSZ_kernel_dimension") != FORMAL_P_LSZ_GRAPH_COUNT
        or len(formal_ids) != FORMAL_P_LSZ_GRAPH_COUNT
        or len(regular_ids) != REGULAR_GRAPH_COUNT
        or canonical_json_hash(formal_ids) != FORMAL_GRAPH_IDS_SHA256
        or canonical_json_hash(regular_ids) != REGULAR_GRAPH_IDS_SHA256
        or set(formal_ids) & set(regular_ids)
        or len(per_leg) != 5
        or any(record.get("kernel_graph_count") != 5 for record in per_leg)
        or payload.get(
            "formal_external_bubbles_called_scaleless_IBP_or_integration_zero"
        )
        is not False
    ):
        raise Phase3H3H4FullFunctionalStreamError("P_LSZ graph namespace changed")
    core = {
        "P_LSZ_graph_audit_sha256": graph["content_hash"],
        "domain_graph_count": 56,
        "regular_graph_count": REGULAR_GRAPH_COUNT,
        "formal_external_graph_count": FORMAL_P_LSZ_GRAPH_COUNT,
        "formal_graph_ids_sha256": FORMAL_GRAPH_IDS_SHA256,
        "regular_graph_ids_sha256": REGULAR_GRAPH_IDS_SHA256,
        "formal_graphs_removed_before_helicity_scalarization": True,
        "formal_graphs_called_scaleless_or_IBP_zero": False,
        "source_exponent_and_graph_id_namespaces_strictly_separate": True,
        "regular_graph_ids": regular_ids,
    }
    return {**core, "P_LSZ_namespace_audit_sha256": canonical_json_hash(core)}


@dataclass(frozen=True)
class Pulled522Term:
    target_master: str
    numerator: fmpq_mpoly
    denominator: fmpq_mpoly
    raw_numerator: str
    raw_denominator: str


class Promoted522KiraTable:
    """Lazy exact pullback of the promoted 522-row shifted-basis table."""

    def __init__(self, spec: Mapping[str, Any]) -> None:
        audit_promoted_partition(spec)
        artifact = _read_pinned_artifact(spec, "promoted_522_table")
        payload = artifact["payload"]
        self.content_hash = artifact["content_hash"]
        self.rows = tuple(payload["rows"])
        self.master_ids = tuple(payload["bases"]["shifted_master_ids"])
        self.by_indices = {tuple(row["indices"]): row for row in self.rows}
        self.ordinal_by_indices = {
            tuple(row["indices"]): int(row["source_ordinal"]) for row in self.rows
        }
        if len(self.by_indices) != SOURCE_COUNT:
            raise Phase3H3H4FullFunctionalStreamError("522 index map changed")
        self.invariant_context = fmpq_mpoly_ctx.get(
            ("d", "s12", "s23", "s34", "s45", "s51")
        )
        self.output_context = fmpq_mpoly_ctx.get(("d", "x", "y", "z", "a", "b"))
        d, *_ = self.output_context.gens()
        profile = readiness._build_profile_context("H3_positive")
        invariants = tuple(
            source_core._lift_chart_polynomial(
                source_core._convert_chart_polynomial(profile, polynomial),
                self.output_context,
            )
            for polynomial in readiness._adjacent_invariants(profile)
        )
        self.substitution = (d, *invariants)
        self._coefficient_cache: dict[
            tuple[str, str], tuple[fmpq_mpoly, fmpq_mpoly]
        ] = {}
        self._row_cache: dict[tuple[int, ...], tuple[Pulled522Term, ...]] = {}

    def _pull(self, payload: Mapping[str, Any]) -> tuple[fmpq_mpoly, fmpq_mpoly]:
        numerator_text = str(payload.get("numerator", ""))
        denominator_text = str(payload.get("denominator", ""))
        if not numerator_text or not denominator_text:
            raise Phase3H3H4FullFunctionalStreamError(
                "promoted coefficient lost numerator/denominator text"
            )
        key = (numerator_text, denominator_text)
        cached = self._coefficient_cache.get(key)
        if cached is None:
            raw_num = source_core._parse_flint_polynomial(
                numerator_text, self.invariant_context
            )
            raw_den = source_core._parse_flint_polynomial(
                denominator_text, self.invariant_context
            )
            num = raw_num.compose(*self.substitution)
            den = raw_den.compose(*self.substitution)
            if not den:
                raise Phase3H3H4FullFunctionalStreamError(
                    "pulled Kira denominator vanished identically"
                )
            cached = (num, den)
            self._coefficient_cache[key] = cached
        return cached

    def row(self, indices: Sequence[int]) -> tuple[Pulled522Term, ...]:
        key = tuple(int(value) for value in indices)
        if key not in self.by_indices:
            raise Phase3H3H4FullFunctionalStreamError(
                f"functional source left promoted 522 inventory: {key}"
            )
        if key not in self._row_cache:
            raw = self.by_indices[key]
            if raw["symbolic_zero"]:
                terms: tuple[Pulled522Term, ...] = ()
            else:
                built = []
                for term in raw["shifted_terms"]:
                    target = term["target_master"]
                    if target not in self.master_ids:
                        raise Phase3H3H4FullFunctionalStreamError(
                            "promoted row left canonical 11MI basis"
                        )
                    numerator, denominator = self._pull(term["coefficient"])
                    built.append(
                        Pulled522Term(
                            target_master=target,
                            numerator=numerator,
                            denominator=denominator,
                            raw_numerator=str(term["coefficient"]["numerator"]),
                            raw_denominator=str(term["coefficient"]["denominator"]),
                        )
                    )
                terms = tuple(built)
            self._row_cache[key] = terms
        return self._row_cache[key]

    def lightweight_audit(self) -> dict[str, Any]:
        expression_pairs = [
            [numerator, denominator]
            for numerator, denominator in sorted(
                {
                    (
                        str(term["coefficient"]["numerator"]),
                        str(term["coefficient"]["denominator"]),
                    )
                    for row in self.rows
                    for term in row["shifted_terms"]
                }
            )
        ]
        core = {
            "table_sha256": self.content_hash,
            "source_count": len(self.rows),
            "route_scaleless_count": sum(row["symbolic_zero"] for row in self.rows),
            "ordinary_count": sum(not row["symbolic_zero"] for row in self.rows),
            "canonical_master_ids": list(self.master_ids),
            "unique_coefficient_pair_count": len(expression_pairs),
            "unique_coefficient_pairs_sha256": canonical_json_hash(expression_pairs),
            "chart_pullback_deferred_until_row_consumption": True,
        }
        return {**core, "promoted_reader_audit_sha256": canonical_json_hash(core)}


def run_lightweight_audit(spec_path: Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    """Validate code/pins/contracts without opening any graph extraction."""

    before_targets = [name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules]
    if before_targets:
        raise Phase3H3H4FullFunctionalStreamError(
            f"target module loaded before audit: {before_targets}"
        )
    spec = load_stage_spec(spec_path)
    imports = static_import_audit()
    partition = audit_promoted_partition(spec)
    p_lsz = audit_P_LSZ_graph_namespace(spec)
    table = Promoted522KiraTable(spec).lightweight_audit()
    after_targets = [name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules]
    if after_targets:
        raise Phase3H3H4FullFunctionalStreamError(
            f"target module loaded during audit: {after_targets}"
        )
    core = {
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
        "partition_audit_sha256": partition["partition_audit_sha256"],
        "P_LSZ_namespace_audit_sha256": p_lsz["P_LSZ_namespace_audit_sha256"],
        "promoted_reader_audit_sha256": table["promoted_reader_audit_sha256"],
        "forbidden_target_import_count": 0,
        "finite_candidate_manifest_consumed": False,
        "graph_extraction_started": False,
        "formal_artifact_written": False,
    }
    return {
        **core,
        "lightweight_audit_sha256": canonical_json_hash(core),
        "partition": partition,
        "P_LSZ": p_lsz,
        "reader": table,
        "import_audit": imports,
    }


@dataclass(frozen=True)
class AffineSourceWeight:
    numerator_intercept: fmpq_mpoly
    numerator_slope: fmpq_mpoly
    denominator: fmpq_mpoly

    def __post_init__(self) -> None:
        context = self.denominator.context()
        if (
            self.numerator_intercept.context() != context
            or self.numerator_slope.context() != context
            or not self.denominator
        ):
            raise Phase3H3H4FullFunctionalStreamError(
                "invalid affine source-weight context or denominator"
            )

    def at(self, state_count: int) -> source_core.RawSourceWeight:
        if type(state_count) is not int:
            raise Phase3H3H4FullFunctionalStreamError("state count must be integral")
        return source_core.RawSourceWeight(
            self.numerator_intercept + state_count * self.numerator_slope,
            self.denominator,
        )

    def evaluate_mod(
        self, coordinates: Sequence[int], prime: int, state_count: int
    ) -> int:
        weight = self.at(state_count)
        if not weight.numerator:
            return 0
        return weight.evaluate_mod(coordinates, prime)

    def payload(self) -> dict[str, Any]:
        return {
            "numerator_intercept": _poly_text(self.numerator_intercept),
            "numerator_slope": _poly_text(self.numerator_slope),
            "denominator": _poly_text(self.denominator),
            "formal_u_degree": 0 if not self.numerator_slope else 1,
        }


@dataclass(frozen=True)
class AffineGraphResult:
    profile_id: str
    graph_id: str
    graph_ordinal: int
    color_coefficient: int
    symmetry_factor: str
    loop_map: tuple[Any, ...]
    denominator_indices: tuple[int, ...]
    tree_count: int
    descendant_count: int
    endpoint_numerator_term_counts: tuple[int, int]
    source_weights: Mapping[tuple[int, ...], AffineSourceWeight]
    wall_seconds: float
    process_maxrss_kib: int


class FunctionalAffineGraphExtractor:
    """Two exact endpoint extractors sharing one four-profile chart contract."""

    def __init__(self, profile_id: str, *, cache_entries: int = 2) -> None:
        if profile_id not in PROFILE_ORDER:
            raise Phase3H3H4FullFunctionalStreamError(
                f"unknown functional profile: {profile_id}"
            )
        self.profile_id = profile_id
        self.endpoint0 = readiness.FunctionalProbeExtractor(
            profile_id, state_count=0, cache_entries=cache_entries
        )
        self.endpoint1 = readiness.FunctionalProbeExtractor(
            profile_id, state_count=1, cache_entries=cache_entries
        )
        left = self.endpoint0.regular_graph_ids()
        right = self.endpoint1.regular_graph_ids()
        if left != right or len(left) != GRAPH_COUNT:
            raise Phase3H3H4FullFunctionalStreamError(
                "endpoint regular graph inventory changed"
            )
        self.graph_ids = left

    def extract(
        self,
        graph_id: str,
        graph_ordinal: int,
        *,
        interrupt_check: Callable[[], bool] | None = None,
    ) -> AffineGraphResult:
        started = perf_counter()
        left = self.endpoint0.extract(graph_id, interrupt_check=interrupt_check)
        right = self.endpoint1.extract(graph_id, interrupt_check=interrupt_check)
        metadata_left = (
            left.color_coefficient,
            left.symmetry_factor,
            left.loop_map,
            left.denominator_indices,
            left.tree_count,
            left.descendant_count,
        )
        metadata_right = (
            right.color_coefficient,
            right.symmetry_factor,
            right.loop_map,
            right.denominator_indices,
            right.tree_count,
            right.descendant_count,
        )
        if metadata_left != metadata_right:
            raise Phase3H3H4FullFunctionalStreamError(
                "graph metadata changed between u=0 and u=1"
            )
        support = sorted(set(left.source_weights) | set(right.source_weights))
        weights: dict[tuple[int, ...], AffineSourceWeight] = {}
        for indices in support:
            endpoint0 = left.source_weights.get(indices)
            endpoint1 = right.source_weights.get(indices)
            representative = endpoint0 if endpoint0 is not None else endpoint1
            assert representative is not None
            denominator = representative.denominator
            if endpoint0 is not None and endpoint0.denominator != denominator:
                raise Phase3H3H4FullFunctionalStreamError(
                    "u=0 graph source has mixed denominators"
                )
            if endpoint1 is not None and endpoint1.denominator != denominator:
                raise Phase3H3H4FullFunctionalStreamError(
                    "endpoint graph denominators changed with u"
                )
            zero = denominator.context().constant(0)
            intercept = endpoint0.numerator if endpoint0 is not None else zero
            endpoint_one = endpoint1.numerator if endpoint1 is not None else zero
            slope = endpoint_one - intercept
            if intercept or slope:
                weights[indices] = AffineSourceWeight(intercept, slope, denominator)
        return AffineGraphResult(
            profile_id=self.profile_id,
            graph_id=graph_id,
            graph_ordinal=graph_ordinal,
            color_coefficient=left.color_coefficient,
            symmetry_factor=left.symmetry_factor,
            loop_map=tuple(left.loop_map),
            denominator_indices=tuple(left.denominator_indices),
            tree_count=left.tree_count,
            descendant_count=left.descendant_count,
            endpoint_numerator_term_counts=(
                left.numerator_term_count,
                right.numerator_term_count,
            ),
            source_weights=dict(sorted(weights.items())),
            wall_seconds=perf_counter() - started,
            process_maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        )


def _numeric_profile_graph_sources(
    profile_id: str,
    graph_ids: Sequence[str],
    *,
    state_count: int,
    prime: int,
    coordinates: Sequence[int],
) -> dict[str, dict[tuple[int, ...], int]]:
    """Compute one full finite-field snapshot, then split it into 31 graphs."""

    point = source_core._chart_point(
        prime, coordinates, parity_swap=profile_id.endswith("parity_swap")
    )
    point_payload = point.as_payload()
    point_payload["point_id"] = (
        f"phase3-h3-h4-full-functional-{profile_id}-u{state_count}"
    )
    assembly = read_artifact(source_core.DEFAULT_ASSEMBLY_PATH)
    snapshot = numeric_family._compute_point_u_snapshot(
        (
            point_payload,
            state_count,
            {
                "helicities": list(readiness.PROFILE_HELICITIES[profile_id]),
                "reference_offset": 1,
                "canonical_word": [1, 2, 3, 4, 5],
                "emitted_ring_id": "R_12345",
            },
            assembly,
            build_graph_color_registry(),
        )
    )
    output = {}
    normalization = pow(point.square_root_two, 5, prime)
    for graph_id in graph_ids:
        metadata = snapshot["graph_metadata"].get(graph_id)
        terms = snapshot["graph_polynomials"].get(graph_id)
        if metadata is None or terms is None:
            raise Phase3H3H4FullFunctionalStreamError(
                "numeric snapshot lost a regular graph"
            )
        polynomial = FFPolynomial(prime=prime, terms=tuple(terms))
        raw = divide_by_squarefree_denominators(
            polynomial,
            metadata["denominator_indices_Y1_to_Y5_zero_based"],
            prefactor=metadata["tree_and_color_prefactor_mod_prime"],
        )
        output[graph_id] = {
            exponent: coefficient * normalization % prime
            for exponent, coefficient in raw.items()
            if coefficient * normalization % prime
        }
    return output


def _affine_graph_mod_values(
    graph: AffineGraphResult,
    *,
    state_count: int,
    prime: int,
    coordinates: Sequence[int],
) -> dict[tuple[int, ...], int]:
    values = {}
    for indices, weight in graph.source_weights.items():
        value = weight.evaluate_mod(coordinates, prime, state_count)
        if value:
            values[indices] = value
    return values


def _graph_vector_payload(
    graph: AffineGraphResult, table: Promoted522KiraTable
) -> dict[str, Any]:
    actual_support = set(graph.source_weights)
    outside = sorted(actual_support - set(table.by_indices))
    if outside:
        raise Phase3H3H4FullFunctionalStreamError(
            f"functional graph left promoted 522 support: {outside[0]}"
        )
    nonzero = []
    ordered_hashes = []
    scaleless_nonzero = 0
    ordinary_nonzero = 0
    for row in table.rows:
        ordinal = int(row["source_ordinal"])
        indices = tuple(row["indices"])
        weight = graph.source_weights.get(indices)
        component = {
            "source_ordinal": ordinal,
            "indices": list(indices),
            "coefficient": weight.payload() if weight is not None else None,
        }
        ordered_hashes.append(canonical_json_hash(component))
        if weight is not None:
            nonzero.append(component)
            if row["symbolic_zero"]:
                scaleless_nonzero += 1
            else:
                ordinary_nonzero += 1
    core = {
        "profile_id": graph.profile_id,
        "graph_ordinal": graph.graph_ordinal,
        "graph_id": graph.graph_id,
        "color_coefficient": graph.color_coefficient,
        "symmetry_factor": graph.symmetry_factor,
        "loop_map": [int(graph.loop_map[0]), list(graph.loop_map[1])],
        "denominator_indices": list(graph.denominator_indices),
        "tree_count": graph.tree_count,
        "descendant_count": graph.descendant_count,
        "endpoint_numerator_term_counts": list(graph.endpoint_numerator_term_counts),
        "exact_fit_state_counts": [0, 1],
        "formal_u_degree_cap": 1,
        "formal_source_count": SOURCE_COUNT,
        "actual_support_formed_before_522_lookup": True,
        "actual_support_count": len(actual_support),
        "outside_522_support_count": 0,
        "route_scaleless_nonzero_source_count": scaleless_nonzero,
        "ordinary_nonzero_source_count": ordinary_nonzero,
        "explicit_zero_fill_count": SOURCE_COUNT - len(nonzero),
        "nonzero_components": nonzero,
        "ordered_component_hashes_sha256": canonical_json_hash(ordered_hashes),
        "lossless_sparse_plus_ordered_hashes": True,
    }
    return {**core, "graph_source_root_sha256": canonical_json_hash(core)}


class FunctionalProfileAccumulator:
    """Deterministic factored sums for one profile's source and 11MI maps."""

    def __init__(self, profile_id: str, table: Promoted522KiraTable) -> None:
        self.profile_id = profile_id
        self.table = table
        self.source_buckets: dict[tuple[int, str], list[Any]] = {}
        self.mi_buckets: dict[tuple[str, str, str], list[Any]] = {}
        self.graph_ids: list[str] = []
        self.source_contribution_count = 0
        self.kira_product_term_count = 0
        self.actual_support: set[tuple[int, ...]] = set()

    def add_graph(self, graph: AffineGraphResult) -> None:
        if graph.profile_id != self.profile_id or graph.graph_id in self.graph_ids:
            raise Phase3H3H4FullFunctionalStreamError(
                "profile accumulator graph identity changed"
            )
        self.graph_ids.append(graph.graph_id)
        for indices, weight in graph.source_weights.items():
            ordinal = self.table.ordinal_by_indices.get(indices)
            if ordinal is None:
                raise Phase3H3H4FullFunctionalStreamError(
                    "actual support reached Kira before 522 containment"
                )
            self.actual_support.add(indices)
            self.source_contribution_count += 1
            denominator_key = _poly_text(weight.denominator)
            source_key = (ordinal, denominator_key)
            bucket = self.source_buckets.get(source_key)
            if bucket is None:
                self.source_buckets[source_key] = [
                    weight.numerator_intercept,
                    weight.numerator_slope,
                    weight.denominator,
                    {graph.graph_id},
                    1,
                ]
            else:
                if bucket[2] != weight.denominator:
                    raise Phase3H3H4FullFunctionalStreamError(
                        "source denominator serialization collision"
                    )
                bucket[0] += weight.numerator_intercept
                bucket[1] += weight.numerator_slope
                bucket[3].add(graph.graph_id)
                bucket[4] += 1

            row = self.table.rows[ordinal]
            if row["symbolic_zero"]:
                if self.table.row(indices):
                    raise Phase3H3H4FullFunctionalStreamError(
                        "route-scaleless source was reduced as ordinary"
                    )
                continue
            lifted_intercept = source_core._lift_chart_polynomial(
                weight.numerator_intercept, self.table.output_context
            )
            lifted_slope = source_core._lift_chart_polynomial(
                weight.numerator_slope, self.table.output_context
            )
            lifted_source_denominator = source_core._lift_chart_polynomial(
                weight.denominator, self.table.output_context
            )
            for term in self.table.row(indices):
                kira_denominator_key = _poly_text(term.denominator)
                mi_key = (
                    term.target_master,
                    _poly_text(lifted_source_denominator),
                    kira_denominator_key,
                )
                mi_bucket = self.mi_buckets.get(mi_key)
                intercept = lifted_intercept * term.numerator
                slope = lifted_slope * term.numerator
                if mi_bucket is None:
                    self.mi_buckets[mi_key] = [
                        intercept,
                        slope,
                        lifted_source_denominator,
                        term.denominator,
                        {graph.graph_id},
                        {ordinal},
                        1,
                    ]
                else:
                    if (
                        mi_bucket[2] != lifted_source_denominator
                        or mi_bucket[3] != term.denominator
                    ):
                        raise Phase3H3H4FullFunctionalStreamError(
                            "MI denominator serialization collision"
                        )
                    mi_bucket[0] += intercept
                    mi_bucket[1] += slope
                    mi_bucket[4].add(graph.graph_id)
                    mi_bucket[5].add(ordinal)
                    mi_bucket[6] += 1
                self.kira_product_term_count += 1

    def source_payload(self) -> dict[str, Any]:
        records_by_ordinal: dict[int, list[dict[str, Any]]] = {}
        for (ordinal, _denominator_key), bucket in sorted(self.source_buckets.items()):
            intercept, slope, denominator, graph_ids, count = bucket
            if not intercept and not slope:
                continue
            records_by_ordinal.setdefault(ordinal, []).append(
                {
                    "denominator": _poly_text(denominator),
                    "numerator_intercept": _poly_text(intercept),
                    "numerator_slope": _poly_text(slope),
                    "formal_u_degree": 0 if not slope else 1,
                    "graph_ids": sorted(graph_ids),
                    "contribution_count": count,
                }
            )
        components = []
        ordered_hashes = []
        scaleless_nonzero = 0
        ordinary_nonzero = 0
        for row in self.table.rows:
            ordinal = row["source_ordinal"]
            component = {
                "source_ordinal": ordinal,
                "indices": list(row["indices"]),
                "route_scaleless": bool(row["symbolic_zero"]),
                "factored_affine_buckets": records_by_ordinal.get(ordinal, []),
            }
            ordered_hashes.append(canonical_json_hash(component))
            if component["factored_affine_buckets"]:
                components.append(component)
                if row["symbolic_zero"]:
                    scaleless_nonzero += 1
                else:
                    ordinary_nonzero += 1
        core = {
            "profile_id": self.profile_id,
            "helicities": list(readiness.PROFILE_HELICITIES[self.profile_id]),
            "parity_swap": self.profile_id.endswith("parity_swap"),
            "graph_count": len(self.graph_ids),
            "graph_ids_sha256": canonical_json_hash(self.graph_ids),
            "formal_source_count": SOURCE_COUNT,
            "route_scaleless_slot_count": SCALELESS_SOURCE_COUNT,
            "ordinary_slot_count": ORDINARY_SOURCE_COUNT,
            "actual_source_support_count_before_522_lookup": len(self.actual_support),
            "source_contribution_count": self.source_contribution_count,
            "route_scaleless_nonzero_component_count": scaleless_nonzero,
            "ordinary_nonzero_component_count": ordinary_nonzero,
            "explicit_zero_component_count": SOURCE_COUNT - len(components),
            "nonzero_components": components,
            "ordered_component_hashes_sha256": canonical_json_hash(ordered_hashes),
            "exact_affine_u": True,
            "lossless_factored_denominator_transport": True,
        }
        return {**core, "profile_source_root_sha256": canonical_json_hash(core)}

    def mi_payload(self) -> dict[str, Any]:
        grouped: dict[str, list[dict[str, Any]]] = {
            master: [] for master in self.table.master_ids
        }
        for (master, _source_key, _kira_key), bucket in sorted(self.mi_buckets.items()):
            intercept, slope, source_den, kira_den, graph_ids, ordinals, count = bucket
            if not intercept and not slope:
                continue
            grouped[master].append(
                {
                    "source_denominator": _poly_text(source_den),
                    "Kira_denominator": _poly_text(kira_den),
                    "numerator_intercept": _poly_text(intercept),
                    "numerator_slope": _poly_text(slope),
                    "formal_u_degree": 0 if not slope else 1,
                    "graph_ids": sorted(graph_ids),
                    "source_ordinals": sorted(ordinals),
                    "contribution_count": count,
                }
            )
        master_components = [
            {"master_id": master, "factored_affine_buckets": grouped[master]}
            for master in self.table.master_ids
        ]
        core = {
            "profile_id": self.profile_id,
            "canonical_shifted_master_ids": list(self.table.master_ids),
            "canonical_shifted_master_count": MASTER_COUNT,
            "ordinary_source_slot_count_reduced": ORDINARY_SOURCE_COUNT,
            "route_scaleless_source_slot_count_not_sent_to_Kira": SCALELESS_SOURCE_COUNT,
            "Kira_product_term_count": self.kira_product_term_count,
            "master_components": master_components,
            "ordered_master_component_hashes_sha256": canonical_json_hash(
                [canonical_json_hash(component) for component in master_components]
            ),
            "ordinary_sources_summed_before_any_zero_test": True,
            "exact_affine_u": True,
            "lossless_two_denominator_layer_transport": True,
            "master_integrals_evaluated": False,
        }
        return {**core, "profile_MI_root_sha256": canonical_json_hash(core)}


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    artifact_type = str(artifact["artifact_type"])
    content_hash = _require_hash(artifact["content_hash"], "artifact content hash")
    if (
        not artifact_type
        or PurePosixPath(artifact_type).parts != (artifact_type,)
        or artifact_type in {".", ".."}
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "artifact type is not a single safe path component"
        )
    return root / artifact_type / f"{content_hash}.json"


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    if set(artifact) != _FORMAL_ENVELOPE_KEYS:
        raise Phase3H3H4FullFunctionalStreamError(
            "formal artifact envelope contains unhashed metadata or unknown fields"
        )
    return canonical_json_bytes(dict(artifact)) + b"\n"


def _capture_process_identity(operation: str) -> ProcessExecutionIdentity:
    """Capture non-injectable Linux process, entry-point and Python identity."""

    if operation not in {"formal_build", "fresh_replay"}:
        raise Phase3H3H4FullFunctionalStreamError(
            "unknown formal execution identity operation"
        )
    pid = os.getpid()
    try:
        raw_stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        close_paren = raw_stat.rfind(")")
        if close_paren < 0:
            raise ValueError("missing /proc stat command terminator")
        tail = raw_stat[close_paren + 2 :].split()
        start_ticks = int(tail[19])
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="ascii"
        ).strip()
        observed_cmdline = Path("/proc/self/cmdline").read_bytes()
        executable_target = os.readlink("/proc/self/exe")
        executable_path = Path(executable_target).resolve(strict=True)
        executable_stat = executable_path.stat()
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise Phase3H3H4FullFunctionalStreamError(
            f"cannot capture real Linux process identity: {exc}"
        ) from exc
    if (
        pid <= 0
        or start_ticks < 0
        or not boot_id
        or not stat_module.S_ISREG(executable_stat.st_mode)
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "captured Linux process identity is incomplete"
        )
    return ProcessExecutionIdentity(
        pid=pid,
        boot_id=boot_id,
        process_start_ticks=start_ticks,
        entry_module=_ENTRY_MODULE,
        entry_cli=_ENTRY_CLI,
        operation=operation,
        observed_cmdline_raw_sha256=sha256(observed_cmdline).hexdigest(),
        observed_cmdline_size_bytes=len(observed_cmdline),
        python_executable_path=str(executable_path),
        python_executable_raw_sha256=_raw_sha256(executable_path),
        python_executable_size_bytes=executable_stat.st_size,
    )


def _validate_process_identity(
    value: Any, label: str, *, expected_operation: str
) -> ProcessExecutionIdentity:
    record = _mapping(value, label)
    expected = {
        "pid",
        "boot_id",
        "process_start_ticks",
        "entry_module",
        "entry_cli",
        "operation",
        "observed_cmdline_raw_sha256",
        "observed_cmdline_size_bytes",
        "python_executable_path",
        "python_executable_raw_sha256",
        "python_executable_size_bytes",
    }
    if set(record) != expected:
        raise Phase3H3H4FullFunctionalStreamError(f"{label} schema changed")
    path = Path(str(record["python_executable_path"]))
    try:
        executable_stat = path.stat()
    except OSError as exc:
        raise Phase3H3H4FullFunctionalStreamError(
            f"{label} Python executable is unavailable: {exc}"
        ) from exc
    if (
        type(record["pid"]) is not int
        or record["pid"] <= 0
        or not isinstance(record["boot_id"], str)
        or not record["boot_id"]
        or type(record["process_start_ticks"]) is not int
        or record["process_start_ticks"] < 0
        or record["entry_module"] != _ENTRY_MODULE
        or record["entry_cli"] != _ENTRY_CLI
        or record["operation"] != expected_operation
        or not _is_sha256(record["observed_cmdline_raw_sha256"])
        or type(record["observed_cmdline_size_bytes"]) is not int
        or record["observed_cmdline_size_bytes"] <= 0
        or not path.is_absolute()
        or not stat_module.S_ISREG(executable_stat.st_mode)
        or record["python_executable_size_bytes"] != executable_stat.st_size
        or _raw_sha256(path)
        != _require_hash(
            record["python_executable_raw_sha256"],
            f"{label} Python executable raw hash",
        )
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            f"{label} is not the registered real process/entry/executable identity"
        )
    return ProcessExecutionIdentity(**dict(record))


def _kernel_identity(identity: ProcessExecutionIdentity) -> tuple[str, int, int]:
    return (identity.boot_id, identity.pid, identity.process_start_ticks)


def _make_build_execution_identity(science_hash: str) -> dict[str, Any]:
    identity = _capture_process_identity("formal_build")
    entry = {
        "entry_module": identity.entry_module,
        "entry_cli": identity.entry_cli,
        "operation": identity.operation,
    }
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "execution_role": "formal_build_prefix_creator",
        "process_identity": asdict(identity),
        "canonical_entry_sha256": canonical_json_hash(entry),
        "captured_from_linux_procfs": True,
        "python_executable_content_verified": True,
    }
    return make_artifact(
        artifact_type=BUILD_EXECUTION_IDENTITY_TYPE,
        spec_hash=science_hash,
        payload={**core, "execution_identity_sha256": canonical_json_hash(core)},
    )


def _validate_build_execution_identity(
    artifact: Mapping[str, Any], *, science_hash: str
) -> ProcessExecutionIdentity:
    try:
        verify_artifact(artifact)
    except ArtifactValidationError as exc:
        raise Phase3H3H4FullFunctionalStreamError(
            f"build execution identity envelope changed: {exc}"
        ) from exc
    if set(artifact) != _FORMAL_ENVELOPE_KEYS:
        raise Phase3H3H4FullFunctionalStreamError(
            "build execution identity contains unhashed metadata"
        )
    payload = _mapping(artifact["payload"], "build execution identity payload")
    expected = {
        "schema_version",
        "stage_id",
        "execution_role",
        "process_identity",
        "canonical_entry_sha256",
        "captured_from_linux_procfs",
        "python_executable_content_verified",
        "execution_identity_sha256",
    }
    if set(payload) != expected:
        raise Phase3H3H4FullFunctionalStreamError(
            "build execution identity payload schema changed"
        )
    identity = _validate_process_identity(
        payload["process_identity"],
        "build process identity",
        expected_operation="formal_build",
    )
    entry = {
        "entry_module": identity.entry_module,
        "entry_cli": identity.entry_cli,
        "operation": identity.operation,
    }
    core = {
        key: value for key, value in payload.items() if key != "execution_identity_sha256"
    }
    if (
        artifact["artifact_type"] != BUILD_EXECUTION_IDENTITY_TYPE
        or artifact["spec_hash"] != science_hash
        or artifact["upstream_hashes"] != []
        or payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["execution_role"] != "formal_build_prefix_creator"
        or payload["canonical_entry_sha256"] != canonical_json_hash(entry)
        or payload["captured_from_linux_procfs"] is not True
        or payload["python_executable_content_verified"] is not True
        or payload["execution_identity_sha256"] != canonical_json_hash(core)
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "build execution identity content changed"
        )
    return identity


_DIRECTORY_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(
    os, "O_NOFOLLOW", 0
)


def _open_directory_chain(path: Path) -> int:
    absolute = path.absolute()
    descriptor = os.open("/", _DIRECTORY_FLAGS)
    try:
        for part in absolute.parts[1:]:
            if part in {"", ".", ".."}:
                raise Phase3H3H4FullFunctionalStreamError(
                    "formal path contains an unsafe directory component"
                )
            next_descriptor = os.open(
                part, _DIRECTORY_FLAGS, dir_fd=descriptor
            )
            os.close(descriptor)
            descriptor = next_descriptor
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _open_formal_root(root: Path, *, create: bool) -> int:
    absolute = root.absolute()
    if absolute == Path("/") or absolute.name in {"", ".", ".."}:
        raise Phase3H3H4FullFunctionalStreamError("unsafe formal artifact root")
    parent_descriptor = _open_directory_chain(absolute.parent)
    created = False
    descriptor: int | None = None
    try:
        if create:
            try:
                os.mkdir(absolute.name, 0o755, dir_fd=parent_descriptor)
                created = True
            except FileExistsError:
                pass
        descriptor = os.open(
            absolute.name, _DIRECTORY_FLAGS, dir_fd=parent_descriptor
        )
        if created:
            os.fchmod(descriptor, 0o755)
            os.fsync(parent_descriptor)
    except OSError as exc:
        if descriptor is not None:
            os.close(descriptor)
        raise Phase3H3H4FullFunctionalStreamError(
            f"formal root must be a real directory without symlink traversal: {exc}"
        ) from exc
    finally:
        os.close(parent_descriptor)
    entry = os.fstat(descriptor)
    if (
        not stat_module.S_ISDIR(entry.st_mode)
        or stat_module.S_IMODE(entry.st_mode) != 0o755
    ):
        os.close(descriptor)
        raise Phase3H3H4FullFunctionalStreamError(
            "formal root must be an exact 0755 real directory"
        )
    return descriptor


def _open_artifact_directory(
    root: Path, artifact_type: str, *, create: bool
) -> tuple[int, int]:
    if PurePosixPath(artifact_type).parts != (artifact_type,):
        raise Phase3H3H4FullFunctionalStreamError("unsafe artifact directory")
    root_descriptor = _open_formal_root(root, create=create)
    created = False
    try:
        if create:
            try:
                os.mkdir(artifact_type, 0o755, dir_fd=root_descriptor)
                created = True
            except FileExistsError:
                pass
        artifact_descriptor = os.open(
            artifact_type, _DIRECTORY_FLAGS, dir_fd=root_descriptor
        )
    except OSError as exc:
        os.close(root_descriptor)
        raise Phase3H3H4FullFunctionalStreamError(
            f"artifact directory is not a real directory: {artifact_type}: {exc}"
        ) from exc
    if created:
        os.fchmod(artifact_descriptor, 0o755)
        os.fsync(root_descriptor)
    root_entry = os.fstat(root_descriptor)
    artifact_entry = os.fstat(artifact_descriptor)
    if (
        stat_module.S_IMODE(artifact_entry.st_mode) != 0o755
        or artifact_entry.st_uid != root_entry.st_uid
        or artifact_entry.st_gid != root_entry.st_gid
    ):
        os.close(artifact_descriptor)
        os.close(root_descriptor)
        raise Phase3H3H4FullFunctionalStreamError(
            f"artifact directory metadata changed: {artifact_type}"
        )
    return root_descriptor, artifact_descriptor


def _decode_exact_artifact(
    raw: bytes, *, path: Path, expected_content_hash: str
) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise Phase3H3H4FullFunctionalStreamError(
            f"formal artifact is not UTF-8 JSON: {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H3H4FullFunctionalStreamError(
            f"formal artifact is not a JSON object: {path}"
        )
    try:
        verify_artifact(value)
    except ArtifactValidationError as exc:
        raise Phase3H3H4FullFunctionalStreamError(
            f"formal artifact envelope changed: {path}: {exc}"
        ) from exc
    if (
        set(value) != _FORMAL_ENVELOPE_KEYS
        or value["content_hash"] != _require_hash(
            expected_content_hash, "expected artifact content hash"
        )
        or raw != _artifact_bytes(value)
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            f"formal artifact is not exact canonical compact JSON+LF: {path}"
        )
    return value


def _read_regular_at(
    directory_descriptor: int, name: str, *, display_path: Path
) -> bytes:
    try:
        before = os.stat(name, dir_fd=directory_descriptor, follow_symlinks=False)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(name, flags, dir_fd=directory_descriptor)
    except OSError as exc:
        raise Phase3H3H4FullFunctionalStreamError(
            f"formal artifact is not a real regular file: {display_path}: {exc}"
        ) from exc
    try:
        after = os.fstat(descriptor)
        if (
            not stat_module.S_ISREG(before.st_mode)
            or not stat_module.S_ISREG(after.st_mode)
            or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
            or stat_module.S_IMODE(after.st_mode) != 0o644
            or after.st_nlink != 1
        ):
            raise Phase3H3H4FullFunctionalStreamError(
                f"formal artifact metadata changed: {display_path}"
            )
        chunks: list[bytes] = []
        while True:
            block = os.read(descriptor, 1 << 20)
            if not block:
                break
            chunks.append(block)
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def _read_exact_artifact(
    root: Path, logical: str, expected_content_hash: str
) -> dict[str, Any]:
    pure = PurePosixPath(logical)
    if len(pure.parts) != 2 or pure.name != f"{expected_content_hash}.json":
        raise Phase3H3H4FullFunctionalStreamError(
            "formal artifact path is not canonical content-addressed storage"
        )
    root_descriptor, artifact_descriptor = _open_artifact_directory(
        root, pure.parts[0], create=False
    )
    try:
        raw = _read_regular_at(
            artifact_descriptor,
            pure.name,
            display_path=root / pure,
        )
    finally:
        os.close(artifact_descriptor)
        os.close(root_descriptor)
    return _decode_exact_artifact(
        raw, path=root / pure, expected_content_hash=expected_content_hash
    )


def _create_once(root: Path, artifact: Mapping[str, Any]) -> Path:
    root = root.absolute()
    path = _artifact_path(root, artifact)
    data = _artifact_bytes(artifact)
    artifact_type = str(artifact["artifact_type"])
    name = path.name
    root_descriptor, directory_descriptor = _open_artifact_directory(
        root, artifact_type, create=True
    )
    temporary_name = f".{name}.tmp-{os.getpid()}-{time_ns()}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        try:
            os.stat(name, dir_fd=directory_descriptor, follow_symlinks=False)
            existing = _read_regular_at(
                directory_descriptor, name, display_path=path
            )
        except FileNotFoundError:
            existing = None
        if existing is not None:
            if existing != data:
                raise Phase3H3H4FullFunctionalStreamError(
                    f"create-once conflict at {path}"
                )
            _decode_exact_artifact(
                existing, path=path, expected_content_hash=artifact["content_hash"]
            )
            return path
        descriptor = os.open(
            temporary_name, flags, 0o600, dir_fd=directory_descriptor
        )
        try:
            os.fchmod(descriptor, 0o644)
            offset = 0
            while offset < len(data):
                offset += os.write(descriptor, data[offset:])
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        try:
            os.link(
                temporary_name,
                name,
                src_dir_fd=directory_descriptor,
                dst_dir_fd=directory_descriptor,
                follow_symlinks=False,
            )
        except FileExistsError:
            existing = _read_regular_at(
                directory_descriptor, name, display_path=path
            )
            if existing != data:
                raise Phase3H3H4FullFunctionalStreamError(
                    f"concurrent create-once conflict at {path}"
                )
        return path
    finally:
        try:
            os.unlink(temporary_name, dir_fd=directory_descriptor)
        except FileNotFoundError:
            pass
        os.fsync(directory_descriptor)
        os.close(directory_descriptor)
        os.close(root_descriptor)


def _member_record(root: Path, path: Path, artifact: Mapping[str, Any]) -> dict[str, Any]:
    raw = _artifact_bytes(artifact)
    return {
        "path": path.relative_to(root.absolute()).as_posix(),
        "artifact_type": artifact["artifact_type"],
        "spec_hash": artifact["spec_hash"],
        "content_hash": artifact["content_hash"],
        "upstream_hashes": list(artifact["upstream_hashes"]),
        "raw_sha256": sha256(raw).hexdigest(),
        "size_bytes": len(raw),
    }


def _write_member(root: Path, artifact: Mapping[str, Any]) -> dict[str, Any]:
    path = _create_once(root, artifact)
    return _member_record(root, path, artifact)


def _strong_tree_snapshot(
    root: Path, *, missing_ok: bool = False
) -> dict[str, tuple[Any, ...]]:
    """Enumerate root/dirs/files through no-follow dirfds and bind metadata."""

    try:
        root_descriptor = _open_formal_root(root, create=False)
    except Phase3H3H4FullFunctionalStreamError:
        if missing_ok and not root.absolute().exists() and not root.absolute().is_symlink():
            return {}
        raise

    def directory_record(entry: os.stat_result) -> tuple[Any, ...]:
        return (
            "directory",
            stat_module.S_IMODE(entry.st_mode),
            entry.st_uid,
            entry.st_gid,
            entry.st_nlink,
            entry.st_dev,
            entry.st_ino,
            entry.st_size,
            entry.st_mtime_ns,
            entry.st_ctime_ns,
        )

    output: dict[str, tuple[Any, ...]] = {
        ".": directory_record(os.fstat(root_descriptor))
    }

    def visit(directory_descriptor: int, prefix: PurePosixPath) -> None:
        try:
            entries = sorted(os.scandir(directory_descriptor), key=lambda item: item.name)
        except OSError as exc:
            raise Phase3H3H4FullFunctionalStreamError(
                f"cannot enumerate formal directory {prefix}: {exc}"
            ) from exc
        for entry in entries:
            logical = (prefix / entry.name).as_posix()
            pure = PurePosixPath(logical)
            if "__pycache__" in pure.parts or pure.suffix.lower() in {".pyc", ".pyo"}:
                raise Phase3H3H4FullFunctionalStreamError(
                    f"formal bytecode/cache entry is forbidden: {logical}"
                )
            stat_before = entry.stat(follow_symlinks=False)
            if stat_module.S_ISLNK(stat_before.st_mode):
                raise Phase3H3H4FullFunctionalStreamError(
                    f"formal tree symlink is forbidden: {logical}"
                )
            if stat_module.S_ISDIR(stat_before.st_mode):
                child = os.open(
                    entry.name, _DIRECTORY_FLAGS, dir_fd=directory_descriptor
                )
                try:
                    stat_after = os.fstat(child)
                    if (stat_before.st_dev, stat_before.st_ino) != (
                        stat_after.st_dev,
                        stat_after.st_ino,
                    ):
                        raise Phase3H3H4FullFunctionalStreamError(
                            f"formal directory changed during enumeration: {logical}"
                        )
                    output[logical] = directory_record(stat_after)
                    visit(child, pure)
                finally:
                    os.close(child)
            elif stat_module.S_ISREG(stat_before.st_mode):
                raw = _read_regular_at(
                    directory_descriptor,
                    entry.name,
                    display_path=root / pure,
                )
                stat_after = os.stat(
                    entry.name,
                    dir_fd=directory_descriptor,
                    follow_symlinks=False,
                )
                if (stat_before.st_dev, stat_before.st_ino) != (
                    stat_after.st_dev,
                    stat_after.st_ino,
                ):
                    raise Phase3H3H4FullFunctionalStreamError(
                        f"formal file changed during enumeration: {logical}"
                    )
                output[logical] = (
                    "file",
                    stat_module.S_IMODE(stat_after.st_mode),
                    stat_after.st_uid,
                    stat_after.st_gid,
                    stat_after.st_nlink,
                    stat_after.st_dev,
                    stat_after.st_ino,
                    len(raw),
                    stat_after.st_mtime_ns,
                    stat_after.st_ctime_ns,
                    sha256(raw).hexdigest(),
                )
            else:
                raise Phase3H3H4FullFunctionalStreamError(
                    f"non-regular formal entry is forbidden: {logical}"
                )

    try:
        visit(root_descriptor, PurePosixPath("."))
    finally:
        os.close(root_descriptor)
    return dict(sorted(output.items()))


def _snapshot_sha256(snapshot: Mapping[str, Sequence[Any]]) -> str:
    return canonical_json_hash(
        [
            {"path": path, "record": list(record)}
            for path, record in sorted(snapshot.items())
        ]
    )


def _formal_inventory(root: Path) -> tuple[tuple[str, tuple[Any, ...]], ...]:
    return tuple(_strong_tree_snapshot(root).items())


def _check_record(spec: Mapping[str, Any], state_count: int) -> Mapping[str, Any]:
    return next(
        record
        for record in spec["affine_u_contract"]["finite_field_checks"]
        if record["state_count"] == state_count
    )


def _build_contract_artifacts(
    spec: Mapping[str, Any], science_hash: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    partition = audit_promoted_partition(spec)
    p_lsz = audit_P_LSZ_graph_namespace(spec)
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "scope": spec["scope"],
            "ordered_profiles": list(PROFILE_ORDER),
            "lane_assignment": {
                key: list(value) for key, value in LANE_ASSIGNMENT.items()
            },
            "exact_fit_state_counts": [0, 1],
            "independent_holdout_state_counts": [2, 3],
            "formal_source_count": SOURCE_COUNT,
            "canonical_shifted_master_count": MASTER_COUNT,
            "external_target_read": False,
            "finite_candidate_manifest_consumed": False,
        },
    )
    witness = make_artifact(
        artifact_type=PARTITION_TYPE,
        spec_hash=science_hash,
        upstream_hashes=[contract["content_hash"]],
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "promoted_522_partition": partition,
            "P_LSZ_graph_namespace": {
                key: value for key, value in p_lsz.items() if key != "regular_graph_ids"
            },
            "P_LSZ_25_graphs_not_counted_among_296_scaleless_sources": True,
            "formal_graphs_called_scaleless_or_IBP_zero": False,
            "ordinary_rows_summed_through_Kira_before_any_zero_test": True,
        },
    )
    return contract, witness


def _build_one_profile(
    *,
    spec: Mapping[str, Any],
    science_hash: str,
    partition_hash: str,
    profile_id: str,
    root: Path,
    table: Promoted522KiraTable | None = None,
    p_lsz: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    started = perf_counter()
    active_table = table or Promoted522KiraTable(spec)
    extractor = FunctionalAffineGraphExtractor(profile_id, cache_entries=2)
    active_p_lsz = p_lsz or audit_P_LSZ_graph_namespace(spec)
    if list(extractor.graph_ids) != active_p_lsz["regular_graph_ids"]:
        raise Phase3H3H4FullFunctionalStreamError(
            "functional extractor regular graphs differ from P_LSZ image"
        )

    numeric_checks: dict[int, dict[str, dict[tuple[int, ...], int]]] = {}
    for state_count in (*FIT_STATE_COUNTS, *HOLDOUT_STATE_COUNTS):
        check = _check_record(spec, state_count)
        numeric_checks[state_count] = _numeric_profile_graph_sources(
            profile_id,
            extractor.graph_ids,
            state_count=state_count,
            prime=int(check["prime"]),
            coordinates=tuple(int(value) for value in check["coordinates_x_y_z_a_b"]),
        )
        print(
            json.dumps(
                {
                    "event": "full-functional-numeric-snapshot-complete",
                    "profile_id": profile_id,
                    "state_count": state_count,
                    "graph_count": GRAPH_COUNT,
                    "process_maxrss_kib": resource.getrusage(
                        resource.RUSAGE_SELF
                    ).ru_maxrss,
                },
                sort_keys=True,
            ),
            file=sys.stderr,
            flush=True,
        )

    accumulator = FunctionalProfileAccumulator(profile_id, active_table)
    graph_members = []
    graph_hashes = []
    validation_records = []
    graph_seconds = []
    for ordinal, graph_id in enumerate(extractor.graph_ids):
        graph = extractor.extract(graph_id, ordinal)
        graph_seconds.append(graph.wall_seconds)
        graph_payload = _graph_vector_payload(graph, active_table)
        graph_artifact = make_artifact(
            artifact_type=GRAPH_CHUNK_TYPE,
            spec_hash=science_hash,
            upstream_hashes=[partition_hash],
            payload=graph_payload,
        )
        graph_members.append(_write_member(root, graph_artifact))
        graph_hashes.append(graph_artifact["content_hash"])
        accumulator.add_graph(graph)

        graph_check_roots = {}
        for state_count in (*FIT_STATE_COUNTS, *HOLDOUT_STATE_COUNTS):
            check = _check_record(spec, state_count)
            prime = int(check["prime"])
            coordinates = tuple(
                int(value) for value in check["coordinates_x_y_z_a_b"]
            )
            predicted = _affine_graph_mod_values(
                graph,
                state_count=state_count,
                prime=prime,
                coordinates=coordinates,
            )
            observed = numeric_checks[state_count][graph_id]
            if predicted != observed:
                union = sorted(set(predicted) | set(observed))
                first = next(
                    indices
                    for indices in union
                    if predicted.get(indices, 0) != observed.get(indices, 0)
                )
                raise Phase3H3H4FullFunctionalStreamError(
                    f"full functional finite-field mismatch: "
                    f"{profile_id}/{graph_id}/u={state_count}/{first}"
                )
            value_payload = [
                {"indices": list(indices), "value_mod_prime": observed[indices]}
                for indices in sorted(observed)
            ]
            graph_check_roots[str(state_count)] = canonical_json_hash(value_payload)
        validation_records.append(
            {
                "graph_ordinal": ordinal,
                "graph_id": graph_id,
                "u0_exact_endpoint_numeric_residual_nonzero_count": 0,
                "u1_exact_endpoint_numeric_residual_nonzero_count": 0,
                "u2_affine_holdout_residual_nonzero_count": 0,
                "u3_affine_holdout_residual_nonzero_count": 0,
                "ordered_state_count_value_roots": graph_check_roots,
            }
        )
        print(
            json.dumps(
                {
                    "event": "full-functional-exact-graph-complete",
                    "profile_id": profile_id,
                    "graph_ordinal": ordinal,
                    "graph_count": GRAPH_COUNT,
                    "graph_id": graph_id,
                    "graph_wall_seconds": round(graph.wall_seconds, 6),
                    "process_maxrss_kib": graph.process_maxrss_kib,
                },
                sort_keys=True,
            ),
            file=sys.stderr,
            flush=True,
        )

    source_payload = accumulator.source_payload()
    if source_payload["graph_count"] != GRAPH_COUNT:
        raise Phase3H3H4FullFunctionalStreamError("profile graph stream incomplete")
    source_artifact = make_artifact(
        artifact_type=PROFILE_SOURCE_TYPE,
        spec_hash=science_hash,
        upstream_hashes=graph_hashes,
        payload=source_payload,
    )
    source_member = _write_member(root, source_artifact)
    mi_payload = accumulator.mi_payload()
    mi_artifact = make_artifact(
        artifact_type=PROFILE_MI_TYPE,
        spec_hash=science_hash,
        upstream_hashes=[source_artifact["content_hash"]],
        payload=mi_payload,
    )
    mi_member = _write_member(root, mi_artifact)
    validation_core = {
        "profile_id": profile_id,
        "graph_count": GRAPH_COUNT,
        "exact_fit_state_counts": [0, 1],
        "independent_holdout_state_counts": [2, 3],
        "finite_field_checks": [
            dict(_check_record(spec, state_count))
            for state_count in (*FIT_STATE_COUNTS, *HOLDOUT_STATE_COUNTS)
        ],
        "graph_records": validation_records,
        "all_31_graphs_pass_u0_u1_endpoint_checks": True,
        "all_31_graphs_pass_u2_u3_independent_holdouts": True,
        "all_functional_u_degrees_at_most_one": True,
    }
    validation_artifact = make_artifact(
        artifact_type=PROFILE_VALIDATION_TYPE,
        spec_hash=science_hash,
        upstream_hashes=graph_hashes,
        payload={
            **validation_core,
            "profile_validation_root_sha256": canonical_json_hash(validation_core),
        },
    )
    validation_member = _write_member(root, validation_artifact)
    return {
        "profile_id": profile_id,
        "members": [
            *graph_members,
            source_member,
            mi_member,
            validation_member,
        ],
        "graph_chunk_hashes": graph_hashes,
        "profile_source_sha256": source_artifact["content_hash"],
        "profile_MI_sha256": mi_artifact["content_hash"],
        "profile_validation_sha256": validation_artifact["content_hash"],
        "wall_seconds": perf_counter() - started,
        "graph_wall_seconds": graph_seconds,
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


def _lane_worker(task: Mapping[str, Any]) -> dict[str, Any]:
    spec = task["spec"]
    science_hash = str(task["science_hash"])
    partition_hash = str(task["partition_hash"])
    lane_id = str(task["lane_id"])
    root = Path(str(task["artifact_root"]))
    if lane_id not in LANE_ASSIGNMENT:
        raise Phase3H3H4FullFunctionalStreamError("unknown production lane")
    table = Promoted522KiraTable(spec)
    p_lsz = audit_P_LSZ_graph_namespace(spec)
    profile_results = [
        _build_one_profile(
            spec=spec,
            science_hash=science_hash,
            partition_hash=partition_hash,
            profile_id=profile_id,
            root=root,
            table=table,
            p_lsz=p_lsz,
        )
        for profile_id in LANE_ASSIGNMENT[lane_id]
    ]
    lane_core = {
        "lane_id": lane_id,
        "ordered_profiles": list(LANE_ASSIGNMENT[lane_id]),
        "profile_source_roots": [
            result["profile_source_sha256"] for result in profile_results
        ],
        "profile_MI_roots": [result["profile_MI_sha256"] for result in profile_results],
        "profile_validation_roots": [
            result["profile_validation_sha256"] for result in profile_results
        ],
        "profile_count": 2,
        "graph_chunk_count": 2 * GRAPH_COUNT,
        "full_profile_streams_complete": True,
    }
    upstream = sorted(
        {
            root_hash
            for result in profile_results
            for root_hash in (
                result["profile_source_sha256"],
                result["profile_MI_sha256"],
                result["profile_validation_sha256"],
            )
        }
    )
    lane_artifact = make_artifact(
        artifact_type=LANE_RECEIPT_TYPE,
        spec_hash=science_hash,
        upstream_hashes=upstream,
        payload={**lane_core, "lane_root_sha256": canonical_json_hash(lane_core)},
    )
    lane_member = _write_member(root, lane_artifact)
    return {
        "lane_id": lane_id,
        "members": [
            *(member for result in profile_results for member in result["members"]),
            lane_member,
        ],
        "lane_receipt_sha256": lane_artifact["content_hash"],
        "profiles": profile_results,
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


def _manifest_artifact(
    *,
    science_hash: str,
    members: Sequence[Mapping[str, Any]],
    lane_roots: Sequence[str],
    build_execution_identity_sha256: str,
    synthetic_protocol_test_only: bool = False,
) -> dict[str, Any]:
    ordered = sorted((dict(member) for member in members), key=lambda item: item["path"])
    paths = [record["path"] for record in ordered]
    hashes = [record["content_hash"] for record in ordered]
    if len(paths) != len(set(paths)) or len(hashes) != len(set(hashes)):
        raise Phase3H3H4FullFunctionalStreamError(
            "formal member path or content hash duplicated"
        )
    known = set(hashes)
    missing = sorted(
        {
            upstream
            for record in ordered
            for upstream in record["upstream_hashes"]
            if upstream not in known
        }
    )
    if missing:
        raise Phase3H3H4FullFunctionalStreamError(
            f"formal member DAG is not closed: {missing}"
        )
    identity_sha256 = _require_hash(
        build_execution_identity_sha256, "build execution identity"
    )
    if identity_sha256 not in known:
        raise Phase3H3H4FullFunctionalStreamError(
            "build execution identity is not a manifest member"
        )
    manifest_roots = sorted({*lane_roots, identity_sha256})
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "member_count": len(ordered),
        "members": ordered,
        "lane_receipt_roots": sorted(lane_roots),
        "build_execution_identity_sha256": identity_sha256,
        "build_prefix_object_count": len(ordered) + 1,
        "profile_count": PROFILE_COUNT,
        "graph_chunk_count": PROFILE_COUNT * GRAPH_COUNT,
        "profile_source_count": PROFILE_COUNT,
        "profile_MI_count": PROFILE_COUNT,
        "profile_validation_count": PROFILE_COUNT,
        "manifest_root_last": True,
        "canonical_compact_sorted_JSON_UTF8_single_LF": True,
        "manifest_members_bind_raw_sha256_and_size": True,
        "unhashed_artifact_metadata_forbidden": True,
        "strong_root_directory_file_tree_required": True,
        "synthetic_protocol_test_only": synthetic_protocol_test_only,
        "scientific_promotion_authorized": not synthetic_protocol_test_only,
        "external_target_read": False,
        "finite_candidate_manifest_consumed": False,
    }
    return make_artifact(
        artifact_type=MANIFEST_TYPE,
        spec_hash=science_hash,
        upstream_hashes=manifest_roots,
        payload={**core, "member_registry_sha256": canonical_json_hash(ordered)},
    )


def _expected_tree_inventory(
    manifest: Mapping[str, Any], clean: Mapping[str, Any] | None
) -> tuple[set[str], set[str]]:
    files = {
        str(record["path"]) for record in manifest["payload"]["members"]
    }
    files.add(
        f"{MANIFEST_TYPE}/{manifest['content_hash']}.json"
    )
    if clean is not None:
        files.add(f"{CLEAN_TYPE}/{clean['content_hash']}.json")
    directories: set[str] = set()
    for logical in files:
        parts = PurePosixPath(logical).parts[:-1]
        for depth in range(1, len(parts) + 1):
            directories.add(PurePosixPath(*parts[:depth]).as_posix())
    return files, directories


def _prefix_file_metadata(
    root: Path, manifest: Mapping[str, Any]
) -> list[dict[str, Any]]:
    snapshot = _strong_tree_snapshot(root)
    logicals = sorted(
        [
            *(str(record["path"]) for record in manifest["payload"]["members"]),
            f"{MANIFEST_TYPE}/{manifest['content_hash']}.json",
        ]
    )
    records: list[dict[str, Any]] = []
    for logical in logicals:
        record = snapshot.get(logical)
        if record is None or record[0] != "file":
            raise Phase3H3H4FullFunctionalStreamError(
                f"build-prefix metadata is missing: {logical}"
            )
        records.append(
            {
                "path": logical,
                "mode": record[1],
                "uid": record[2],
                "gid": record[3],
                "nlink": record[4],
                "device": record[5],
                "inode": record[6],
                "size_bytes": record[7],
                "mtime_ns": record[8],
                "ctime_ns": record[9],
                "raw_sha256": record[10],
            }
        )
    return records


def _manifest_member_artifacts(
    root: Path, manifest: Mapping[str, Any]
) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for raw_record in manifest["payload"]["members"]:
        record = _mapping(raw_record, "manifest member")
        logical = str(record["path"])
        output[logical] = _read_exact_artifact(
            root, logical, str(record["content_hash"])
        )
    return output


def _make_process_bound_clean(
    *,
    root: Path,
    manifest: Mapping[str, Any],
    members: Mapping[str, Mapping[str, Any]],
    fresh_lane_roots: Sequence[str],
    synthetic_protocol_test_only: bool,
) -> dict[str, Any]:
    identity_hash = manifest["payload"]["build_execution_identity_sha256"]
    build_identity_artifact = next(
        artifact
        for artifact in members.values()
        if artifact["content_hash"] == identity_hash
    )
    build_identity = _validate_build_execution_identity(
        build_identity_artifact, science_hash=manifest["spec_hash"]
    )
    replay_identity = _capture_process_identity("fresh_replay")
    if _kernel_identity(build_identity) == _kernel_identity(replay_identity):
        raise Phase3H3H4FullFunctionalStreamError(
            "fresh replay must execute in a genuinely different real OS process"
        )
    if (
        build_identity.python_executable_path
        != replay_identity.python_executable_path
        or build_identity.python_executable_raw_sha256
        != replay_identity.python_executable_raw_sha256
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "fresh replay Python executable identity differs from build"
        )
    prefix_metadata = _prefix_file_metadata(root, manifest)
    replay_record = asdict(replay_identity)
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "manifest_sha256": manifest["content_hash"],
        "stored_manifest_raw_sha256": sha256(_artifact_bytes(manifest)).hexdigest(),
        "stored_manifest_size_bytes": len(_artifact_bytes(manifest)),
        "build_execution_identity_sha256": build_identity_artifact["content_hash"],
        "build_process_identity": asdict(build_identity),
        "replay_process_identity": replay_record,
        "replay_execution_identity_sha256": canonical_json_hash(replay_record),
        "fresh_recomputed_member_count": len(members),
        "fresh_recomputed_lane_receipt_roots": sorted(fresh_lane_roots),
        "build_prefix_object_count": len(members) + 1,
        "build_prefix_file_metadata_sha256": canonical_json_hash(prefix_metadata),
        "fresh_manifest_bytes_identical": True,
        "zero_write_rebuild_before_clean": True,
        "build_prefix_files_strongly_unchanged": True,
        "fresh_replay_executed_in_distinct_real_OS_process": True,
        "canonical_entry_and_python_executable_bound": True,
        "clean_replay_root_last": True,
        "synthetic_protocol_test_only": synthetic_protocol_test_only,
        "scientific_promotion_authorized": not synthetic_protocol_test_only,
        "external_target_read": False,
        "finite_candidate_manifest_consumed": False,
    }
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=manifest["spec_hash"],
        upstream_hashes=[manifest["content_hash"], build_identity_artifact["content_hash"]],
        payload={**core, "clean_evidence_sha256": canonical_json_hash(core)},
    )


def _validate_process_bound_clean(
    clean: Mapping[str, Any],
    *,
    root: Path,
    manifest: Mapping[str, Any],
    members: Mapping[str, Mapping[str, Any]],
) -> None:
    try:
        verify_artifact(clean)
    except ArtifactValidationError as exc:
        raise Phase3H3H4FullFunctionalStreamError(
            f"clean replay envelope changed: {exc}"
        ) from exc
    if set(clean) != _FORMAL_ENVELOPE_KEYS:
        raise Phase3H3H4FullFunctionalStreamError(
            "clean replay contains unhashed metadata"
        )
    payload = _mapping(clean["payload"], "clean replay payload")
    expected = {
        "schema_version",
        "stage_id",
        "manifest_sha256",
        "stored_manifest_raw_sha256",
        "stored_manifest_size_bytes",
        "build_execution_identity_sha256",
        "build_process_identity",
        "replay_process_identity",
        "replay_execution_identity_sha256",
        "fresh_recomputed_member_count",
        "fresh_recomputed_lane_receipt_roots",
        "build_prefix_object_count",
        "build_prefix_file_metadata_sha256",
        "fresh_manifest_bytes_identical",
        "zero_write_rebuild_before_clean",
        "build_prefix_files_strongly_unchanged",
        "fresh_replay_executed_in_distinct_real_OS_process",
        "canonical_entry_and_python_executable_bound",
        "clean_replay_root_last",
        "synthetic_protocol_test_only",
        "scientific_promotion_authorized",
        "external_target_read",
        "finite_candidate_manifest_consumed",
        "clean_evidence_sha256",
    }
    if set(payload) != expected:
        raise Phase3H3H4FullFunctionalStreamError(
            "clean replay payload schema changed"
        )
    identity_hash = manifest["payload"]["build_execution_identity_sha256"]
    build_identity_artifact = next(
        artifact
        for artifact in members.values()
        if artifact["content_hash"] == identity_hash
    )
    build_identity = _validate_build_execution_identity(
        build_identity_artifact, science_hash=manifest["spec_hash"]
    )
    replay_identity = _validate_process_identity(
        payload["replay_process_identity"],
        "clean replay process identity",
        expected_operation="fresh_replay",
    )
    stored_build = _validate_process_identity(
        payload["build_process_identity"],
        "clean build process identity",
        expected_operation="formal_build",
    )
    core = {
        key: value for key, value in payload.items() if key != "clean_evidence_sha256"
    }
    synthetic = manifest["payload"]["synthetic_protocol_test_only"]
    replay_lane_roots = payload["fresh_recomputed_lane_receipt_roots"]
    if (
        clean["artifact_type"] != CLEAN_TYPE
        or clean["spec_hash"] != manifest["spec_hash"]
        or clean["upstream_hashes"]
        != sorted([manifest["content_hash"], identity_hash])
        or payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["manifest_sha256"] != manifest["content_hash"]
        or payload["stored_manifest_raw_sha256"]
        != sha256(_artifact_bytes(manifest)).hexdigest()
        or payload["stored_manifest_size_bytes"] != len(_artifact_bytes(manifest))
        or payload["build_execution_identity_sha256"] != identity_hash
        or stored_build != build_identity
        or _kernel_identity(replay_identity) == _kernel_identity(build_identity)
        or replay_identity.python_executable_path
        != build_identity.python_executable_path
        or replay_identity.python_executable_raw_sha256
        != build_identity.python_executable_raw_sha256
        or payload["replay_execution_identity_sha256"]
        != canonical_json_hash(asdict(replay_identity))
        or payload["fresh_recomputed_member_count"] != len(members)
        or replay_lane_roots != manifest["payload"]["lane_receipt_roots"]
        or payload["build_prefix_object_count"] != len(members) + 1
        or payload["build_prefix_file_metadata_sha256"]
        != canonical_json_hash(_prefix_file_metadata(root, manifest))
        or payload["fresh_manifest_bytes_identical"] is not True
        or payload["zero_write_rebuild_before_clean"] is not True
        or payload["build_prefix_files_strongly_unchanged"] is not True
        or payload["fresh_replay_executed_in_distinct_real_OS_process"] is not True
        or payload["canonical_entry_and_python_executable_bound"] is not True
        or payload["clean_replay_root_last"] is not True
        or payload["synthetic_protocol_test_only"] is not synthetic
        or payload["scientific_promotion_authorized"] is synthetic
        or payload["external_target_read"] is not False
        or payload["finite_candidate_manifest_consumed"] is not False
        or payload["clean_evidence_sha256"] != canonical_json_hash(core)
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "process-bound clean replay evidence changed"
        )


def _verify_formal_tree(
    root: Path,
    manifest: Mapping[str, Any],
    members: Mapping[str, Mapping[str, Any]],
    clean: Mapping[str, Any] | None,
) -> dict[str, tuple[Any, ...]]:
    snapshot = _strong_tree_snapshot(root)
    files, directories = _expected_tree_inventory(manifest, clean)
    expected_entries = {".", *directories, *files}
    if set(snapshot) != expected_entries:
        raise Phase3H3H4FullFunctionalStreamError(
            "formal root/directory/file inventory changed: "
            f"extra={sorted(set(snapshot) - expected_entries)}, "
            f"missing={sorted(expected_entries - set(snapshot))}"
        )
    root_record = snapshot["."]
    if root_record[0] != "directory" or root_record[1] != 0o755:
        raise Phase3H3H4FullFunctionalStreamError("formal root metadata changed")
    for logical in directories:
        record = snapshot[logical]
        direct_children = sum(
            parent != logical
            and PurePosixPath(parent).parent.as_posix() == logical
            for parent in directories
        )
        if (
            record[0] != "directory"
            or record[1] != 0o755
            or record[2:4] != root_record[2:4]
            or record[4] != 2 + direct_children
        ):
            raise Phase3H3H4FullFunctionalStreamError(
                f"formal directory metadata changed: {logical}"
            )
    for logical in files:
        record = snapshot[logical]
        if (
            record[0] != "file"
            or record[1] != 0o644
            or record[2:4] != root_record[2:4]
            or record[4] != 1
        ):
            raise Phase3H3H4FullFunctionalStreamError(
                f"formal file metadata changed: {logical}"
            )
    manifest_path = root / MANIFEST_TYPE / f"{manifest['content_hash']}.json"
    manifest_mtime = manifest_path.stat().st_mtime_ns
    if any(
        (root / PurePosixPath(logical)).stat().st_mtime_ns > manifest_mtime
        for logical in members
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "manifest is not build-root-last"
        )
    if clean is not None:
        _validate_process_bound_clean(
            clean, root=root, manifest=manifest, members=members
        )
        clean_path = root / CLEAN_TYPE / f"{clean['content_hash']}.json"
        if clean_path.stat().st_mtime_ns < manifest_mtime:
            raise Phase3H3H4FullFunctionalStreamError(
                "clean replay is not terminal-root-last"
            )
    return snapshot


def _verify_manifest(
    root: Path,
    manifest_sha256: str,
    *,
    allow_clean: bool,
    expected_clean_sha256: str | None = None,
) -> dict[str, Any]:
    manifest_sha256 = _require_hash(manifest_sha256, "manifest")
    root = root.absolute()
    manifest_logical = f"{MANIFEST_TYPE}/{manifest_sha256}.json"
    manifest = _read_exact_artifact(root, manifest_logical, manifest_sha256)
    if manifest["artifact_type"] != MANIFEST_TYPE:
        raise Phase3H3H4FullFunctionalStreamError("formal manifest type changed")
    payload = _mapping(manifest["payload"], "formal manifest payload")
    expected_payload_keys = {
        "schema_version",
        "stage_id",
        "member_count",
        "members",
        "lane_receipt_roots",
        "build_execution_identity_sha256",
        "build_prefix_object_count",
        "profile_count",
        "graph_chunk_count",
        "profile_source_count",
        "profile_MI_count",
        "profile_validation_count",
        "manifest_root_last",
        "canonical_compact_sorted_JSON_UTF8_single_LF",
        "manifest_members_bind_raw_sha256_and_size",
        "unhashed_artifact_metadata_forbidden",
        "strong_root_directory_file_tree_required",
        "synthetic_protocol_test_only",
        "scientific_promotion_authorized",
        "external_target_read",
        "finite_candidate_manifest_consumed",
        "member_registry_sha256",
    }
    if set(payload) != expected_payload_keys:
        raise Phase3H3H4FullFunctionalStreamError(
            "formal manifest payload schema changed"
        )
    member_records = payload.get("members")
    if not isinstance(member_records, list) or payload.get("member_count") != len(member_records):
        raise Phase3H3H4FullFunctionalStreamError("manifest member schema changed")
    known: dict[str, Mapping[str, Any]] = {}
    artifacts: dict[str, dict[str, Any]] = {}
    expected_record_keys = {
        "path",
        "artifact_type",
        "spec_hash",
        "content_hash",
        "upstream_hashes",
        "raw_sha256",
        "size_bytes",
    }
    for record in member_records:
        if not isinstance(record, Mapping):
            raise Phase3H3H4FullFunctionalStreamError("manifest member is not a mapping")
        if set(record) != expected_record_keys:
            raise Phase3H3H4FullFunctionalStreamError(
                "manifest member byte-binding schema changed"
            )
        logical = str(record.get("path", ""))
        pure = PurePosixPath(logical)
        content_hash = _require_hash(record.get("content_hash"), "member content hash")
        if (
            len(pure.parts) != 2
            or pure.parts[0] != record.get("artifact_type")
            or pure.name != f"{content_hash}.json"
            or pure.is_absolute()
        ):
            raise Phase3H3H4FullFunctionalStreamError(
                "manifest member path escaped canonical storage"
            )
        artifact = _read_exact_artifact(
            root, logical, content_hash
        )
        raw = _artifact_bytes(artifact)
        if (
            artifact["artifact_type"] != record.get("artifact_type")
            or artifact["spec_hash"] != record.get("spec_hash")
            or artifact["upstream_hashes"] != record.get("upstream_hashes")
            or artifact["spec_hash"] != manifest["spec_hash"]
            or record["raw_sha256"] != sha256(raw).hexdigest()
            or record["size_bytes"] != len(raw)
        ):
            raise Phase3H3H4FullFunctionalStreamError(
                f"manifest member envelope changed: {logical}"
            )
        known[artifact["content_hash"]] = record
        artifacts[logical] = artifact
    if len(known) != len(member_records) or len(artifacts) != len(member_records):
        raise Phase3H3H4FullFunctionalStreamError("manifest content hashes duplicated")
    missing = sorted(
        {
            upstream
            for record in member_records
            for upstream in record["upstream_hashes"]
            if upstream not in known
        }
    )
    identity_hash = _require_hash(
        payload["build_execution_identity_sha256"], "manifest build identity"
    )
    raw_lane_roots = payload["lane_receipt_roots"]
    if not isinstance(raw_lane_roots, list):
        raise Phase3H3H4FullFunctionalStreamError(
            "manifest lane roots must be an ordered list"
        )
    lane_roots = [
        _require_hash(value, "manifest lane receipt root")
        for value in raw_lane_roots
    ]
    identity_artifacts = [
        artifact
        for artifact in artifacts.values()
        if artifact["artifact_type"] == BUILD_EXECUTION_IDENTITY_TYPE
    ]
    expected_roots = sorted({*lane_roots, identity_hash})
    synthetic = payload["synthetic_protocol_test_only"]
    lane_artifacts = [
        artifact
        for artifact in artifacts.values()
        if artifact["artifact_type"] == LANE_RECEIPT_TYPE
    ]
    if (
        missing
        or any(root_hash not in known for root_hash in manifest["upstream_hashes"])
        or manifest["upstream_hashes"] != expected_roots
        or len(identity_artifacts) != 1
        or identity_artifacts[0]["content_hash"] != identity_hash
        or lane_roots != sorted(set(lane_roots))
        or len(lane_roots) != 2
        or sorted(artifact["content_hash"] for artifact in lane_artifacts)
        != lane_roots
    ):
        raise Phase3H3H4FullFunctionalStreamError("manifest dependency closure changed")
    _validate_build_execution_identity(
        identity_artifacts[0], science_hash=manifest["spec_hash"]
    )
    type_counts = {
        artifact_type: sum(
            artifact["artifact_type"] == artifact_type
            for artifact in artifacts.values()
        )
        for artifact_type in {
            BUILD_EXECUTION_IDENTITY_TYPE,
            CONTRACT_TYPE,
            PARTITION_TYPE,
            GRAPH_CHUNK_TYPE,
            PROFILE_SOURCE_TYPE,
            PROFILE_MI_TYPE,
            PROFILE_VALIDATION_TYPE,
            LANE_RECEIPT_TYPE,
        }
    }
    expected_type_counts = (
        {
            BUILD_EXECUTION_IDENTITY_TYPE: 1,
            CONTRACT_TYPE: 1,
            PARTITION_TYPE: 1,
            GRAPH_CHUNK_TYPE: 0,
            PROFILE_SOURCE_TYPE: 0,
            PROFILE_MI_TYPE: 0,
            PROFILE_VALIDATION_TYPE: 0,
            LANE_RECEIPT_TYPE: 2,
        }
        if synthetic
        else {
            BUILD_EXECUTION_IDENTITY_TYPE: 1,
            CONTRACT_TYPE: 1,
            PARTITION_TYPE: 1,
            GRAPH_CHUNK_TYPE: PROFILE_COUNT * GRAPH_COUNT,
            PROFILE_SOURCE_TYPE: PROFILE_COUNT,
            PROFILE_MI_TYPE: PROFILE_COUNT,
            PROFILE_VALIDATION_TYPE: PROFILE_COUNT,
            LANE_RECEIPT_TYPE: 2,
        }
    )
    if (
        payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["build_prefix_object_count"] != len(member_records) + 1
        or payload["profile_count"] != PROFILE_COUNT
        or payload["graph_chunk_count"] != PROFILE_COUNT * GRAPH_COUNT
        or payload["profile_source_count"] != PROFILE_COUNT
        or payload["profile_MI_count"] != PROFILE_COUNT
        or payload["profile_validation_count"] != PROFILE_COUNT
        or payload["manifest_root_last"] is not True
        or payload["canonical_compact_sorted_JSON_UTF8_single_LF"] is not True
        or payload["manifest_members_bind_raw_sha256_and_size"] is not True
        or payload["unhashed_artifact_metadata_forbidden"] is not True
        or payload["strong_root_directory_file_tree_required"] is not True
        or type(synthetic) is not bool
        or payload["scientific_promotion_authorized"] is synthetic
        or payload["external_target_read"] is not False
        or payload["finite_candidate_manifest_consumed"] is not False
        or payload["member_registry_sha256"]
        != canonical_json_hash(member_records)
        or (not synthetic and len(member_records) != BUILD_MEMBER_COUNT)
        or (synthetic and len(member_records) != 5)
        or type_counts != expected_type_counts
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "formal manifest protocol/count fields changed"
        )
    clean: dict[str, Any] | None = None
    if allow_clean:
        if expected_clean_sha256 is None:
            raise Phase3H3H4FullFunctionalStreamError(
                "clean replay hash must be explicitly pinned"
            )
        clean_hash = _require_hash(expected_clean_sha256, "clean replay")
        clean = _read_exact_artifact(
            root, f"{CLEAN_TYPE}/{clean_hash}.json", clean_hash
        )
    elif expected_clean_sha256 is not None:
        raise Phase3H3H4FullFunctionalStreamError(
            "clean replay cannot be accepted before authorization"
        )
    _verify_formal_tree(root, manifest, artifacts, clean)
    return manifest


def _run_two_lanes(
    *,
    spec: Mapping[str, Any],
    science_hash: str,
    partition_hash: str,
    artifact_root: Path,
    lanes: int,
) -> list[dict[str, Any]]:
    if lanes != 2:
        raise Phase3H3H4FullFunctionalStreamError(
            "production requires the registered two-lane decomposition"
        )
    context = mp.get_context("spawn")
    tasks = [
        {
            "spec": dict(spec),
            "science_hash": science_hash,
            "partition_hash": partition_hash,
            "lane_id": lane_id,
            "artifact_root": str(artifact_root.absolute()),
        }
        for lane_id in LANE_ASSIGNMENT
    ]
    with ProcessPoolExecutor(max_workers=2, mp_context=context) as pool:
        results = list(pool.map(_lane_worker, tasks))
    by_id = {result["lane_id"]: result for result in results}
    if set(by_id) != set(LANE_ASSIGNMENT):
        raise Phase3H3H4FullFunctionalStreamError("production lane coverage changed")
    return [by_id[lane_id] for lane_id in LANE_ASSIGNMENT]


def _build_prefix(
    *,
    spec: Mapping[str, Any],
    science_hash: str,
    artifact_root: Path,
    lanes: int,
    build_execution_identity: Mapping[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    _validate_build_execution_identity(
        build_execution_identity, science_hash=science_hash
    )
    contract, partition = _build_contract_artifacts(spec, science_hash)
    members = [
        _write_member(artifact_root, build_execution_identity),
        _write_member(artifact_root, contract),
        _write_member(artifact_root, partition),
    ]
    lane_results = _run_two_lanes(
        spec=spec,
        science_hash=science_hash,
        partition_hash=partition["content_hash"],
        artifact_root=artifact_root,
        lanes=lanes,
    )
    members.extend(
        member for lane in lane_results for member in lane["members"]
    )
    manifest = _manifest_artifact(
        science_hash=science_hash,
        members=members,
        lane_roots=[lane["lane_receipt_sha256"] for lane in lane_results],
        build_execution_identity_sha256=build_execution_identity["content_hash"],
    )
    if len(members) != BUILD_MEMBER_COUNT:
        raise Phase3H3H4FullFunctionalStreamError(
            "formal build member count changed"
        )
    return manifest, members, lane_results


def build_phase3_h3_h4_full_functional_stream(
    *,
    spec_path: Path = DEFAULT_SPEC_PATH,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    lanes: int = 2,
) -> dict[str, Any]:
    """Run the two production lanes and write a manifest-last build prefix."""

    started = perf_counter()
    gate = production_runtime_gate()
    spec_raw_before = _raw_sha256(spec_path)
    spec = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        registry["registration_state"] != "DRAFT_PENDING_BUILD"
        or registry["build_authorized"] is not True
    ):
        raise Phase3H3H4FullFunctionalStreamError("formal build is not authorized")
    root = artifact_root.absolute()
    existing = _strong_tree_snapshot(root, missing_ok=True)
    if any(logical != "." for logical in existing):
        raise Phase3H3H4FullFunctionalStreamError(
            "formal build requires an empty exact artifact root"
        )
    root_descriptor = _open_formal_root(root, create=True)
    os.close(root_descriptor)
    science_hash = scientific_stage_spec_hash(spec)
    build_identity = _make_build_execution_identity(science_hash)
    manifest, members, lane_results = _build_prefix(
        spec=spec,
        science_hash=science_hash,
        artifact_root=root,
        lanes=lanes,
        build_execution_identity=build_identity,
    )
    manifest_member = _write_member(root, manifest)
    if _raw_sha256(spec_path) != spec_raw_before:
        raise Phase3H3H4FullFunctionalStreamError("StageSpec changed during build")
    _verify_manifest(root, manifest["content_hash"], allow_clean=False)
    return {
        "stage_id": STAGE_ID,
        "status": BUILT_STATUS,
        "scientific_stage_spec_sha256": science_hash,
        "member_count": len(members),
        "build_prefix_object_count": BUILD_PREFIX_OBJECT_COUNT,
        "manifest_path": manifest_member["path"],
        "manifest_sha256": manifest["content_hash"],
        "build_execution_identity_sha256": build_identity["content_hash"],
        "lane_receipt_roots": [
            lane["lane_receipt_sha256"] for lane in lane_results
        ],
        "lane_wall_seconds": {
            lane["lane_id"]: round(
                sum(profile["wall_seconds"] for profile in lane["profiles"]), 6
            )
            for lane in lane_results
        },
        "lane_process_maxrss_kib": {
            lane["lane_id"]: lane["process_maxrss_kib"] for lane in lane_results
        },
        "runtime_gate": gate.payload(),
        "wall_seconds": round(perf_counter() - started, 6),
        "manifest_root_last": True,
        "fresh_replay_complete": False,
    }


def replay_phase3_h3_h4_full_functional_stream(
    manifest_sha256: str,
    *,
    spec_path: Path = DEFAULT_SPEC_PATH,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    lanes: int = 2,
) -> dict[str, Any]:
    """Recompute the full stream, require zero prefix writes, append clean."""

    started = perf_counter()
    gate = production_runtime_gate()
    spec_raw_before = _raw_sha256(spec_path)
    spec = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    manifest_sha256 = _require_hash(manifest_sha256, "manifest")
    if (
        registry["registration_state"] != "BUILD_REGISTERED_REPLAY_PENDING"
        or registry["replay_authorized"] is not True
        or registry["registered_manifest_sha256"] != manifest_sha256
    ):
        raise Phase3H3H4FullFunctionalStreamError("fresh replay is not authorized")
    root = artifact_root.absolute()
    original_manifest = _verify_manifest(root, manifest_sha256, allow_clean=False)
    before = _strong_tree_snapshot(root)
    science_hash = scientific_stage_spec_hash(spec)
    if original_manifest["spec_hash"] != science_hash:
        raise Phase3H3H4FullFunctionalStreamError(
            "registered manifest scientific StageSpec changed"
        )
    original_members = _manifest_member_artifacts(root, original_manifest)
    build_identity = next(
        artifact
        for artifact in original_members.values()
        if artifact["artifact_type"] == BUILD_EXECUTION_IDENTITY_TYPE
    )
    rebuilt_manifest, members, lane_results = _build_prefix(
        spec=spec,
        science_hash=science_hash,
        artifact_root=root,
        lanes=lanes,
        build_execution_identity=build_identity,
    )
    if rebuilt_manifest["content_hash"] != manifest_sha256:
        raise Phase3H3H4FullFunctionalStreamError(
            "fresh full-stream replay changed the manifest root"
        )
    after_rebuild = _strong_tree_snapshot(root)
    if before != after_rebuild:
        raise Phase3H3H4FullFunctionalStreamError(
            "fresh replay changed formal prefix before clean"
        )
    if _raw_sha256(spec_path) != spec_raw_before:
        raise Phase3H3H4FullFunctionalStreamError("StageSpec changed during replay")
    rebuilt_members = _manifest_member_artifacts(root, original_manifest)
    clean = _make_process_bound_clean(
        root=root,
        manifest=original_manifest,
        members=rebuilt_members,
        fresh_lane_roots=[lane["lane_receipt_sha256"] for lane in lane_results],
        synthetic_protocol_test_only=False,
    )
    clean_member = _write_member(root, clean)
    verified_snapshot = _strong_tree_snapshot(root)
    _verify_manifest(
        root,
        manifest_sha256,
        allow_clean=True,
        expected_clean_sha256=clean["content_hash"],
    )
    total_root = canonical_json_hash(
        {"manifest_sha256": manifest_sha256, "clean_sha256": clean["content_hash"]}
    )
    return {
        "stage_id": STAGE_ID,
        "status": REGISTERED_STATUS,
        "manifest_sha256": manifest_sha256,
        "clean_path": clean_member["path"],
        "clean_sha256": clean["content_hash"],
        "registered_total_root_sha256": total_root,
        "build_execution_identity_sha256": build_identity["content_hash"],
        "registered_object_count": REGISTERED_OBJECT_COUNT,
        "strong_tree_snapshot_sha256": _snapshot_sha256(verified_snapshot),
        "strong_tree_entry_count": len(verified_snapshot),
        "runtime_gate": gate.payload(),
        "wall_seconds": round(perf_counter() - started, 6),
        "zero_write_rebuild_before_clean": True,
        "fresh_replay_complete": True,
    }


def verify_registered_formal_stream(
    *,
    spec_path: Path = DEFAULT_SPEC_PATH,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Cheap public verification after registration; performs no computation."""

    spec = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    if registry["registration_state"] != "REGISTERED":
        raise Phase3H3H4FullFunctionalStreamError("stream is not registered")
    root = artifact_root.absolute()
    before = _strong_tree_snapshot(root)
    manifest_hash = registry["registered_manifest_sha256"]
    manifest = _verify_manifest(
        root,
        manifest_hash,
        allow_clean=True,
        expected_clean_sha256=registry["registered_clean_sha256"],
    )
    clean = _read_exact_artifact(
        root,
        f"{CLEAN_TYPE}/{registry['registered_clean_sha256']}.json",
        registry["registered_clean_sha256"],
    )
    after = _strong_tree_snapshot(root)
    if before != after:
        raise Phase3H3H4FullFunctionalStreamError(
            "registered public replay was not strongly zero-write"
        )
    total = canonical_json_hash(
        {"manifest_sha256": manifest_hash, "clean_sha256": clean["content_hash"]}
    )
    if total != registry["registered_total_root_sha256"]:
        raise Phase3H3H4FullFunctionalStreamError("registered total root changed")
    return {
        "stage_id": STAGE_ID,
        "status": REGISTERED_STATUS,
        "member_count": manifest["payload"]["member_count"],
        "registered_object_count": REGISTERED_OBJECT_COUNT,
        "manifest_sha256": manifest_hash,
        "build_execution_identity_sha256": manifest["payload"][
            "build_execution_identity_sha256"
        ],
        "clean_sha256": clean["content_hash"],
        "registered_total_root_sha256": total,
        "zero_write_public_verification": True,
        "strong_tree_snapshot_before_sha256": _snapshot_sha256(before),
        "strong_tree_snapshot_after_sha256": _snapshot_sha256(after),
        "strong_tree_entry_count": len(after),
        "strong_tree_file_count": sum(
            record[0] == "file" for record in after.values()
        ),
        "strong_tree_directory_count": sum(
            record[0] == "directory" for record in after.values()
        ),
    }


_SYNTHETIC_PROTOCOL_SPEC_HASH = sha256(
    b"phase3-h3-h4-full-functional-522-formal-output-protocol-test-v1"
).hexdigest()


def _synthetic_protocol_artifacts(
    build_identity: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Tiny deterministic DAG used only to exercise the storage protocol."""

    _validate_build_execution_identity(
        build_identity, science_hash=_SYNTHETIC_PROTOCOL_SPEC_HASH
    )
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=_SYNTHETIC_PROTOCOL_SPEC_HASH,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "synthetic_protocol_test_only": True,
            "scientific_promotion_authorized": False,
        },
    )
    partition = make_artifact(
        artifact_type=PARTITION_TYPE,
        spec_hash=_SYNTHETIC_PROTOCOL_SPEC_HASH,
        upstream_hashes=[contract["content_hash"]],
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "synthetic_protocol_test_only": True,
            "scientific_promotion_authorized": False,
        },
    )
    lanes = [
        make_artifact(
            artifact_type=LANE_RECEIPT_TYPE,
            spec_hash=_SYNTHETIC_PROTOCOL_SPEC_HASH,
            upstream_hashes=[partition["content_hash"]],
            payload={
                "schema_version": 1,
                "stage_id": STAGE_ID,
                "lane_id": lane_id,
                "synthetic_protocol_test_only": True,
                "scientific_promotion_authorized": False,
            },
        )
        for lane_id in LANE_ASSIGNMENT
    ]
    return [dict(build_identity), contract, partition, *lanes], [
        artifact["content_hash"] for artifact in lanes
    ]


def build_synthetic_output_protocol_bundle(artifact_root: Path) -> dict[str, Any]:
    """Write a tiny non-promotable prefix using the real build process identity."""

    root = artifact_root.absolute()
    existing = _strong_tree_snapshot(root, missing_ok=True)
    if any(logical != "." for logical in existing):
        raise Phase3H3H4FullFunctionalStreamError(
            "synthetic protocol build requires an empty exact root"
        )
    descriptor = _open_formal_root(root, create=True)
    os.close(descriptor)
    identity = _make_build_execution_identity(_SYNTHETIC_PROTOCOL_SPEC_HASH)
    artifacts, lane_roots = _synthetic_protocol_artifacts(identity)
    members = [_write_member(root, artifact) for artifact in artifacts]
    manifest = _manifest_artifact(
        science_hash=_SYNTHETIC_PROTOCOL_SPEC_HASH,
        members=members,
        lane_roots=lane_roots,
        build_execution_identity_sha256=identity["content_hash"],
        synthetic_protocol_test_only=True,
    )
    _write_member(root, manifest)
    snapshot = _strong_tree_snapshot(root)
    _verify_manifest(root, manifest["content_hash"], allow_clean=False)
    return {
        "stage_id": STAGE_ID,
        "status": "SYNTHETIC_OUTPUT_PROTOCOL_BUILD_COMPLETE",
        "manifest_sha256": manifest["content_hash"],
        "build_execution_identity_sha256": identity["content_hash"],
        "member_count": len(members),
        "build_prefix_object_count": len(members) + 1,
        "strong_tree_snapshot_sha256": _snapshot_sha256(snapshot),
        "synthetic_protocol_test_only": True,
        "scientific_promotion_authorized": False,
    }


def replay_synthetic_output_protocol_bundle(
    artifact_root: Path, manifest_sha256: str
) -> dict[str, Any]:
    """Rebuild the tiny DAG in memory and append clean from a fresh process."""

    root = artifact_root.absolute()
    manifest = _verify_manifest(root, manifest_sha256, allow_clean=False)
    if manifest["payload"]["synthetic_protocol_test_only"] is not True:
        raise Phase3H3H4FullFunctionalStreamError(
            "synthetic replay refuses a promotable manifest"
        )
    before = _strong_tree_snapshot(root)
    stored_members = _manifest_member_artifacts(root, manifest)
    identity = next(
        artifact
        for artifact in stored_members.values()
        if artifact["artifact_type"] == BUILD_EXECUTION_IDENTITY_TYPE
    )
    artifacts, lane_roots = _synthetic_protocol_artifacts(identity)
    rebuilt_records = [
        _member_record(root, _artifact_path(root, artifact), artifact)
        for artifact in artifacts
    ]
    rebuilt_manifest = _manifest_artifact(
        science_hash=_SYNTHETIC_PROTOCOL_SPEC_HASH,
        members=rebuilt_records,
        lane_roots=lane_roots,
        build_execution_identity_sha256=identity["content_hash"],
        synthetic_protocol_test_only=True,
    )
    if rebuilt_manifest != manifest or _strong_tree_snapshot(root) != before:
        raise Phase3H3H4FullFunctionalStreamError(
            "synthetic fresh replay changed the prefix or manifest bytes"
        )
    clean = _make_process_bound_clean(
        root=root,
        manifest=manifest,
        members=stored_members,
        fresh_lane_roots=lane_roots,
        synthetic_protocol_test_only=True,
    )
    _write_member(root, clean)
    after = _strong_tree_snapshot(root)
    _verify_manifest(
        root,
        manifest["content_hash"],
        allow_clean=True,
        expected_clean_sha256=clean["content_hash"],
    )
    return {
        "stage_id": STAGE_ID,
        "status": "SYNTHETIC_OUTPUT_PROTOCOL_FRESH_REPLAY_COMPLETE",
        "manifest_sha256": manifest["content_hash"],
        "clean_sha256": clean["content_hash"],
        "registered_object_count": len(stored_members) + 2,
        "strong_tree_snapshot_sha256": _snapshot_sha256(after),
        "synthetic_protocol_test_only": True,
        "scientific_promotion_authorized": False,
    }


def verify_synthetic_output_protocol_bundle(
    artifact_root: Path, manifest_sha256: str, clean_sha256: str
) -> dict[str, Any]:
    """Public strong-tree zero-write verification for the synthetic bundle."""

    root = artifact_root.absolute()
    before = _strong_tree_snapshot(root)
    manifest = _verify_manifest(
        root,
        manifest_sha256,
        allow_clean=True,
        expected_clean_sha256=clean_sha256,
    )
    after = _strong_tree_snapshot(root)
    if (
        manifest["payload"]["synthetic_protocol_test_only"] is not True
        or before != after
    ):
        raise Phase3H3H4FullFunctionalStreamError(
            "synthetic public replay changed the tree or lost its non-promotion marker"
        )
    return {
        "stage_id": STAGE_ID,
        "status": "SYNTHETIC_OUTPUT_PROTOCOL_PUBLIC_ZERO_WRITE_VERIFIED",
        "manifest_sha256": manifest["content_hash"],
        "clean_sha256": clean_sha256,
        "strong_tree_snapshot_before_sha256": _snapshot_sha256(before),
        "strong_tree_snapshot_after_sha256": _snapshot_sha256(after),
        "strong_tree_entry_count": len(after),
        "zero_write_public_verification": True,
        "synthetic_protocol_test_only": True,
        "scientific_promotion_authorized": False,
    }


__all__ = [
    "BUILD_EXECUTION_IDENTITY_TYPE",
    "BUILD_MEMBER_COUNT",
    "BUILD_PREFIX_OBJECT_COUNT",
    "BUILT_STATUS",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "FIT_STATE_COUNTS",
    "FunctionalAffineGraphExtractor",
    "FunctionalProfileAccumulator",
    "HOLDOUT_STATE_COUNTS",
    "LANE_ASSIGNMENT",
    "Phase3H3H4FullFunctionalStreamError",
    "Promoted522KiraTable",
    "REGISTERED_STATUS",
    "REGISTERED_OBJECT_COUNT",
    "RuntimeGate",
    "audit_P_LSZ_graph_namespace",
    "audit_promoted_partition",
    "build_phase3_h3_h4_full_functional_stream",
    "build_synthetic_output_protocol_bundle",
    "load_stage_spec",
    "production_runtime_gate",
    "replay_phase3_h3_h4_full_functional_stream",
    "replay_synthetic_output_protocol_bundle",
    "run_lightweight_audit",
    "scientific_stage_spec_hash",
    "validate_stage_spec",
    "verify_registered_formal_stream",
    "verify_synthetic_output_protocol_bundle",
]
