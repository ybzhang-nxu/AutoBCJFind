"""Draft/registered adapter for the path-aware H3/H4 BDK endpoint target.

The adapter binds only frozen kinematics and target-side branch data.  It does
not import or inspect the H3/H4 finite candidate, coefficient stream, reduction
tables, or scalar-master results. Numerical 48-cell production is explicit and
freeze-gated.  The draft state exposes the production state machine without
claiming values; the registered state requires all 48 target cells, the five
build roots, and an independently replayed clean root. Exact input/path audit
plus predecessor and synthetic-branch focused checks remain no-store.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
from decimal import Decimal, localcontext
from hashlib import sha256
import importlib
import json
import multiprocessing
import os
from pathlib import Path
from pathlib import PurePosixPath
import re
import tempfile
from typing import Any, Mapping

import yaml

from .artifact_dag import (
    BUNDLE_MANIFEST_TYPE,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
)
from .phase3_h3_h4_complex_scalar_path_inventory import (
    PARITY_ALIASES,
    load_frozen_path_inventory,
    load_stage_spec as load_path_inventory_spec,
    validate_stage_spec as validate_path_inventory_spec,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h3_h4_bdk_mixed_sign_path_target_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/phase3-h3-h4-bdk-mixed-sign-path-target"
DEFAULT_FINITE_ARTIFACT_ROOT = ROOT / "artifacts/phase3-h3-h4-finite-candidate-assembly"

STAGE_ID = "5pt-phase3-h3-h4-bdk-mixed-sign-path-target-v1"
DRAFT_STATUS = "DRAFT_PHASE3_H3_H4_BDK_MIXED_SIGN_PATH_TARGET_UNREGISTERED"
STATUS = DRAFT_STATUS
READINESS_STATUS = "PHASE3_H3_H4_BDK_MIXED_SIGN_PATH_TARGET_READY_FOR_FOCUSED_VALIDATION"
PRODUCTION_READY_STATUS = "PHASE3_H3_H4_BDK_TARGET_PRODUCTION_IMPLEMENTED_NOT_EXECUTED"
FREEZE_PENDING = "PENDING_FINAL_FINITE_MANIFEST"
FREEZE_BLOCKED_STATUS = "BLOCKED_ON_FINAL_FINITE_MANIFEST_REGISTRATION"
BLOCKED_STATUS = FREEZE_BLOCKED_STATUS
FORMAL_BUILD_STATUS = "PHASE3_H3_H4_BDK_TARGET_FORMAL_BUILT"
FORMAL_REGISTERED_STATUS = "PHASE3_H3_H4_BDK_TARGET_FORMAL_REGISTERED"
REGISTERED_STATUS = FORMAL_REGISTERED_STATUS
POINT_ORDER = tuple(f"complex_generic_{index}" for index in range(5)) + (
    "complex_generic_0_parity_conjugate",
    "complex_generic_1_parity_conjugate",
) + tuple(f"physical_2to3_request_{index}" for index in range(5))
HELICITY_ORDER = ("H3", "H4")
SCHEME_ORDER = ("FDH", "HV")
CELL_ORDER = tuple(
    (point_id, helicity_id, scheme)
    for point_id in POINT_ORDER
    for helicity_id in HELICITY_ORDER
    for scheme in SCHEME_ORDER
)

CONTRACT_TYPE = "Phase3H3H4BDKMixedSignTargetContract"
AUDIT_TYPE = "Phase3H3H4BDKMixedSignTargetExactAudit"
CHUNK_TYPE = "Phase3H3H4BDKMixedSignTargetChunk"
CERTIFICATE_TYPE = "Phase3H3H4BDKMixedSignTargetCertificate"
CLEAN_TYPE = "Phase3H3H4BDKMixedSignTargetCleanReplay"
_LAST_FORMAL_BUILD_PID: int | None = None

_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")


class Phase3H3H4BDKMixedSignTargetError(RuntimeError):
    """Raised when a target input, source pin, or scope boundary changes."""


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(loader: Any, node: Any, deep: bool = False) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise Phase3H3H4BDKMixedSignTargetError(f"duplicate YAML key: {key!r}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        value = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except Phase3H3H4BDKMixedSignTargetError:
        raise
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H3H4BDKMixedSignTargetError(f"cannot load target StageSpec: {exc}") from exc
    if not isinstance(value, Mapping):
        raise Phase3H3H4BDKMixedSignTargetError("target StageSpec must be a mapping")
    return json.loads(canonical_json_bytes(dict(value)).decode("utf-8"))


def stage_spec_scientific_hash(spec: Mapping[str, Any]) -> str:
    value = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    value.pop("source_pins", None)
    value["status"] = "PUBLICATION_REGISTRATION_STATE_NORMALIZED"
    target_matrix = value.get("target_matrix")
    if isinstance(target_matrix, dict):
        target_matrix["production_values_executed_here"] = 0
    focused = value.get("focused_validation_contract")
    if isinstance(focused, dict):
        focused["48_cell_production_executed"] = False
    read_boundary = value.get("read_boundary")
    if isinstance(read_boundary, dict):
        read_boundary["formal_artifact_write"] = False
    registry = value.get("formal_promotion_registry")
    if isinstance(registry, dict):
        registry["registration_state"] = "FORMAL_REGISTRATION_STATE_NORMALIZED"
        registry["production_build_authorized"] = False
        registry["production_replay_authorized"] = False
        registry["freeze_manifest_sha256"] = "FINITE_FREEZE_REGISTRATION_NORMALIZED"
        for key in (
            "contract_sha256",
            "exact_audit_sha256",
            "ordered_target_chunks_sha256",
            "certificate_sha256",
            "target_manifest_sha256",
            "clean_replay_sha256",
        ):
            registry[key] = "FORMAL_REGISTRATION_NORMALIZED"
        registry["artifact_writes_executed"] = 0
    claim = value.get("claim_boundary")
    if isinstance(claim, dict):
        claim["status"] = "PUBLICATION_REGISTRATION_STATE_NORMALIZED"
        claim["production_status"] = "PRODUCTION_REGISTRATION_STATE_NORMALIZED"
        claim["registration_blocked_status"] = (
            "FORMAL_REGISTRATION_STATE_NORMALIZED"
        )
        claim["production_target_values_executed"] = 0
        claim["formal_target_bundle_written"] = False
        claim["formal_clean_replay_written"] = False
        claim["registered_48_cell_coverage_changed"] = False
    freeze_input = value.get("freeze_input_contract")
    if isinstance(freeze_input, dict):
        freeze_input["pinned_freeze_manifest_sha256"] = (
            "FINITE_FREEZE_REGISTRATION_NORMALIZED"
        )
    return canonical_json_hash(value)


def source_pin_records(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    return [
        {"source_kind": kind, "path": row["path"], "sha256": row["sha256"]}
        for kind, row in spec["source_pins"].items()
    ]


def validate_stage_spec(spec: Mapping[str, Any], *, allow_draft: bool = False) -> None:
    required = {
        "schema_version",
        "stage_id",
        "status",
        "scope",
        "primary_source_pins",
        "upstream_pins",
        "target_matrix",
        "branch_contract",
        "scheme_contract",
        "freeze_input_contract",
        "numerical_contract",
        "freeze_first_contract",
        "focused_validation_contract",
        "read_boundary",
        "claim_boundary",
        "formal_artifact_contract",
        "formal_promotion_registry",
        "source_pins",
    }
    if set(spec) != required:
        raise Phase3H3H4BDKMixedSignTargetError("target StageSpec root fields changed")
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["status"] not in {DRAFT_STATUS, REGISTERED_STATUS}
        or spec["scope"] != "target_only_mixed_sign_path_aware_BDK_H3_H4_successor"
    ):
        raise Phase3H3H4BDKMixedSignTargetError("target StageSpec identity changed")
    registered_state = spec["status"] == REGISTERED_STATUS
    source = spec["primary_source_pins"]
    if source != {
        "identifier": "hep-ph/9302280v1",
        "pdf_url": "https://arxiv.org/pdf/hep-ph/9302280v1",
        "pdf_sha256": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
        "eprint_url": "https://export.arxiv.org/e-print/hep-ph/9302280v1",
        "eprint_gzip_sha256": "394ded55f156be44872e4ae2871b94532b0ad0b1ea3d047b8d0d9227d9aaabd4",
        "decompressed_tex_sha256": "03724a4596cbb57bf08e22c778ee790a62f32f5f3bde0628ac83c6302798276b",
        "formula_locations": [
            "definitions_of_L0_L1_L2_Ls1",
            "universal_Vg_including_minus_delta_R_over_3",
            "adjacent_and_nonadjacent_MHV_blocks",
            "Totalamp",
        ],
    }:
        raise Phase3H3H4BDKMixedSignTargetError("primary source pins changed")
    matrix = spec["target_matrix"]
    if matrix != {
        "helicities": ["H3", "H4"],
        "schemes": ["FDH", "HV"],
        "unique_scalar_paths": 10,
        "complex_base_points": 5,
        "complex_parity_alias_points": 2,
        "physical_points": 5,
        "endpoint_points": 12,
        "future_target_cells": 48,
        "point_order": list(POINT_ORDER),
        "production_values_executed_here": 48 if registered_state else 0,
    }:
        raise Phase3H3H4BDKMixedSignTargetError("target matrix changed")
    branch = spec["branch_contract"]
    if (
        branch.get("path_formula") != "(1-x)*E+x*P+i*eta*x*(1-x)"
        or branch.get("log_transport") != "Euclidean_anchor_plus_integral_sprime_over_s"
        or branch.get("dilog_transport") != "public_complex_scalar_laurent.transport_dilog"
        or branch.get("endpoint_principal_log_or_polylog_fallback") is not False
        or branch.get("all_BDK_composite_letters_exact_path_certified") is not True
        or branch.get("parity_scalar_path_reuse_but_spinor_sheet_recomputed") is not True
        or branch.get("unmaterialized_physical_opposite_parity_sheet_claimed") is not False
    ):
        raise Phase3H3H4BDKMixedSignTargetError("branch contract weakened")
    scheme = spec["scheme_contract"]
    if scheme != {
        "FDH_delta_R": 0,
        "HV_delta_R": 1,
        "H3_HV_only_extension": "universal_Vg_minus_delta_R_over_3",
        "H3_HV_no_helicity_specific_extra_term": True,
        "convention_mapping_must_be_pinned": True,
    }:
        raise Phase3H3H4BDKMixedSignTargetError("scheme contract changed")
    freeze_input = spec["freeze_input_contract"]
    freeze_root = freeze_input.get("pinned_freeze_manifest_sha256")
    normalized_freeze_input = dict(freeze_input)
    normalized_freeze_input["pinned_freeze_manifest_sha256"] = FREEZE_PENDING
    if (
        freeze_root != FREEZE_PENDING and _HASH_RE.fullmatch(str(freeze_root)) is None
    ) or normalized_freeze_input != {
        "finite_artifact_root": "artifacts/phase3-h3-h4-finite-candidate-assembly",
        "finite_stage_id": "5pt-phase3-h3-h4-finite-candidate-assembly-v1",
        "finite_scientific_spec_sha256": "9dba272472867fa4d324916831288bbbb9dffcbfeb8f19a79e1b06c1ef1446da",
        "pinned_freeze_manifest_sha256": FREEZE_PENDING,
        "manifest_artifact_type": BUNDLE_MANIFEST_TYPE,
        "prediction_artifact_type": "Phase3H3H4FinitePredictionChunk",
        "ready_artifact_type": "Phase3H3H4FiniteCandidateAssemblyReady",
        "prediction_count": 48,
        "manifest_envelope_and_member_metadata_read": True,
        "member_file_existence_and_root_last_stat_checked": True,
        "prediction_member_payload_bytes_read": False,
        "ready_member_payload_bytes_read": False,
    }:
        raise Phase3H3H4BDKMixedSignTargetError("freeze input contract changed")
    numerical = spec["numerical_contract"]
    if numerical != {
        "backend": "python-flint-acb",
        "backend_version": "0.8.0",
        "primary_bits": 192,
        "repeat_bits": 224,
        "goal_bits": 150,
        "primary_minimum_relative_accuracy_bits": 120,
        "repeat_minimum_relative_accuracy_bits": 140,
        "depth_limit": 40,
        "eval_limit": 200000,
        "process_start_method": "spawn",
        "default_workers": 12,
        "worker_thread_environment": {
            "FLINT_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
        },
        "task_granularity": "point_helicity_with_FDH_HV_transport_reuse",
        "task_count": 24,
        "canonical_cell_order": "point_then_helicity_then_scheme",
        "primary_repeat_real_and_imaginary_Acb_overlap_required": True,
        "midpoint_only_acceptance_forbidden": True,
    }:
        raise Phase3H3H4BDKMixedSignTargetError("numerical contract changed")
    freeze = spec["freeze_first_contract"]
    if (
        freeze.get("future_candidate_prediction_root_must_exist_before_target_import") is not True
        or freeze.get("future_target_root_written_last") is not True
        or freeze.get("future_clean_replay_in_fresh_process") is not True
        or freeze.get("registered_target_production_entrypoint_exposed_here") is not True
        or freeze.get("build_requires_exact_pinned_existing_freeze_manifest_root") is not True
        or freeze.get("build_imports_target_only_after_freeze_manifest_validation") is not True
        or freeze.get("replay_recomputes_all_48_cells_before_clean_append") is not True
    ):
        raise Phase3H3H4BDKMixedSignTargetError("freeze-first contract weakened")
    if spec["focused_validation_contract"] != {
        "predecessor_cases": [
            {
                "point": "bdk-adjacent-mhv-euclidean-q1",
                "helicity": "H3",
                "schemes": ["FDH"],
            },
            {
                "point": "bdk-nonadjacent-mhv-euclidean-q5",
                "helicity": "H4",
                "schemes": ["FDH", "HV"],
            },
        ],
        "predecessor_absolute_tolerance": "1e-24",
        "synthetic_log_cut_side_negative_control": True,
        "synthetic_dilog_winding_cut_side_negative_control": True,
        "exact_12_point_24_point_helicity_audit": True,
        "no_store_pilot_cell_implemented": True,
        "48_cell_production_implemented": True,
        "48_cell_production_executed": registered_state,
    }:
        raise Phase3H3H4BDKMixedSignTargetError("focused validation contract changed")
    if spec["read_boundary"] != {
        "candidate_numerator_read": False,
        "finite_manifest_envelope_read": True,
        "finite_manifest_member_metadata_read": True,
        "finite_prediction_payload_values_read": False,
        "finite_ready_payload_read": False,
        "coefficient_stream_read": False,
        "MI_vector_read": False,
        "Kira_or_reduction_read": False,
        "current_finite_candidate_values_read": False,
        "formal_artifact_write": registered_state,
    }:
        raise Phase3H3H4BDKMixedSignTargetError("read boundary changed")
    claim = spec["claim_boundary"]
    freeze_is_registered = _HASH_RE.fullmatch(str(freeze_root)) is not None
    if claim != {
        "status": REGISTERED_STATUS if registered_state else DRAFT_STATUS,
        "readiness_status": READINESS_STATUS,
        "production_status": (
            REGISTERED_STATUS
            if registered_state
            else (PRODUCTION_READY_STATUS if freeze_is_registered else FREEZE_BLOCKED_STATUS)
        ),
        "registration_blocked_status": (
            "NOT_BLOCKED_TARGET_FORMAL_REGISTERED"
            if registered_state
            else (
                "BLOCKED_ON_48_TARGET_BUILD_AND_FRESH_REPLAY"
                if freeze_is_registered
                else "BLOCKED_ON_FINAL_FINITE_MANIFEST_THEN_48_TARGET_BUILD_AND_FRESH_REPLAY"
            )
        ),
        "old_Euclidean_targets_reproduced_by_focused_test": True,
        "synthetic_branch_paths_required": True,
        "registered_48_cell_coverage_changed": registered_state,
        "production_target_values_executed": 48 if registered_state else 0,
        "formal_target_bundle_written": registered_state,
        "formal_clean_replay_written": registered_state,
        "H3_H4_amplitude_finite_gate": False,
    }:
        raise Phase3H3H4BDKMixedSignTargetError("claim boundary changed")
    if spec["formal_artifact_contract"] != {
        "artifact_root": "artifacts/phase3-h3-h4-bdk-mixed-sign-path-target",
        "ordered_artifact_types": [
            CONTRACT_TYPE,
            AUDIT_TYPE,
            f"48x{CHUNK_TYPE}",
            CERTIFICATE_TYPE,
            BUNDLE_MANIFEST_TYPE,
            CLEAN_TYPE,
        ],
        "target_chunk_count": 48,
        "build_contract_then_audit_then_chunks_then_certificate_then_manifest_root_last": True,
        "clean_replay_separate_fresh_process_root_last": True,
        "registered_replay_strict_recursive_zero_write": True,
        "content_addressed_create_once": True,
        "recursive_inventory_exact_no_symlinks": True,
    }:
        raise Phase3H3H4BDKMixedSignTargetError("formal artifact contract changed")
    registry = spec["formal_promotion_registry"]
    if set(registry) != {
        "registration_state",
        "production_build_authorized",
        "production_replay_authorized",
        "freeze_manifest_sha256",
        "contract_sha256",
        "exact_audit_sha256",
        "ordered_target_chunks_sha256",
        "certificate_sha256",
        "target_manifest_sha256",
        "clean_replay_sha256",
        "artifact_writes_executed",
    }:
        raise Phase3H3H4BDKMixedSignTargetError("formal registry schema changed")
    if (
        registry["freeze_manifest_sha256"]
        != freeze_input["pinned_freeze_manifest_sha256"]
        or registry["production_replay_authorized"] is not True
    ):
        raise Phase3H3H4BDKMixedSignTargetError("freeze/replay registry changed")
    build_root_keys = (
        "contract_sha256",
        "exact_audit_sha256",
        "ordered_target_chunks_sha256",
        "certificate_sha256",
        "target_manifest_sha256",
    )
    build_roots_are_hashes = all(
        _HASH_RE.fullmatch(str(registry[key])) is not None for key in build_root_keys
    )
    build_roots_are_pending = all(
        registry[key] == "DRAFT_PENDING_BUILD" for key in build_root_keys
    )
    clean_is_hash = (
        _HASH_RE.fullmatch(str(registry["clean_replay_sha256"])) is not None
    )
    clean_is_pending = registry["clean_replay_sha256"] == "DRAFT_PENDING_REPLAY"
    if registered_state:
        if (
            registry["registration_state"] != "REGISTERED"
            or registry["production_build_authorized"] is not False
            or registry["artifact_writes_executed"] != 53
            or not build_roots_are_hashes
            or not clean_is_hash
        ):
            raise Phase3H3H4BDKMixedSignTargetError(
                "REGISTERED registry lacks five build roots and clean root"
            )
    elif registry["registration_state"] == "DRAFT_PENDING_BUILD":
        if (
            registry["production_build_authorized"] is not True
            or registry["artifact_writes_executed"] != 0
            or not build_roots_are_pending
            or not clean_is_pending
        ):
            raise Phase3H3H4BDKMixedSignTargetError("DRAFT build registry changed")
    elif registry["registration_state"] == "DRAFT_BUILD_REGISTERED_REPLAY_PENDING":
        if (
            registry["production_build_authorized"] is not False
            or registry["artifact_writes_executed"] != 52
            or not build_roots_are_hashes
            or not clean_is_pending
        ):
            raise Phase3H3H4BDKMixedSignTargetError("DRAFT replay registry changed")
    else:
        raise Phase3H3H4BDKMixedSignTargetError("unknown DRAFT registry state")
    expected_kinds = {"core", "adapter", "cli", "test", "documentation"}
    if set(spec["source_pins"]) != expected_kinds:
        raise Phase3H3H4BDKMixedSignTargetError("source pin inventory changed")
    if any(
        not isinstance(row, Mapping) or set(row) != {"path", "sha256"}
        for row in spec["source_pins"].values()
    ):
        raise Phase3H3H4BDKMixedSignTargetError("source pin record fields changed")
    for row in source_pin_records(spec):
        digest = row["sha256"]
        if digest == "DRAFT":
            if not allow_draft:
                raise Phase3H3H4BDKMixedSignTargetError("a source pin remains DRAFT")
            continue
        if _HASH_RE.fullmatch(digest) is None:
            raise Phase3H3H4BDKMixedSignTargetError("invalid source SHA-256")
        source_path = ROOT / row["path"]
        if not source_path.is_file() or _sha256_file(source_path) != digest:
            raise Phase3H3H4BDKMixedSignTargetError(f"live source pin changed: {row['path']}")


def _read_pin(pin: Mapping[str, Any]) -> dict[str, Any]:
    path = ROOT / pin["path"]
    if not path.is_file() or _sha256_file(path) != pin["file_sha256"]:
        raise Phase3H3H4BDKMixedSignTargetError(f"pinned artifact file changed: {path}")
    artifact = read_artifact(path, expected_content_hash=pin["content_hash"])
    if artifact["artifact_type"] != pin["artifact_type"]:
        raise Phase3H3H4BDKMixedSignTargetError("pinned artifact type changed")
    return artifact


def _target_core() -> Any:
    """Lazy target import; future production must call it only after freeze."""

    return importlib.import_module("autobcj_minireplay.bdk_mixed_sign_path_target")


def load_target_input_suite(
    spec: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load 12 frozen target inputs without evaluating any target value."""

    upstream = spec["upstream_pins"]
    path_spec_path = ROOT / upstream["path_inventory_spec_path"]
    if _sha256_file(path_spec_path) != upstream["path_inventory_spec_sha256"]:
        raise Phase3H3H4BDKMixedSignTargetError("registered path inventory spec changed")
    path_spec = load_path_inventory_spec(path_spec_path)
    validate_path_inventory_spec(path_spec)
    for path_key, hash_key in (
        ("path_inventory_module_path", "path_inventory_module_sha256"),
        ("complex_scalar_module_path", "complex_scalar_module_sha256"),
    ):
        live = ROOT / upstream[path_key]
        if not live.is_file() or _sha256_file(live) != upstream[hash_key]:
            raise Phase3H3H4BDKMixedSignTargetError(f"pinned upstream changed: {path_key}")
    conventions_path = ROOT / upstream["conventions_spec_path"]
    if _sha256_file(conventions_path) != upstream["conventions_spec_raw_sha256"]:
        raise Phase3H3H4BDKMixedSignTargetError("conventions raw pin changed")
    conventions = yaml.load(
        conventions_path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader
    )
    if canonical_json_hash(conventions) != upstream["conventions_spec_canonical_sha256"]:
        raise Phase3H3H4BDKMixedSignTargetError("conventions canonical pin changed")
    dimensional = conventions.get("dimensional_regularization", {})
    if (
        dimensional.get("schemes")
        != {"FDH": "D_loop=4-2*epsilon; D_spin=4", "HV": "D_loop=4-2*epsilon; D_spin=4-2*epsilon"}
        or dimensional.get("bridge", {}).get("fdh_to_hv")
        != "A_n^(1,HV)=A_n^(1,FDH)-(1/3)*cGamma*A_n^(0)"
    ):
        raise Phase3H3H4BDKMixedSignTargetError("FDH/HV convention bridge changed")
    paths, path_evidence = load_frozen_path_inventory(path_spec)
    by_path = {path.path_id: path for path in paths}
    selection = _read_pin(upstream["selection"])
    payload = selection["payload"]
    base = payload["complex_generic_quota"]["base_points"]
    parity = payload["parity_quota"]["records"]
    if [row["point_id"] for row in base] != list(POINT_ORDER[:5]):
        raise Phase3H3H4BDKMixedSignTargetError("complex point order changed")
    if [(row["point_id"], row["parity_of"]) for row in parity] != list(PARITY_ALIASES):
        raise Phase3H3H4BDKMixedSignTargetError("parity alias contract changed")
    suite: list[dict[str, Any]] = []
    for row in base:
        suite.append(
            {
                "point_id": row["point_id"],
                "path": by_path[row["point_id"]],
                "lambdas": row["spinors"]["lambda"],
                "tilde_lambdas": row["spinors"]["tilde_lambda"],
                "sheet": "positive_complex_sheet",
                "scalar_path_reuse_of": None,
                "source_root": selection["content_hash"],
            }
        )
    for row in parity:
        suite.append(
            {
                "point_id": row["point_id"],
                "path": by_path[row["parity_of"]],
                "lambdas": row["spinors"]["lambda"],
                "tilde_lambdas": row["spinors"]["tilde_lambda"],
                "sheet": "parity_conjugate_complex_sheet",
                "scalar_path_reuse_of": row["parity_of"],
                "source_root": selection["content_hash"],
            }
        )
    physical_roots = []
    for ordinal, pin in enumerate(upstream["physical_points"]):
        artifact = _read_pin(pin)
        physical_roots.append(artifact["content_hash"])
        point = artifact["payload"]["point"]
        point_id = point["request_id"]
        if point_id != POINT_ORDER[7 + ordinal]:
            raise Phase3H3H4BDKMixedSignTargetError("physical point order changed")
        suite.append(
            {
                "point_id": point_id,
                "path": by_path[point_id],
                "lambdas": point["spinors"]["lambda"],
                "tilde_lambdas": point["spinors"]["tilde_lambda"],
                "sheet": "frozen_physical_spinor_sheet",
                "scalar_path_reuse_of": None,
                "source_root": artifact["content_hash"],
            }
        )
    if [row["point_id"] for row in suite] != list(POINT_ORDER):
        raise Phase3H3H4BDKMixedSignTargetError("12-point ledger order changed")
    evidence = {
        "selection_sha256": selection["content_hash"],
        "physical_point_sha256s": physical_roots,
        "path_evidence_root": canonical_json_hash(path_evidence),
        "unique_path_count": len(paths),
        "point_count": len(suite),
        "parity_alias_count": len(parity),
        "target_values_evaluated": 0,
    }
    return suite, evidence


def audit_target_input_suite(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Exact-only audit of all 12 spinor sheets and all BDK path letters."""

    core = _target_core()
    suite, evidence = load_target_input_suite(spec)
    path_certificates: dict[tuple[str, str], dict[str, Any]] = {}
    point_records = []
    for row in suite:
        for helicity_id, helicities in (("H3", core.H3_HELICITIES), ("H4", core.H4_HELICITIES)):
            key = (row["path"].path_id, helicity_id)
            if key not in path_certificates:
                path_certificates[key] = core.certify_bdk_function_path(row["path"], helicity_id)
            point = {
                "point_id": row["point_id"],
                "helicities": list(helicities),
                "lambdas": row["lambdas"],
                "tilde_lambdas": row["tilde_lambdas"],
            }
            validated = core.validate_bdk_point(point, row["path"], helicity_id)
            point_records.append(
                {
                    "point_id": row["point_id"],
                    "path_id": row["path"].path_id,
                    "helicity_id": helicity_id,
                    "sheet": row["sheet"],
                    "scalar_path_reuse_of": row["scalar_path_reuse_of"],
                    "endpoint_spinor_root": validated.endpoint_spinor_root,
                    "path_certificate_sha256": path_certificates[key]["certificate_sha256"],
                }
            )
    ordered_certificates = [path_certificates[key] for key in sorted(path_certificates)]
    core_payload = {
        "evidence": evidence,
        "point_records": point_records,
        "unique_path_helicity_certificates": ordered_certificates,
        "point_helicity_records": len(point_records),
        "unique_path_helicity_certificate_count": len(ordered_certificates),
        "future_scheme_cells_per_point_helicity": 2,
        "future_target_cells": len(point_records) * 2,
        "all_exact_spinor_and_BDK_path_gates_passed": True,
        "numerical_target_values_evaluated": 0,
    }
    return {**core_payload, "audit_sha256": canonical_json_hash(core_payload)}


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise Phase3H3H4BDKMixedSignTargetError(f"invalid {label} SHA-256")
    return value


def _normalise_member_path(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise Phase3H3H4BDKMixedSignTargetError("unsafe finite manifest member path")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != value or value == ".":
        raise Phase3H3H4BDKMixedSignTargetError("unsafe finite manifest member path")
    return value


def _validate_manifest_metadata_graph(
    members: list[Mapping[str, Any]], roots: list[str]
) -> None:
    by_hash: dict[str, Mapping[str, Any]] = {}
    for member in members:
        content_hash = member["content_hash"]
        if content_hash in by_hash:
            raise Phase3H3H4BDKMixedSignTargetError("duplicate finite member content hash")
        by_hash[content_hash] = member
    if any(root not in by_hash for root in roots):
        raise Phase3H3H4BDKMixedSignTargetError("finite manifest root is missing")
    if any(
        upstream not in by_hash
        for member in members
        for upstream in member["upstream_hashes"]
    ):
        raise Phase3H3H4BDKMixedSignTargetError("finite manifest metadata is not dependency closed")
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(content_hash: str) -> None:
        if content_hash in visited:
            return
        if content_hash in visiting:
            raise Phase3H3H4BDKMixedSignTargetError("finite manifest metadata has a cycle")
        visiting.add(content_hash)
        for upstream in by_hash[content_hash]["upstream_hashes"]:
            visit(upstream)
        visiting.remove(content_hash)
        visited.add(content_hash)

    for root in roots:
        visit(root)
    if visited != set(by_hash):
        raise Phase3H3H4BDKMixedSignTargetError("finite manifest has unreachable metadata")


def validate_freeze_manifest_root(
    spec: Mapping[str, Any],
    freeze_manifest_root: str,
    *,
    finite_artifact_root: Path = DEFAULT_FINITE_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Validate only the frozen finite manifest envelope and member metadata.

    The 48 prediction files and the ready file are stat'ed for existence and
    root-last ordering, but their bytes and payload values are never opened.
    """

    freeze_manifest_root = _require_hash(freeze_manifest_root, "freeze manifest")
    contract = spec["freeze_input_contract"]
    registry = spec["formal_promotion_registry"]
    if (
        freeze_manifest_root != contract["pinned_freeze_manifest_sha256"]
        or freeze_manifest_root != registry["freeze_manifest_sha256"]
    ):
        raise Phase3H3H4BDKMixedSignTargetError("freeze manifest is not the pinned finite root")
    root = finite_artifact_root.resolve(strict=True)
    if root.is_symlink() or not root.is_dir():
        raise Phase3H3H4BDKMixedSignTargetError("finite artifact root is not a real directory")
    manifest_path = root / BUNDLE_MANIFEST_TYPE / f"{freeze_manifest_root}.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise Phase3H3H4BDKMixedSignTargetError("finite freeze manifest does not exist")
    manifest = read_artifact(manifest_path, expected_content_hash=freeze_manifest_root)
    if (
        manifest["artifact_type"] != BUNDLE_MANIFEST_TYPE
        or manifest["spec_hash"] != contract["finite_scientific_spec_sha256"]
    ):
        raise Phase3H3H4BDKMixedSignTargetError("finite freeze manifest identity changed")
    payload = manifest["payload"]
    if not isinstance(payload, Mapping) or set(payload) != {
        "bundle_schema_version",
        "members",
        "root_hashes",
    } or payload["bundle_schema_version"] != 1:
        raise Phase3H3H4BDKMixedSignTargetError("finite freeze manifest payload changed")
    raw_members = payload["members"]
    roots = payload["root_hashes"]
    if not isinstance(raw_members, list) or not isinstance(roots, list) or len(roots) != 1:
        raise Phase3H3H4BDKMixedSignTargetError("finite manifest member/root shape changed")
    members: list[dict[str, Any]] = []
    expected_keys = {"path", "artifact_type", "spec_hash", "content_hash", "upstream_hashes"}
    for raw in raw_members:
        if not isinstance(raw, Mapping) or set(raw) != expected_keys:
            raise Phase3H3H4BDKMixedSignTargetError("finite manifest member fields changed")
        member = dict(raw)
        member["path"] = _normalise_member_path(member["path"])
        _require_hash(member["content_hash"], "finite member")
        if member["spec_hash"] != contract["finite_scientific_spec_sha256"]:
            raise Phase3H3H4BDKMixedSignTargetError("finite member science root changed")
        if (
            not isinstance(member["upstream_hashes"], list)
            or member["upstream_hashes"] != sorted(set(member["upstream_hashes"]))
        ):
            raise Phase3H3H4BDKMixedSignTargetError("finite member upstream roots changed")
        for upstream in member["upstream_hashes"]:
            _require_hash(upstream, "finite member upstream")
        members.append(member)
    if [member["path"] for member in members] != sorted(member["path"] for member in members):
        raise Phase3H3H4BDKMixedSignTargetError("finite manifest members are not canonical")
    if len({member["path"] for member in members}) != len(members):
        raise Phase3H3H4BDKMixedSignTargetError("finite manifest paths are duplicated")
    roots = [_require_hash(value, "finite manifest root member") for value in roots]
    if roots != manifest["upstream_hashes"]:
        raise Phase3H3H4BDKMixedSignTargetError("finite manifest root bindings changed")
    _validate_manifest_metadata_graph(members, roots)
    predictions = [
        row for row in members if row["artifact_type"] == contract["prediction_artifact_type"]
    ]
    ready = [row for row in members if row["artifact_type"] == contract["ready_artifact_type"]]
    type_counts: dict[str, int] = {}
    for member in members:
        type_counts[member["artifact_type"]] = type_counts.get(member["artifact_type"], 0) + 1
    expected_type_counts = {
        "Phase3H3H4FiniteAssemblyContract": 1,
        "Phase3H3H4FiniteAssemblyInputEvidence": 1,
        "Phase3H3H4ExactCoefficientLaurentCapture": 1,
        "Phase3H3H4ComplexScalarInventoryCapture": 1,
        "Phase3H3H4P5EndpointOmissionComposition": 1,
        contract["prediction_artifact_type"]: contract["prediction_count"],
        contract["ready_artifact_type"]: 1,
    }
    if type_counts != expected_type_counts or len(predictions) != 48 or len(ready) != 1:
        raise Phase3H3H4BDKMixedSignTargetError("finite frozen prediction inventory changed")
    prediction_hashes = sorted(row["content_hash"] for row in predictions)
    if ready[0]["content_hash"] != roots[0] or ready[0]["upstream_hashes"] != prediction_hashes:
        raise Phase3H3H4BDKMixedSignTargetError("finite ready root does not freeze all predictions")
    resolved_members = []
    for member in members:
        candidate = root / PurePosixPath(member["path"])
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            raise Phase3H3H4BDKMixedSignTargetError("a frozen finite member is absent") from exc
        if (
            not resolved.is_relative_to(root)
            or candidate.is_symlink()
            or not candidate.is_file()
        ):
            raise Phase3H3H4BDKMixedSignTargetError("unsafe frozen finite member path")
        resolved_members.append(candidate)
    latest_member_mtime = max(path.stat().st_mtime_ns for path in resolved_members)
    if manifest_path.stat().st_mtime_ns <= latest_member_mtime:
        raise Phase3H3H4BDKMixedSignTargetError("finite manifest is not root-last")
    evidence = {
        "finite_stage_id": contract["finite_stage_id"],
        "freeze_manifest_sha256": freeze_manifest_root,
        "finite_scientific_spec_sha256": manifest["spec_hash"],
        "ready_sha256": ready[0]["content_hash"],
        "prediction_count": len(predictions),
        "ordered_prediction_member_sha256": canonical_json_hash(
            [row["content_hash"] for row in predictions]
        ),
        "manifest_envelope_verified": True,
        "manifest_member_metadata_graph_verified": True,
        "all_member_files_exist_without_payload_open": True,
        "manifest_root_last_stat_verified": True,
        "prediction_payload_values_read": False,
        "ready_payload_read": False,
        "member_payload_file_bytes_read": 0,
        "manifest_envelope_file_read_count": 1,
    }
    return {**evidence, "freeze_evidence_sha256": canonical_json_hash(evidence)}


def _cell_descriptor(suite: list[dict[str, Any]], ordinal: int) -> dict[str, Any]:
    if ordinal < 0 or ordinal >= len(CELL_ORDER):
        raise Phase3H3H4BDKMixedSignTargetError("target cell ordinal out of range")
    point_id, helicity_id, scheme = CELL_ORDER[ordinal]
    point_ordinal = POINT_ORDER.index(point_id)
    row = suite[point_ordinal]
    if row["point_id"] != point_id:
        raise Phase3H3H4BDKMixedSignTargetError("target point order changed")
    helicities = [-1, -1, 1, 1, 1] if helicity_id == "H3" else [-1, 1, -1, 1, 1]
    return {
        "cell_ordinal": ordinal,
        "point_ordinal": point_ordinal,
        "point_id": point_id,
        "path_id": row["path"].path_id,
        "helicity_id": helicity_id,
        "helicities": helicities,
        "scheme": scheme,
        "delta_R": 0 if scheme == "FDH" else 1,
        "sheet": row["sheet"],
        "scalar_path_reuse_of": row["scalar_path_reuse_of"],
        "source_root": row["source_root"],
    }


def _point_helicity_task_payload(
    row: Mapping[str, Any],
    helicity_id: str,
    numerical: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "point": {
            "point_id": row["point_id"],
            "helicities": [-1, -1, 1, 1, 1]
            if helicity_id == "H3"
            else [-1, 1, -1, 1, 1],
            "lambdas": row["lambdas"],
            "tilde_lambdas": row["tilde_lambdas"],
        },
        "path": row["path"].as_payload(),
        "helicity_id": helicity_id,
        "primary_bits": numerical["primary_bits"],
        "repeat_bits": numerical["repeat_bits"],
        "goal_bits": numerical["goal_bits"],
        "primary_minimum_relative_accuracy_bits": numerical[
            "primary_minimum_relative_accuracy_bits"
        ],
        "repeat_minimum_relative_accuracy_bits": numerical[
            "repeat_minimum_relative_accuracy_bits"
        ],
        "depth_limit": numerical["depth_limit"],
        "eval_limit": numerical["eval_limit"],
    }


def _evaluate_point_helicity_task(payload: Mapping[str, Any]) -> dict[str, Any]:
    from .complex_scalar_laurent import FrozenPlusI0Path

    core = _target_core()
    path = FrozenPlusI0Path.from_payload(payload["path"])
    common = {
        "helicity_id": payload["helicity_id"],
        "goal_bits": int(payload["goal_bits"]),
        "depth_limit": int(payload["depth_limit"]),
        "eval_limit": int(payload["eval_limit"]),
    }
    primary = core.evaluate_bdk_mixed_sign_path_target_schemes(
        payload["point"],
        path,
        bits=int(payload["primary_bits"]),
        minimum_relative_accuracy_bits=int(
            payload["primary_minimum_relative_accuracy_bits"]
        ),
        **common,
    )
    repeat = core.evaluate_bdk_mixed_sign_path_target_schemes(
        payload["point"],
        path,
        bits=int(payload["repeat_bits"]),
        minimum_relative_accuracy_bits=int(
            payload["repeat_minimum_relative_accuracy_bits"]
        ),
        **common,
    )
    result = {
        "point_id": payload["point"]["point_id"],
        "path_id": path.path_id,
        "helicity_id": payload["helicity_id"],
        "primary": primary,
        "repeat": repeat,
        "target_module_imported_after_freeze_validation_in_parent": True,
    }
    return {**result, "task_sha256": canonical_json_hash(result)}


def _component_overlap(primary: Mapping[str, Any], repeat: Mapping[str, Any]) -> bool:
    with localcontext() as decimal_context:
        decimal_context.prec = 180
        first_mid = Decimal(primary["midpoint"])
        second_mid = Decimal(repeat["midpoint"])
        first_radius = Decimal(primary["radius"])
        second_radius = Decimal(repeat["radius"])
        return abs(first_mid - second_mid) <= first_radius + second_radius


def _target_overlap(primary: Mapping[str, Any], repeat: Mapping[str, Any]) -> dict[str, Any]:
    first = primary["finite_target"]["value"]
    second = repeat["finite_target"]["value"]
    real = _component_overlap(first["real"], second["real"])
    imaginary = _component_overlap(first["imag"], second["imag"])
    if not real or not imaginary:
        raise Phase3H3H4BDKMixedSignTargetError("primary/repeat Acb targets do not overlap")
    core = {
        "method": "closed_Arb_midpoint_radius_interval_intersection",
        "real_overlap": real,
        "imaginary_overlap": imaginary,
        "midpoint_only_acceptance": False,
        "primary_working_bits": first["working_bits"],
        "repeat_working_bits": second["working_bits"],
    }
    return {**core, "overlap_sha256": canonical_json_hash(core)}


def _cells_from_task_results(
    suite: list[dict[str, Any]], task_results: Mapping[tuple[str, str], Mapping[str, Any]]
) -> list[dict[str, Any]]:
    cells = []
    for ordinal in range(len(CELL_ORDER)):
        descriptor = _cell_descriptor(suite, ordinal)
        task = task_results[(descriptor["point_id"], descriptor["helicity_id"])]
        scheme = descriptor["scheme"]
        primary = task["primary"]["targets"][scheme]
        repeat = task["repeat"]["targets"][scheme]
        if (
            primary["point_id"] != descriptor["point_id"]
            or repeat["point_id"] != descriptor["point_id"]
            or primary["helicity_id"] != descriptor["helicity_id"]
            or repeat["helicity_id"] != descriptor["helicity_id"]
            or primary["finite_target"]["scheme"] != scheme
            or repeat["finite_target"]["scheme"] != scheme
        ):
            raise Phase3H3H4BDKMixedSignTargetError("target evaluator result order changed")
        core = {
            **descriptor,
            "primary_target": primary,
            "repeat_target": repeat,
            "primary_repeat_overlap": _target_overlap(primary, repeat),
            "primary_scheme_pair_sha256": task["primary"]["scheme_pair_sha256"],
            "repeat_scheme_pair_sha256": task["repeat"]["scheme_pair_sha256"],
            "scheme_transport_reused": True,
            "finite_prediction_value_read": False,
        }
        cells.append({**core, "cell_sha256": canonical_json_hash(core)})
    if [
        (row["point_id"], row["helicity_id"], row["scheme"]) for row in cells
    ] != list(CELL_ORDER):
        raise Phase3H3H4BDKMixedSignTargetError("48-cell target order changed")
    return cells


def _compute_all_target_cells(
    spec: Mapping[str, Any], suite: list[dict[str, Any]], *, workers: int
) -> list[dict[str, Any]]:
    numerical = spec["numerical_contract"]
    if workers < 1 or workers > numerical["default_workers"]:
        raise Phase3H3H4BDKMixedSignTargetError("workers must be between 1 and 12")
    for name, value in numerical["worker_thread_environment"].items():
        existing = os.environ.get(name)
        if existing is not None and existing != value:
            raise Phase3H3H4BDKMixedSignTargetError(
                f"{name} must be {value} for deterministic spawned workers"
            )
        os.environ[name] = value
    requests = [
        (
            (row["point_id"], helicity_id),
            _point_helicity_task_payload(row, helicity_id, numerical),
        )
        for row in suite
        for helicity_id in HELICITY_ORDER
    ]
    task_results: dict[tuple[str, str], Mapping[str, Any]] = {}
    if workers == 1:
        for key, payload in requests:
            task_results[key] = _evaluate_point_helicity_task(payload)
    else:
        context = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
            futures = {
                pool.submit(_evaluate_point_helicity_task, payload): key
                for key, payload in requests
            }
            for future in as_completed(futures):
                task_results[futures[future]] = future.result()
    if set(task_results) != {key for key, _payload in requests}:
        raise Phase3H3H4BDKMixedSignTargetError("target task inventory is incomplete")
    return _cells_from_task_results(suite, task_results)


def pilot_target_cell_no_store(
    freeze_manifest_root: str,
    *,
    cell_ordinal: int = 0,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    finite_artifact_root: Path = DEFAULT_FINITE_ARTIFACT_ROOT,
    bits: int = 192,
    repeat_bits: int = 224,
    goal_bits: int = 150,
) -> dict[str, Any]:
    """Evaluate one frozen target cell, with no artifact writes."""

    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    freeze = validate_freeze_manifest_root(
        spec, freeze_manifest_root, finite_artifact_root=finite_artifact_root
    )
    suite, evidence = load_target_input_suite(spec)
    descriptor = _cell_descriptor(suite, cell_ordinal)
    row = suite[descriptor["point_ordinal"]]
    numerical = dict(spec["numerical_contract"])
    numerical.update(
        {
            "primary_bits": bits,
            "repeat_bits": repeat_bits,
            "goal_bits": goal_bits,
            "primary_minimum_relative_accuracy_bits": min(64, bits - 48),
            "repeat_minimum_relative_accuracy_bits": min(64, repeat_bits - 48),
        }
    )
    core_module = _target_core()
    point = {
        "point_id": row["point_id"],
        "helicities": descriptor["helicities"],
        "lambdas": row["lambdas"],
        "tilde_lambdas": row["tilde_lambdas"],
    }
    common = {
        "helicity_id": descriptor["helicity_id"],
        "delta_R": descriptor["delta_R"],
        "goal_bits": goal_bits,
        "depth_limit": numerical["depth_limit"],
        "eval_limit": numerical["eval_limit"],
    }
    primary = core_module.evaluate_bdk_mixed_sign_path_target(
        point,
        row["path"],
        bits=bits,
        minimum_relative_accuracy_bits=numerical[
            "primary_minimum_relative_accuracy_bits"
        ],
        **common,
    )
    repeat = core_module.evaluate_bdk_mixed_sign_path_target(
        point,
        row["path"],
        bits=repeat_bits,
        minimum_relative_accuracy_bits=numerical[
            "repeat_minimum_relative_accuracy_bits"
        ],
        **common,
    )
    core = {
        "stage_id": STAGE_ID,
        "status": "PHASE3_H3_H4_BDK_TARGET_PILOT_NO_STORE_VERIFIED",
        "freeze_evidence_sha256": freeze["freeze_evidence_sha256"],
        "input_evidence_sha256": canonical_json_hash(evidence),
        "cell": {
            **descriptor,
            "primary_target": primary,
            "repeat_target": repeat,
            "primary_repeat_overlap": _target_overlap(primary, repeat),
            "scheme_transport_reused": False,
            "unrequested_scheme_target_evaluated": False,
        },
        "target_values_evaluated": 1,
        "finite_prediction_payload_values_read": False,
        "formal_artifact_write": False,
    }
    return {**core, "pilot_sha256": canonical_json_hash(core)}


def run_target_production_no_store(
    freeze_manifest_root: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    finite_artifact_root: Path = DEFAULT_FINITE_ARTIFACT_ROOT,
    workers: int = 12,
    bits: int = 192,
    repeat_bits: int = 224,
) -> dict[str, Any]:
    """Compute all 48 target cells in memory without writing artifacts."""

    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    numerical = spec["numerical_contract"]
    if bits != numerical["primary_bits"] or repeat_bits != numerical["repeat_bits"]:
        raise Phase3H3H4BDKMixedSignTargetError(
            "formal target production is frozen to 192/224 bits"
        )
    freeze = validate_freeze_manifest_root(
        spec, freeze_manifest_root, finite_artifact_root=finite_artifact_root
    )
    # The target core is imported only inside this exact audit, after the
    # finite manifest envelope and all 48 prediction commitments are frozen.
    audit = audit_target_input_suite(spec)
    suite, input_evidence = load_target_input_suite(spec)
    cells = _compute_all_target_cells(spec, suite, workers=workers)
    cell_roots = [row["cell_sha256"] for row in cells]
    core = {
        "stage_id": STAGE_ID,
        "status": "PHASE3_H3_H4_BDK_TARGET_48_CELL_NO_STORE_VERIFIED",
        "stage_spec_scientific_sha256": stage_spec_scientific_hash(spec),
        "freeze_evidence": freeze,
        "exact_audit": audit,
        "target_input_evidence_sha256": canonical_json_hash(input_evidence),
        "cell_order": [list(row) for row in CELL_ORDER],
        "cells": cells,
        "ordered_cell_sha256s": cell_roots,
        "ordered_cells_sha256": canonical_json_hash(cell_roots),
        "cell_count": len(cells),
        "point_helicity_transport_task_count": 24,
        "scheme_transport_reused_for_all_tasks": True,
        "primary_bits": bits,
        "repeat_bits": repeat_bits,
        "all_primary_repeat_Acb_rectangles_overlap": True,
        "finite_prediction_payload_values_read": False,
        "ready_payload_read": False,
        "formal_artifact_write": False,
    }
    return {**core, "production_sha256": canonical_json_hash(core)}


def build_formal_target_artifacts(
    spec: Mapping[str, Any], production: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build contract -> audit -> 48 chunks -> certificate -> manifest."""

    scientific = stage_spec_scientific_hash(spec)
    if (
        production.get("cell_count") != 48
        or production.get("cell_order") != [list(row) for row in CELL_ORDER]
        or production.get("finite_prediction_payload_values_read") is not False
        or production.get("all_primary_repeat_Acb_rectangles_overlap") is not True
    ):
        raise Phase3H3H4BDKMixedSignTargetError("48-cell production payload is incomplete")
    cells = production["cells"]
    if not isinstance(cells, list) or len(cells) != 48:
        raise Phase3H3H4BDKMixedSignTargetError("target chunk inventory changed")
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=scientific,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": FORMAL_BUILD_STATUS,
            "freeze_manifest_sha256": production["freeze_evidence"][
                "freeze_manifest_sha256"
            ],
            "finite_prediction_count": 48,
            "finite_prediction_payload_values_read": False,
            "target_cell_order": [list(row) for row in CELL_ORDER],
            "primary_bits": 192,
            "repeat_bits": 224,
            "root_last_order": [
                CONTRACT_TYPE,
                AUDIT_TYPE,
                f"48x{CHUNK_TYPE}",
                CERTIFICATE_TYPE,
                BUNDLE_MANIFEST_TYPE,
            ],
        },
    )
    audit = make_artifact(
        artifact_type=AUDIT_TYPE,
        spec_hash=scientific,
        payload={
            "freeze_evidence": production["freeze_evidence"],
            "exact_target_input_audit": production["exact_audit"],
            "target_input_evidence_sha256": production[
                "target_input_evidence_sha256"
            ],
            "target_core_imported_only_after_freeze_validation": True,
            "finite_prediction_payload_values_read": False,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    chunks = []
    for ordinal, cell in enumerate(cells):
        cell_core = {key: value for key, value in cell.items() if key != "cell_sha256"}
        primary_target = cell.get("primary_target", {})
        repeat_target = cell.get("repeat_target", {})
        primary_core = {
            key: value for key, value in primary_target.items() if key != "target_sha256"
        }
        repeat_core = {
            key: value for key, value in repeat_target.items() if key != "target_sha256"
        }
        if (
            cell.get("cell_ordinal") != ordinal
            or (
                cell.get("point_id"),
                cell.get("helicity_id"),
                cell.get("scheme"),
            )
            != CELL_ORDER[ordinal]
            or cell.get("finite_prediction_value_read") is not False
            or cell.get("primary_repeat_overlap", {}).get("real_overlap") is not True
            or cell.get("primary_repeat_overlap", {}).get("imaginary_overlap") is not True
            or cell.get("cell_sha256") != canonical_json_hash(cell_core)
            or primary_target.get("target_sha256") != canonical_json_hash(primary_core)
            or repeat_target.get("target_sha256") != canonical_json_hash(repeat_core)
            or primary_target.get("finite_target", {})
            .get("value", {})
            .get("working_bits")
            != 192
            or repeat_target.get("finite_target", {})
            .get("value", {})
            .get("working_bits")
            != 224
        ):
            raise Phase3H3H4BDKMixedSignTargetError(
                f"target cell {ordinal} contract changed"
            )
        chunks.append(
            make_artifact(
                artifact_type=CHUNK_TYPE,
                spec_hash=scientific,
                payload=dict(cell),
                upstream_hashes=[audit["content_hash"]],
            )
        )
    chunk_hashes = [chunk["content_hash"] for chunk in chunks]
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=scientific,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": "PHASE3_H3_H4_BDK_TARGET_48_CELL_CERTIFIED",
            "freeze_manifest_sha256": production["freeze_evidence"][
                "freeze_manifest_sha256"
            ],
            "contract_sha256": contract["content_hash"],
            "exact_audit_sha256": audit["content_hash"],
            "target_chunk_count": len(chunks),
            "ordered_target_chunk_sha256s": chunk_hashes,
            "ordered_target_chunks_sha256": canonical_json_hash(chunk_hashes),
            "cell_order": [list(row) for row in CELL_ORDER],
            "all_48_primary_repeat_Acb_rectangles_overlap": True,
            "all_scheme_pairs_reuse_branch_transport": True,
            "finite_prediction_payload_values_read": False,
            "H3_H4_amplitude_finite_gate": False,
        },
        upstream_hashes=chunk_hashes,
    )
    build = [contract, audit, *chunks, certificate]
    mapping = {
        f"{artifact['artifact_type']}/{artifact['content_hash']}.json": artifact
        for artifact in build
    }
    manifest = make_bundle_manifest(
        mapping,
        spec_hash=scientific,
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "target_only_48_cell_frozen"},
    )
    verify_bundle_manifest(manifest, mapping)
    return build, manifest


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(dict(artifact)) + b"\n"


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    if path.is_symlink():
        raise Phase3H3H4BDKMixedSignTargetError(f"artifact path is symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != encoded:
            raise Phase3H3H4BDKMixedSignTargetError(f"create-once conflict at {path}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink():
        raise Phase3H3H4BDKMixedSignTargetError("artifact parent is a symlink")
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
            return True
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != encoded:
                raise Phase3H3H4BDKMixedSignTargetError(
                    f"create-once conflict at {path}"
                )
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / str(artifact["artifact_type"]) / f"{artifact['content_hash']}.json"


def _formal_inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise Phase3H3H4BDKMixedSignTargetError("formal root is not a real directory")
    allowed = {
        CONTRACT_TYPE,
        AUDIT_TYPE,
        CHUNK_TYPE,
        CERTIFICATE_TYPE,
        BUNDLE_MANIFEST_TYPE,
        CLEAN_TYPE,
    }
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Phase3H3H4BDKMixedSignTargetError("formal tree contains a symlink")
        relative = path.relative_to(root)
        if path.is_dir():
            if len(relative.parts) != 1 or path.name not in allowed:
                raise Phase3H3H4BDKMixedSignTargetError(
                    f"unexpected formal directory: {relative.as_posix()}"
                )
        elif path.is_file():
            if len(relative.parts) != 2 or path.parent.name not in allowed:
                raise Phase3H3H4BDKMixedSignTargetError(
                    f"unexpected formal file: {relative.as_posix()}"
                )
            files.append(relative.as_posix())
        else:
            raise Phase3H3H4BDKMixedSignTargetError("unexpected formal filesystem entry")
    return tuple(files)


def _expected_paths(
    root: Path,
    build: list[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any] | None = None,
) -> list[Path]:
    paths = [_artifact_path(root, artifact) for artifact in build]
    paths.append(_artifact_path(root, manifest))
    if clean is not None:
        paths.append(_artifact_path(root, clean))
    return paths


def _validate_prefix(root: Path, paths: list[Path], *, required: int | None = None) -> int:
    expected = [path.relative_to(root).as_posix() for path in paths]
    inventory = _formal_inventory(root)
    unexpected = sorted(set(inventory) - set(expected))
    if unexpected:
        raise Phase3H3H4BDKMixedSignTargetError(
            f"formal inventory has unexpected files: {unexpected}"
        )
    present = [relative in inventory for relative in expected]
    prefix = 0
    while prefix < len(present) and present[prefix]:
        prefix += 1
    if any(present[prefix:]):
        raise Phase3H3H4BDKMixedSignTargetError("formal root is not root-last prefix")
    if required is not None and prefix != required:
        raise Phase3H3H4BDKMixedSignTargetError("formal prefix length changed")
    return prefix


def _verify_terminal_root_last(paths: list[Path]) -> None:
    if len(paths) < 2 or not all(path.is_file() for path in paths):
        raise Phase3H3H4BDKMixedSignTargetError("root-last files are incomplete")
    if paths[-1].stat().st_mtime_ns <= max(
        path.stat().st_mtime_ns for path in paths[:-1]
    ):
        raise Phase3H3H4BDKMixedSignTargetError("terminal formal object is not root-last")


def _tree_snapshot(root: Path) -> tuple[tuple[Any, ...], ...]:
    if not root.exists():
        return ()
    _formal_inventory(root)
    rows = []
    for path in sorted(root.rglob("*")):
        stat = path.stat()
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            rows.append(
                (
                    "dir",
                    relative,
                    stat.st_mode,
                    stat.st_ino,
                    stat.st_size,
                    stat.st_mtime_ns,
                    stat.st_ctime_ns,
                )
            )
        else:
            rows.append(
                (
                    "file",
                    relative,
                    stat.st_mode,
                    stat.st_ino,
                    stat.st_size,
                    stat.st_mtime_ns,
                    stat.st_ctime_ns,
                    _sha256_file(path),
                )
            )
    return tuple(rows)


def _formal_roots(
    build: list[Mapping[str, Any]], manifest: Mapping[str, Any]
) -> dict[str, str]:
    chunks = build[2:50]
    return {
        "contract_sha256": build[0]["content_hash"],
        "exact_audit_sha256": build[1]["content_hash"],
        "ordered_target_chunks_sha256": canonical_json_hash(
            [chunk["content_hash"] for chunk in chunks]
        ),
        "certificate_sha256": build[-1]["content_hash"],
        "target_manifest_sha256": manifest["content_hash"],
    }


def _check_registered_roots(
    spec: Mapping[str, Any],
    build: list[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    *,
    required: bool,
) -> None:
    registry = spec["formal_promotion_registry"]
    for key, actual in _formal_roots(build, manifest).items():
        expected = registry[key]
        if expected == "DRAFT_PENDING_BUILD" and not required:
            continue
        if _require_hash(expected, key) != actual:
            raise Phase3H3H4BDKMixedSignTargetError(f"registered target root changed: {key}")


def write_formal_target_build(
    spec: Mapping[str, Any],
    build: list[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    *,
    artifact_root: Path,
) -> dict[str, Any]:
    global _LAST_FORMAL_BUILD_PID
    if spec["formal_promotion_registry"]["production_build_authorized"] is not True:
        raise Phase3H3H4BDKMixedSignTargetError("formal target build is not authorized")
    _check_registered_roots(spec, build, manifest, required=False)
    root = artifact_root.resolve(strict=False)
    paths = _expected_paths(root, build, manifest)
    prefix = _validate_prefix(root, paths)
    created = []
    objects = [*build, manifest]
    for index in range(prefix, len(objects)):
        created.append(_atomic_create_once(paths[index], _artifact_bytes(objects[index])))
        _validate_prefix(root, paths, required=index + 1)
    _verify_terminal_root_last(paths)
    verify_bundle_manifest(paths[-1], bundle_root=root)
    roots = _formal_roots(build, manifest)
    _LAST_FORMAL_BUILD_PID = os.getpid()
    return {
        "status": FORMAL_BUILD_STATUS,
        **roots,
        "formal_artifact_count": len(objects),
        "target_chunk_count": 48,
        "manifest_root_last": True,
        "formal_artifact_write": any(created),
    }


def build_target_only(
    freeze_manifest_root: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    finite_artifact_root: Path = DEFAULT_FINITE_ARTIFACT_ROOT,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int = 12,
    bits: int = 192,
    repeat_bits: int = 224,
) -> dict[str, Any]:
    """Execute the authorized 48-cell target-only production and formal build."""

    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    production = run_target_production_no_store(
        freeze_manifest_root,
        spec_path=spec_path,
        finite_artifact_root=finite_artifact_root,
        workers=workers,
        bits=bits,
        repeat_bits=repeat_bits,
    )
    build, manifest = build_formal_target_artifacts(spec, production)
    return write_formal_target_build(
        spec, build, manifest, artifact_root=artifact_root
    )


def _make_clean_replay(
    scientific: str,
    build: list[Mapping[str, Any]],
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    roots = _formal_roots(build, manifest)
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=scientific,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": FORMAL_REGISTERED_STATUS,
            **roots,
            "fresh_process_recomputed_all_48_target_cells": True,
            "all_build_objects_rebuilt_byte_identical": True,
            "finite_prediction_payload_values_read": False,
            "clean_replay_root_last": True,
            "H3_H4_amplitude_finite_gate": False,
        },
        upstream_hashes=[manifest["content_hash"]],
    )


def _reopen_formal_build(
    root: Path,
    build: list[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    *,
    registered_clean: str | None,
) -> None:
    expected = {
        _artifact_path(root, artifact).relative_to(root).as_posix()
        for artifact in [*build, manifest]
    }
    if registered_clean is not None:
        expected.add((Path(CLEAN_TYPE) / f"{registered_clean}.json").as_posix())
    if set(_formal_inventory(root)) != expected:
        raise Phase3H3H4BDKMixedSignTargetError("formal target inventory changed")
    for artifact in [*build, manifest]:
        stored = read_artifact(
            _artifact_path(root, artifact), expected_content_hash=artifact["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise Phase3H3H4BDKMixedSignTargetError("stored target object changed")
    verify_bundle_manifest(_artifact_path(root, manifest), bundle_root=root)


def _append_or_verify_clean(
    spec: Mapping[str, Any],
    build: list[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    *,
    artifact_root: Path,
) -> dict[str, Any]:
    registry = spec["formal_promotion_registry"]
    root = artifact_root.resolve(strict=True)
    before = _tree_snapshot(root)
    registered = registry["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY"
    registered_clean = registry["clean_replay_sha256"] if registered else None
    _reopen_formal_build(
        root, build, manifest, registered_clean=registered_clean
    )
    if before != _tree_snapshot(root):
        raise Phase3H3H4BDKMixedSignTargetError("reopen changed formal target tree")
    clean = _make_clean_replay(stage_spec_scientific_hash(spec), build, manifest)
    paths = _expected_paths(root, build, manifest, clean)
    if registered:
        if _require_hash(registered_clean, "registered clean") != clean["content_hash"]:
            raise Phase3H3H4BDKMixedSignTargetError("registered clean target root changed")
        _validate_prefix(root, paths, required=len(paths))
        stored = read_artifact(
            _artifact_path(root, clean), expected_content_hash=clean["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(clean):
            raise Phase3H3H4BDKMixedSignTargetError("stored clean replay changed")
        if before != _tree_snapshot(root):
            raise Phase3H3H4BDKMixedSignTargetError("registered target replay was not zero-write")
        wrote = False
    else:
        _validate_prefix(root, paths, required=len(paths) - 1)
        wrote = _atomic_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
        _validate_prefix(root, paths, required=len(paths))
    _verify_terminal_root_last(paths)
    return {
        "status": FORMAL_REGISTERED_STATUS,
        **_formal_roots(build, manifest),
        "clean_replay_sha256": clean["content_hash"],
        "target_chunk_count": 48,
        "clean_replay_root_last": True,
        "registered_replay_zero_write": registered,
        "formal_artifact_write": wrote,
        "finite_prediction_payload_values_read": False,
    }


def replay_target(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    finite_artifact_root: Path = DEFAULT_FINITE_ARTIFACT_ROOT,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    workers: int = 12,
) -> dict[str, Any]:
    """Freshly recompute all targets, then append or verify the clean root."""

    if _LAST_FORMAL_BUILD_PID == os.getpid():
        raise Phase3H3H4BDKMixedSignTargetError(
            "target clean replay must run in a fresh process after formal build"
        )
    certificate_sha256 = _require_hash(certificate_sha256, "target certificate")
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    registry = spec["formal_promotion_registry"]
    if (
        registry["production_replay_authorized"] is not True
        or registry["certificate_sha256"] == "DRAFT_PENDING_BUILD"
        or registry["certificate_sha256"] != certificate_sha256
    ):
        raise Phase3H3H4BDKMixedSignTargetError(
            "target replay certificate is not registered"
        )
    root = artifact_root.resolve(strict=True)
    stored_certificate = read_artifact(
        root / CERTIFICATE_TYPE / f"{certificate_sha256}.json",
        expected_content_hash=certificate_sha256,
    )
    if stored_certificate["artifact_type"] != CERTIFICATE_TYPE:
        raise Phase3H3H4BDKMixedSignTargetError("target replay artifact is not a certificate")
    freeze_manifest_root = stored_certificate["payload"]["freeze_manifest_sha256"]
    production = run_target_production_no_store(
        freeze_manifest_root,
        spec_path=spec_path,
        finite_artifact_root=finite_artifact_root,
        workers=workers,
        bits=192,
        repeat_bits=224,
    )
    build, manifest = build_formal_target_artifacts(spec, production)
    _check_registered_roots(spec, build, manifest, required=True)
    if build[-1]["content_hash"] != certificate_sha256:
        raise Phase3H3H4BDKMixedSignTargetError("fresh target certificate changed")
    return _append_or_verify_clean(
        spec, build, manifest, artifact_root=artifact_root
    )


def _midpoint_decimal(payload: Mapping[str, Any], component: str) -> Decimal:
    return Decimal(payload[component]["midpoint"])


def validate_euclidean_predecessors(
    *, bits: int = 160, goal_bits: int = 105
) -> dict[str, Any]:
    """Reproduce old frozen H3/q1 and H4/q5 values without writing artifacts."""

    core = _target_core()
    adjacent_spec = yaml.safe_load(
        (ROOT / "specs/gate1b_euclidean_finite_smoke_5pt.yaml").read_text(encoding="utf-8")
    )
    nonadjacent_spec = yaml.safe_load(
        (ROOT / "specs/nonadjacent_mhv_euclidean_finite_benchmark_5pt.yaml").read_text(encoding="utf-8")
    )
    q1 = adjacent_spec["fixed_point"]
    q5 = nonadjacent_spec["fixed_point"]

    def point(row: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "point_id": row["point_id"],
            "helicities": row["helicities"],
            "lambdas": row["lambdas"],
            "tilde_lambdas": row["tilde_lambdas"],
        }

    q1_path = core.euclidean_constant_ratio_path(q1["point_id"], q1["adjacent_invariants"])
    q5_path = core.euclidean_constant_ratio_path(q5["point_id"], q5["adjacent_invariants"])
    q1_new = core.evaluate_bdk_mixed_sign_path_target(
        point(q1), q1_path, helicity_id="H3", delta_R=0, bits=bits,
        goal_bits=goal_bits, minimum_relative_accuracy_bits=75
    )
    q5_new = {
        delta: core.evaluate_bdk_mixed_sign_path_target(
            point(q5), q5_path, helicity_id="H4", delta_R=delta, bits=bits,
            goal_bits=goal_bits, minimum_relative_accuracy_bits=75
        )
        for delta in (0, 1)
    }
    # These legacy modules are imported only after all three new values exist.
    old_h3 = importlib.import_module("autobcj_minireplay.bdk_adjacent_mhv_target")
    old_h4 = importlib.import_module("autobcj_minireplay.bdk_nonadjacent_mhv_target")
    q1_old = old_h3.evaluate_bdk_adjacent_mhv_target(
        {**point(q1), "adjacent_invariants": q1["adjacent_invariants"]}, dps=100
    )
    q5_old = {
        delta: old_h4.evaluate_bdk_nonadjacent_mhv_target(
            {**point(q5), "adjacent_invariants": q5["adjacent_invariants"]},
            delta_R=delta,
            dps=100,
        )
        for delta in (0, 1)
    }
    with localcontext() as decimal_context:
        decimal_context.prec = 80
        q1_error = abs(
            _midpoint_decimal(q1_new["finite_target"]["value"], "real")
            - Decimal(q1_old["finite_target"]["real"])
        )
        q5_errors = {
            delta: abs(
                _midpoint_decimal(q5_new[delta]["finite_target"]["value"], "real")
                - Decimal(q5_old[delta]["finite_target"]["real"])
            )
            for delta in (0, 1)
        }
    tolerance = Decimal("1e-24")
    if q1_error > tolerance or any(error > tolerance for error in q5_errors.values()):
        raise Phase3H3H4BDKMixedSignTargetError("Euclidean predecessor reproduction failed")
    result = {
        "q1_H3_FDH_absolute_error": str(q1_error),
        "q5_H4_FDH_absolute_error": str(q5_errors[0]),
        "q5_H4_HV_absolute_error": str(q5_errors[1]),
        "required_absolute_tolerance": str(tolerance),
        "old_targets_imported_after_new_values_frozen_in_memory": True,
        "all_three_reproduced": True,
        "formal_artifact_write": False,
    }
    return {**result, "validation_sha256": canonical_json_hash(result)}


def validate_synthetic_branch_transports(
    *, bits: int = 160, goal_bits: int = 105
) -> dict[str, Any]:
    """Exercise two cases where endpoint-only branch handling is insufficient."""

    from flint import acb, ctx
    from .complex_scalar_laurent import FrozenPlusI0Path, transport_dilog

    core = _target_core()
    log_path = FrozenPlusI0Path.from_payload(
        {
            "path_id": "synthetic_log_lower_lip",
            "invariant_order": ["s"],
            "euclidean_origin": ["-2"],
            "endpoint": ["3"],
            "imaginary_lift_eta": ["5"],
            "formula": "(1-x)*E+x*P+i*eta*x*(1-x)",
        }
    )
    transported_log, log_record = core.transport_continuous_log_minus(
        log_path, "s", bits=bits, goal_bits=goal_bits
    )
    winding_path = FrozenPlusI0Path.from_payload(
        {
            "path_id": "synthetic_dilog_opposite_cut_side",
            "invariant_order": ["s", "m"],
            "euclidean_origin": ["-2", "-4"],
            "endpoint": ["-5", "2"],
            "imaginary_lift_eta": ["1", "4"],
            "formula": "(1-x)*E+x*P+i*eta*x*(1-x)",
        }
    )
    transported_dilog, dilog_record = transport_dilog(
        winding_path,
        channel_name="s",
        mass_name="m",
        bits=bits,
        goal_bits=goal_bits,
    )
    with ctx.workprec(bits):
        endpoint_principal_log = acb(-3).log()
        endpoint_principal_dilog = acb(7) / 5
        endpoint_principal_dilog = endpoint_principal_dilog.polylog(2)
        log_transport_imag = float(transported_log.imag.mid())
        log_principal_imag = float(endpoint_principal_log.imag.mid())
        dilog_transport_imag = float(transported_dilog.imag.mid())
        dilog_principal_imag = float(endpoint_principal_dilog.imag.mid())
    if not (
        log_transport_imag < -3
        and log_principal_imag > 3
        and dilog_transport_imag > 1
        and dilog_principal_imag < -1
    ):
        raise Phase3H3H4BDKMixedSignTargetError("synthetic branch negative controls failed")
    result = {
        "log_lower_lip_transport_imag_sign": "negative",
        "same_endpoint_principal_log_imag_sign": "positive",
        "log_endpoint_principal_fallback_would_be_wrong_by_2pi_i": True,
        "dilog_path_transport_imag_sign": "positive",
        "same_endpoint_principal_dilog_imag_sign": "negative",
        "dilog_endpoint_principal_fallback_would_select_other_cut_side": True,
        "log_transport_record": log_record,
        "dilog_transport_record": dilog_record,
        "formal_artifact_write": False,
    }
    return {**result, "validation_sha256": canonical_json_hash(result)}


def readiness(
    spec_path: str | Path = DEFAULT_SPEC_PATH, *, allow_draft: bool = False
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    registered_state = spec["status"] == REGISTERED_STATUS
    freeze_root = spec["freeze_input_contract"]["pinned_freeze_manifest_sha256"]
    freeze_registered = _HASH_RE.fullmatch(freeze_root) is not None
    freeze = (
        validate_freeze_manifest_root(spec, freeze_root)
        if freeze_registered
        else None
    )
    audit = audit_target_input_suite(spec)
    core = {
        "stage_id": STAGE_ID,
        "status": READINESS_STATUS,
        "publication_status": spec["status"],
        "production_status": (
            REGISTERED_STATUS
            if registered_state
            else (PRODUCTION_READY_STATUS if freeze_registered else FREEZE_BLOCKED_STATUS)
        ),
        "registration_status": (
            "NOT_BLOCKED_TARGET_FORMAL_REGISTERED"
            if registered_state
            else (
                "BLOCKED_ON_48_TARGET_BUILD_AND_FRESH_REPLAY"
                if freeze_registered
                else "BLOCKED_ON_FINAL_FINITE_MANIFEST_THEN_48_TARGET_BUILD_AND_FRESH_REPLAY"
            )
        ),
        "stage_spec_scientific_sha256": stage_spec_scientific_hash(spec),
        "finite_freeze_manifest_registered": freeze_registered,
        "freeze_evidence_sha256": (
            freeze["freeze_evidence_sha256"] if freeze is not None else FREEZE_PENDING
        ),
        "exact_input_audit_sha256": audit["audit_sha256"],
        "endpoint_points": 12,
        "unique_scalar_paths": 10,
        "point_helicity_records": 24,
        "future_target_cells": 48,
        "target_values_evaluated": 48 if registered_state else 0,
        "formal_artifact_writes": (
            spec["formal_promotion_registry"]["artifact_writes_executed"]
        ),
        "target_only_48_cell_production_implemented": True,
        "formal_root_last_and_fresh_replay_state_machine_implemented": True,
        "registered_coverage_changed": registered_state,
        "formal_target_bundle_written": registered_state,
        "formal_clean_replay_written": registered_state,
        "H3_H4_amplitude_finite_gate": False,
        "finite_prediction_payload_values_read": False,
    }
    return {**core, "readiness_sha256": canonical_json_hash(core)}


__all__ = [
    "BLOCKED_STATUS",
    "CELL_ORDER",
    "CERTIFICATE_TYPE",
    "CHUNK_TYPE",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_FINITE_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "FORMAL_BUILD_STATUS",
    "FORMAL_REGISTERED_STATUS",
    "POINT_ORDER",
    "PRODUCTION_READY_STATUS",
    "REGISTERED_STATUS",
    "Phase3H3H4BDKMixedSignTargetError",
    "READINESS_STATUS",
    "STAGE_ID",
    "STATUS",
    "audit_target_input_suite",
    "build_formal_target_artifacts",
    "build_target_only",
    "load_stage_spec",
    "load_target_input_suite",
    "pilot_target_cell_no_store",
    "readiness",
    "replay_target",
    "run_target_production_no_store",
    "source_pin_records",
    "stage_spec_scientific_hash",
    "validate_euclidean_predecessors",
    "validate_freeze_manifest_root",
    "validate_stage_spec",
    "validate_synthetic_branch_transports",
]
