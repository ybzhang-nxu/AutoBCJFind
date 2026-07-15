"""Fail-closed H1/H2 functional ``epsilon_i -> k_i`` gauge streams.

The production engine in this module is deliberately answer-blind.  It builds
the four H1/H2 functional spinor charts, replaces one open external
polarization by its momentum *before* graph/source scalarization, enumerates
all 31 retained graphs at ``u=0,1``, and consumes the promoted 522-row
reduction inventory as the disjoint partition

``296 independently route-scaleless + 226 ordinary rows -> 11 shifted MI``.

The 25 formal ``P_LSZ`` external graphs remain an independent graph-ID
namespace.  They are never inserted into the 522 exponent namespace and are
never called IBP-zero, scaleless, or integration-zero.

Production is blocked until the four content-addressed reconstructed H1/H2
rational candidate maps are registered.  The payload contract accepts both
the R1 and future cached-R2 producer paths without accepting a naked digest,
known answer, or superseded lineage.  The default StageSpec therefore
performs no graph work and cannot write artifacts.  Once registered, the formal protocol is
create-once: twenty lossless job chunks are written first, a manifest is
written root-last, and a fresh full recomputation appends one terminal clean
replay object.  A registered public replay is byte-for-byte zero-write.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from hashlib import sha256
import json
from multiprocessing import get_context
import os
from pathlib import Path, PurePosixPath
import resource
import stat as stat_module
import sys
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from flint import fmpq_mpoly
import yaml

from . import phase3_h1_h2_current_formula_streaming as source_core
from . import phase3_h1_h4_gauge_hard_gate_successor as gauge_contract
from . import phase3_h3_h4_affine_u_hv_source_mi_stream as affine_core
from . import phase3_h3_h4_functional_gauge_replacement_stream as H3_H4_stream
from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h1_h2_functional_gauge_replacement_stream_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = (
    ROOT / "artifacts/phase3-h1-h2-functional-gauge-replacement-stream"
)
MODULE_SOURCE_RELATIVE = (
    "src/autobcj_minireplay/phase3_h1_h2_functional_gauge_replacement_stream.py"
)
CLI_SOURCE_RELATIVE = (
    "scripts/build_phase3_h1_h2_functional_gauge_replacement_stream.py"
)

STAGE_ID = "5pt-phase3-h1-h2-functional-gauge-replacement-stream-v1"
PENDING_STATUS = "PENDING_REGISTERED_H1_H2_RECONSTRUCTED_RATIONAL_FUNCTION_LINEAGE"
VERIFIED_STATUS = "PHASE3_H1_H2_20_FUNCTIONAL_GAUGE_STREAMS_VERIFIED"
BLOCKER = "REGISTERED_H1_H2_RECONSTRUCTED_RATIONAL_FUNCTION_LINEAGE_MISSING"

JOB_TYPE = "Phase3H1H2FunctionalGaugeReplacementJobChunk"
IDENTITY_TYPE = "Phase3H1H2FunctionalGaugeReplacementBuildExecutionIdentity"
MANIFEST_TYPE = "Phase3H1H2FunctionalGaugeReplacementManifest"
CLEAN_TYPE = "Phase3H1H2FunctionalGaugeReplacementCleanReplay"
ARTIFACT_TYPES = (JOB_TYPE, IDENTITY_TYPE, MANIFEST_TYPE, CLEAN_TYPE)

FAMILY_ORDER = ("H1", "H2")
SHEET_ORDER = ("positive", "parity_swap")
PROFILE_ORDER = tuple(
    f"{family}_{sheet}" for family in FAMILY_ORDER for sheet in SHEET_ORDER
)
LEG_ORDER = (1, 2, 3, 4, 5)
JOB_IDS = tuple(
    f"{profile}_leg{leg}" for profile in PROFILE_ORDER for leg in LEG_ORDER
)
FAMILY_HELICITIES = {
    "H1": (1, 1, 1, 1, 1),
    "H2": (-1, 1, 1, 1, 1),
}

SOURCE_COUNT = 522
SCALELESS_SOURCE_COUNT = 296
ORDINARY_SOURCE_COUNT = 226
MASTER_COUNT = 11
REGULAR_GRAPH_COUNT = 31
FORMAL_GRAPH_COUNT = 25
JOB_COUNT = 20
AFFINE_COEFFICIENT_COUNT = 2
EXACT_ZERO_SLOT_COUNT = JOB_COUNT * MASTER_COUNT * AFFINE_COEFFICIENT_COUNT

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

REQUIRED_AVAILABLE_GIB = 96
MAX_SWAP_USED_BYTES = 1 << 20
CONFLICTING_PROCESS_TOKENS = (
    "build_stage_s",
    "build_phase3_h1_h2_functional_gauge_replacement_stream.py",
    "build_phase3_h1_h2_current_formula_rational_function_theorem.py",
    "build_phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
    "build_phase3_h1_h2_functional_clear_cache_production.py",
    "build_phase3_h3_h4_full_functional_522_source_mi_stream.py",
    "build_phase3_h3_h4_functional_gauge_replacement_stream.py",
)
CANDIDATE_FIELDS = {
    "numerator",
    "denominator",
    "numerator_term_count",
    "denominator_term_count",
    "numerator_total_degree",
    "denominator_total_degree",
    "numerator_multidegree",
    "denominator_multidegree",
}

FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.mhv_universal_pole_target",
)

EXPECTED_SOURCE_PIN_PATHS = {
    "module": "src/autobcj_minireplay/phase3_h1_h2_functional_gauge_replacement_stream.py",
    "script": "scripts/build_phase3_h1_h2_functional_gauge_replacement_stream.py",
    "test": "tests/test_phase3_h1_h2_functional_gauge_replacement_stream.py",
    "documentation": "docs/PHASE3_H1_H2_FUNCTIONAL_GAUGE_REPLACEMENT_STREAM.md",
    "gauge_contract_module": "src/autobcj_minireplay/phase3_h1_h4_gauge_hard_gate_successor.py",
    "gauge_contract_spec": "specs/phase3_h1_h4_gauge_hard_gate_successor_5pt.yaml",
    "H3_H4_reference_module": "src/autobcj_minireplay/phase3_h3_h4_functional_gauge_replacement_stream.py",
    "cached_R2_module": "src/autobcj_minireplay/phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
    "cached_R2_spec": "specs/phase3_h1_h2_cached_rational_function_formal_successor_r2_5pt.yaml",
    "affine_cache_module": "src/autobcj_minireplay/phase3_h3_h4_affine_u_hv_source_mi_stream.py",
    "affine_cache_spec": "specs/phase3_h3_h4_affine_u_hv_source_mi_stream_5pt.yaml",
    "source_core_module": "src/autobcj_minireplay/phase3_h1_h2_current_formula_streaming.py",
    "artifact_dag_module": "src/autobcj_minireplay/artifact_dag.py",
    "graph_assembly": "artifacts/graph-color-assembly/graph_color_assembly_certificate.json",
    "old_472_table": "artifacts/symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionTable.json",
    "promoted_522_table": "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension-promotion/Phase4SymbolicDynamicKira522ReductionTable/ef730c49c5371cd1f20d44e4f7a0ae2349a3b3d999a3c65d437c2c644798ab40.json",
    "route_scaleless_witness": "artifacts/stage-s-all207-fixed-profile-lsz-dimreg-quotient/StageSAll207CanonicalRoute296ScalelessWitness/606c508dc5a5b78d474a152af6d51fd32607f451a7561fb4416d05512d78a4cd.json",
    "P_LSZ_graph_audit": "artifacts/stage-s-lsz-zero-tree-projection/StageSLSZGraphKernelAudit/1efb1cc1908eb32ff0c0bd794eee3f3a56dc0ff444062e5a426c6fff7f679e3d.json",
}
PYTHON_SOURCE_PIN_IDS = {
    pin_id
    for pin_id, path in EXPECTED_SOURCE_PIN_PATHS.items()
    if path.endswith(".py")
}
EXECUTION_SOURCE_PIN_IDS = {
    "module",
    "script",
    "gauge_contract_module",
    "H3_H4_reference_module",
    "cached_R2_module",
    "affine_cache_module",
    "source_core_module",
    "artifact_dag_module",
}


class Phase3H1H2FunctionalGaugeError(RuntimeError):
    """A source pin, namespace, exact stream, gate, or replay changed."""


class FinalCandidateLineagePending(Phase3H1H2FunctionalGaugeError):
    """The required final reconstructed candidate lineage is not registered."""


@dataclass(frozen=True, slots=True)
class ReplayResult:
    status: str
    ordered_job_chunk_roots_sha256: str
    build_execution_identity_sha256: str | None
    manifest_sha256: str
    clean_replay_sha256: str | None
    file_count: int
    write_count: int
    H1_H2_functional_gauge_gate: bool


@dataclass(frozen=True, slots=True)
class _EndpointResult:
    job_id: str
    state_count: int
    source_contributions: Mapping[tuple[int, str], source_core.RawSourceWeight]
    source_common_denominator: fmpq_mpoly
    kira_common_denominator: fmpq_mpoly
    master_numerators: Mapping[str, fmpq_mpoly]
    regular_graph_ids: tuple[str, ...]
    source_union: frozenset[tuple[int, ...]]
    route_scaleless_contribution_count: int
    ordinary_contribution_count: int
    kira_product_term_count: int
    process_maxrss_kib: int


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader with recursive duplicate-key rejection."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in result
        except TypeError as exc:
            raise Phase3H1H2FunctionalGaugeError(
                "unhashable StageSpec mapping key"
            ) from exc
        if duplicate:
            raise Phase3H1H2FunctionalGaugeError(
                f"duplicate StageSpec YAML key rejected: {key!r}"
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H1H2FunctionalGaugeError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H1H2FunctionalGaugeError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    if set(value) != expected:
        raise Phase3H1H2FunctionalGaugeError(
            f"{label} schema changed: missing={sorted(expected-set(value))}, "
            f"extra={sorted(set(value)-expected)}"
        )


def _is_hash(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and value == value.lower()
        and all(character in "0123456789abcdef" for character in value)
    )


def _require_hash(value: Any, label: str) -> str:
    if not _is_hash(value):
        raise Phase3H1H2FunctionalGaugeError(f"{label} is not a lowercase SHA-256")
    return str(value)


def _safe_logical_path(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise Phase3H1H2FunctionalGaugeError(f"unsafe {label}")
    parsed = PurePosixPath(value)
    if parsed.is_absolute() or ".." in parsed.parts or parsed.as_posix() != value:
        raise Phase3H1H2FunctionalGaugeError(f"unsafe {label}")
    return value


def _raw_sha256(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase3H1H2FunctionalGaugeError(f"cannot read pinned path {path}") from exc
    return digest.hexdigest()


def _resolve_no_symlink_workspace_path(logical: str, label: str) -> Path:
    current = ROOT.resolve(strict=True)
    parts = PurePosixPath(logical).parts
    for index, part in enumerate(parts):
        current = current / part
        try:
            entry = current.lstat()
        except OSError as exc:
            raise Phase3H1H2FunctionalGaugeError(
                f"unreadable pinned path component for {label}: {exc}"
            ) from exc
        if stat_module.S_ISLNK(entry.st_mode):
            raise Phase3H1H2FunctionalGaugeError(
                f"symlink pinned path component forbidden: {label}"
            )
        if index < len(parts) - 1 and not stat_module.S_ISDIR(entry.st_mode):
            raise Phase3H1H2FunctionalGaugeError(
                f"non-directory pinned path ancestor: {label}"
            )
    resolved = current.resolve(strict=True)
    if not resolved.is_relative_to(ROOT.resolve(strict=True)):
        raise Phase3H1H2FunctionalGaugeError(f"escaped source pin: {label}")
    return resolved


def _poly_text(value: fmpq_mpoly) -> str:
    return source_core._poly_text(value)


def _pending_registration() -> dict[str, Any]:
    return {
        "registration_state": "PENDING_FINAL_CANDIDATE",
        "formal_build_authorized": False,
        "fresh_replay_authorized": False,
        "public_zero_write_replay_authorized": False,
        "ordered_job_chunk_roots_sha256": "PENDING_FUNCTIONAL_STREAM_BUILD",
        "build_execution_identity_sha256": "PENDING_BUILD_EXECUTION_IDENTITY",
        "manifest_sha256": "PENDING_PROCESS_BOUND_MANIFEST",
        "clean_replay_sha256": "PENDING_FRESH_REPLAY",
    }


def _pending_claim() -> dict[str, Any]:
    return {
        "status": PENDING_STATUS,
        "final_candidate_lineage_bound": False,
        "H1_H2_functional_gauge_replacement_stream_count": 0,
        "required_H1_H2_functional_gauge_replacement_stream_count": JOB_COUNT,
        "exact_affine_MI_zero_slots_verified": 0,
        "required_exact_affine_MI_zero_slots": EXACT_ZERO_SLOT_COUNT,
        "route_scaleless_296_bound_independently_per_job": False,
        "ordinary_226_reduced_to_11MI_per_job": False,
        "P_LSZ_25_graph_namespace_bound_per_job": False,
        "H1_H2_functional_gauge_gate": False,
        "full_H1_H4_gauge_hard_gate": False,
        "external_target_read": False,
        "formal_artifacts_written": False,
        "scientific_full_numerator_certificate": False,
    }


def expected_job_registry() -> list[dict[str, Any]]:
    records = []
    for profile_id in PROFILE_ORDER:
        family, sheet = profile_id.split("_", 1)
        for leg in LEG_ORDER:
            records.append(
                {
                    "job_id": f"{profile_id}_leg{leg}",
                    "family_id": family,
                    "parity_sheet": sheet,
                    "profile_id": profile_id,
                    "helicities": list(FAMILY_HELICITIES[family]),
                    "replaced_external_leg": leg,
                    "status": "PENDING_FINAL_CANDIDATE_LINEAGE",
                    "job_chunk_sha256": "PENDING_FUNCTIONAL_STREAM_BUILD",
                }
            )
    return records


def obligation_ledger() -> dict[str, Any]:
    jobs = expected_job_registry()
    if len(jobs) != JOB_COUNT or [item["job_id"] for item in jobs] != list(JOB_IDS):
        raise Phase3H1H2FunctionalGaugeError("20-job enumeration changed")
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "coefficient_domain": "Frac(Q(d,x,y,z,a,b))[u]_degree_le_1",
        "chart_variable_order": ["d", "x", "y", "z", "a", "b", "u"],
        "job_count": JOB_COUNT,
        "job_order": list(JOB_IDS),
        "jobs_sha256": canonical_json_hash(jobs),
        "per_job": {
            "replacement": "epsilon_i_to_k_i_before_graph_source_scalarization",
            "ordered_source_count": SOURCE_COUNT,
            "route_scaleless_count": SCALELESS_SOURCE_COUNT,
            "ordinary_to_11MI_count": ORDINARY_SOURCE_COUNT,
            "canonical_shifted_master_count": MASTER_COUNT,
            "affine_coefficients_per_master": AFFINE_COEFFICIENT_COUNT,
            "P_LSZ_formal_graph_count": FORMAL_GRAPH_COUNT,
            "retained_regular_graph_count": REGULAR_GRAPH_COUNT,
        },
        "aggregate": {
            "ordered_source_slots": JOB_COUNT * SOURCE_COUNT,
            "route_scaleless_witness_bindings": JOB_COUNT * SCALELESS_SOURCE_COUNT,
            "ordinary_source_reduction_bindings": JOB_COUNT * ORDINARY_SOURCE_COUNT,
            "canonical_MI_affine_pairs": JOB_COUNT * MASTER_COUNT,
            "exact_affine_MI_zero_slots": EXACT_ZERO_SLOT_COUNT,
            "P_LSZ_formal_graph_bindings": JOB_COUNT * FORMAL_GRAPH_COUNT,
            "retained_regular_graph_bindings": JOB_COUNT * REGULAR_GRAPH_COUNT,
        },
        "external_target_read": False,
    }


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    view["status"] = PENDING_STATUS
    view["registration"] = _pending_registration()
    view["claim_boundary"] = _pending_claim()
    view["job_registry"] = expected_job_registry()
    return view


def scientific_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def _validate_source_pins(pins: Mapping[str, Any]) -> None:
    expected = set(EXPECTED_SOURCE_PIN_PATHS) | {"forbidden_target_modules"}
    _exact_keys(pins, expected, "source_pins")
    artifacts = {
        "graph_assembly",
        "old_472_table",
        "promoted_522_table",
        "route_scaleless_witness",
        "P_LSZ_graph_audit",
    }
    for pin_id in sorted(expected - {"forbidden_target_modules"}):
        record = _mapping(pins[pin_id], f"source_pins.{pin_id}")
        keys = {"path", "raw_sha256"}
        if pin_id in artifacts:
            keys |= {"artifact_type", "content_sha256"}
        _exact_keys(record, keys, f"source_pins.{pin_id}")
        logical = _safe_logical_path(record["path"], f"source path for {pin_id}")
        parsed = PurePosixPath(logical)
        if "__pycache__" in parsed.parts or parsed.suffix in {".pyc", ".pyo"}:
            raise Phase3H1H2FunctionalGaugeError(
                f"bytecode source pin forbidden: {pin_id}"
            )
        if logical != EXPECTED_SOURCE_PIN_PATHS[pin_id]:
            raise Phase3H1H2FunctionalGaugeError(
                f"noncanonical source-pin path: {pin_id}"
            )
        if pin_id in PYTHON_SOURCE_PIN_IDS and parsed.suffix != ".py":
            raise Phase3H1H2FunctionalGaugeError(
                f"Python source pin required: {pin_id}"
            )
        path = _resolve_no_symlink_workspace_path(logical, pin_id)
        expected_raw = record["raw_sha256"]
        if _raw_sha256(path) != _require_hash(
            expected_raw, f"source_pins.{pin_id}.raw_sha256"
        ):
            raise Phase3H1H2FunctionalGaugeError(f"stale raw source pin: {pin_id}")
        if pin_id in artifacts:
            _require_hash(record["content_sha256"], f"{pin_id}.content_sha256")
    forbidden = list(_sequence(pins["forbidden_target_modules"], "target denylist"))
    if forbidden != list(FORBIDDEN_TARGET_MODULES):
        raise Phase3H1H2FunctionalGaugeError("target denylist changed")


def _registered_claim(value: Mapping[str, Any]) -> bool:
    expected = {
        "status": VERIFIED_STATUS,
        "final_candidate_lineage_bound": True,
        "H1_H2_functional_gauge_replacement_stream_count": JOB_COUNT,
        "required_H1_H2_functional_gauge_replacement_stream_count": JOB_COUNT,
        "exact_affine_MI_zero_slots_verified": EXACT_ZERO_SLOT_COUNT,
        "required_exact_affine_MI_zero_slots": EXACT_ZERO_SLOT_COUNT,
        "route_scaleless_296_bound_independently_per_job": True,
        "ordinary_226_reduced_to_11MI_per_job": True,
        "P_LSZ_25_graph_namespace_bound_per_job": True,
        "H1_H2_functional_gauge_gate": True,
        "full_H1_H4_gauge_hard_gate": False,
        "external_target_read": False,
        "formal_artifacts_written": True,
        "scientific_full_numerator_certificate": False,
    }
    return dict(value) == expected


def _pending_final_candidate_lineage() -> dict[str, Any]:
    return {
        "registration_state": "PENDING",
        "producer_path": "PENDING_ATTESTED_R2",
        "path": "PENDING_REGISTERED_H1_H2_RECONSTRUCTED_RATIONAL_FUNCTION_LINEAGE",
        "artifact_type": "Phase3H1H2CurrentFormulaRationalCandidateMaps",
        "content_sha256": "PENDING_REGISTERED_H1_H2_RECONSTRUCTED_RATIONAL_FUNCTION_LINEAGE",
        "R2_identity_attestation_closure": {
            "registration_state": "PENDING_IF_R2_SELECTED",
            "R2_spec_path": "specs/phase3_h1_h2_cached_rational_function_formal_successor_r2_5pt.yaml",
            "shared_output_root": "artifacts/phase3-h1-h2-current-formula-rational-function-theorem",
            "attestation_root": "artifacts/phase3-h1-h2-cached-rational-function-formal-successor-r2-attestations",
            "candidate_maps_sha256": "PENDING_R2_CANDIDATE_MAPS",
            "clean_replay_sha256": "PENDING_R2_CLEAN_REPLAY",
            "build_execution_identity_sha256": "PENDING_R2_BUILD_EXECUTION_IDENTITY",
            "replay_execution_attestation_sha256": "PENDING_R2_REPLAY_EXECUTION_ATTESTATION",
            "attestation_closure_sha256": "PENDING_R2_ATTESTATION_CLOSURE",
        },
        "required_payload_contract": {
            "accepted_producer_paths": [
                "phase3_h1_h2_cached_rational_function_formal_successor_R2",
            ],
            "ordered_profile_ids": list(PROFILE_ORDER),
            "content_addressed_candidate_maps_required": True,
            "candidate_freeze_required": True,
            "target_imported_before_candidate_freeze": False,
            "known_answer_artifact_accepted": False,
            "superseded_candidate_artifact_accepted": False,
            "cached_R2_naked_candidate_map_or_clean_accepted": False,
            "cached_R2_typed_identity_attestation_closure_required": True,
        },
    }


def validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        _mapping(spec, "StageSpec"),
        {
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "read_boundary",
            "final_candidate_lineage",
            "functional_stream_contract",
            "reduction_contract",
            "P_LSZ_contract",
            "hard_gate_consumer_contract",
            "execution",
            "job_registry",
            "formal_protocol",
            "registration",
            "claim_boundary",
        },
        "StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "target_unread_H1_H2_twenty_functional_epsilon_to_k_affine_MI_zero_streams"
    ):
        raise Phase3H1H2FunctionalGaugeError("StageSpec identity changed")
    _validate_source_pins(_mapping(spec["source_pins"], "source_pins"))
    if spec["read_boundary"] != {
        "external_target_module_value_or_artifact_read": False,
        "known_answer_module_value_or_artifact_read": False,
        "superseded_candidate_lineage_consumed": False,
        "master_integral_evaluated": False,
        "normal_helicity_endpoint_result_substitutes_for_gauge_stream": False,
        "historical_tree_or_point_Ward_consumed": False,
        "reconstructed_rational_function_metadata_read_only_after_registration": True,
    }:
        raise Phase3H1H2FunctionalGaugeError("read boundary changed")

    lineage = _mapping(spec["final_candidate_lineage"], "final candidate lineage")
    _exact_keys(
        lineage,
        {
            "registration_state",
            "producer_path",
            "path",
            "artifact_type",
            "content_sha256",
            "R2_identity_attestation_closure",
            "required_payload_contract",
        },
        "final candidate lineage",
    )
    pending_lineage = {
        "registration_state": "PENDING",
        "producer_path": "PENDING_ATTESTED_R2",
        "path": "PENDING_REGISTERED_H1_H2_RECONSTRUCTED_RATIONAL_FUNCTION_LINEAGE",
        "artifact_type": "Phase3H1H2CurrentFormulaRationalCandidateMaps",
        "content_sha256": "PENDING_REGISTERED_H1_H2_RECONSTRUCTED_RATIONAL_FUNCTION_LINEAGE",
        "R2_identity_attestation_closure": {
            "registration_state": "PENDING_IF_R2_SELECTED",
            "R2_spec_path": "specs/phase3_h1_h2_cached_rational_function_formal_successor_r2_5pt.yaml",
            "shared_output_root": "artifacts/phase3-h1-h2-current-formula-rational-function-theorem",
            "attestation_root": "artifacts/phase3-h1-h2-cached-rational-function-formal-successor-r2-attestations",
            "candidate_maps_sha256": "PENDING_R2_CANDIDATE_MAPS",
            "clean_replay_sha256": "PENDING_R2_CLEAN_REPLAY",
            "build_execution_identity_sha256": "PENDING_R2_BUILD_EXECUTION_IDENTITY",
            "replay_execution_attestation_sha256": "PENDING_R2_REPLAY_EXECUTION_ATTESTATION",
            "attestation_closure_sha256": "PENDING_R2_ATTESTATION_CLOSURE",
        },
        "required_payload_contract": {
            "accepted_producer_paths": [
                "phase3_h1_h2_cached_rational_function_formal_successor_R2",
            ],
            "ordered_profile_ids": list(PROFILE_ORDER),
            "content_addressed_candidate_maps_required": True,
            "candidate_freeze_required": True,
            "target_imported_before_candidate_freeze": False,
            "known_answer_artifact_accepted": False,
            "superseded_candidate_artifact_accepted": False,
            "cached_R2_naked_candidate_map_or_clean_accepted": False,
            "cached_R2_typed_identity_attestation_closure_required": True,
        },
    }
    if lineage["registration_state"] == "PENDING":
        if dict(lineage) != pending_lineage:
            raise Phase3H1H2FunctionalGaugeError("pending candidate boundary changed")
    elif lineage["registration_state"] == "REGISTERED":
        producer_path = lineage["producer_path"]
        closure = _mapping(
            lineage["R2_identity_attestation_closure"],
            "R2 identity-attestation closure",
        )
        if (
            _safe_logical_path(lineage["path"], "candidate lineage path")
            != lineage["path"]
            or not _is_hash(lineage["content_sha256"])
            or lineage["artifact_type"]
            != "Phase3H1H2CurrentFormulaRationalCandidateMaps"
            or lineage["required_payload_contract"]
            != pending_lineage["required_payload_contract"]
            or producer_path
            not in pending_lineage["required_payload_contract"][
                "accepted_producer_paths"
            ]
        ):
            raise Phase3H1H2FunctionalGaugeError("registered candidate contract changed")
        _exact_keys(
            closure,
            {
                "registration_state",
                "R2_spec_path",
                "shared_output_root",
                "attestation_root",
                "candidate_maps_sha256",
                "clean_replay_sha256",
                "build_execution_identity_sha256",
                "replay_execution_attestation_sha256",
                "attestation_closure_sha256",
            },
            "R2 identity-attestation closure",
        )
        if (
            closure["registration_state"] != "REGISTERED"
            or closure["R2_spec_path"]
            != "specs/phase3_h1_h2_cached_rational_function_formal_successor_r2_5pt.yaml"
            or closure["shared_output_root"]
            != "artifacts/phase3-h1-h2-current-formula-rational-function-theorem"
            or closure["attestation_root"]
            != "artifacts/phase3-h1-h2-cached-rational-function-formal-successor-r2-attestations"
            or any(
                not _is_hash(closure[key])
                for key in (
                    "candidate_maps_sha256",
                    "clean_replay_sha256",
                    "build_execution_identity_sha256",
                    "replay_execution_attestation_sha256",
                    "attestation_closure_sha256",
                )
            )
        ):
            raise Phase3H1H2FunctionalGaugeError(
                "cached R2 requires a registered typed identity-attestation closure"
            )
    else:
        raise Phase3H1H2FunctionalGaugeError("candidate registration state changed")

    if spec["functional_stream_contract"] != {
        "families": list(FAMILY_ORDER),
        "parity_sheets": list(SHEET_ORDER),
        "external_legs": list(LEG_ORDER),
        "job_order": list(JOB_IDS),
        "job_count": JOB_COUNT,
        "replacement": "epsilon_i_to_k_i_before_graph_source_scalarization",
        "coefficient_domain": "Frac(Q(d,x,y,z,a,b))[u]_degree_le_1",
        "fit_state_counts": [0, 1],
        "canonical_shifted_master_count": MASTER_COUNT,
        "affine_coefficients_per_master": AFFINE_COEFFICIENT_COUNT,
        "exact_zero_slots": EXACT_ZERO_SLOT_COUNT,
        "lossless_source_and_MI_payloads": True,
    }:
        raise Phase3H1H2FunctionalGaugeError("functional stream contract changed")
    if spec["reduction_contract"] != {
        "ordered_source_count_per_job": SOURCE_COUNT,
        "ordered_exponents_sha256": COMBINED_EXPONENTS_SHA256,
        "route_scaleless_count_per_job": SCALELESS_SOURCE_COUNT,
        "route_scaleless_exponents_sha256": SCALELESS_EXPONENTS_SHA256,
        "route_scaleless_requires_independent_witness": True,
        "ordinary_count_per_job": ORDINARY_SOURCE_COUNT,
        "ordinary_exponents_sha256": ORDINARY_EXPONENTS_SHA256,
        "ordinary_rows_reduced_through_promoted_Kira_to_11MI": True,
        "ordinary_source_coefficients_individually_zero_required": False,
    }:
        raise Phase3H1H2FunctionalGaugeError("522 reduction contract changed")
    if spec["P_LSZ_contract"] != {
        "domain_dimension": 56,
        "rank": REGULAR_GRAPH_COUNT,
        "kernel_dimension": FORMAL_GRAPH_COUNT,
        "formal_graph_count": FORMAL_GRAPH_COUNT,
        "regular_graph_count": REGULAR_GRAPH_COUNT,
        "formal_graph_ids_sha256": FORMAL_GRAPH_IDS_SHA256,
        "regular_graph_ids_sha256": REGULAR_GRAPH_IDS_SHA256,
        "acts_before_helicity_scalarization": True,
        "formal_graph_namespace": "formal_external_graph_ids",
        "source_namespace": "canonical_five_index_exponents",
        "namespaces_strictly_disjoint": True,
        "formal_graphs_called_scaleless_IBP_or_integration_zero": False,
    }:
        raise Phase3H1H2FunctionalGaugeError("P_LSZ contract changed")
    if spec["hard_gate_consumer_contract"] != {
        "consumer_stage_id": gauge_contract.STAGE_ID,
        "required_full_job_count": gauge_contract.JOB_COUNT,
        "H1_H2_producer_job_order": list(JOB_IDS),
        "H3_H4_reference_stage_id": H3_H4_stream.STAGE_ID,
        "H3_H4_reference_job_order": list(H3_H4_stream.JOB_IDS),
        "future_composition_job_order": list(JOB_IDS + H3_H4_stream.JOB_IDS),
        "H1_H2_exact_affine_MI_zero_slots": EXACT_ZERO_SLOT_COUNT,
        "H3_H4_exact_affine_MI_zero_slots": H3_H4_stream.EXACT_ZERO_SLOT_COUNT,
        "full_H1_H4_exact_affine_MI_zero_slots": (
            EXACT_ZERO_SLOT_COUNT + H3_H4_stream.EXACT_ZERO_SLOT_COUNT
        ),
        "tree_or_point_Ward_evidence_accepted_as_functional_stream": False,
    }:
        raise Phase3H1H2FunctionalGaugeError("hard-gate consumer contract changed")
    execution = spec["execution"]
    if execution != {
        "required_MemAvailable_GiB": REQUIRED_AVAILABLE_GIB,
        "maximum_swap_used_bytes": MAX_SWAP_USED_BYTES,
        "default_workers": 4,
        "maximum_workers": 4,
        "estimated_peak_GiB_per_worker": 20,
        "estimated_parent_and_serialized_payload_GiB": 8,
        "estimated_default_aggregate_peak_GiB": 88,
        "master_polynomial_cache_entries": 2,
        "worker_start_method": "fork",
        "one_job_runs_u0_then_u1_in_one_worker": True,
        "worker_reuses_read_only_promoted_Kira_pullback_cache_across_jobs": True,
        "heavy_stage_exclusive_scheduler_required": True,
        "conflicting_process_tokens": list(CONFLICTING_PROCESS_TOKENS),
        "conflict_scan_required_before_worker_fork": True,
    }:
        raise Phase3H1H2FunctionalGaugeError("execution contract changed")
    job_registry = list(_sequence(spec["job_registry"], "job registry"))
    pending_jobs = job_registry == expected_job_registry()
    registered_jobs = len(job_registry) == JOB_COUNT
    if registered_jobs:
        for expected_job, raw_job in zip(
            expected_job_registry(), job_registry, strict=True
        ):
            job = _mapping(raw_job, "registered job")
            registered_jobs = registered_jobs and (
                set(job) == set(expected_job)
                and all(
                    job[key] == expected_job[key]
                    for key in expected_job
                    if key not in {"status", "job_chunk_sha256"}
                )
                and job.get("status") == "REGISTERED_VERIFIED"
                and _is_hash(job.get("job_chunk_sha256"))
            )
    if not pending_jobs and not registered_jobs:
        raise Phase3H1H2FunctionalGaugeError("20-job registry changed")
    if spec["formal_protocol"] != {
        "artifact_root": "artifacts/phase3-h1-h2-functional-gauge-replacement-stream",
        "job_artifact_type": JOB_TYPE,
        "build_execution_identity_artifact_type": IDENTITY_TYPE,
        "manifest_artifact_type": MANIFEST_TYPE,
        "clean_replay_artifact_type": CLEAN_TYPE,
        "job_chunk_count": JOB_COUNT,
        "content_hashed_member_count_before_manifest": JOB_COUNT + 1,
        "manifest_object_ordinal": JOB_COUNT + 2,
        "clean_object_ordinal": JOB_COUNT + 3,
        "create_once": True,
        "canonical_compact_JSON_plus_LF": True,
        "unhashed_metadata_forbidden": True,
        "no_follow_dirfd_publish": True,
        "atomic_temp_fsync_hardlink_publish": True,
        "exact_directory_mode": "0755",
        "exact_file_mode": "0644",
        "manifest_written_root_last": True,
        "fresh_full_recompute_before_clean_append": True,
        "clean_replay_terminal_root_last": True,
        "registered_public_replay_zero_write": True,
        "recursive_inventory_exact": True,
    }:
        raise Phase3H1H2FunctionalGaugeError("formal protocol changed")

    registration = _mapping(spec["registration"], "registration")
    _exact_keys(registration, set(_pending_registration()), "registration")
    state = registration["registration_state"]
    if state == "PENDING_FINAL_CANDIDATE":
        if dict(registration) != _pending_registration():
            raise Phase3H1H2FunctionalGaugeError("pending registration changed")
    elif state in {"BUILD_REGISTERED", "MANIFEST_REGISTERED", "FULLY_REGISTERED"}:
        if lineage["registration_state"] != "REGISTERED":
            raise Phase3H1H2FunctionalGaugeError(
                "formal registration precedes final candidate registration"
            )
        _require_hash(
            registration["ordered_job_chunk_roots_sha256"],
            "registration.ordered_job_chunk_roots_sha256",
        )
        if state == "BUILD_REGISTERED":
            if (
                registration["formal_build_authorized"] is not True
                or registration["fresh_replay_authorized"] is not False
                or registration["public_zero_write_replay_authorized"] is not False
                or registration["build_execution_identity_sha256"]
                != "PENDING_BUILD_EXECUTION_IDENTITY"
                or registration["manifest_sha256"]
                != "PENDING_PROCESS_BOUND_MANIFEST"
                or registration["clean_replay_sha256"] != "PENDING_FRESH_REPLAY"
            ):
                raise Phase3H1H2FunctionalGaugeError("build registration changed")
        else:
            _require_hash(
                registration["build_execution_identity_sha256"],
                "registration.build_execution_identity_sha256",
            )
            _require_hash(registration["manifest_sha256"], "registration.manifest_sha256")
            if state == "MANIFEST_REGISTERED":
                if (
                    registration["formal_build_authorized"] is not False
                    or registration["fresh_replay_authorized"] is not True
                    or registration["public_zero_write_replay_authorized"] is not False
                    or registration["clean_replay_sha256"] != "PENDING_FRESH_REPLAY"
                ):
                    raise Phase3H1H2FunctionalGaugeError(
                        "manifest registration changed"
                    )
            elif (
                registration["formal_build_authorized"] is not False
                or registration["fresh_replay_authorized"] is not False
                or registration["public_zero_write_replay_authorized"] is not True
                or not _is_hash(registration["clean_replay_sha256"])
            ):
                raise Phase3H1H2FunctionalGaugeError("full registration changed")
    else:
        raise Phase3H1H2FunctionalGaugeError("registration state changed")
    if state == "FULLY_REGISTERED" and canonical_json_hash(
        [record["job_chunk_sha256"] for record in job_registry]
    ) != registration["ordered_job_chunk_roots_sha256"]:
        raise Phase3H1H2FunctionalGaugeError(
            "registered job roots do not match aggregate root"
        )

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    _exact_keys(claim, set(_pending_claim()), "claim boundary")
    if spec["status"] == PENDING_STATUS:
        if (
            dict(claim) != _pending_claim()
            or state
            not in {
                "PENDING_FINAL_CANDIDATE",
                "BUILD_REGISTERED",
                "MANIFEST_REGISTERED",
            }
            or not (pending_jobs or registered_jobs)
        ):
            raise Phase3H1H2FunctionalGaugeError("pending claim boundary changed")
    elif spec["status"] == VERIFIED_STATUS:
        if (
            not _registered_claim(claim)
            or state != "FULLY_REGISTERED"
            or not registered_jobs
        ):
            raise Phase3H1H2FunctionalGaugeError("registered claim boundary changed")
    else:
        raise Phase3H1H2FunctionalGaugeError("StageSpec status changed")


def load_spec(path: str | Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    spec_path = Path(path)
    try:
        raw = spec_path.read_bytes()
        parsed = yaml.load(raw.decode("utf-8"), Loader=_UniqueKeyLoader)
    except Phase3H1H2FunctionalGaugeError:
        raise
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H2FunctionalGaugeError(f"cannot load StageSpec: {exc}") from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_spec(spec)
    return spec, sha256(raw).hexdigest(), scientific_spec_hash(spec)


def _read_pin_artifact(spec: Mapping[str, Any], pin_id: str) -> dict[str, Any]:
    pin = spec["source_pins"][pin_id]
    try:
        artifact = read_artifact(
            ROOT / pin["path"], expected_content_hash=pin["content_sha256"]
        )
    except ArtifactValidationError as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"invalid pinned artifact {pin_id}: {exc}"
        ) from exc
    if artifact["artifact_type"] != pin["artifact_type"]:
        raise Phase3H1H2FunctionalGaugeError(f"artifact type changed: {pin_id}")
    return artifact


def _audit_static_target_boundary(spec: Mapping[str, Any]) -> None:
    imports: set[str] = set()
    for pin_id in sorted(EXECUTION_SOURCE_PIN_IDS):
        path = ROOT / spec["source_pins"][pin_id]["path"]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
    forbidden = []
    for imported in imports:
        normalized = imported.lstrip(".")
        for target in FORBIDDEN_TARGET_MODULES:
            if normalized == target or normalized.endswith(target.rsplit(".", 1)[-1]):
                forbidden.append(imported)
    if forbidden:
        raise Phase3H1H2FunctionalGaugeError(
            f"external target import boundary failed: {sorted(set(forbidden))}"
        )


def audit_hard_gate_consumer_contract(
    *,
    ledger: Mapping[str, Any] | None = None,
    H3_H4_job_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Prove exact positive compatibility with the existing 40-job consumer."""

    value = gauge_contract.build_obligation_ledger() if ledger is None else ledger
    jobs = list(_sequence(value.get("jobs"), "hard-gate jobs"))
    per_job = _mapping(value.get("per_job_contract"), "hard-gate per-job contract")
    all_job_ids = [record.get("job_id") for record in jobs]
    H1_H2_ids = [
        record.get("job_id")
        for record in jobs
        if record.get("family_id") in FAMILY_ORDER
    ]
    reference_ids = list(
        H3_H4_stream.JOB_IDS if H3_H4_job_ids is None else H3_H4_job_ids
    )
    expected_full = list(JOB_IDS + H3_H4_stream.JOB_IDS)
    if (
        value.get("job_count") != gauge_contract.JOB_COUNT
        or all_job_ids != expected_full
        or H1_H2_ids != list(JOB_IDS)
        or reference_ids != list(H3_H4_stream.JOB_IDS)
        or list(JOB_IDS) + reference_ids != expected_full
        or set(JOB_IDS) & set(reference_ids)
        or per_job.get("replacement")
        != "epsilon_i_to_k_i_before_graph_scalarization"
        or per_job.get("ordered_source_count") != SOURCE_COUNT
        or per_job.get("route_scaleless_source_count") != SCALELESS_SOURCE_COUNT
        or per_job.get("ordinary_source_count_reduced_to_MI")
        != ORDINARY_SOURCE_COUNT
        or per_job.get("canonical_shifted_master_count") != MASTER_COUNT
        or per_job.get("affine_u_coefficient_count_per_master")
        != AFFINE_COEFFICIENT_COUNT
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "H1/H2 producer is incompatible with the 40-job hard-gate consumer"
        )
    return {
        "consumer_stage_id": gauge_contract.STAGE_ID,
        "consumer_job_count": gauge_contract.JOB_COUNT,
        "H1_H2_producer_job_count": JOB_COUNT,
        "H3_H4_reference_job_count": H3_H4_stream.JOB_COUNT,
        "future_composed_job_count": JOB_COUNT + H3_H4_stream.JOB_COUNT,
        "future_composed_job_order_sha256": canonical_json_hash(expected_full),
        "full_exact_affine_MI_zero_slot_count": (
            EXACT_ZERO_SLOT_COUNT + H3_H4_stream.EXACT_ZERO_SLOT_COUNT
        ),
        "tree_or_point_Ward_consumed": False,
        "compatible": True,
    }


def audit_upstream_contracts(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Audit the promoted rows, independent scaleless proof, and P_LSZ IDs."""

    _audit_static_target_boundary(spec)
    hard_gate_spec = gauge_contract.load_stage_spec(
        ROOT / spec["source_pins"]["gauge_contract_spec"]["path"]
    )
    hard_gate_ledger = gauge_contract.build_obligation_ledger()
    consumer = audit_hard_gate_consumer_contract(ledger=hard_gate_ledger)
    hard_gate_jobs = hard_gate_ledger["jobs"]
    consumed_jobs = [
        record["job_id"]
        for record in hard_gate_jobs
        if record["family_id"] in FAMILY_ORDER
    ]
    per_job = hard_gate_ledger["per_job_contract"]
    if (
        consumed_jobs != list(JOB_IDS)
        or hard_gate_spec["gauge_job_contract"]["job_count"] != 40
        or per_job["ordered_source_count"] != SOURCE_COUNT
        or per_job["route_scaleless_source_count"] != SCALELESS_SOURCE_COUNT
        or per_job["ordinary_source_count_reduced_to_MI"] != ORDINARY_SOURCE_COUNT
        or per_job["canonical_shifted_master_count"] != MASTER_COUNT
        or per_job["affine_u_coefficient_count_per_master"]
        != AFFINE_COEFFICIENT_COUNT
        or hard_gate_spec["P_LSZ_witness_contract"]["formal_graph_count"]
        != FORMAL_GRAPH_COUNT
        or hard_gate_spec["P_LSZ_witness_contract"]["regular_graph_count"]
        != REGULAR_GRAPH_COUNT
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "H1--H2 gauge hard-gate obligation consumption changed"
        )
    promoted = _read_pin_artifact(spec, "promoted_522_table")
    route = _read_pin_artifact(spec, "route_scaleless_witness")
    graph = _read_pin_artifact(spec, "P_LSZ_graph_audit")
    assembly = _read_pin_artifact(spec, "graph_assembly")
    _read_pin_artifact(spec, "old_472_table")

    payload = promoted["payload"]
    rows = list(_sequence(payload["rows"], "promoted rows"))
    coverage = _mapping(payload["source_coverage"], "source coverage")
    if (
        len(rows) != SOURCE_COUNT
        or [row.get("source_ordinal") for row in rows] != list(range(SOURCE_COUNT))
        or coverage.get("source_count") != SOURCE_COUNT
        or coverage.get("symbolic_zero_count") != SCALELESS_SOURCE_COUNT
        or coverage.get("ordinary_nonzero_count") != ORDINARY_SOURCE_COUNT
        or coverage.get("ordered_exponents_sha256") != COMBINED_EXPONENTS_SHA256
    ):
        raise Phase3H1H2FunctionalGaugeError("promoted 522 inventory changed")
    zero = [row["indices"] for row in rows if row["symbolic_zero"]]
    ordinary = [row["indices"] for row in rows if not row["symbolic_zero"]]
    if (
        canonical_json_hash(zero) != SCALELESS_EXPONENTS_SHA256
        or canonical_json_hash(ordinary) != ORDINARY_EXPONENTS_SHA256
        or len(payload["bases"]["shifted_master_ids"]) != MASTER_COUNT
        or payload["bases"]["shifted_master_ids"] != list(source_core.MASTER_IDS)
    ):
        raise Phase3H1H2FunctionalGaugeError("promoted source/MI order changed")

    route_payload = route["payload"]
    route_records = list(route_payload["route_proof_records"])
    if (
        route_payload["actual_row_count"] != SCALELESS_SOURCE_COUNT
        or route_payload["actual_rows_sha256"] != SCALELESS_EXPONENTS_SHA256
        or route_payload["all_296_independently_dimreg_scaleless_zero"] is not True
        or route_payload["normalized_kira_scaleless_witness_consumed"] is not False
        or route_payload["formal_external_graphs_called_scaleless_or_IBP_zero"]
        is not False
        or len(route_records) != SCALELESS_SOURCE_COUNT
        or {tuple(record["indices"]) for record in route_records}
        != {tuple(indices) for indices in zero}
    ):
        raise Phase3H1H2FunctionalGaugeError("independent 296-row witness changed")

    graph_payload = graph["payload"]
    formal_ids = sorted(record["graph_id"] for record in graph_payload["formal_graph_records"])
    regular_ids = sorted(record[0] for record in graph_payload["regular_graph_records"])
    by_leg = list(graph_payload["kernel_graphs_by_external_leg"])
    if (
        graph_payload["P_LSZ_domain_dimension"] != 56
        or graph_payload["P_LSZ_rank"] != REGULAR_GRAPH_COUNT
        or graph_payload["P_LSZ_kernel_dimension"] != FORMAL_GRAPH_COUNT
        or graph_payload["P_LSZ_is_applied_before_helicity_scalarization"] is not True
        or graph_payload["formal_external_bubbles_called_scaleless_IBP_or_integration_zero"]
        is not False
        or len(formal_ids) != FORMAL_GRAPH_COUNT
        or len(regular_ids) != REGULAR_GRAPH_COUNT
        or canonical_json_hash(formal_ids) != FORMAL_GRAPH_IDS_SHA256
        or canonical_json_hash(regular_ids) != REGULAR_GRAPH_IDS_SHA256
        or len(by_leg) != 5
        or any(record["kernel_graph_count"] != 5 for record in by_leg)
        or set(formal_ids) & set(regular_ids)
    ):
        raise Phase3H1H2FunctionalGaugeError("P_LSZ graph namespace changed")

    source_tokens = {tuple(row["indices"]) for row in rows}
    if len(source_tokens) != SOURCE_COUNT:
        raise Phase3H1H2FunctionalGaugeError("522 exponent namespace is not unique")
    route_by_indices = {tuple(record["indices"]): record for record in route_records}
    return {
        "promoted_artifact": promoted,
        "route_artifact": route,
        "graph_artifact": graph,
        "assembly_artifact": assembly,
        "rows": rows,
        "row_by_indices": {tuple(row["indices"]): row for row in rows},
        "route_by_indices": route_by_indices,
        "formal_graph_ids": formal_ids,
        "regular_graph_ids": regular_ids,
        "kernel_graphs_by_leg": {
            int(record["external_leg"]): list(record["kernel_graph_ids"])
            for record in by_leg
        },
        "source_partition": [SOURCE_COUNT, SCALELESS_SOURCE_COUNT, ORDINARY_SOURCE_COUNT],
        "P_LSZ_partition": [56, REGULAR_GRAPH_COUNT, FORMAL_GRAPH_COUNT],
        "gauge_hard_gate_parent_job_count": 40,
        "consumed_H1_H2_obligation_job_count": len(consumed_jobs),
        "consumed_H1_H2_obligation_jobs_sha256": canonical_json_hash(consumed_jobs),
        "hard_gate_consumer_contract": consumer,
        "external_target_read": False,
    }


def _audit_R2_identity_attestation_closure(
    lineage: Mapping[str, Any],
) -> None:
    """Replay R2's only downstream API over both exact registered trees."""

    if lineage["producer_path"] != "phase3_h1_h2_cached_rational_function_formal_successor_R2":
        raise Phase3H1H2FunctionalGaugeError(
            "H1/H2 gauge admission requires the attested R2 producer"
        )
    closure = _mapping(
        lineage["R2_identity_attestation_closure"],
        "R2 identity-attestation closure",
    )
    try:
        from . import (
            phase3_h1_h2_cached_rational_function_formal_successor_r2 as cached_R2,
        )

        result = cached_R2.successor_promotion_attestation_closure(
            spec_path=ROOT / closure["R2_spec_path"],
            output_root=ROOT / closure["shared_output_root"],
            attestation_root=ROOT / closure["attestation_root"],
        )
    except Exception as exc:
        raise Phase3H1H2FunctionalGaugeError(
            "R2 public two-tree identity-attestation closure failed"
        ) from exc
    result = dict(_mapping(result, "R2 public attestation closure result"))
    expected_result_keys = {
        "schema_version",
        "stage_id",
        "candidate_maps_sha256",
        "clean_replay_sha256",
        "build_execution_identity_sha256",
        "replay_execution_attestation_sha256",
        "shared_complete_strong_tree_sha256",
        "attestation_complete_strong_tree_sha256",
        "build_replay_kernel_identities_distinct",
        "build_replay_public_kernel_identities_pairwise_distinct",
        "entry_and_executable_content_identical",
        "legacy_shared_four_object_science_reverified",
        "public_two_tree_zero_write",
        "synthetic_protocol_fixture",
        "attestation_closure_sha256",
        "public_verifier_process_identity_sha256",
    }
    _exact_keys(result, expected_result_keys, "R2 public attestation closure result")
    closure_core = {
        key: value
        for key, value in result.items()
        if key
        not in {
            "attestation_closure_sha256",
            "public_verifier_process_identity_sha256",
        }
    }
    expected = {
        "candidate_maps_sha256": lineage["content_sha256"],
        "clean_replay_sha256": closure["clean_replay_sha256"],
        "build_execution_identity_sha256": closure[
            "build_execution_identity_sha256"
        ],
        "replay_execution_attestation_sha256": closure[
            "replay_execution_attestation_sha256"
        ],
        "attestation_closure_sha256": closure["attestation_closure_sha256"],
    }
    if (
        result["schema_version"] != 1
        or result["stage_id"] != cached_R2.STAGE_ID
        or result["attestation_closure_sha256"]
        != canonical_json_hash(closure_core)
        or not _is_hash(result["public_verifier_process_identity_sha256"])
        or closure["candidate_maps_sha256"] != lineage["content_sha256"]
        or any(result.get(key) != value for key, value in expected.items())
        or result.get("build_replay_kernel_identities_distinct") is not True
        or result.get("build_replay_public_kernel_identities_pairwise_distinct")
        is not True
        or result.get("entry_and_executable_content_identical") is not True
        or result.get("legacy_shared_four_object_science_reverified") is not True
        or result.get("public_two_tree_zero_write") is not True
        or result.get("synthetic_protocol_fixture") is not False
        or not _is_hash(result.get("shared_complete_strong_tree_sha256"))
        or not _is_hash(result.get("attestation_complete_strong_tree_sha256"))
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "R2 public attestation closure does not bind candidate/clean/identity roots"
        )


def _audit_final_candidate(
    spec: Mapping[str, Any], upstream: Mapping[str, Any]
) -> dict[str, Any]:
    lineage = spec["final_candidate_lineage"]
    if lineage["registration_state"] != "REGISTERED":
        raise FinalCandidateLineagePending(BLOCKER)
    if lineage["producer_path"] != "phase3_h1_h2_cached_rational_function_formal_successor_R2":
        raise Phase3H1H2FunctionalGaugeError(
            "uncached R1/naked candidate maps cannot enter H1/H2 gauge admission"
        )
    _audit_R2_identity_attestation_closure(lineage)
    logical = _safe_logical_path(lineage["path"], "candidate lineage path")
    resolved = _resolve_no_symlink_workspace_path(logical, "candidate lineage")
    try:
        artifact = read_artifact(
            resolved, expected_content_hash=lineage["content_sha256"]
        )
    except (ArtifactValidationError, OSError) as exc:
        raise Phase3H1H2FunctionalGaugeError(
            "registered final candidate lineage is unreadable"
        ) from exc
    if artifact["artifact_type"] != lineage["artifact_type"]:
        raise Phase3H1H2FunctionalGaugeError("final candidate artifact type changed")
    payload = _mapping(artifact["payload"], "final candidate payload")
    if (
        payload.get("status")
        != "PHASE3_H1_H2_CURRENT_FORMULA_RATIONAL_CANDIDATES_FROZEN"
        or payload.get("target_modules_imported_before_candidate_freeze") is not False
        or payload.get("formal_CAS_written_during_candidate_construction") is not False
        or not _is_hash(payload.get("candidate_freeze_sha256"))
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "registered reconstructed rational-function boundary changed"
        )
    profiles = list(_sequence(payload.get("ordered_profiles"), "candidate profiles"))
    if [record.get("profile_id") for record in profiles] != list(PROFILE_ORDER):
        raise Phase3H1H2FunctionalGaugeError(
            "registered reconstructed rational-function profile order changed"
        )
    for raw_record in profiles:
        record = _mapping(raw_record, "candidate profile")
        if set(record) != {"profile_id", "candidate", "candidate_sha256", "summary"}:
            raise Phase3H1H2FunctionalGaugeError("candidate profile schema changed")
        candidate = _mapping(record["candidate"], "candidate rational function")
        if (
            set(candidate) != CANDIDATE_FIELDS
            or not isinstance(candidate.get("numerator"), str)
            or not candidate["numerator"]
            or not isinstance(candidate.get("denominator"), str)
            or not candidate["denominator"]
            or any(
                type(candidate[key]) is not int or candidate[key] < 1
                for key in ("numerator_term_count", "denominator_term_count")
            )
            or any(
                type(candidate[key]) is not int or candidate[key] < 0
                for key in ("numerator_total_degree", "denominator_total_degree")
            )
            or any(
                not isinstance(candidate[key], list)
                or len(candidate[key]) != 5
                or any(type(value) is not int or value < 0 for value in candidate[key])
                for key in ("numerator_multidegree", "denominator_multidegree")
            )
            or canonical_json_hash(candidate) != record["candidate_sha256"]
        ):
            raise Phase3H1H2FunctionalGaugeError(
                "candidate rational function is not losslessly content-addressed"
            )
    if (
        lineage["producer_path"]
        == "phase3_h1_h2_cached_rational_function_formal_successor_R2"
        and lineage["required_payload_contract"][
            "cached_R2_typed_identity_attestation_closure_required"
        ]
        is not True
    ):
        raise Phase3H1H2FunctionalGaugeError("cached R2 closure contract changed")
    return artifact


def inspect_readiness(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> dict[str, Any]:
    spec, raw_hash, science_hash = load_spec(spec_path)
    upstream = audit_upstream_contracts(spec)
    lineage_registered = spec["final_candidate_lineage"]["registration_state"] == "REGISTERED"
    resources = resource_gate_status()
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "stage_spec_raw_sha256": raw_hash,
        "stage_spec_scientific_sha256": science_hash,
        "job_count": JOB_COUNT,
        "job_order": list(JOB_IDS),
        "source_partition": upstream["source_partition"],
        "P_LSZ_partition": upstream["P_LSZ_partition"],
        "exact_affine_MI_zero_slots_required": EXACT_ZERO_SLOT_COUNT,
        "hard_gate_consumer_contract": upstream["hard_gate_consumer_contract"],
        "final_candidate_lineage_registered": lineage_registered,
        "final_candidate_artifact_type": spec["final_candidate_lineage"]["artifact_type"],
        "cached_R2_requires_typed_identity_attestation_closure": spec["final_candidate_lineage"][
            "required_payload_contract"
        ]["cached_R2_typed_identity_attestation_closure_required"],
        "ordered_blockers": [] if lineage_registered else [BLOCKER],
        "resource_gate": resources,
        "production_build_authorized": spec["registration"]["formal_build_authorized"],
        "H1_H2_functional_gauge_gate": False,
        "historical_tree_or_point_Ward_consumed": False,
        "external_target_read": False,
        "persistent_write_count": 0,
    }


def memory_gate_status(meminfo_text: str | None = None) -> dict[str, Any]:
    if meminfo_text is None:
        try:
            meminfo_text = Path("/proc/meminfo").read_text(encoding="utf-8")
        except OSError as exc:
            raise Phase3H1H2FunctionalGaugeError("cannot read /proc/meminfo") from exc
    values: dict[str, int] = {}
    for line in meminfo_text.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0].endswith(":"):
            try:
                values[fields[0][:-1]] = int(fields[1]) * 1024
            except ValueError:
                continue
    required = {"MemAvailable", "SwapTotal", "SwapFree"}
    if not required <= set(values):
        raise Phase3H1H2FunctionalGaugeError("incomplete /proc/meminfo")
    swap_used = max(0, values["SwapTotal"] - values["SwapFree"])
    required_bytes = REQUIRED_AVAILABLE_GIB << 30
    passed = values["MemAvailable"] >= required_bytes and swap_used <= MAX_SWAP_USED_BYTES
    return {
        "required_MemAvailable_GiB": REQUIRED_AVAILABLE_GIB,
        "observed_MemAvailable_bytes": values["MemAvailable"],
        "maximum_swap_used_bytes": MAX_SWAP_USED_BYTES,
        "observed_swap_used_bytes": swap_used,
        "memory_gate_passed": passed,
    }


def conflict_gate_status(
    process_cmdlines: Mapping[int, str] | None = None,
) -> dict[str, Any]:
    """Return a deterministic fail-closed heavy-stage conflict inventory."""

    if process_cmdlines is None:
        observed: dict[int, str] = {}
        proc = Path("/proc")
        for entry in proc.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                raw = (entry / "cmdline").read_bytes()
            except (OSError, PermissionError):
                continue
            if raw:
                observed[int(entry.name)] = raw.replace(b"\0", b" ").decode(
                    "utf-8", errors="replace"
                )
        process_cmdlines = observed
    own = {os.getpid()}
    current = os.getpid()
    while current > 1:
        try:
            raw_stat = Path(f"/proc/{current}/stat").read_text(encoding="ascii")
            close = raw_stat.rfind(")")
            parent = int(raw_stat[close + 2 :].split()[1])
        except (OSError, ValueError, IndexError):
            break
        if parent <= 0 or parent in own:
            break
        own.add(parent)
        current = parent
    conflicts = []
    for pid, cmdline in sorted(process_cmdlines.items()):
        if pid in own or not isinstance(cmdline, str):
            continue
        matched = [token for token in CONFLICTING_PROCESS_TOKENS if token in cmdline]
        if matched:
            conflicts.append(
                {"pid": int(pid), "matched_tokens": matched}
            )
    return {
        "conflicting_process_tokens": list(CONFLICTING_PROCESS_TOKENS),
        "conflict_count": len(conflicts),
        "conflicts": conflicts[:8],
        "conflicts_truncated": len(conflicts) > 8,
        "conflict_gate_passed": not conflicts,
    }


def resource_gate_status(
    *,
    meminfo_text: str | None = None,
    process_cmdlines: Mapping[int, str] | None = None,
) -> dict[str, Any]:
    memory = memory_gate_status(meminfo_text)
    conflict = conflict_gate_status(process_cmdlines)
    return {
        "memory": memory,
        "conflict": conflict,
        "resource_gate_passed": (
            memory["memory_gate_passed"] and conflict["conflict_gate_passed"]
        ),
    }


def _require_resource_gate() -> dict[str, Any]:
    status = resource_gate_status()
    if not status["memory"]["memory_gate_passed"]:
        raise Phase3H1H2FunctionalGaugeError(
            "96GiB MemAvailable / <=1MiB swap gate is not satisfied"
        )
    if not status["conflict"]["conflict_gate_passed"]:
        raise Phase3H1H2FunctionalGaugeError(
            "heavy-stage conflict gate is not satisfied"
        )
    return status


def _audit_runtime_target_boundary(
    loaded_modules: Sequence[str] | None = None,
) -> None:
    modules = tuple(sys.modules) if loaded_modules is None else tuple(loaded_modules)
    forbidden = sorted(
        module
        for module in modules
        if any(module == target or module.startswith(target + ".") for target in FORBIDDEN_TARGET_MODULES)
    )
    if forbidden:
        raise Phase3H1H2FunctionalGaugeError(
            f"target/known-answer module loaded before candidate freeze: {forbidden}"
        )


def _job_parts(job_id: str) -> tuple[str, str, str, int]:
    if job_id not in JOB_IDS:
        raise Phase3H1H2FunctionalGaugeError(f"unknown gauge job: {job_id}")
    profile_id, leg_text = job_id.rsplit("_leg", 1)
    family, sheet = profile_id.split("_", 1)
    return family, sheet, profile_id, int(leg_text)


def _polarization_factor(
    profile: source_core.SymbolicProfileContext, profile_id: str, leg_zero: int
) -> fmpq_mpoly:
    reference = (leg_zero + 1) % 5
    family = profile_id.split("_", 1)[0]
    helicity = FAMILY_HELICITIES[family][leg_zero]
    if helicity == 1:
        return (
            profile.lambdas[reference][0] * profile.lambdas[leg_zero][1]
            - profile.lambdas[reference][1] * profile.lambdas[leg_zero][0]
        )
    return -(
        profile.tilde_lambdas[leg_zero][0]
        * profile.tilde_lambdas[reference][1]
        - profile.tilde_lambdas[leg_zero][1]
        * profile.tilde_lambdas[reference][0]
    )


def build_gauge_profile_context(job_id: str) -> source_core.SymbolicProfileContext:
    """Replace one polarization by momentum before any graph scalarization."""

    _family, _sheet, profile_id, leg = _job_parts(job_id)
    base = source_core._build_profile_context(profile_id)
    index = leg - 1
    factor = _polarization_factor(base, profile_id, index)
    if not factor:
        raise Phase3H1H2FunctionalGaugeError("gauge leg polarization factor vanished")
    quotient = base.polarization_denominator / factor
    if quotient * factor != base.polarization_denominator:
        raise Phase3H1H2FunctionalGaugeError(
            "replaced leg polarization denominator did not divide exactly"
        )
    polarizations = list(base.polarizations)
    polarizations[index] = base.momenta[index]
    return replace(
        base,
        profile_id=job_id,
        polarizations=tuple(polarizations),
        polarization_denominator=quotient,
    )


class FunctionalGaugeExtractor(source_core.StreamingGraphExtractor):
    """Exact-Q functional graph extractor for one job and integer ``u``."""

    def __init__(self, job_id: str, *, state_count: int, cache_entries: int = 2) -> None:
        if type(state_count) is not int:
            raise Phase3H1H2FunctionalGaugeError("state count must be an integer")
        self.profile = build_gauge_profile_context(job_id)
        self.assembly = read_artifact(source_core.DEFAULT_ASSEMBLY_PATH)
        self.static = self.assembly["payload"]["static_assembly"]
        self.graph_by_id = {graph["graph_id"]: graph for graph in self.static["graphs"]}
        registry = source_core.build_graph_color_registry()
        self.registry_by_id = {graph["graph_id"]: graph for graph in registry["graphs"]}
        ring = next(
            channel for channel in self.static["ring_channels"] if channel["ring_id"] == "R_12345"
        )
        self.color_by_id = {
            item["graph_id"]: item["color_coefficient"] for item in ring["contributions"]
        }
        coefficients = {
            record["name"]: Fraction(record["numerator"], record["denominator"])
            for record in self.static["coefficient_records"]
            if record["numerator"]
        }
        if len(coefficients) != 30:
            raise Phase3H1H2FunctionalGaugeError("current-formula coefficient count changed")
        self.state_count = state_count
        self.cache = affine_core.StateCountMasterPolynomialCache(
            self.profile,
            coefficients,
            state_count=state_count,
            max_entries=cache_entries,
        )

    def clear_master_cache(self) -> None:
        """Bound resident memory without mutating the registered upstream class."""

        self.cache._cache.clear()


class Promoted522CharacteristicZeroKiraRows(source_core.CharacteristicZeroKiraRows):
    """Promoted inventory with a fully warmed, read-only pullback cache."""

    def __init__(self, promoted_path: Path) -> None:
        super().__init__()
        artifact = read_artifact(promoted_path)
        if artifact["artifact_type"] != "Phase4SymbolicDynamicKira522ReductionTable":
            raise Phase3H1H2FunctionalGaugeError("promoted Kira table type changed")
        rows = artifact["payload"]["rows"]
        self._raw_by_indices = {tuple(row["indices"]): row for row in rows}
        if (
            len(self._raw_by_indices) != SOURCE_COUNT
            or sum(bool(row["symbolic_zero"]) for row in rows) != SCALELESS_SOURCE_COUNT
        ):
            raise Phase3H1H2FunctionalGaugeError("promoted Kira row partition changed")
        self._row_cache.clear()
        for indices in sorted(self._raw_by_indices):
            self.row(indices)
        # Fork workers may reuse these objects across jobs, but scientific row
        # evaluation is never permitted to mutate the warmed cache.
        self._raw_coefficient_cache = MappingProxyType(
            dict(self._raw_coefficient_cache)
        )
        self._coefficient_cache = MappingProxyType(dict(self._coefficient_cache))
        self._row_cache = MappingProxyType(dict(self._row_cache))
        self.read_only_cache_sha256 = canonical_json_hash(
            [
                [list(indices), len(terms)]
                for indices, terms in sorted(self._row_cache.items())
            ]
        )


def _compute_endpoint(
    spec: Mapping[str, Any],
    job_id: str,
    state_count: int,
    cache_entries: int,
    *,
    upstream: Mapping[str, Any],
    kira: Promoted522CharacteristicZeroKiraRows,
) -> _EndpointResult:
    extractor = FunctionalGaugeExtractor(
        job_id, state_count=state_count, cache_entries=cache_entries
    )
    graph_ids = extractor.regular_graph_ids()
    if list(graph_ids) != upstream["regular_graph_ids"]:
        raise Phase3H1H2FunctionalGaugeError("functional regular graph order changed")
    source_registry = source_core.build_source_denominator_registry(
        job_id, extractor=extractor
    )
    output = kira.output_context
    accumulator = source_core.FactoredLaurentAccumulator()
    contributions: dict[tuple[int, str], source_core.RawSourceWeight] = {}
    source_union: set[tuple[int, ...]] = set()
    route_count = ordinary_count = product_count = 0
    row_by_indices = upstream["row_by_indices"]
    for graph_id in graph_ids:
        graph = extractor.extract(graph_id)
        for indices, weight in graph.source_weights.items():
            row = row_by_indices.get(indices)
            if row is None:
                raise Phase3H1H2FunctionalGaugeError(
                    f"gauge source left promoted 522 inventory: {indices}"
                )
            key = (int(row["source_ordinal"]), graph_id)
            if key in contributions:
                raise Phase3H1H2FunctionalGaugeError("duplicate graph/source contribution")
            contributions[key] = weight
            source_union.add(indices)
            if row["symbolic_zero"]:
                if indices not in upstream["route_by_indices"]:
                    raise Phase3H1H2FunctionalGaugeError(
                        "scaleless source lacks independent route witness"
                    )
                route_count += 1
                continue
            ordinary_count += 1
            lifted_denominator = source_core._lift_chart_polynomial(
                weight.denominator, output
            )
            source_key = _poly_text(lifted_denominator)
            source_numerator = source_core._lift_chart_polynomial(weight.numerator, output)
            terms = kira.row(indices)
            if not terms:
                raise Phase3H1H2FunctionalGaugeError("ordinary row has no 11MI reduction")
            for term in terms:
                accumulator.add(
                    target_master=term.target_master,
                    graph_id=graph_id,
                    source_denominator_key=source_key,
                    source_denominator=lifted_denominator,
                    kira_denominator=term.denominator,
                    denominator_factor_powers=term.denominator_factor_powers,
                    numerator=source_numerator * term.numerator,
                )
                product_count += 1
        extractor.clear_master_cache()
    source_lcm = source_core._lift_chart_polynomial(
        source_registry.global_denominator, output
    )
    kira_lcm = output.constant(1)
    for factor_id in sorted(source_core.KIRA_INVARIANT_FACTOR_CAPS):
        kira_lcm *= kira.pulled_factors[factor_id] ** source_core.KIRA_INVARIANT_FACTOR_CAPS[
            factor_id
        ]
    numerators = source_core.clear_factored_laurent_buckets_to_lcms(
        accumulator.freeze(), source_lcm=source_lcm, kira_lcm=kira_lcm
    )
    return _EndpointResult(
        job_id=job_id,
        state_count=state_count,
        source_contributions=contributions,
        source_common_denominator=source_lcm,
        kira_common_denominator=kira_lcm,
        master_numerators=numerators,
        regular_graph_ids=tuple(graph_ids),
        source_union=frozenset(source_union),
        route_scaleless_contribution_count=route_count,
        ordinary_contribution_count=ordinary_count,
        kira_product_term_count=product_count,
        process_maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def _serialize_affine_source_records(
    upstream: Mapping[str, Any], left: _EndpointResult, right: _EndpointResult
) -> list[dict[str, Any]]:
    records = []
    by_ordinal: dict[int, list[dict[str, Any]]] = {ordinal: [] for ordinal in range(SOURCE_COUNT)}
    keys = sorted(set(left.source_contributions) | set(right.source_contributions))
    # Graph-level denominators are chart polynomials and identical at u=0,1.
    for ordinal, graph_id in keys:
        a = left.source_contributions.get((ordinal, graph_id))
        b = right.source_contributions.get((ordinal, graph_id))
        denominator = (a or b).denominator
        if a is not None and a.denominator != denominator:
            raise Phase3H1H2FunctionalGaugeError("u=0 source denominator changed")
        if b is not None and b.denominator != denominator:
            raise Phase3H1H2FunctionalGaugeError("u=1 source denominator changed")
        chart_zero = denominator.context().constant(0)
        intercept = a.numerator if a is not None else chart_zero
        endpoint_one = b.numerator if b is not None else chart_zero
        by_ordinal[ordinal].append(
            {
                "graph_id": graph_id,
                "numerator_intercept": _poly_text(intercept),
                "numerator_slope": _poly_text(endpoint_one - intercept),
                "denominator": _poly_text(denominator),
            }
        )
    for row in upstream["rows"]:
        ordinal = int(row["source_ordinal"])
        indices = tuple(row["indices"])
        scaleless = bool(row["symbolic_zero"])
        route_record = upstream["route_by_indices"].get(indices)
        if scaleless != (route_record is not None):
            raise Phase3H1H2FunctionalGaugeError("source/route partition mismatch")
        records.append(
            {
                "source_ordinal": ordinal,
                "indices": list(indices),
                "reduction_class": (
                    "ROUTE_SCALELESS_INDEPENDENT_296"
                    if scaleless
                    else "ORDINARY_PROMOTED_KIRA_TO_11MI_226"
                ),
                "route_witness_record_sha256": (
                    canonical_json_hash(route_record) if route_record is not None else None
                ),
                "graph_contributions": by_ordinal[ordinal],
                "explicit_zero_source_slot": not by_ordinal[ordinal],
            }
        )
    return records


def compute_job_payload(
    spec: Mapping[str, Any],
    job_id: str,
    *,
    cache_entries: int = 2,
    _upstream: Mapping[str, Any] | None = None,
    _candidate: Mapping[str, Any] | None = None,
    _kira: Promoted522CharacteristicZeroKiraRows | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute one lossless affine-u stream and require all 22 MI slots zero."""

    upstream = audit_upstream_contracts(spec) if _upstream is None else _upstream
    candidate = (
        _audit_final_candidate(spec, upstream) if _candidate is None else _candidate
    )
    kira = _kira or Promoted522CharacteristicZeroKiraRows(
        ROOT / spec["source_pins"]["promoted_522_table"]["path"]
    )
    left = _compute_endpoint(
        spec,
        job_id,
        0,
        cache_entries,
        upstream=upstream,
        kira=kira,
    )
    right = _compute_endpoint(
        spec,
        job_id,
        1,
        cache_entries,
        upstream=upstream,
        kira=kira,
    )
    if (
        left.regular_graph_ids != right.regular_graph_ids
        or left.source_common_denominator != right.source_common_denominator
        or left.kira_common_denominator != right.kira_common_denominator
    ):
        raise Phase3H1H2FunctionalGaugeError("u endpoint metadata/denominators changed")
    source_records = _serialize_affine_source_records(upstream, left, right)
    affine_MI = []
    zero_slots = 0
    for master in source_core.MASTER_IDS:
        intercept = left.master_numerators[master]
        slope = right.master_numerators[master] - intercept
        zero_slots += int(not intercept) + int(not slope)
        affine_MI.append(
            {
                "master_id": master,
                "numerator_intercept": _poly_text(intercept),
                "numerator_slope": _poly_text(slope),
                "source_common_denominator": _poly_text(left.source_common_denominator),
                "kira_common_denominator": _poly_text(left.kira_common_denominator),
                "intercept_exact_zero": not bool(intercept),
                "slope_exact_zero": not bool(slope),
            }
        )
    if zero_slots != MASTER_COUNT * AFFINE_COEFFICIENT_COUNT:
        first = next(
            record
            for record in affine_MI
            if not record["intercept_exact_zero"] or not record["slope_exact_zero"]
        )
        raise Phase3H1H2FunctionalGaugeError(
            f"functional gauge hard check failed: {job_id}/{first['master_id']}"
        )
    family, sheet, profile_id, leg = _job_parts(job_id)
    active_formal = upstream["kernel_graphs_by_leg"][leg]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": VERIFIED_STATUS,
        "synthetic_only": False,
        "job_id": job_id,
        "family_id": family,
        "parity_sheet": sheet,
        "profile_id": profile_id,
        "helicities": list(FAMILY_HELICITIES[family]),
        "replaced_external_leg": leg,
        "replacement_contract": {
            "operation": "epsilon_i_to_k_i",
            "applied_before_graph_source_scalarization": True,
            "other_legs_helicity_scalarized_only_after_open_slot_replacement": True,
        },
        "final_candidate_lineage_sha256": candidate["content_hash"],
        "source_partition": {
            "ordered_source_count": SOURCE_COUNT,
            "route_scaleless_count": SCALELESS_SOURCE_COUNT,
            "ordinary_count": ORDINARY_SOURCE_COUNT,
            "ordered_exponents_sha256": COMBINED_EXPONENTS_SHA256,
            "route_scaleless_exponents_sha256": SCALELESS_EXPONENTS_SHA256,
            "ordinary_exponents_sha256": ORDINARY_EXPONENTS_SHA256,
        },
        "P_LSZ_graph_namespace": {
            "namespace": "formal_external_graph_ids",
            "all_formal_graph_ids": upstream["formal_graph_ids"],
            "all_formal_graph_ids_sha256": FORMAL_GRAPH_IDS_SHA256,
            "active_replaced_leg_kernel_graph_ids": active_formal,
            "active_replaced_leg_kernel_graph_count": 5,
            "projection_applied_before_helicity_scalarization": True,
            "excluded_from_522_source_exponent_namespace": True,
            "called_scaleless_IBP_or_integration_zero": False,
        },
        "regular_graph_namespace": {
            "namespace": "retained_regular_graph_ids",
            "graph_ids": list(left.regular_graph_ids),
            "graph_ids_sha256": REGULAR_GRAPH_IDS_SHA256,
            "graph_count": REGULAR_GRAPH_COUNT,
        },
        "fit_state_counts": [0, 1],
        "source_records": source_records,
        "source_records_sha256": canonical_json_hash(source_records),
        "canonical_11MI_affine_coefficients": affine_MI,
        "canonical_11MI_affine_coefficients_sha256": canonical_json_hash(affine_MI),
        "exact_affine_MI_zero_slot_count": zero_slots,
        "all_22_affine_MI_coefficients_exact_zero": True,
        "external_target_read": False,
    }
    diagnostics = {
        "job_id": job_id,
        "u0_source_union_count": len(left.source_union),
        "u1_source_union_count": len(right.source_union),
        "u0_route_scaleless_contribution_count": left.route_scaleless_contribution_count,
        "u1_route_scaleless_contribution_count": right.route_scaleless_contribution_count,
        "u0_ordinary_contribution_count": left.ordinary_contribution_count,
        "u1_ordinary_contribution_count": right.ordinary_contribution_count,
        "u0_kira_product_term_count": left.kira_product_term_count,
        "u1_kira_product_term_count": right.kira_product_term_count,
        "process_maxrss_kib": max(left.process_maxrss_kib, right.process_maxrss_kib),
    }
    validate_job_payload(payload, synthetic_allowed=False)
    return payload, diagnostics


def validate_job_payload(
    payload: Mapping[str, Any], *, synthetic_allowed: bool = True
) -> dict[str, Any]:
    value = _mapping(payload, "job payload")
    expected = {
        "schema_version",
        "stage_id",
        "status",
        "synthetic_only",
        "job_id",
        "family_id",
        "parity_sheet",
        "profile_id",
        "helicities",
        "replaced_external_leg",
        "replacement_contract",
        "final_candidate_lineage_sha256",
        "source_partition",
        "P_LSZ_graph_namespace",
        "regular_graph_namespace",
        "fit_state_counts",
        "source_records",
        "source_records_sha256",
        "canonical_11MI_affine_coefficients",
        "canonical_11MI_affine_coefficients_sha256",
        "exact_affine_MI_zero_slot_count",
        "all_22_affine_MI_coefficients_exact_zero",
        "external_target_read",
    }
    _exact_keys(value, expected, "job payload")
    job_id = value["job_id"]
    family, sheet, profile_id, leg = _job_parts(job_id)
    if (
        value["schema_version"] != 1
        or value["stage_id"] != STAGE_ID
        or value["status"] != VERIFIED_STATUS
        or type(value["synthetic_only"]) is not bool
        or (value["synthetic_only"] and not synthetic_allowed)
        or value["family_id"] != family
        or value["parity_sheet"] != sheet
        or value["profile_id"] != profile_id
        or value["helicities"] != list(FAMILY_HELICITIES[family])
        or value["replaced_external_leg"] != leg
        or value["fit_state_counts"] != [0, 1]
        or value["external_target_read"] is not False
    ):
        raise Phase3H1H2FunctionalGaugeError("job identity or read boundary changed")
    if value["replacement_contract"] != {
        "operation": "epsilon_i_to_k_i",
        "applied_before_graph_source_scalarization": True,
        "other_legs_helicity_scalarized_only_after_open_slot_replacement": True,
    }:
        raise Phase3H1H2FunctionalGaugeError("replacement order changed")
    _require_hash(value["final_candidate_lineage_sha256"], "candidate lineage")
    if value["source_partition"] != {
        "ordered_source_count": SOURCE_COUNT,
        "route_scaleless_count": SCALELESS_SOURCE_COUNT,
        "ordinary_count": ORDINARY_SOURCE_COUNT,
        "ordered_exponents_sha256": COMBINED_EXPONENTS_SHA256,
        "route_scaleless_exponents_sha256": SCALELESS_EXPONENTS_SHA256,
        "ordinary_exponents_sha256": ORDINARY_EXPONENTS_SHA256,
    }:
        raise Phase3H1H2FunctionalGaugeError("job 522 partition changed")
    formal = value["P_LSZ_graph_namespace"]
    regular = value["regular_graph_namespace"]
    if (
        formal.get("namespace") != "formal_external_graph_ids"
        or len(formal.get("all_formal_graph_ids", [])) != FORMAL_GRAPH_COUNT
        or formal.get("all_formal_graph_ids_sha256") != FORMAL_GRAPH_IDS_SHA256
        or len(formal.get("active_replaced_leg_kernel_graph_ids", [])) != 5
        or formal.get("active_replaced_leg_kernel_graph_count") != 5
        or formal.get("projection_applied_before_helicity_scalarization") is not True
        or formal.get("excluded_from_522_source_exponent_namespace") is not True
        or formal.get("called_scaleless_IBP_or_integration_zero") is not False
        or regular.get("namespace") != "retained_regular_graph_ids"
        or len(regular.get("graph_ids", [])) != REGULAR_GRAPH_COUNT
        or regular.get("graph_ids_sha256") != REGULAR_GRAPH_IDS_SHA256
        or regular.get("graph_count") != REGULAR_GRAPH_COUNT
        or canonical_json_hash(formal["all_formal_graph_ids"])
        != FORMAL_GRAPH_IDS_SHA256
        or canonical_json_hash(regular["graph_ids"]) != REGULAR_GRAPH_IDS_SHA256
        or not set(formal["active_replaced_leg_kernel_graph_ids"]) <= set(
            formal["all_formal_graph_ids"]
        )
        or set(formal["all_formal_graph_ids"]) & set(regular["graph_ids"])
    ):
        raise Phase3H1H2FunctionalGaugeError("job graph namespaces changed")
    sources = list(_sequence(value["source_records"], "source records"))
    source_indices: list[list[int]] = []
    for ordinal, raw_record in enumerate(sources):
        record = _mapping(raw_record, "source record")
        _exact_keys(
            record,
            {
                "source_ordinal",
                "indices",
                "reduction_class",
                "route_witness_record_sha256",
                "graph_contributions",
                "explicit_zero_source_slot",
            },
            "source record",
        )
        indices = list(_sequence(record["indices"], "source indices"))
        contributions = list(
            _sequence(record["graph_contributions"], "graph contributions")
        )
        if (
            record["source_ordinal"] != ordinal
            or len(indices) != 5
            or any(type(component) is not int for component in indices)
            or record["explicit_zero_source_slot"] != (not contributions)
        ):
            raise Phase3H1H2FunctionalGaugeError("lossless source record changed")
        graph_ids = []
        for raw_contribution in contributions:
            contribution = _mapping(raw_contribution, "graph contribution")
            _exact_keys(
                contribution,
                {
                    "graph_id",
                    "numerator_intercept",
                    "numerator_slope",
                    "denominator",
                },
                "graph contribution",
            )
            if (
                contribution["graph_id"] not in regular["graph_ids"]
                or any(
                    not isinstance(contribution[key], str)
                    or not contribution[key]
                    for key in (
                        "numerator_intercept",
                        "numerator_slope",
                        "denominator",
                    )
                )
            ):
                raise Phase3H1H2FunctionalGaugeError(
                    "lossless graph contribution changed"
                )
            graph_ids.append(contribution["graph_id"])
        if graph_ids != sorted(set(graph_ids)):
            raise Phase3H1H2FunctionalGaugeError(
                "graph contributions are not unique canonical order"
            )
        source_indices.append(indices)
    if (
        len(sources) != SOURCE_COUNT
        or [record.get("source_ordinal") for record in sources] != list(range(SOURCE_COUNT))
        or canonical_json_hash(sources) != value["source_records_sha256"]
        or len({tuple(indices) for indices in source_indices}) != SOURCE_COUNT
        or canonical_json_hash(source_indices) != COMBINED_EXPONENTS_SHA256
    ):
        raise Phase3H1H2FunctionalGaugeError("lossless 522 source stream changed")
    scaleless = [
        record for record in sources
        if record.get("reduction_class") == "ROUTE_SCALELESS_INDEPENDENT_296"
    ]
    ordinary = [
        record for record in sources
        if record.get("reduction_class") == "ORDINARY_PROMOTED_KIRA_TO_11MI_226"
    ]
    if (
        len(scaleless) != SCALELESS_SOURCE_COUNT
        or len(ordinary) != ORDINARY_SOURCE_COUNT
        or canonical_json_hash([record["indices"] for record in scaleless])
        != SCALELESS_EXPONENTS_SHA256
        or canonical_json_hash([record["indices"] for record in ordinary])
        != ORDINARY_EXPONENTS_SHA256
        or any(not _is_hash(record.get("route_witness_record_sha256")) for record in scaleless)
        or any(record.get("route_witness_record_sha256") is not None for record in ordinary)
    ):
        raise Phase3H1H2FunctionalGaugeError("job 296/226 witness binding changed")
    coefficients = list(
        _sequence(value["canonical_11MI_affine_coefficients"], "MI coefficients")
    )
    if (
        len(coefficients) != MASTER_COUNT
        or [record.get("master_id") for record in coefficients]
        != list(source_core.MASTER_IDS)
        or canonical_json_hash(coefficients)
        != value["canonical_11MI_affine_coefficients_sha256"]
    ):
        raise Phase3H1H2FunctionalGaugeError("canonical 11MI affine order changed")
    zero_slots = 0
    for record in coefficients:
        if set(record) != {
            "master_id",
            "numerator_intercept",
            "numerator_slope",
            "source_common_denominator",
            "kira_common_denominator",
            "intercept_exact_zero",
            "slope_exact_zero",
        } or any(
            not isinstance(record[key], str) or not record[key]
            for key in (
                "source_common_denominator",
                "kira_common_denominator",
            )
        ):
            raise Phase3H1H2FunctionalGaugeError("lossless MI record changed")
        if record.get("intercept_exact_zero") is not True or record.get(
            "numerator_intercept"
        ) != "0":
            raise Phase3H1H2FunctionalGaugeError("MI affine intercept is nonzero")
        if record.get("slope_exact_zero") is not True or record.get(
            "numerator_slope"
        ) != "0":
            raise Phase3H1H2FunctionalGaugeError("MI affine slope is nonzero")
        zero_slots += 2
    if (
        zero_slots != 22
        or value["exact_affine_MI_zero_slot_count"] != 22
        or value["all_22_affine_MI_coefficients_exact_zero"] is not True
    ):
        raise Phase3H1H2FunctionalGaugeError("22-slot hard zero check changed")
    return {
        "job_id": job_id,
        "source_partition": [SOURCE_COUNT, SCALELESS_SOURCE_COUNT, ORDINARY_SOURCE_COUNT],
        "P_LSZ_partition": [56, REGULAR_GRAPH_COUNT, FORMAL_GRAPH_COUNT],
        "exact_zero_slot_count": zero_slots,
        "synthetic_only": value["synthetic_only"],
    }


def validate_bundle_payloads(
    payloads: Sequence[Mapping[str, Any]], *, synthetic_allowed: bool = True
) -> dict[str, Any]:
    if len(payloads) != JOB_COUNT:
        raise Phase3H1H2FunctionalGaugeError("bundle must contain 20 job payloads")
    audits = [
        validate_job_payload(payload, synthetic_allowed=synthetic_allowed)
        for payload in payloads
    ]
    if [audit["job_id"] for audit in audits] != list(JOB_IDS):
        raise Phase3H1H2FunctionalGaugeError("bundle job order changed")
    synthetic = all(audit["synthetic_only"] for audit in audits)
    if any(audit["synthetic_only"] != synthetic for audit in audits):
        raise Phase3H1H2FunctionalGaugeError("mixed synthetic/scientific bundle")
    return {
        "job_count": JOB_COUNT,
        "source_slot_count": JOB_COUNT * SOURCE_COUNT,
        "route_scaleless_binding_count": JOB_COUNT * SCALELESS_SOURCE_COUNT,
        "ordinary_reduction_binding_count": JOB_COUNT * ORDINARY_SOURCE_COUNT,
        "P_LSZ_formal_graph_binding_count": JOB_COUNT * FORMAL_GRAPH_COUNT,
        "regular_graph_binding_count": JOB_COUNT * REGULAR_GRAPH_COUNT,
        "exact_affine_MI_zero_slot_count": EXACT_ZERO_SLOT_COUNT,
        "synthetic_only": synthetic,
    }


_WORKER_INPUT_CACHE: dict[
    str,
    tuple[
        Mapping[str, Any],
        Mapping[str, Any],
        Mapping[str, Any],
        Promoted522CharacteristicZeroKiraRows,
    ],
] = {}


def _worker(task: Mapping[str, Any]) -> dict[str, Any]:
    _audit_runtime_target_boundary()
    spec_path = str(task["spec_path"])
    cache_key = f"{spec_path}:{_raw_sha256(Path(spec_path))}"
    cached = _WORKER_INPUT_CACHE.get(cache_key)
    if cached is None:
        spec, _raw, _science = load_spec(spec_path)
        upstream = audit_upstream_contracts(spec)
        candidate = _audit_final_candidate(spec, upstream)
        kira = Promoted522CharacteristicZeroKiraRows(
            ROOT / spec["source_pins"]["promoted_522_table"]["path"]
        )
        cached = (spec, upstream, candidate, kira)
        _WORKER_INPUT_CACHE[cache_key] = cached
    spec, upstream, candidate, kira = cached
    payload, diagnostics = compute_job_payload(
        spec,
        task["job_id"],
        cache_entries=task["cache_entries"],
        _upstream=upstream,
        _candidate=candidate,
        _kira=kira,
    )
    _audit_runtime_target_boundary()
    return {"payload": payload, "diagnostics": diagnostics}


def _snapshot_paths(spec_path: Path, spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    paths = {spec_path.resolve(strict=True)}
    for record in spec["source_pins"].values():
        if isinstance(record, Mapping) and isinstance(record.get("path"), str):
            paths.add((ROOT / record["path"]).resolve(strict=True))
    lineage = spec["final_candidate_lineage"]
    if lineage["registration_state"] == "REGISTERED":
        paths.add((ROOT / lineage["path"]).resolve(strict=True))
        if (
            lineage["producer_path"]
            == "phase3_h1_h2_cached_rational_function_formal_successor_R2"
        ):
            for record in lineage["R2_identity_attestation_closure"].values():
                if isinstance(record, Mapping) and isinstance(record.get("path"), str):
                    paths.add((ROOT / record["path"]).resolve(strict=True))
    output = []
    for path in sorted(paths):
        stat = path.stat()
        output.append(
            {
                "path": path.relative_to(ROOT).as_posix(),
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "sha256": _raw_sha256(path),
            }
        )
    return output


# ---------------------------------------------------------------------------
# FormalOutputAdmissionGate v2
# ---------------------------------------------------------------------------
# The definitions below intentionally replace the original file-only output
# helpers.  They keep the twenty scientific job payloads unchanged while
# making the build/replay provenance a content-hashed part of the tree.

_DIRECTORY_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_DIRECTORY", 0)
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_CLOEXEC", 0)
)
_FILE_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_CLOEXEC", 0)
)
_ARTIFACT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}


def _serialized(artifact: Mapping[str, Any]) -> bytes:
    """Return the only admitted representation: compact canonical JSON+LF."""

    try:
        verify_artifact(artifact)
    except ArtifactValidationError as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"invalid formal artifact envelope: {exc}"
        ) from exc
    if set(artifact) != _ARTIFACT_ENVELOPE_KEYS:
        raise Phase3H1H2FunctionalGaugeError(
            "formal artifacts may not carry missing or unhashed metadata fields"
        )
    return canonical_json_bytes(dict(artifact)) + b"\n"


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    artifact_type = artifact.get("artifact_type")
    content_hash = artifact.get("content_hash")
    if artifact_type not in ARTIFACT_TYPES or not _is_hash(content_hash):
        raise Phase3H1H2FunctionalGaugeError("unsafe formal artifact identity")
    return root / str(artifact_type) / f"{content_hash}.json"


def _logical_path(artifact: Mapping[str, Any]) -> str:
    return f"{artifact['artifact_type']}/{artifact['content_hash']}.json"


def _assert_real_ancestors(root: Path) -> Path:
    absolute = Path(os.path.abspath(root))
    parent = absolute.parent
    try:
        resolved = parent.resolve(strict=True)
        parent_stat = parent.lstat()
    except OSError as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"formal root parent is unavailable: {exc}"
        ) from exc
    if (
        resolved != parent
        or stat_module.S_ISLNK(parent_stat.st_mode)
        or not stat_module.S_ISDIR(parent_stat.st_mode)
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "formal root parent path may not traverse symlinks"
        )
    return absolute


def _strong_tree_snapshot(root: Path) -> dict[str, dict[str, Any]]:
    """Bind root, every directory and every regular file through dirfds."""

    root = _assert_real_ancestors(root)
    if not root.exists():
        if root.is_symlink():
            raise Phase3H1H2FunctionalGaugeError(
                "formal root may not be a dangling symlink"
            )
        return {}
    try:
        root_lstat = root.lstat()
    except OSError as exc:
        raise Phase3H1H2FunctionalGaugeError(f"cannot stat formal root: {exc}") from exc
    if stat_module.S_ISLNK(root_lstat.st_mode) or not stat_module.S_ISDIR(
        root_lstat.st_mode
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "formal root must be a real directory"
        )

    output: dict[str, dict[str, Any]] = {}

    def directory_record(entry: os.stat_result) -> dict[str, Any]:
        mode = stat_module.S_IMODE(entry.st_mode)
        if mode != 0o755:
            raise Phase3H1H2FunctionalGaugeError(
                "formal root/member directory mode must be exact 0755"
            )
        return {
            "kind": "directory",
            "mode": mode,
            "uid": entry.st_uid,
            "gid": entry.st_gid,
            "device": entry.st_dev,
            "inode": entry.st_ino,
            "nlink": entry.st_nlink,
            "size_bytes": entry.st_size,
            "mtime_ns": entry.st_mtime_ns,
            "ctime_ns": entry.st_ctime_ns,
        }

    def walk(fd: int, logical: str, entry: os.stat_result) -> None:
        output[logical] = directory_record(entry)
        try:
            names = sorted(os.listdir(fd))
        except OSError as exc:
            raise Phase3H1H2FunctionalGaugeError(
                f"cannot enumerate formal directory {logical}: {exc}"
            ) from exc
        for name in names:
            if not name or name in {".", ".."} or "/" in name or "\0" in name:
                raise Phase3H1H2FunctionalGaugeError(
                    f"unsafe formal entry name: {name!r}"
                )
            child_logical = name if logical == "." else f"{logical}/{name}"
            pure = PurePosixPath(child_logical)
            if "__pycache__" in pure.parts or pure.suffix.lower() in {".pyc", ".pyo"}:
                raise Phase3H1H2FunctionalGaugeError(
                    f"bytecode/cache entry forbidden: {child_logical}"
                )
            try:
                child_lstat = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except OSError as exc:
                raise Phase3H1H2FunctionalGaugeError(
                    f"cannot lstat formal entry {child_logical}: {exc}"
                ) from exc
            if stat_module.S_ISLNK(child_lstat.st_mode):
                raise Phase3H1H2FunctionalGaugeError(
                    f"formal tree symlink forbidden: {child_logical}"
                )
            if stat_module.S_ISDIR(child_lstat.st_mode):
                try:
                    child_fd = os.open(name, _DIRECTORY_FLAGS, dir_fd=fd)
                except OSError as exc:
                    raise Phase3H1H2FunctionalGaugeError(
                        f"cannot open formal directory {child_logical}: {exc}"
                    ) from exc
                try:
                    opened = os.fstat(child_fd)
                    if (opened.st_dev, opened.st_ino) != (
                        child_lstat.st_dev,
                        child_lstat.st_ino,
                    ):
                        raise Phase3H1H2FunctionalGaugeError(
                            f"formal directory raced: {child_logical}"
                        )
                    walk(child_fd, child_logical, opened)
                finally:
                    os.close(child_fd)
            elif stat_module.S_ISREG(child_lstat.st_mode):
                try:
                    child_fd = os.open(name, _FILE_FLAGS, dir_fd=fd)
                except OSError as exc:
                    raise Phase3H1H2FunctionalGaugeError(
                        f"cannot open formal file {child_logical}: {exc}"
                    ) from exc
                try:
                    opened = os.fstat(child_fd)
                    if (opened.st_dev, opened.st_ino) != (
                        child_lstat.st_dev,
                        child_lstat.st_ino,
                    ):
                        raise Phase3H1H2FunctionalGaugeError(
                            f"formal file raced: {child_logical}"
                        )
                    mode = stat_module.S_IMODE(opened.st_mode)
                    if mode != 0o644 or opened.st_nlink != 1:
                        raise Phase3H1H2FunctionalGaugeError(
                            f"formal file must be exact 0644 singleton: {child_logical}"
                        )
                    digest = sha256()
                    size = 0
                    while True:
                        block = os.read(child_fd, 1 << 20)
                        if not block:
                            break
                        digest.update(block)
                        size += len(block)
                    output[child_logical] = {
                        "kind": "file",
                        "mode": mode,
                        "uid": opened.st_uid,
                        "gid": opened.st_gid,
                        "device": opened.st_dev,
                        "inode": opened.st_ino,
                        "nlink": opened.st_nlink,
                        "size_bytes": size,
                        "mtime_ns": opened.st_mtime_ns,
                        "ctime_ns": opened.st_ctime_ns,
                        "raw_sha256": digest.hexdigest(),
                    }
                finally:
                    os.close(child_fd)
            else:
                raise Phase3H1H2FunctionalGaugeError(
                    f"non-regular formal entry forbidden: {child_logical}"
                )

    try:
        root_fd = os.open(root, _DIRECTORY_FLAGS)
    except OSError as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"cannot open formal root without following links: {exc}"
        ) from exc
    try:
        opened_root = os.fstat(root_fd)
        if (opened_root.st_dev, opened_root.st_ino) != (
            root_lstat.st_dev,
            root_lstat.st_ino,
        ):
            raise Phase3H1H2FunctionalGaugeError("formal root raced")
        walk(root_fd, ".", opened_root)
    finally:
        os.close(root_fd)
    owner = (output["."]["uid"], output["."]["gid"])
    if any((record["uid"], record["gid"]) != owner for record in output.values()):
        raise Phase3H1H2FunctionalGaugeError(
            "formal entry ownership differs from formal root"
        )
    return dict(sorted(output.items()))


def _snapshot(root: Path) -> dict[str, tuple[str, int, int, int]]:
    strong = _strong_tree_snapshot(root)
    return {
        logical: (
            str(record["raw_sha256"]),
            int(record["size_bytes"]),
            int(record["mtime_ns"]),
            int(record["inode"]),
        )
        for logical, record in strong.items()
        if record["kind"] == "file"
    }


def _prepare_real_root(root: Path) -> tuple[int, int]:
    root = _assert_real_ancestors(root)
    parent_fd: int | None = None
    root_fd: int | None = None
    try:
        parent_stat = root.parent.lstat()
        parent_fd = os.open(root.parent, _DIRECTORY_FLAGS)
        opened_parent = os.fstat(parent_fd)
        if (opened_parent.st_dev, opened_parent.st_ino) != (
            parent_stat.st_dev,
            parent_stat.st_ino,
        ):
            raise Phase3H1H2FunctionalGaugeError("formal root parent raced")
        created = False
        try:
            os.mkdir(root.name, 0o700, dir_fd=parent_fd)
            created = True
        except FileExistsError:
            pass
        root_fd = os.open(root.name, _DIRECTORY_FLAGS, dir_fd=parent_fd)
        if created:
            os.fchmod(root_fd, 0o755)
            os.fsync(root_fd)
            os.fsync(parent_fd)
        root_stat = os.fstat(root_fd)
        if (
            not stat_module.S_ISDIR(root_stat.st_mode)
            or stat_module.S_IMODE(root_stat.st_mode) != 0o755
        ):
            raise Phase3H1H2FunctionalGaugeError(
                "formal root mode must be exact 0755"
            )
        result = parent_fd, root_fd
        parent_fd = root_fd = None
        return result
    except Phase3H1H2FunctionalGaugeError:
        raise
    except OSError as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"cannot prepare formal root through dirfds: {exc}"
        ) from exc
    finally:
        if root_fd is not None:
            os.close(root_fd)
        if parent_fd is not None:
            os.close(parent_fd)


def _write_create_once(path: Path, raw: bytes) -> None:
    """Atomically publish one exact-0644 file through no-follow dirfds."""

    path = Path(os.path.abspath(path))
    root = path.parent.parent
    if path.parent.name not in ARTIFACT_TYPES or not path.name.endswith(".json"):
        raise Phase3H1H2FunctionalGaugeError("unsafe formal artifact path")
    outer_fd: int | None = None
    root_fd: int | None = None
    member_fd: int | None = None
    descriptor: int | None = None
    temporary_name: str | None = None
    try:
        outer_fd, root_fd = _prepare_real_root(root)
        created = False
        try:
            os.mkdir(path.parent.name, 0o700, dir_fd=root_fd)
            created = True
        except FileExistsError:
            pass
        member_fd = os.open(path.parent.name, _DIRECTORY_FLAGS, dir_fd=root_fd)
        if created:
            os.fchmod(member_fd, 0o755)
            os.fsync(member_fd)
            os.fsync(root_fd)
        member_stat = os.fstat(member_fd)
        if stat_module.S_IMODE(member_stat.st_mode) != 0o755:
            raise Phase3H1H2FunctionalGaugeError(
                "formal member directory mode must be exact 0755"
            )
        try:
            os.stat(path.name, dir_fd=member_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise Phase3H1H2FunctionalGaugeError(
                f"create-once collision: {path}"
            )
        temporary_name = f".{path.name}.tmp-{os.getpid()}-{os.urandom(16).hex()}"
        descriptor = os.open(
            temporary_name,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
            dir_fd=member_fd,
        )
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
            os.fchmod(handle.fileno(), 0o644)
            os.fsync(handle.fileno())
        os.link(
            temporary_name,
            path.name,
            src_dir_fd=member_fd,
            dst_dir_fd=member_fd,
            follow_symlinks=False,
        )
        os.unlink(temporary_name, dir_fd=member_fd)
        temporary_name = None
        os.fsync(member_fd)
        os.fsync(root_fd)
    except Phase3H1H2FunctionalGaugeError:
        raise
    except OSError as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"atomic formal publish failed for {path}: {exc}"
        ) from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if temporary_name is not None and member_fd is not None:
            try:
                os.unlink(temporary_name, dir_fd=member_fd)
                os.fsync(member_fd)
            except OSError:
                pass
        for fd in (member_fd, root_fd, outer_fd):
            if fd is not None:
                os.close(fd)


def _capture_current_process_identity() -> dict[str, Any]:
    pid = os.getpid()
    try:
        raw_stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        close = raw_stat.rfind(")")
        if close < 0:
            raise ValueError("missing /proc stat terminator")
        start_ticks = int(raw_stat[close + 2 :].split()[19])
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="ascii"
        ).strip()
        cmdline_raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        argv = [
            os.fsdecode(value)
            for value in cmdline_raw.rstrip(b"\0").split(b"\0")
            if value
        ]
        executable = Path(f"/proc/{pid}/exe").resolve(strict=True)
        module_path = (ROOT / MODULE_SOURCE_RELATIVE).resolve(strict=True)
        cli_path = (ROOT / CLI_SOURCE_RELATIVE).resolve(strict=True)
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"cannot capture real process identity: {exc}"
        ) from exc
    core = {
        "pid": pid,
        "boot_id": boot_id,
        "process_start_ticks": start_ticks,
        "proc_cmdline_raw_hex": cmdline_raw.hex(),
        "proc_cmdline_raw_sha256": sha256(cmdline_raw).hexdigest(),
        "proc_cmdline_argv": argv,
        "python_executable_path": executable.as_posix(),
        "python_executable_file_sha256": _raw_sha256(executable),
        "module_entry_path": MODULE_SOURCE_RELATIVE,
        "module_entry_file_sha256": _raw_sha256(module_path),
        "cli_entry_path": CLI_SOURCE_RELATIVE,
        "cli_entry_file_sha256": _raw_sha256(cli_path),
    }
    if not boot_id or start_ticks <= 0 or not cmdline_raw or not argv:
        raise Phase3H1H2FunctionalGaugeError("real process identity is incomplete")
    return {**core, "identity_evidence_sha256": canonical_json_hash(core)}


def _validate_process_identity(
    value: Any, label: str, *, require_current_process: bool = False
) -> dict[str, Any]:
    expected = {
        "pid",
        "boot_id",
        "process_start_ticks",
        "proc_cmdline_raw_hex",
        "proc_cmdline_raw_sha256",
        "proc_cmdline_argv",
        "python_executable_path",
        "python_executable_file_sha256",
        "module_entry_path",
        "module_entry_file_sha256",
        "cli_entry_path",
        "cli_entry_file_sha256",
        "identity_evidence_sha256",
    }
    record = dict(_mapping(value, label))
    _exact_keys(record, expected, label)
    try:
        raw_cmdline = bytes.fromhex(record["proc_cmdline_raw_hex"])
    except (TypeError, ValueError) as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"{label} cmdline is not exact raw hex"
        ) from exc
    decoded = [
        os.fsdecode(item)
        for item in raw_cmdline.rstrip(b"\0").split(b"\0")
        if item
    ]
    core = {key: item for key, item in record.items() if key != "identity_evidence_sha256"}
    executable_path = Path(str(record["python_executable_path"]))
    try:
        executable_lstat = executable_path.lstat()
    except OSError as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"{label} Python executable is unavailable: {exc}"
        ) from exc
    if (
        type(record["pid"]) is not int
        or record["pid"] <= 0
        or not isinstance(record["boot_id"], str)
        or not record["boot_id"]
        or type(record["process_start_ticks"]) is not int
        or record["process_start_ticks"] <= 0
        or not raw_cmdline
        or sha256(raw_cmdline).hexdigest() != record["proc_cmdline_raw_sha256"]
        or decoded != record["proc_cmdline_argv"]
        or not isinstance(record["python_executable_path"], str)
        or not executable_path.is_absolute()
        or stat_module.S_ISLNK(executable_lstat.st_mode)
        or not stat_module.S_ISREG(executable_lstat.st_mode)
        or not _is_hash(record["python_executable_file_sha256"])
        or _raw_sha256(executable_path)
        != record["python_executable_file_sha256"]
        or record["module_entry_path"] != MODULE_SOURCE_RELATIVE
        or record["cli_entry_path"] != CLI_SOURCE_RELATIVE
        or record["module_entry_file_sha256"]
        != _raw_sha256(ROOT / MODULE_SOURCE_RELATIVE)
        or record["cli_entry_file_sha256"] != _raw_sha256(ROOT / CLI_SOURCE_RELATIVE)
        or record["identity_evidence_sha256"] != canonical_json_hash(core)
    ):
        raise Phase3H1H2FunctionalGaugeError(
            f"{label} is not an exact kernel/process/entry identity"
        )
    if require_current_process and record != _capture_current_process_identity():
        raise Phase3H1H2FunctionalGaugeError(
            f"{label} does not describe the real current process"
        )
    return record


def _kernel_process_key(identity: Mapping[str, Any]) -> tuple[str, int, int]:
    return (
        str(identity["boot_id"]),
        int(identity["pid"]),
        int(identity["process_start_ticks"]),
    )


def _entry_content_key(identity: Mapping[str, Any]) -> tuple[str, str, str]:
    return (
        str(identity["python_executable_file_sha256"]),
        str(identity["module_entry_file_sha256"]),
        str(identity["cli_entry_file_sha256"]),
    )


def _protocol_job_artifacts(
    spec: Mapping[str, Any],
    payloads: Sequence[Mapping[str, Any]],
    *,
    candidate_root: str,
    synthetic_only: bool,
) -> list[dict[str, Any]]:
    audit = validate_bundle_payloads(payloads, synthetic_allowed=synthetic_only)
    if audit["synthetic_only"] != synthetic_only:
        raise Phase3H1H2FunctionalGaugeError("synthetic bundle marker changed")
    pins = spec["source_pins"]
    fixed = [
        pins[name]["content_sha256"]
        for name in (
            "promoted_522_table",
            "route_scaleless_witness",
            "P_LSZ_graph_audit",
            "graph_assembly",
        )
    ]
    return [
        make_artifact(
            artifact_type=JOB_TYPE,
            spec_hash=scientific_spec_hash(spec),
            upstream_hashes=[candidate_root, *fixed],
            payload=dict(payload),
        )
        for payload in payloads
    ]


def _build_identity_artifact(
    spec: Mapping[str, Any],
    jobs: Sequence[Mapping[str, Any]],
    *,
    candidate_root: str,
    synthetic_only: bool,
) -> dict[str, Any]:
    identity = _capture_current_process_identity()
    _validate_process_identity(
        identity, "build process identity", require_current_process=True
    )
    roots = [str(item["content_hash"]) for item in jobs]
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "execution_role": "formal_prefix_builder",
        "synthetic_only": synthetic_only,
        "candidate_lineage_sha256": candidate_root,
        "ordered_job_chunk_roots_sha256": canonical_json_hash(roots),
        "process_identity": identity,
        "captured_from_linux_procfs": True,
        "caller_supplied_process_identity_accepted": False,
        "cross_boot_replay_allowed_if_entry_content_identical": True,
    }
    return make_artifact(
        artifact_type=IDENTITY_TYPE,
        spec_hash=scientific_spec_hash(spec),
        upstream_hashes=[candidate_root, *roots],
        payload={**core, "build_identity_evidence_sha256": canonical_json_hash(core)},
    )


def _validate_build_identity_artifact(
    artifact: Mapping[str, Any],
    *,
    spec: Mapping[str, Any],
    jobs: Sequence[Mapping[str, Any]],
    candidate_root: str,
    synthetic_only: bool,
) -> dict[str, Any]:
    _serialized(artifact)
    roots = [str(item["content_hash"]) for item in jobs]
    payload = dict(_mapping(artifact["payload"], "build identity payload"))
    expected_keys = {
        "schema_version",
        "stage_id",
        "execution_role",
        "synthetic_only",
        "candidate_lineage_sha256",
        "ordered_job_chunk_roots_sha256",
        "process_identity",
        "captured_from_linux_procfs",
        "caller_supplied_process_identity_accepted",
        "cross_boot_replay_allowed_if_entry_content_identical",
        "build_identity_evidence_sha256",
    }
    _exact_keys(payload, expected_keys, "build identity payload")
    identity = _validate_process_identity(
        payload["process_identity"], "stored build process identity"
    )
    core = {
        key: item
        for key, item in payload.items()
        if key != "build_identity_evidence_sha256"
    }
    if (
        artifact["artifact_type"] != IDENTITY_TYPE
        or artifact["spec_hash"] != scientific_spec_hash(spec)
        or artifact["upstream_hashes"] != sorted(set([candidate_root, *roots]))
        or payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["execution_role"] != "formal_prefix_builder"
        or payload["synthetic_only"] is not synthetic_only
        or payload["candidate_lineage_sha256"] != candidate_root
        or payload["ordered_job_chunk_roots_sha256"] != canonical_json_hash(roots)
        or payload["captured_from_linux_procfs"] is not True
        or payload["caller_supplied_process_identity_accepted"] is not False
        or payload["cross_boot_replay_allowed_if_entry_content_identical"] is not True
        or payload["build_identity_evidence_sha256"] != canonical_json_hash(core)
    ):
        raise Phase3H1H2FunctionalGaugeError("build execution identity changed")
    return identity


def _member_inventory(
    jobs: Sequence[Mapping[str, Any]], identity: Mapping[str, Any]
) -> list[dict[str, Any]]:
    members = [*jobs, identity]
    return [
        {
            "relative_path": _logical_path(item),
            "artifact_type": item["artifact_type"],
            "content_hash": item["content_hash"],
            "raw_file_sha256": sha256(_serialized(item)).hexdigest(),
            "size_bytes": len(_serialized(item)),
        }
        for item in members
    ]


def _manifest_artifact(
    spec: Mapping[str, Any],
    jobs: Sequence[Mapping[str, Any]],
    identity: Mapping[str, Any],
    *,
    candidate_root: str,
    synthetic_only: bool,
) -> dict[str, Any]:
    payloads = [dict(_mapping(item["payload"], "job payload")) for item in jobs]
    audit = validate_bundle_payloads(payloads, synthetic_allowed=synthetic_only)
    roots = [str(item["content_hash"]) for item in jobs]
    inventory = _member_inventory(jobs, identity)
    return make_artifact(
        artifact_type=MANIFEST_TYPE,
        spec_hash=scientific_spec_hash(spec),
        upstream_hashes=[candidate_root, *roots, identity["content_hash"]],
        payload={
            "schema_version": 2,
            "stage_id": STAGE_ID,
            "status": VERIFIED_STATUS,
            "synthetic_only": synthetic_only,
            "candidate_lineage_sha256": candidate_root,
            "job_count": JOB_COUNT,
            "job_order": list(JOB_IDS),
            "ordered_job_chunk_roots": roots,
            "ordered_job_chunk_roots_sha256": canonical_json_hash(roots),
            "build_execution_identity_sha256": identity["content_hash"],
            "content_hashed_member_count": JOB_COUNT + 1,
            "member_inventory": inventory,
            "member_inventory_sha256": canonical_json_hash(inventory),
            **audit,
            "all_440_affine_MI_coefficients_exact_zero": True,
            "H1_H2_functional_gauge_gate": not synthetic_only,
            "full_H1_H4_gauge_hard_gate": False,
            "external_target_read": False,
            "canonical_compact_JSON_plus_LF": True,
            "unhashed_metadata_forbidden": True,
            "manifest_is_object_22_and_root_last": True,
        },
    )


def _artifacts_from_payloads(
    spec: Mapping[str, Any],
    payloads: Sequence[Mapping[str, Any]],
    *,
    candidate_root: str,
    synthetic_only: bool,
) -> dict[str, Any]:
    jobs = _protocol_job_artifacts(
        spec,
        payloads,
        candidate_root=candidate_root,
        synthetic_only=synthetic_only,
    )
    identity = _build_identity_artifact(
        spec,
        jobs,
        candidate_root=candidate_root,
        synthetic_only=synthetic_only,
    )
    manifest = _manifest_artifact(
        spec,
        jobs,
        identity,
        candidate_root=candidate_root,
        synthetic_only=synthetic_only,
    )
    return {"jobs": jobs, "identity": identity, "manifest": manifest}


def _expected_prefix(artifacts: Mapping[str, Any]) -> dict[str, bytes]:
    values = [*artifacts["jobs"], artifacts["identity"], artifacts["manifest"]]
    return {_logical_path(item): _serialized(item) for item in values}


def _read_exact_artifact(path: Path, expected: Mapping[str, Any]) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
        parsed = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"cannot read exact formal artifact {path}: {exc}"
        ) from exc
    if raw != _serialized(expected) or parsed != expected:
        raise Phase3H1H2FunctionalGaugeError(
            f"formal artifact is not exact canonical JSON+LF: {path}"
        )
    try:
        loaded = read_artifact(path, expected_content_hash=expected["content_hash"])
    except (ArtifactValidationError, OSError) as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"formal artifact envelope changed: {path}"
        ) from exc
    if loaded != expected or set(loaded) != _ARTIFACT_ENVELOPE_KEYS:
        raise Phase3H1H2FunctionalGaugeError(
            f"unhashed metadata or artifact content changed: {path}"
        )
    return loaded


def _verify_prefix(
    root: Path, artifacts: Mapping[str, Any]
) -> dict[str, dict[str, Any]]:
    expected = _expected_prefix(artifacts)
    strong = _strong_tree_snapshot(root)
    expected_dirs = {PurePosixPath(logical).parts[0] for logical in expected}
    expected_entries = {".", *expected_dirs, *expected}
    if set(strong) != expected_entries:
        raise Phase3H1H2FunctionalGaugeError(
            "formal prefix root/directory/file inventory mismatch"
        )
    for logical, raw in expected.items():
        path = root / PurePosixPath(logical)
        if path.read_bytes() != raw:
            raise Phase3H1H2FunctionalGaugeError("formal prefix bytes changed")
    jobs = artifacts["jobs"]
    identity = artifacts["identity"]
    manifest = artifacts["manifest"]
    synthetic = bool(manifest["payload"]["synthetic_only"])
    candidate = str(manifest["payload"]["candidate_lineage_sha256"])
    _validate_build_identity_artifact(
        identity,
        spec=artifacts["spec"],
        jobs=jobs,
        candidate_root=candidate,
        synthetic_only=synthetic,
    )
    expected_manifest = _manifest_artifact(
        artifacts["spec"],
        jobs,
        identity,
        candidate_root=candidate,
        synthetic_only=synthetic,
    )
    if manifest != expected_manifest:
        raise Phase3H1H2FunctionalGaugeError("byte-bound manifest changed")
    for item in [*jobs, identity, manifest]:
        _read_exact_artifact(_artifact_path(root, item), item)
    manifest_mtime = strong[_logical_path(manifest)]["mtime_ns"]
    if any(
        strong[_logical_path(item)]["mtime_ns"] > manifest_mtime
        for item in [*jobs, identity]
    ):
        raise Phase3H1H2FunctionalGaugeError("manifest is not root-last")
    return strong


def _clean_artifact(
    spec: Mapping[str, Any], artifacts: Mapping[str, Any]
) -> dict[str, Any]:
    jobs = artifacts["jobs"]
    identity_artifact = artifacts["identity"]
    manifest = artifacts["manifest"]
    candidate = manifest["payload"]["candidate_lineage_sha256"]
    synthetic = manifest["payload"]["synthetic_only"]
    build_identity = _validate_build_identity_artifact(
        identity_artifact,
        spec=spec,
        jobs=jobs,
        candidate_root=candidate,
        synthetic_only=synthetic,
    )
    replay_identity = _capture_current_process_identity()
    _validate_process_identity(
        replay_identity, "replay process identity", require_current_process=True
    )
    if _kernel_process_key(build_identity) == _kernel_process_key(replay_identity):
        raise Phase3H1H2FunctionalGaugeError(
            "fresh replay must execute in a genuinely different process"
        )
    if _entry_content_key(build_identity) != _entry_content_key(replay_identity):
        raise Phase3H1H2FunctionalGaugeError(
            "build/replay Python, module, or CLI entry content changed"
        )
    prefix = [
        {
            "relative_path": logical,
            "raw_file_sha256": sha256(raw).hexdigest(),
            "size_bytes": len(raw),
        }
        for logical, raw in sorted(_expected_prefix(artifacts).items())
    ]
    manifest_raw = _serialized(manifest)
    core = {
        "schema_version": 2,
        "stage_id": STAGE_ID,
        "status": VERIFIED_STATUS,
        "synthetic_only": synthetic,
        "manifest_sha256": manifest["content_hash"],
        "stored_manifest_raw_file_sha256": sha256(manifest_raw).hexdigest(),
        "stored_manifest_size_bytes": len(manifest_raw),
        "build_execution_identity_sha256": identity_artifact["content_hash"],
        "build_process_identity": build_identity,
        "replay_process_identity": replay_identity,
        "prefix_file_count": JOB_COUNT + 2,
        "prefix_raw_inventory": prefix,
        "prefix_raw_inventory_sha256": canonical_json_hash(prefix),
        "fresh_full_scientific_recompute_equal": True,
        "prefix_strong_tree_unchanged_before_clean_append": True,
        "different_kernel_process_fresh_replay": True,
        "build_and_replay_entry_content_identical": True,
        "cross_boot_replay_allowed": True,
        "clean_is_object_23_and_terminal_root_last": True,
        "H1_H2_functional_gauge_gate": not synthetic,
        "external_target_read": False,
    }
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=scientific_spec_hash(spec),
        upstream_hashes=[identity_artifact["content_hash"], manifest["content_hash"]],
        payload={**core, "clean_evidence_sha256": canonical_json_hash(core)},
    )


def _validate_clean_artifact(
    clean: Mapping[str, Any],
    *,
    spec: Mapping[str, Any],
    artifacts: Mapping[str, Any],
) -> None:
    _serialized(clean)
    payload = dict(_mapping(clean["payload"], "clean payload"))
    build = _validate_process_identity(
        payload.get("build_process_identity"), "clean-stored build process identity"
    )
    replay = _validate_process_identity(
        payload.get("replay_process_identity"), "clean replay process identity"
    )
    identity = artifacts["identity"]
    manifest = artifacts["manifest"]
    stored_build = _validate_build_identity_artifact(
        identity,
        spec=spec,
        jobs=artifacts["jobs"],
        candidate_root=manifest["payload"]["candidate_lineage_sha256"],
        synthetic_only=manifest["payload"]["synthetic_only"],
    )
    prefix = [
        {
            "relative_path": logical,
            "raw_file_sha256": sha256(raw).hexdigest(),
            "size_bytes": len(raw),
        }
        for logical, raw in sorted(_expected_prefix(artifacts).items())
    ]
    manifest_raw = _serialized(manifest)
    core = {key: item for key, item in payload.items() if key != "clean_evidence_sha256"}
    if (
        clean["artifact_type"] != CLEAN_TYPE
        or clean["spec_hash"] != scientific_spec_hash(spec)
        or clean["upstream_hashes"]
        != sorted({identity["content_hash"], manifest["content_hash"]})
        or payload.get("schema_version") != 2
        or payload.get("stage_id") != STAGE_ID
        or payload.get("status") != VERIFIED_STATUS
        or payload.get("synthetic_only") is not manifest["payload"]["synthetic_only"]
        or payload.get("manifest_sha256") != manifest["content_hash"]
        or payload.get("stored_manifest_raw_file_sha256")
        != sha256(manifest_raw).hexdigest()
        or payload.get("stored_manifest_size_bytes") != len(manifest_raw)
        or payload.get("build_execution_identity_sha256") != identity["content_hash"]
        or build != stored_build
        or _kernel_process_key(build) == _kernel_process_key(replay)
        or _entry_content_key(build) != _entry_content_key(replay)
        or payload.get("prefix_file_count") != JOB_COUNT + 2
        or payload.get("prefix_raw_inventory") != prefix
        or payload.get("prefix_raw_inventory_sha256") != canonical_json_hash(prefix)
        or payload.get("fresh_full_scientific_recompute_equal") is not True
        or payload.get("prefix_strong_tree_unchanged_before_clean_append") is not True
        or payload.get("different_kernel_process_fresh_replay") is not True
        or payload.get("build_and_replay_entry_content_identical") is not True
        or payload.get("cross_boot_replay_allowed") is not True
        or payload.get("clean_is_object_23_and_terminal_root_last") is not True
        or payload.get("H1_H2_functional_gauge_gate")
        is not (not manifest["payload"]["synthetic_only"])
        or payload.get("external_target_read") is not False
        or payload.get("clean_evidence_sha256") != canonical_json_hash(core)
    ):
        raise Phase3H1H2FunctionalGaugeError("process-bound clean evidence changed")


def _verify_complete_tree(
    root: Path, artifacts: Mapping[str, Any], clean: Mapping[str, Any]
) -> dict[str, dict[str, Any]]:
    expected_prefix = _expected_prefix(artifacts)
    expected = {**expected_prefix, _logical_path(clean): _serialized(clean)}
    strong = _strong_tree_snapshot(root)
    expected_dirs = {PurePosixPath(logical).parts[0] for logical in expected}
    if set(strong) != {".", *expected_dirs, *expected}:
        raise Phase3H1H2FunctionalGaugeError(
            "complete formal root/directory/file inventory mismatch"
        )
    # Prefix verification cannot run against a tree containing clean, so check
    # the same bytes/envelopes directly here.
    for item in [*artifacts["jobs"], artifacts["identity"], artifacts["manifest"], clean]:
        _read_exact_artifact(_artifact_path(root, item), item)
    manifest = artifacts["manifest"]
    expected_manifest = _manifest_artifact(
        artifacts["spec"],
        artifacts["jobs"],
        artifacts["identity"],
        candidate_root=manifest["payload"]["candidate_lineage_sha256"],
        synthetic_only=manifest["payload"]["synthetic_only"],
    )
    if manifest != expected_manifest:
        raise Phase3H1H2FunctionalGaugeError("byte-bound manifest changed")
    _validate_clean_artifact(clean, spec=artifacts["spec"], artifacts=artifacts)
    manifest_mtime = strong[_logical_path(artifacts["manifest"])]["mtime_ns"]
    if any(
        strong[_logical_path(item)]["mtime_ns"] > manifest_mtime
        for item in [*artifacts["jobs"], artifacts["identity"]]
    ):
        raise Phase3H1H2FunctionalGaugeError("manifest is not root-last")
    clean_mtime = strong[_logical_path(clean)]["mtime_ns"]
    if clean_mtime < manifest_mtime:
        raise Phase3H1H2FunctionalGaugeError("clean replay is not terminal root-last")
    return strong


def _validate_public_process_is_distinct(
    artifacts: Mapping[str, Any], clean: Mapping[str, Any]
) -> None:
    public_identity = _capture_current_process_identity()
    _validate_process_identity(
        public_identity, "public replay process identity", require_current_process=True
    )
    build_identity = _validate_process_identity(
        artifacts["identity"]["payload"]["process_identity"],
        "public-stored build process identity",
    )
    replay_identity = _validate_process_identity(
        clean["payload"]["replay_process_identity"],
        "public-stored replay process identity",
    )
    if _kernel_process_key(public_identity) in {
        _kernel_process_key(build_identity),
        _kernel_process_key(replay_identity),
    }:
        raise Phase3H1H2FunctionalGaugeError(
            "public replay must be a third distinct kernel process"
        )
    if (
        _entry_content_key(public_identity) != _entry_content_key(build_identity)
        or _entry_content_key(public_identity) != _entry_content_key(replay_identity)
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "public replay entry/executable content changed"
        )


def _only_artifact_in_directory(root: Path, artifact_type: str) -> dict[str, Any]:
    directory = root / artifact_type
    try:
        names = sorted(path for path in directory.iterdir())
    except OSError as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"cannot enumerate {artifact_type}: {exc}"
        ) from exc
    if len(names) != 1 or names[0].suffix != ".json":
        raise Phase3H1H2FunctionalGaugeError(
            f"{artifact_type} must contain exactly one JSON artifact"
        )
    try:
        raw = names[0].read_bytes()
        artifact = json.loads(raw.decode("utf-8"))
        verify_artifact(artifact)
    except (OSError, UnicodeError, json.JSONDecodeError, ArtifactValidationError) as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"cannot load {artifact_type}: {exc}"
        ) from exc
    if (
        artifact.get("artifact_type") != artifact_type
        or set(artifact) != _ARTIFACT_ENVELOPE_KEYS
        or raw != _serialized(artifact)
    ):
        raise Phase3H1H2FunctionalGaugeError(
            f"noncanonical or metadata-bearing {artifact_type}"
        )
    return artifact


def _load_prefix_for_jobs(
    root: Path,
    spec: Mapping[str, Any],
    jobs: Sequence[Mapping[str, Any]],
    *,
    candidate_root: str,
    synthetic_only: bool,
    allow_terminal_clean: bool = False,
) -> dict[str, Any]:
    identity = _only_artifact_in_directory(root, IDENTITY_TYPE)
    manifest = _only_artifact_in_directory(root, MANIFEST_TYPE)
    artifacts = {
        "spec": spec,
        "jobs": list(jobs),
        "identity": identity,
        "manifest": manifest,
    }
    expected_manifest = _manifest_artifact(
        spec,
        jobs,
        identity,
        candidate_root=candidate_root,
        synthetic_only=synthetic_only,
    )
    if manifest != expected_manifest:
        raise Phase3H1H2FunctionalGaugeError("stored byte-bound manifest changed")
    if not allow_terminal_clean:
        _verify_prefix(root, artifacts)
    else:
        _validate_build_identity_artifact(
            identity,
            spec=spec,
            jobs=jobs,
            candidate_root=candidate_root,
            synthetic_only=synthetic_only,
        )
    return artifacts


def _assert_registered_roots(
    spec: Mapping[str, Any], artifacts: Mapping[str, Any], *, include_clean: bool
) -> None:
    registry = spec["registration"]
    roots = [item["content_hash"] for item in artifacts["jobs"]]
    if registry["ordered_job_chunk_roots_sha256"] != canonical_json_hash(roots):
        raise Phase3H1H2FunctionalGaugeError("registered job aggregate root changed")
    if registry["registration_state"] in {"MANIFEST_REGISTERED", "FULLY_REGISTERED"}:
        if (
            registry["build_execution_identity_sha256"]
            != artifacts["identity"]["content_hash"]
            or registry["manifest_sha256"] != artifacts["manifest"]["content_hash"]
        ):
            raise Phase3H1H2FunctionalGaugeError(
                "registered identity/manifest roots changed"
            )
    if include_clean and registry["clean_replay_sha256"] != artifacts["clean"]["content_hash"]:
        raise Phase3H1H2FunctionalGaugeError("registered clean root changed")


def compute_bundle_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, workers: int | None = None
) -> dict[str, Any]:
    spec_file = Path(spec_path).resolve(strict=True)
    spec, raw_spec_hash, science = load_spec(spec_file)
    if spec["final_candidate_lineage"]["registration_state"] != "REGISTERED":
        raise FinalCandidateLineagePending(BLOCKER)
    _audit_runtime_target_boundary()
    gate = _require_resource_gate()
    requested = spec["execution"]["default_workers"] if workers is None else workers
    if type(requested) is not int or not 1 <= requested <= spec["execution"]["maximum_workers"]:
        raise Phase3H1H2FunctionalGaugeError("worker count must be in [1,4]")
    before = _snapshot_paths(spec_file, spec)
    stable_spec, stable_raw, stable_science = load_spec(spec_file)
    if (
        stable_spec != spec
        or stable_raw != raw_spec_hash
        or stable_science != science
        or _snapshot_paths(spec_file, spec) != before
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "StageSpec or pinned inputs changed before parent audit"
        )
    upstream = audit_upstream_contracts(spec)
    candidate = _audit_final_candidate(spec, upstream)
    kira = Promoted522CharacteristicZeroKiraRows(
        ROOT / spec["source_pins"]["promoted_522_table"]["path"]
    )
    if before != _snapshot_paths(spec_file, spec):
        raise Phase3H1H2FunctionalGaugeError(
            "pinned inputs changed during parent audit/cache warmup"
        )
    cache_key = f"{spec_file}:{raw_spec_hash}"
    if _WORKER_INPUT_CACHE:
        raise Phase3H1H2FunctionalGaugeError("stale parent worker cache entry")
    _WORKER_INPUT_CACHE[cache_key] = (spec, upstream, candidate, kira)
    try:
        tasks = [
            {
                "spec_path": str(spec_file),
                "job_id": job_id,
                "cache_entries": spec["execution"]["master_polynomial_cache_entries"],
            }
            for job_id in JOB_IDS
        ]
        if requested == 1:
            results = list(map(_worker, tasks))
        else:
            with ProcessPoolExecutor(
                max_workers=requested, mp_context=get_context("fork")
            ) as executor:
                results = list(executor.map(_worker, tasks, chunksize=1))
    finally:
        _WORKER_INPUT_CACHE.clear()
    payloads = [item["payload"] for item in results]
    validate_bundle_payloads(payloads, synthetic_allowed=False)
    post_upstream = audit_upstream_contracts(spec)
    post_candidate = _audit_final_candidate(spec, post_upstream)
    if post_candidate["content_hash"] != candidate["content_hash"]:
        raise Phase3H1H2FunctionalGaugeError(
            "candidate lineage changed after worker completion"
        )
    if before != _snapshot_paths(spec_file, spec):
        raise Phase3H1H2FunctionalGaugeError("pinned inputs changed during no-store run")
    jobs = _protocol_job_artifacts(
        spec,
        payloads,
        candidate_root=candidate["content_hash"],
        synthetic_only=False,
    )
    roots = [item["content_hash"] for item in jobs]
    return {
        "ok": True,
        "status": VERIFIED_STATUS,
        "stage_spec_scientific_sha256": science,
        "candidate_lineage_sha256": candidate["content_hash"],
        "ordered_job_chunk_roots": roots,
        "ordered_job_chunk_roots_sha256": canonical_json_hash(roots),
        "build_execution_identity_sha256": "PROCESS_BOUND_AT_BUILD",
        "manifest_sha256": "PROCESS_BOUND_AFTER_BUILD_IDENTITY",
        "clean_replay_sha256": "PROCESS_BOUND_IN_DISTINCT_REPLAY",
        "exact_affine_MI_zero_slot_count": EXACT_ZERO_SLOT_COUNT,
        "input_snapshots_sha256": canonical_json_hash(before),
        "resource_gate": gate,
        "worker_count": requested,
        "diagnostics": [item["diagnostics"] for item in results],
        "payloads": payloads,
        "persistent_write_count": 0,
        "external_target_read": False,
    }


def _empty_destination_snapshot(root: Path) -> dict[str, dict[str, Any]]:
    snapshot = _strong_tree_snapshot(root)
    if snapshot and set(snapshot) != {"."}:
        raise Phase3H1H2FunctionalGaugeError(
            "formal build requires an absent or exactly empty real root"
        )
    return snapshot


def _require_exact_production_output_root(
    output_root: str | Path, spec: Mapping[str, Any]
) -> Path:
    expected = Path(os.path.abspath(ROOT / spec["formal_protocol"]["artifact_root"]))
    supplied = Path(output_root)
    if ".." in supplied.parts or Path(os.path.abspath(supplied)) != expected:
        raise Phase3H1H2FunctionalGaugeError(
            "production output root differs from the exact StageSpec root"
        )
    _assert_real_ancestors(expected)
    if expected.is_symlink():
        raise Phase3H1H2FunctionalGaugeError("production output root may not be a symlink")
    return expected


def _require_exact_production_spec_path(spec_path: str | Path) -> Path:
    supplied = Path(spec_path)
    expected = Path(os.path.abspath(DEFAULT_SPEC_PATH))
    if ".." in supplied.parts or Path(os.path.abspath(supplied)) != expected:
        raise Phase3H1H2FunctionalGaugeError(
            "production StageSpec path differs from the checked-in StageSpec"
        )
    logical = expected.relative_to(ROOT.resolve(strict=True)).as_posix()
    return _resolve_no_symlink_workspace_path(logical, "production StageSpec")


def _publish_prefix(root: Path, artifacts: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    expected_so_far: dict[str, bytes] = {}
    for item in [*artifacts["jobs"], artifacts["identity"], artifacts["manifest"]]:
        # A hostile entry injected between publishes is detected before the
        # next temporary file is created.
        current = _strong_tree_snapshot(root)
        expected_dirs = {PurePosixPath(path).parts[0] for path in expected_so_far}
        expected_entries = ({"."} if current else set()) | expected_dirs | set(expected_so_far)
        if set(current) != expected_entries:
            raise Phase3H1H2FunctionalGaugeError(
                "unsafe existing formal entry detected before atomic publish"
            )
        for logical, raw in expected_so_far.items():
            if (root / logical).read_bytes() != raw:
                raise Phase3H1H2FunctionalGaugeError(
                    "formal prefix changed before atomic publish"
                )
        raw = _serialized(item)
        _write_create_once(_artifact_path(root, item), raw)
        expected_so_far[_logical_path(item)] = raw
    return _verify_prefix(root, artifacts)


def build_registered(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    workers: int | None = None,
    authorize_formal_write: bool = False,
) -> ReplayResult:
    spec, _raw, _science = load_spec(spec_path)
    registry = spec["registration"]
    if (
        registry["registration_state"] != "BUILD_REGISTERED"
        or registry["formal_build_authorized"] is not True
    ):
        if spec["final_candidate_lineage"]["registration_state"] != "REGISTERED":
            raise FinalCandidateLineagePending(BLOCKER)
        raise Phase3H1H2FunctionalGaugeError("formal build is not registered")
    if authorize_formal_write is not True:
        raise Phase3H1H2FunctionalGaugeError("formal build requires explicit CLI authorization")
    _require_exact_production_spec_path(spec_path)
    root = _require_exact_production_output_root(output_root, spec)
    initial = _empty_destination_snapshot(root)
    run = compute_bundle_no_store(spec_path=spec_path, workers=workers)
    if _strong_tree_snapshot(root) != initial:
        raise Phase3H1H2FunctionalGaugeError(
            "formal destination changed during scientific computation"
        )
    artifacts = _artifacts_from_payloads(
        spec,
        run["payloads"],
        candidate_root=run["candidate_lineage_sha256"],
        synthetic_only=False,
    )
    artifacts["spec"] = spec
    _assert_registered_roots(spec, artifacts, include_clean=False)
    _publish_prefix(root, artifacts)
    return ReplayResult(
        VERIFIED_STATUS,
        run["ordered_job_chunk_roots_sha256"],
        artifacts["identity"]["content_hash"],
        artifacts["manifest"]["content_hash"],
        None,
        JOB_COUNT + 2,
        JOB_COUNT + 2,
        True,
    )


def append_fresh_clean_replay(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    workers: int | None = None,
    authorize_clean_append: bool = False,
) -> ReplayResult:
    spec, _raw, _science = load_spec(spec_path)
    registry = spec["registration"]
    if (
        registry["registration_state"] != "MANIFEST_REGISTERED"
        or registry["fresh_replay_authorized"] is not True
    ):
        raise Phase3H1H2FunctionalGaugeError("fresh replay is not registered")
    if authorize_clean_append is not True:
        raise Phase3H1H2FunctionalGaugeError("clean append requires explicit CLI authorization")
    _require_exact_production_spec_path(spec_path)
    root = _require_exact_production_output_root(output_root, spec)
    before = _strong_tree_snapshot(root)
    run = compute_bundle_no_store(spec_path=spec_path, workers=workers)
    jobs = _protocol_job_artifacts(
        spec,
        run["payloads"],
        candidate_root=run["candidate_lineage_sha256"],
        synthetic_only=False,
    )
    artifacts = _load_prefix_for_jobs(
        root,
        spec,
        jobs,
        candidate_root=run["candidate_lineage_sha256"],
        synthetic_only=False,
    )
    if _strong_tree_snapshot(root) != before:
        raise Phase3H1H2FunctionalGaugeError(
            "prefix strong tree changed during fresh replay"
        )
    _assert_registered_roots(spec, artifacts, include_clean=False)
    clean = _clean_artifact(spec, artifacts)
    _write_create_once(_artifact_path(root, clean), _serialized(clean))
    artifacts["clean"] = clean
    _verify_complete_tree(root, artifacts, clean)
    return ReplayResult(
        VERIFIED_STATUS,
        run["ordered_job_chunk_roots_sha256"],
        artifacts["identity"]["content_hash"],
        artifacts["manifest"]["content_hash"],
        clean["content_hash"],
        JOB_COUNT + 3,
        1,
        True,
    )


def _load_public_tree(
    root: Path, spec: Mapping[str, Any], *, synthetic_only: bool
) -> tuple[dict[str, Any], dict[str, Any]]:
    _strong_tree_snapshot(root)
    job_directory = root / JOB_TYPE
    try:
        job_paths = sorted(job_directory.iterdir())
    except OSError as exc:
        raise Phase3H1H2FunctionalGaugeError(f"cannot enumerate job artifacts: {exc}") from exc
    if len(job_paths) != JOB_COUNT:
        raise Phase3H1H2FunctionalGaugeError("registered job artifact count changed")
    jobs: list[dict[str, Any]] = []
    for path in job_paths:
        try:
            raw = path.read_bytes()
            artifact = json.loads(raw.decode("utf-8"))
            verify_artifact(artifact)
        except (OSError, UnicodeError, json.JSONDecodeError, ArtifactValidationError) as exc:
            raise Phase3H1H2FunctionalGaugeError(f"cannot load job artifact: {exc}") from exc
        if (
            artifact.get("artifact_type") != JOB_TYPE
            or set(artifact) != _ARTIFACT_ENVELOPE_KEYS
            or raw != _serialized(artifact)
        ):
            raise Phase3H1H2FunctionalGaugeError("noncanonical job artifact changed")
        validate_job_payload(artifact["payload"], synthetic_allowed=synthetic_only)
        jobs.append(artifact)
    jobs.sort(key=lambda item: JOB_IDS.index(item["payload"]["job_id"]))
    if [item["payload"]["job_id"] for item in jobs] != list(JOB_IDS):
        raise Phase3H1H2FunctionalGaugeError("registered job order changed")
    candidate_root = jobs[0]["payload"]["final_candidate_lineage_sha256"]
    artifacts = _load_prefix_for_jobs(
        root,
        spec,
        jobs,
        candidate_root=candidate_root,
        synthetic_only=synthetic_only,
        allow_terminal_clean=True,
    )
    clean = _only_artifact_in_directory(root, CLEAN_TYPE)
    artifacts["clean"] = clean
    _verify_complete_tree(root, artifacts, clean)
    _validate_public_process_is_distinct(artifacts, clean)
    return artifacts, clean


def public_zero_write_replay(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    authorize_public_replay: bool = False,
) -> ReplayResult:
    _audit_runtime_target_boundary()
    spec_file = Path(spec_path).resolve(strict=True)
    spec, _raw, _science = load_spec(spec_file)
    registry = spec["registration"]
    if (
        registry["registration_state"] != "FULLY_REGISTERED"
        or registry["public_zero_write_replay_authorized"] is not True
    ):
        raise Phase3H1H2FunctionalGaugeError("public replay is not registered")
    if authorize_public_replay is not True:
        raise Phase3H1H2FunctionalGaugeError("public replay requires explicit CLI authorization")
    _require_exact_production_spec_path(spec_path)
    root = _require_exact_production_output_root(output_root, spec)
    input_before = _snapshot_paths(spec_file, spec)
    upstream = audit_upstream_contracts(spec)
    candidate = _audit_final_candidate(spec, upstream)
    before = _strong_tree_snapshot(root)
    artifacts, clean = _load_public_tree(root, spec, synthetic_only=False)
    if (
        artifacts["manifest"]["payload"]["candidate_lineage_sha256"]
        != candidate["content_hash"]
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "public tree candidate lineage differs from live registered input"
        )
    _assert_registered_roots(spec, artifacts, include_clean=True)
    after = _strong_tree_snapshot(root)
    if before != after or input_before != _snapshot_paths(spec_file, spec):
        raise Phase3H1H2FunctionalGaugeError(
            "public replay changed formal tree or pinned inputs"
        )
    return ReplayResult(
        VERIFIED_STATUS,
        registry["ordered_job_chunk_roots_sha256"],
        registry["build_execution_identity_sha256"],
        registry["manifest_sha256"],
        registry["clean_replay_sha256"],
        JOB_COUNT + 3,
        0,
        True,
    )


def _read_synthetic_payload_file(path: str | Path) -> list[dict[str, Any]]:
    source = Path(path)
    try:
        raw = source.read_bytes()
        payloads = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise Phase3H1H2FunctionalGaugeError(
            f"cannot read synthetic protocol payloads: {exc}"
        ) from exc
    if raw != canonical_json_bytes(payloads) + b"\n" or not isinstance(payloads, list):
        raise Phase3H1H2FunctionalGaugeError(
            "synthetic protocol payload file must be canonical JSON+LF"
        )
    validate_bundle_payloads(payloads, synthetic_allowed=True)
    return payloads


def _require_synthetic_output_root(output_root: str | Path) -> Path:
    supplied = Path(output_root)
    resolved = supplied.resolve(strict=False)
    production = DEFAULT_OUTPUT_ROOT.resolve(strict=False)
    repository_artifacts = (ROOT / "artifacts").resolve(strict=False)
    if (
        ".." in supplied.parts
        or resolved == production
        or resolved.is_relative_to(repository_artifacts)
    ):
        raise Phase3H1H2FunctionalGaugeError(
            "synthetic protocol requires an explicit non-production output root"
        )
    return supplied


def _synthetic_protocol_build(
    *, spec_path: str | Path, payload_file: str | Path, output_root: str | Path
) -> dict[str, Any]:
    root = _require_synthetic_output_root(output_root)
    initial = _empty_destination_snapshot(root)
    payloads = _read_synthetic_payload_file(payload_file)
    spec, _raw, _science = load_spec(spec_path)
    if _strong_tree_snapshot(root) != initial:
        raise Phase3H1H2FunctionalGaugeError("synthetic destination changed")
    artifacts = _artifacts_from_payloads(
        spec, payloads, candidate_root="a" * 64, synthetic_only=True
    )
    artifacts["spec"] = spec
    snapshot = _publish_prefix(root, artifacts)
    return {
        "synthetic_only": True,
        "object_count": JOB_COUNT + 2,
        "build_execution_identity_sha256": artifacts["identity"]["content_hash"],
        "manifest_sha256": artifacts["manifest"]["content_hash"],
        "strong_tree_entry_count": len(snapshot),
        "H1_H2_functional_gauge_gate": False,
    }


def _synthetic_protocol_append(
    *, spec_path: str | Path, payload_file: str | Path, output_root: str | Path
) -> dict[str, Any]:
    root = _require_synthetic_output_root(output_root)
    before = _strong_tree_snapshot(root)
    payloads = _read_synthetic_payload_file(payload_file)
    spec, _raw, _science = load_spec(spec_path)
    jobs = _protocol_job_artifacts(
        spec, payloads, candidate_root="a" * 64, synthetic_only=True
    )
    artifacts = _load_prefix_for_jobs(
        root,
        spec,
        jobs,
        candidate_root="a" * 64,
        synthetic_only=True,
    )
    if _strong_tree_snapshot(root) != before:
        raise Phase3H1H2FunctionalGaugeError("synthetic prefix changed before clean")
    clean = _clean_artifact(spec, artifacts)
    _write_create_once(_artifact_path(root, clean), _serialized(clean))
    artifacts["clean"] = clean
    snapshot = _verify_complete_tree(root, artifacts, clean)
    return {
        "synthetic_only": True,
        "object_count": JOB_COUNT + 3,
        "clean_replay_sha256": clean["content_hash"],
        "strong_tree_entry_count": len(snapshot),
        "different_kernel_process_fresh_replay": True,
        "H1_H2_functional_gauge_gate": False,
    }


def _synthetic_protocol_public(
    *, spec_path: str | Path, output_root: str | Path
) -> dict[str, Any]:
    root = _require_synthetic_output_root(output_root)
    before = _strong_tree_snapshot(root)
    spec, _raw, _science = load_spec(spec_path)
    _artifacts, clean = _load_public_tree(root, spec, synthetic_only=True)
    after = _strong_tree_snapshot(root)
    if before != after:
        raise Phase3H1H2FunctionalGaugeError(
            "synthetic public replay changed formal tree"
        )
    return {
        "synthetic_only": True,
        "object_count": JOB_COUNT + 3,
        "clean_replay_sha256": clean["content_hash"],
        "write_count": 0,
        "strong_tree_unchanged": True,
        "H1_H2_functional_gauge_gate": False,
    }


__all__ = [
    "AFFINE_COEFFICIENT_COUNT",
    "BLOCKER",
    "CONFLICTING_PROCESS_TOKENS",
    "CLEAN_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EXACT_ZERO_SLOT_COUNT",
    "FORMAL_GRAPH_COUNT",
    "FunctionalGaugeExtractor",
    "JOB_COUNT",
    "JOB_IDS",
    "JOB_TYPE",
    "MANIFEST_TYPE",
    "MASTER_COUNT",
    "ORDINARY_SOURCE_COUNT",
    "PENDING_STATUS",
    "Phase3H1H2FunctionalGaugeError",
    "FinalCandidateLineagePending",
    "REGULAR_GRAPH_COUNT",
    "ReplayResult",
    "SCALELESS_SOURCE_COUNT",
    "SOURCE_COUNT",
    "VERIFIED_STATUS",
    "append_fresh_clean_replay",
    "audit_hard_gate_consumer_contract",
    "audit_upstream_contracts",
    "build_gauge_profile_context",
    "build_registered",
    "compute_bundle_no_store",
    "compute_job_payload",
    "conflict_gate_status",
    "expected_job_registry",
    "inspect_readiness",
    "load_spec",
    "memory_gate_status",
    "obligation_ledger",
    "public_zero_write_replay",
    "resource_gate_status",
    "scientific_spec_hash",
    "validate_bundle_payloads",
    "validate_job_payload",
]
