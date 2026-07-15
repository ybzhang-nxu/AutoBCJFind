"""Read-only H3/H4 amplitude hard-gate readiness composition v3.

This stage composes four already registered endpoint/branch gates and reports
five still-open functional gates.  It never evaluates an amplitude, imports a
target producer, or writes a formal artifact.  In particular, the registered
48-cell comparison is retained as pointwise evidence and is never promoted to
a rational-function, residue, gauge, or factorization theorem.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    BUNDLE_MANIFEST_TYPE,
    canonical_json_hash,
    read_artifact,
    verify_bundle_manifest,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_amplitude_hard_gate_readiness_v3_5pt.yaml"
)

STAGE_ID = "5pt-phase3-h3-h4-amplitude-hard-gate-readiness-v3"
DRAFT_STATUS = "PHASE3_H3_H4_AMPLITUDE_HARD_GATE_READINESS_V3_DRAFT"
REGISTERED_STATUS = (
    "PHASE3_H3_H4_AMPLITUDE_HARD_GATE_READINESS_V3_REGISTERED_BLOCKED"
)

CLOSED_GATE_IDS = (
    "PHYSICAL_POINT_BRANCH_GATE",
    "FINITE_CANDIDATE_FORMAL_ASSEMBLY_GATE",
    "BRANCH_AWARE_TARGET_FORMAL_PRODUCTION_GATE",
    "POSTFREEZE_48_CELL_TARGET_COMPARISON_GATE",
)
BLOCKER_IDS = (
    "FULL_FUNCTIONAL_FOUR_PROFILE_ROOTS_MISSING",
    "FUNCTIONAL_RESIDUE_GATE_PENDING",
    "SPURIOUS_POLE_CANCELLATION_PENDING",
    "H3_H4_FUNCTIONAL_GAUGE_GATE_PENDING",
    "ADJACENT_AND_SOFT_FACTORIZATION_GATE_PENDING",
)

OWN_ARTIFACT_ROOT_REL = "artifacts/phase3-h3-h4-amplitude-hard-gate-readiness-v3"
OWN_RUNTIME_ROOT_REL = "runlogs/phase3-h3-h4-amplitude-hard-gate-readiness-v3"
OWN_ARTIFACT_ROOT = ROOT / OWN_ARTIFACT_ROOT_REL
OWN_RUNTIME_ROOT = ROOT / OWN_RUNTIME_ROOT_REL

PHYSICAL_SPEC_RAW = "d2b7fe495df4cb19af6d79f9213d42d1fbf8eb2768ca6430e2527510696acca2"
PHYSICAL_SPEC_HASH = "f9e5fcc7dbfdaed2e5196fe09f19fb154f81a97eee72c556b0566e3139f4afdd"
PHYSICAL_COMPOSITION = "5d037e5b0a52f4764d7d1a93461da3b3fb0b6491da2b9585787eff07814289d8"
PHYSICAL_CLEAN = "52917bdb32db019babab2e5461d7c463c3479b40a310ce138c6566f3fec0fcf8"

FINITE_SPEC_RAW = "f7ecdc96532cff6eab99a980c05c9528e85256ecdc3617befbe2e72ecb61a901"
FINITE_SCIENCE = "9dba272472867fa4d324916831288bbbb9dffcbfeb8f19a79e1b06c1ef1446da"
FINITE_READY = "b1d8a4a9241ad268550f5dd7060badf4ff91b6726c706606c5e958ca7596dbdc"
FINITE_MANIFEST = "a19428338e4c827f3ca61e7035a8e4390f28564569b38c66c63837e45de9b584"
FINITE_CLEAN = "f4d0f67f862bfbc6d31a0e6debf31956e087040fefbbcf77d7fcd6b225a247c0"

TARGET_SPEC_RAW = "7eb1c70b4ef726554b5ff44b37a3217e28dd634578bb19dd6ade7e9173405f76"
TARGET_SCIENCE = "419c7d4ed8221c403eb224754c11984cc5241c90170f9e701dc214fc5f3179f6"
TARGET_CERTIFICATE = "4e1423400954624b1bf1122eb108de89bd0664b029f6faffe395b8453308fc08"
TARGET_MANIFEST = "caa0a890760e13e56b83a6d70aabe2a27fa994d9902ca8321d2698ee0869ab76"
TARGET_CLEAN = "ff27421df5a348d62468ad21073f9db70e8af40f978a84a6baeca4ae23251583"

COMPARISON_SPEC_RAW = "b20b9fbe18b1925d54c0024c72704051c716af85443995126b1bec29ed987208"
COMPARISON_SCIENCE = "5446931345d48144852aa8e7bfbc90f0b761879a297e1198dc2b919f6d2a193e"
COMPARISON_READY = "9482dbcddc315cdadee1ab6bde7c534d36b3fb2295586fcbfbae67b351f9651b"
COMPARISON_MANIFEST = "f8f7e968a4dfd2927b890c66a388689cb15ae6f48ba7c970aca5ce66959ffe4e"
COMPARISON_CLEAN = "7e13aee4fc21c277267b40b3bb55fac3863f382dcafce8bb094cae7372449bc0"

FULL_FUNCTIONAL_SPEC_RAW = (
    "cb6eea70e1e5b5e47d8c615ed28152e7f13ef09ee4f250428ac424848fb28626"
)
FULL_FUNCTIONAL_SCIENCE = (
    "177d625447a1ad95fa3f0107ca8a3837899275d90a8d73017f703489aaf547a7"
)
RESIDUE_SPEC_RAW = "ee8d784bf5f59e6068a31a8268f34b1a12f84fe5796cdfcfd03d678112b22f82"
RESIDUE_SCIENCE = "b6bf9ca7d65623bfbc2a32059a49707b9dff370c923c0007c0073b5ec12537b1"
GAUGE_SPEC_RAW = "63c3a68b9336e66a3b56518308d65b3c3f8ac6f13e8f659f0d61bf8cf74032df"
ADJACENT_SOFT_SPEC_RAW = (
    "efb25ea690ed5f6deb49f908dce46359a2cfd924fc749539246c3916511c9cbe"
)
ADJACENT_SOFT_SCIENCE = (
    "79e977c30edb35901dbf3906daf912a51ed53a2770110f22084e98795c72a926"
)
ADJACENT_SOFT_NO_STORE = (
    "83b06dfa1634a9dade8d110878abb6d40e9df5c48b4cd649bd6a5f12aacffa33"
)
ARTIFACT_DAG_RAW = "0cf55fe78fbc18c5c414d54c1049c29a4cd8c6d4235d7d8da4e87a79a27138d3"

SOURCE_PIN_PATHS = {
    "module": "src/autobcj_minireplay/phase3_h3_h4_amplitude_hard_gate_readiness_v3.py",
    "script": "scripts/build_phase3_h3_h4_amplitude_hard_gate_readiness_v3.py",
    "test": "tests/test_phase3_h3_h4_amplitude_hard_gate_readiness_v3.py",
    "documentation": "docs/PHASE3_H3_H4_AMPLITUDE_HARD_GATE_READINESS_V3.md",
    "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
    "physical_spec": "specs/phase3_h1_h4_validation_physical_gate_composition_5pt.yaml",
    "finite_spec": "specs/phase3_h3_h4_finite_candidate_assembly_5pt.yaml",
    "target_spec": "specs/phase3_h3_h4_bdk_mixed_sign_path_target_5pt.yaml",
    "comparison_spec": (
        "specs/phase3_h3_h4_postfreeze_external_target_comparison_v2_5pt.yaml"
    ),
    "full_functional_spec": (
        "specs/phase3_h3_h4_full_functional_522_source_mi_stream_5pt.yaml"
    ),
    "residue_spurious_spec": (
        "specs/phase3_h3_h4_functional_residue_spurious_hard_gate_5pt.yaml"
    ),
    "functional_gauge_spec": (
        "specs/phase3_h3_h4_functional_gauge_replacement_stream_5pt.yaml"
    ),
    "adjacent_soft_factorization_spec": (
        "specs/phase3_adjacent_factorization_hard_gate_production_5pt.yaml"
    ),
}
IMMUTABLE_SOURCE_PIN_HASHES = {
    "artifact_dag": ARTIFACT_DAG_RAW,
    "physical_spec": PHYSICAL_SPEC_RAW,
    "finite_spec": FINITE_SPEC_RAW,
    "target_spec": TARGET_SPEC_RAW,
    "comparison_spec": COMPARISON_SPEC_RAW,
    "full_functional_spec": FULL_FUNCTIONAL_SPEC_RAW,
    "residue_spurious_spec": RESIDUE_SPEC_RAW,
    "functional_gauge_spec": GAUGE_SPEC_RAW,
    "adjacent_soft_factorization_spec": ADJACENT_SOFT_SPEC_RAW,
}

FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.phase3_h3_h4_bdk_mixed_sign_path_target",
    "autobcj_minireplay.bdk_mixed_sign_path_target",
    "autobcj_minireplay.phase3_h3_h4_postfreeze_external_target_comparison_v2",
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.mhv_universal_pole_target",
    "autobcj_minireplay.phase3_h3_h4_four_point_splitting_postfreeze_target",
)


class Phase3H3H4AmplitudeReadinessV3Error(RuntimeError):
    """A source pin, registered gate, blocker, or read boundary changed."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """Reject duplicate YAML keys recursively."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise Phase3H3H4AmplitudeReadinessV3Error(
                f"duplicate YAML key rejected: {key!r}"
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H3H4AmplitudeReadinessV3Error(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes, bytearray)) or not isinstance(value, Sequence):
        raise Phase3H3H4AmplitudeReadinessV3Error(f"{label} must be a sequence")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    mapping = _mapping(value, label)
    if set(mapping) != set(expected):
        raise Phase3H3H4AmplitudeReadinessV3Error(f"{label} keys changed")
    return mapping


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


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        parsed = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except Phase3H3H4AmplitudeReadinessV3Error:
        raise
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            f"cannot load unique-key YAML {path}: {exc}"
        ) from exc
    return dict(_mapping(parsed, f"YAML {path}"))


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    registration = view["registration"]
    registration["registration_state"] = "REGISTRATION_STATE_NORMALIZED"
    registration["registered_no_store_readiness"] = False
    registration["registered_readiness_root_sha256"] = "REGISTRATION_NORMALIZED"
    claim = view["claim_boundary"]
    claim["status"] = "REGISTRATION_STATE_NORMALIZED"
    claim["registered_no_store_readiness"] = False
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def verify_artifact_pin(
    path: Path,
    *,
    raw_sha256: str,
    content_sha256: str,
    artifact_type: str,
) -> dict[str, Any]:
    """Verify raw bytes, content hash, and type for one read-only artifact."""

    if _raw_sha256(path) != raw_sha256:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            f"artifact raw bytes changed: {path}"
        )
    artifact = read_artifact(path, expected_content_hash=content_sha256)
    if artifact.get("artifact_type") != artifact_type:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            f"artifact type changed: {path}"
        )
    return artifact


def _validate_source_pins(pins: Mapping[str, Any], *, status: str) -> None:
    expected_ids = tuple(SOURCE_PIN_PATHS)
    pins = _exact_keys(pins, expected_ids, "V3 source pins")
    for pin_id in expected_ids:
        pin = _exact_keys(pins[pin_id], ("path", "raw_sha256"), f"source pin {pin_id}")
        path_text = pin["path"]
        if path_text != SOURCE_PIN_PATHS[pin_id] or "superseded" in path_text:
            raise Phase3H3H4AmplitudeReadinessV3Error(
                f"source pin path changed: {pin_id}"
            )
        path = (ROOT / path_text).resolve(strict=True)
        if not path.is_relative_to(ROOT.resolve()):
            raise Phase3H3H4AmplitudeReadinessV3Error(
                f"source pin escaped repository: {pin_id}"
            )
        expected_hash = pin["raw_sha256"]
        immutable_hash = IMMUTABLE_SOURCE_PIN_HASHES.get(pin_id)
        if immutable_hash is not None and expected_hash != immutable_hash:
            raise Phase3H3H4AmplitudeReadinessV3Error(
                f"immutable source hash changed: {pin_id}"
            )
        if expected_hash == "DRAFT":
            if status != DRAFT_STATUS or pin_id in IMMUTABLE_SOURCE_PIN_HASHES:
                raise Phase3H3H4AmplitudeReadinessV3Error(
                    f"draft source pin not permitted: {pin_id}"
                )
            continue
        if not _is_sha256(expected_hash) or _raw_sha256(path) != expected_hash:
            raise Phase3H3H4AmplitudeReadinessV3Error(
                f"source pin changed: {pin_id}"
            )


def _validate_artifact_record(record: Mapping[str, Any], label: str) -> None:
    _exact_keys(
        record,
        ("path", "raw_sha256", "content_sha256", "artifact_type"),
        label,
    )
    if (
        not isinstance(record["path"], str)
        or "superseded" in record["path"]
        or not _is_sha256(record["raw_sha256"])
        or not _is_sha256(record["content_sha256"])
        or not isinstance(record["artifact_type"], str)
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error(f"{label} changed")


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "closed_gate_contract",
            "blocker_contract",
            "pointwise_boundary",
            "read_boundary",
            "registration",
            "claim_boundary",
        ),
        "top-level V3 StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") not in {DRAFT_STATUS, REGISTERED_STATUS}
        or spec.get("scope")
        != "read_only_registered_endpoint_gates_and_exact_functional_blocker_composition"
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("V3 StageSpec identity changed")
    _validate_source_pins(
        _mapping(spec["source_pins"], "source pins"), status=spec["status"]
    )

    closed = _exact_keys(
        spec["closed_gate_contract"],
        ("ordered_gate_ids", "physical_path", "finite_candidate", "target", "comparison"),
        "closed gate contract",
    )
    if closed["ordered_gate_ids"] != list(CLOSED_GATE_IDS):
        raise Phase3H3H4AmplitudeReadinessV3Error("closed gate order changed")
    expected_closed = {
        "physical_path": {
            "spec_pin_id": "physical_spec",
            "stage_id": "5pt-phase3-h1-h4-validation-physical-gate-composition-v1",
            "expected_status": "PHASE3_H1_H4_PHYSICAL_POINT_BRANCH_GATE_COMPOSED_AMPLITUDE_PENDING",
            "scientific_spec_sha256": PHYSICAL_SPEC_HASH,
            "artifact_root": "artifacts/phase3-h1-h4-validation-physical-gate-composition",
            "composition_sha256": PHYSICAL_COMPOSITION,
            "clean_replay_sha256": PHYSICAL_CLEAN,
            "total_file_count": 2,
        },
        "finite_candidate": {
            "spec_pin_id": "finite_spec",
            "stage_id": "5pt-phase3-h3-h4-finite-candidate-assembly-v1",
            "expected_status": "PHASE3_H3_H4_FINITE_CANDIDATE_ASSEMBLY_FORMAL_REGISTERED",
            "scientific_spec_sha256": FINITE_SCIENCE,
            "artifact_root": "artifacts/phase3-h3-h4-finite-candidate-assembly",
            "terminal_sha256": FINITE_READY,
            "manifest_sha256": FINITE_MANIFEST,
            "clean_replay_sha256": FINITE_CLEAN,
            "manifest_member_count": 54,
            "total_file_count": 56,
        },
        "target": {
            "spec_pin_id": "target_spec",
            "stage_id": "5pt-phase3-h3-h4-bdk-mixed-sign-path-target-v1",
            "expected_status": "PHASE3_H3_H4_BDK_TARGET_FORMAL_REGISTERED",
            "scientific_spec_sha256": TARGET_SCIENCE,
            "artifact_root": "artifacts/phase3-h3-h4-bdk-mixed-sign-path-target",
            "terminal_sha256": TARGET_CERTIFICATE,
            "manifest_sha256": TARGET_MANIFEST,
            "clean_replay_sha256": TARGET_CLEAN,
            "manifest_member_count": 51,
            "total_file_count": 53,
        },
        "comparison": {
            "spec_pin_id": "comparison_spec",
            "stage_id": "5pt-phase3-h3-h4-postfreeze-external-target-comparison-v2",
            "expected_status": "PHASE3_H3_H4_POSTFREEZE_MIXED_SIGN_COMPARISON_V2_VERIFIED",
            "scientific_spec_sha256": COMPARISON_SCIENCE,
            "artifact_root": "artifacts/phase3-h3-h4-postfreeze-external-target-comparison-v2",
            "terminal_sha256": COMPARISON_READY,
            "manifest_sha256": COMPARISON_MANIFEST,
            "clean_replay_sha256": COMPARISON_CLEAN,
            "manifest_member_count": 51,
            "total_file_count": 53,
        },
    }
    for gate_id, expected in expected_closed.items():
        if dict(_mapping(closed[gate_id], gate_id)) != expected:
            raise Phase3H3H4AmplitudeReadinessV3Error(
                f"closed gate contract changed: {gate_id}"
            )

    blockers = _exact_keys(
        spec["blocker_contract"],
        (
            "ordered_ids",
            "blocker_count",
            "full_functional",
            "residue_spurious",
            "functional_gauge",
            "adjacent_soft_factorization",
        ),
        "blocker contract",
    )
    if blockers["ordered_ids"] != list(BLOCKER_IDS) or blockers["blocker_count"] != 5:
        raise Phase3H3H4AmplitudeReadinessV3Error("blocker order/count changed")
    expected_blocker_records = {
        "full_functional": {
            "spec_pin_id": "full_functional_spec",
            "expected_status": "PHASE3_H3_H4_FULL_FUNCTIONAL_522_STREAM_CODE_READY_PRODUCTION_PENDING",
            "scientific_spec_sha256": FULL_FUNCTIONAL_SCIENCE,
            "registration_state": "DRAFT_PENDING_BUILD",
            "manifest_sha256": "DRAFT_PENDING_BUILD",
            "clean_replay_sha256": "DRAFT_PENDING_REPLAY",
            "total_root_sha256": "DRAFT_PENDING_REPLAY",
            "four_profile_roots_registered": False,
        },
        "residue_spurious": {
            "spec_pin_id": "residue_spurious_spec",
            "expected_status": "PHASE3_H3_H4_FUNCTIONAL_RESIDUE_SPURIOUS_CODE_READY_BLOCKED_ON_FOUR_FUNCTION_ROOTS",
            "scientific_spec_sha256": RESIDUE_SCIENCE,
            "functional_residue_gate_verified": False,
            "spurious_pole_cancellation_verified": False,
            "formal_artifact_root_absent": True,
        },
        "functional_gauge": {
            "spec_pin_id": "functional_gauge_spec",
            "expected_status": "PENDING_FINAL_RECONSTRUCTED_CANDIDATE_FUNCTIONAL_LINEAGE",
            "registration_state": "PENDING_FINAL_CANDIDATE",
            "observed_stream_count": 0,
            "required_stream_count": 20,
            "observed_exact_zero_slots": 0,
            "required_exact_zero_slots": 440,
            "H3_H4_functional_gauge_gate": False,
        },
        "adjacent_soft_factorization": {
            "spec_pin_id": "adjacent_soft_factorization_spec",
            "expected_status": "BLOCKED_ON_EXACT_FUNCTION_LIMIT_TARGET_BRANCH_AND_H5_H6_INTERFACES",
            "scientific_spec_sha256": ADJACENT_SOFT_SCIENCE,
            "no_store_total_root_sha256": ADJACENT_SOFT_NO_STORE,
            "adjacent_obligation_count": 20,
            "soft_obligation_count": 20,
            "holomorphic_soft_obligation_count": 12,
            "anti_holomorphic_soft_obligation_count": 8,
            "factorization_hard_gate_complete": False,
            "formal_write_count": 0,
            "persistent_artifact_count": 0,
        },
    }
    for blocker_id, expected in expected_blocker_records.items():
        if dict(_mapping(blockers[blocker_id], blocker_id)) != expected:
            raise Phase3H3H4AmplitudeReadinessV3Error(
                f"blocker evidence contract changed: {blocker_id}"
            )

    pointwise = _mapping(spec["pointwise_boundary"], "pointwise boundary")
    if dict(pointwise) != {
        "comparison_point_count": 12,
        "comparison_cell_count": 48,
        "comparison_gate_closed": True,
        "comparison_is_function_identity_theorem": False,
        "comparison_is_residue_theorem": False,
        "comparison_is_gauge_theorem": False,
        "comparison_is_factorization_theorem": False,
    }:
        raise Phase3H3H4AmplitudeReadinessV3Error("pointwise boundary changed")
    read_boundary = _mapping(spec["read_boundary"], "read boundary")
    if dict(read_boundary) != {
        "upstream_specs_and_registered_artifacts_read_only": True,
        "upstream_registered_tree_count": 4,
        "upstream_registered_tree_snapshot_file_count": 164,
        "upstream_registered_trees_unchanged": True,
        "external_target_module_imported": False,
        "external_target_source_read": False,
        "heavy_functional_builder_called": False,
        "formal_artifact_write": False,
        "superseded_root_read": False,
        "workspace_root": ".",
        "asserted_absent_write_roots": [
            OWN_ARTIFACT_ROOT_REL,
            OWN_RUNTIME_ROOT_REL,
        ],
        "own_artifact_root_absent": True,
        "own_runtime_root_absent": True,
        "global_workspace_zero_write_claimed": False,
    }:
        raise Phase3H3H4AmplitudeReadinessV3Error("read boundary changed")

    registration = _mapping(spec["registration"], "registration")
    if spec["status"] == DRAFT_STATUS:
        expected_registration = {
            "registration_state": "DRAFT_NO_STORE",
            "registered_no_store_readiness": False,
            "registered_readiness_root_sha256": "DRAFT_PENDING_NO_STORE",
            "persistent_artifact_count": 0,
            "formal_artifact_root": "FORBIDDEN_READINESS_ONLY",
        }
    else:
        expected_registration = {
            "registration_state": "REGISTERED_NO_STORE",
            "registered_no_store_readiness": True,
            "registered_readiness_root_sha256": registration.get(
                "registered_readiness_root_sha256"
            ),
            "persistent_artifact_count": 0,
            "formal_artifact_root": "FORBIDDEN_READINESS_ONLY",
        }
        if not _is_sha256(registration.get("registered_readiness_root_sha256")):
            raise Phase3H3H4AmplitudeReadinessV3Error(
                "registered no-store readiness root is invalid"
            )
    if dict(registration) != expected_registration:
        raise Phase3H3H4AmplitudeReadinessV3Error("registration state changed")

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    expected_claim = {
        "status": spec["status"],
        "readiness_composition_only": True,
        "registered_no_store_readiness": spec["status"] == REGISTERED_STATUS,
        "physical_point_branch_gate": True,
        "finite_candidate_formal_assembly_gate": True,
        "branch_aware_target_formal_production_gate": True,
        "postfreeze_target_comparison_gate": True,
        "full_functional_four_profile_roots_registered": False,
        "functional_residue_gate_verified": False,
        "spurious_pole_cancellation_verified": False,
        "H3_H4_functional_gauge_gate": False,
        "adjacent_and_soft_factorization_gate": False,
        "H3_H4_amplitude_finite_gate": False,
        "pointwise_comparison_promoted_to_function_theorem": False,
        "external_target_module_read": False,
        "formal_artifacts_written": False,
        "persistent_artifact_count": 0,
        "scientific_full_numerator_certificate": False,
    }
    if dict(claim) != expected_claim:
        raise Phase3H3H4AmplitudeReadinessV3Error("claim boundary changed")


def load_spec(path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    resolved = path.resolve(strict=True)
    spec = _load_yaml(resolved)
    _validate_spec(spec)
    return spec, _raw_sha256(resolved), scientific_stage_spec_hash(spec)


def audit_static_imports(paths: Sequence[Path] | None = None) -> dict[str, Any]:
    """Reject any source-level import of target or comparison producers."""

    if paths is None:
        spec = _load_yaml(DEFAULT_SPEC_PATH)
        paths = tuple(
            ROOT / spec["source_pins"][pin_id]["path"]
            for pin_id in ("module", "script")
        )
    records = []
    all_imports: list[str] = []
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = ("." * node.level) + (node.module or "")
                imports.append(base)
                imports.extend(
                    f"{base}.{alias.name}" if node.module else f"{base}{alias.name}"
                    for alias in node.names
                    if alias.name != "*"
                )
        records.append({"path": str(path), "imports": sorted(imports)})
        all_imports.extend(imports)
    forbidden = []
    for imported in all_imports:
        normalized = imported.lstrip(".")
        for target in FORBIDDEN_TARGET_MODULES:
            if normalized == target or normalized.endswith(target.rsplit(".", 1)[-1]):
                forbidden.append(imported)
    if forbidden:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            f"forbidden target import present: {sorted(set(forbidden))}"
        )
    return {
        "audited_source_count": len(records),
        "records": records,
        "forbidden_target_imports": [],
    }


def _snapshot(paths: Sequence[Path]) -> tuple[tuple[str, int, int, str], ...]:
    records = []
    for root in paths:
        if root.is_symlink() or any(path.is_symlink() for path in root.rglob("*")):
            raise Phase3H3H4AmplitudeReadinessV3Error(
                f"read-only tree contains symlink: {root}"
            )
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            stat = path.stat()
            records.append(
                (
                    path.relative_to(ROOT).as_posix(),
                    stat.st_size,
                    stat.st_mtime_ns,
                    _raw_sha256(path),
                )
            )
    return tuple(records)


def _assert_own_write_roots_absent() -> dict[str, Any]:
    """Hard-fail if this no-store readiness stage has acquired write roots."""

    roots = {
        "own_artifact_root": OWN_ARTIFACT_ROOT,
        "own_runtime_root": OWN_RUNTIME_ROOT,
    }
    present = [
        label
        for label, path in roots.items()
        if path.exists() or path.is_symlink()
    ]
    if present:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            f"readiness-only write root unexpectedly exists: {present}"
        )
    return {
        "workspace_root": ".",
        "asserted_absent_write_roots": [
            OWN_ARTIFACT_ROOT_REL,
            OWN_RUNTIME_ROOT_REL,
        ],
        "own_artifact_root_absent": True,
        "own_runtime_root_absent": True,
        "global_workspace_zero_write_claimed": False,
    }


def _verify_adjacent_soft_no_store(
    spec: Mapping[str, Any], record: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Reverify the combined adjacent/soft successor in a fresh read-only process.

    Isolation prevents test-order-dependent preloaded target modules from being
    mistaken for imports performed by the successor itself.  ``-B`` and the
    environment gate prohibit bytecode writes before that module is imported.
    """

    path = (ROOT / spec["source_pins"][record["spec_pin_id"]]["path"]).resolve(
        strict=True
    )
    upstream_spec = _load_yaml(path)
    request = _mapping(upstream_spec.get("request_contract"), "adjacent/soft request")
    claim = _mapping(upstream_spec.get("claim_boundary"), "adjacent/soft claim")
    if (
        upstream_spec.get("status") != record["expected_status"]
        or request.get("adjacent_request_count") != 20
        or len(request.get("ordered_adjacent_request_ids", ())) != 20
        or request.get("soft_request_count") != 20
        or len(request.get("ordered_soft_request_ids", ())) != 20
        or request.get("holomorphic_soft_request_count") != 12
        or len(request.get("ordered_holomorphic_soft_request_ids", ())) != 12
        or request.get("anti_holomorphic_soft_request_count") != 8
        or len(request.get("ordered_anti_holomorphic_soft_request_ids", ())) != 8
        or claim.get("factorization_hard_gate_complete") is not False
        or claim.get("registered_formal_hard_gate") is not False
        or claim.get("persistent_artifact_count") != 0
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error(
            "combined adjacent/soft StageSpec boundary changed"
        )

    child_code = "\n".join(
        (
            "import json, sys",
            "from pathlib import Path",
            "from autobcj_minireplay.phase3_adjacent_factorization_hard_gate_production import run_phase3_adjacent_factorization_no_store",
            "result = run_phase3_adjacent_factorization_no_store(Path(sys.argv[1]), workers=1)",
            "print(json.dumps(result, allow_nan=False, sort_keys=True, separators=(',', ':')))",
        )
    )
    environment = os.environ.copy()
    environment.update(
        {
            "PYTHONDONTWRITEBYTECODE": "1",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
        }
    )
    completed = subprocess.run(
        [sys.executable, "-B", "-c", child_code, str(path)],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            "combined adjacent/soft no-store revalidation failed: "
            + completed.stderr.strip()
        )
    try:
        result = _mapping(json.loads(completed.stdout), "adjacent/soft no-store result")
    except (json.JSONDecodeError, TypeError) as exc:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            "combined adjacent/soft no-store output is not canonical JSON"
        ) from exc
    if (
        result.get("stage_spec_raw_sha256") != ADJACENT_SOFT_SPEC_RAW
        or result.get("stage_spec_scientific_sha256") != ADJACENT_SOFT_SCIENCE
        or result.get("no_store_total_root_sha256") != ADJACENT_SOFT_NO_STORE
        or result.get("status") != record["expected_status"]
        or result.get("factorization_hard_gate_complete") is not False
        or result.get("authorized_postfreeze_target_read") is not False
        or result.get("formal_write_count") != 0
        or result.get("persistent_artifact_count") != 0
        or result.get("blocker_count") != 10
        or result.get("exact_factorization_theorem") is not None
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error(
            "combined adjacent/soft no-store evidence changed"
        )
    return dict(upstream_spec), dict(result)


def _verify_bundle_gate(
    record: Mapping[str, Any],
    *,
    manifest_type: str,
    terminal_type: str,
    clean_type: str,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    root = (ROOT / record["artifact_root"]).resolve(strict=True)
    if "superseded" in str(root) or root.is_symlink():
        raise Phase3H3H4AmplitudeReadinessV3Error("superseded bundle root rejected")
    manifest_path = root / manifest_type / f"{record['manifest_sha256']}.json"
    verification = verify_bundle_manifest(
        manifest_path,
        bundle_root=root,
        expected_manifest_hash=record["manifest_sha256"],
    )
    manifest = read_artifact(manifest_path, expected_content_hash=record["manifest_sha256"])
    terminal_path = root / terminal_type / f"{record['terminal_sha256']}.json"
    terminal = read_artifact(terminal_path, expected_content_hash=record["terminal_sha256"])
    clean_path = root / clean_type / f"{record['clean_replay_sha256']}.json"
    clean = read_artifact(clean_path, expected_content_hash=record["clean_replay_sha256"])
    file_paths = [path for path in root.rglob("*") if path.is_file()]
    newest_nonclean_mtime = max(
        path.stat().st_mtime_ns for path in file_paths if path != clean_path
    )
    if (
        verification.artifact_count != record["manifest_member_count"]
        or verification.root_hashes != (record["terminal_sha256"],)
        or manifest.get("artifact_type") != BUNDLE_MANIFEST_TYPE
        or manifest.get("spec_hash") != record["scientific_spec_sha256"]
        or terminal.get("artifact_type") != terminal_type
        or terminal.get("spec_hash") != record["scientific_spec_sha256"]
        or clean.get("artifact_type") != clean_type
        or clean.get("spec_hash") != record["scientific_spec_sha256"]
        or clean.get("upstream_hashes") != [record["manifest_sha256"]]
        or len(file_paths) != record["total_file_count"]
        or clean_path.stat().st_mtime_ns < newest_nonclean_mtime
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error(
            f"registered bundle gate changed: {record['stage_id']}"
        )
    return manifest, terminal, clean


def _verify_physical_gate(record: Mapping[str, Any]) -> dict[str, Any]:
    root = (ROOT / record["artifact_root"]).resolve(strict=True)
    composition_path = root / (
        "Phase3H1H4ValidationPhysicalGateComposition/"
        f"{record['composition_sha256']}.json"
    )
    clean_path = root / (
        "Phase3H1H4ValidationPhysicalGateCompositionCleanReplay/"
        f"{record['clean_replay_sha256']}.json"
    )
    composition = read_artifact(
        composition_path, expected_content_hash=record["composition_sha256"]
    )
    clean = read_artifact(clean_path, expected_content_hash=record["clean_replay_sha256"])
    if (
        composition.get("spec_hash") != record["scientific_spec_sha256"]
        or clean.get("spec_hash") != record["scientific_spec_sha256"]
        or clean.get("upstream_hashes") != [record["composition_sha256"]]
        or composition["payload"]["claim_boundary"].get("physical_point_branch_gate")
        is not True
        or composition["payload"]["path_closure"].get("kinematic_factor_path_count")
        != 75
        or composition["payload"]["path_closure"].get("Gram_path_count") != 5
        or clean["payload"].get("byte_identical_live_scientific_rebuild") is not True
        or clean_path.stat().st_mtime_ns < composition_path.stat().st_mtime_ns
        or len([path for path in root.rglob("*") if path.is_file()])
        != record["total_file_count"]
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("physical gate changed")
    core = {
        "gate_id": CLOSED_GATE_IDS[0],
        "composition_sha256": composition["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "physical_request_count": 5,
        "kinematic_factor_path_count": 75,
        "Gram_path_count": 5,
        "gate_closed": True,
    }
    return {**core, "gate_record_sha256": canonical_json_hash(core)}


def _read_and_check_status(spec: Mapping[str, Any], pin_id: str, expected: str) -> dict[str, Any]:
    payload = _load_yaml(ROOT / spec["source_pins"][pin_id]["path"])
    if payload.get("status") != expected:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            f"upstream status changed: {pin_id}"
        )
    return payload


def _verify_closed_gates(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    contract = spec["closed_gate_contract"]
    physical_record = contract["physical_path"]
    physical_spec = _load_yaml(ROOT / spec["source_pins"]["physical_spec"]["path"])
    if (
        physical_spec["claim_boundary"].get("status")
        != physical_record["expected_status"]
        or physical_spec["composition_contract"].get("physical_point_branch_gate")
        is not True
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("physical StageSpec gate reopened")
    physical = _verify_physical_gate(physical_record)

    finite_record = contract["finite_candidate"]
    finite_spec = _read_and_check_status(spec, "finite_spec", finite_record["expected_status"])
    if (
        finite_spec["formal_promotion_registry"].get("manifest_sha256") != FINITE_MANIFEST
        or finite_spec["formal_promotion_registry"].get("clean_replay_sha256") != FINITE_CLEAN
        or finite_spec["claim_boundary"].get("registered_formal_assembly") is not True
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("finite registration changed")
    _manifest, finite_terminal, finite_clean = _verify_bundle_gate(
        finite_record,
        manifest_type=BUNDLE_MANIFEST_TYPE,
        terminal_type="Phase3H3H4FiniteCandidateAssemblyReady",
        clean_type="Phase3H3H4FiniteCandidateAssemblyCleanReplay",
    )
    if (
        finite_terminal["payload"].get("prediction_count") != 48
        or finite_terminal["payload"].get("H3_H4_amplitude_finite_gate") is not False
        or finite_clean["payload"].get("all_build_objects_rebuilt_byte_identical")
        is not True
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("finite terminal gate changed")
    finite_core = {
        "gate_id": CLOSED_GATE_IDS[1],
        "scientific_spec_sha256": FINITE_SCIENCE,
        "ready_sha256": FINITE_READY,
        "manifest_sha256": FINITE_MANIFEST,
        "clean_replay_sha256": FINITE_CLEAN,
        "prediction_count": 48,
        "gate_closed": True,
    }
    finite = {**finite_core, "gate_record_sha256": canonical_json_hash(finite_core)}

    target_record = contract["target"]
    target_spec = _read_and_check_status(spec, "target_spec", target_record["expected_status"])
    target_registry = target_spec["formal_promotion_registry"]
    if (
        target_registry.get("target_manifest_sha256") != TARGET_MANIFEST
        or target_registry.get("clean_replay_sha256") != TARGET_CLEAN
        or target_registry.get("certificate_sha256") != TARGET_CERTIFICATE
        or target_registry.get("registration_state") != "REGISTERED"
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("target registration changed")
    _manifest, target_terminal, target_clean = _verify_bundle_gate(
        target_record,
        manifest_type=BUNDLE_MANIFEST_TYPE,
        terminal_type="Phase3H3H4BDKMixedSignTargetCertificate",
        clean_type="Phase3H3H4BDKMixedSignTargetCleanReplay",
    )
    if (
        target_terminal["payload"].get("target_chunk_count") != 48
        or target_terminal["payload"].get("all_48_primary_repeat_Acb_rectangles_overlap")
        is not True
        or target_clean["payload"].get("all_build_objects_rebuilt_byte_identical")
        is not True
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("target terminal gate changed")
    target_core = {
        "gate_id": CLOSED_GATE_IDS[2],
        "scientific_spec_sha256": TARGET_SCIENCE,
        "certificate_sha256": TARGET_CERTIFICATE,
        "manifest_sha256": TARGET_MANIFEST,
        "clean_replay_sha256": TARGET_CLEAN,
        "target_cell_count": 48,
        "gate_closed": True,
    }
    target = {**target_core, "gate_record_sha256": canonical_json_hash(target_core)}

    comparison_record = contract["comparison"]
    comparison_spec = _read_and_check_status(
        spec, "comparison_spec", comparison_record["expected_status"]
    )
    comparison_registry = comparison_spec["formal_registry"]
    if (
        comparison_registry.get("manifest_sha256") != COMPARISON_MANIFEST
        or comparison_registry.get("clean_replay_sha256") != COMPARISON_CLEAN
        or comparison_registry.get("ready_sha256") != COMPARISON_READY
        or comparison_spec["claim_boundary"].get("target_comparison_gate") is not True
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("comparison registration changed")
    _manifest, comparison_terminal, comparison_clean = _verify_bundle_gate(
        comparison_record,
        manifest_type=BUNDLE_MANIFEST_TYPE,
        terminal_type="Phase3H3H4PostfreezeComparisonV2Ready",
        clean_type="Phase3H3H4PostfreezeComparisonV2CleanReplay",
    )
    if (
        comparison_terminal["payload"].get("outcome_count") != 48
        or comparison_terminal["payload"].get("all_48_outcomes_passed") is not True
        or comparison_terminal["payload"].get("target_comparison_gate") is not True
        or comparison_terminal["payload"].get("synthetic_only") is not False
        or comparison_clean["payload"].get("target_comparison_gate") is not True
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("comparison terminal gate changed")
    comparison_core = {
        "gate_id": CLOSED_GATE_IDS[3],
        "scientific_spec_sha256": COMPARISON_SCIENCE,
        "ready_sha256": COMPARISON_READY,
        "manifest_sha256": COMPARISON_MANIFEST,
        "clean_replay_sha256": COMPARISON_CLEAN,
        "comparison_point_count": 12,
        "comparison_cell_count": 48,
        "gate_closed": True,
        "used_as_functional_theorem": False,
    }
    comparison = {
        **comparison_core,
        "gate_record_sha256": canonical_json_hash(comparison_core),
    }
    return [physical, finite, target, comparison]


def _verify_blockers(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    contract = spec["blocker_contract"]
    full = _read_and_check_status(
        spec, "full_functional_spec", contract["full_functional"]["expected_status"]
    )
    full_registry = full["formal_registry"]
    if (
        full_registry.get("registration_state") != "DRAFT_PENDING_BUILD"
        or full_registry.get("registered_manifest_sha256") != "DRAFT_PENDING_BUILD"
        or full_registry.get("registered_clean_sha256") != "DRAFT_PENDING_REPLAY"
        or full_registry.get("registered_total_root_sha256") != "DRAFT_PENDING_REPLAY"
        or full["claim_boundary"].get("registered_for_residue_and_gauge_consumers")
        is not False
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("full-functional blocker changed")

    residue = _read_and_check_status(
        spec, "residue_spurious_spec", contract["residue_spurious"]["expected_status"]
    )
    if (
        residue["claim_boundary"].get("functional_residue_gate_verified") is not False
        or residue["claim_boundary"].get("spurious_pole_cancellation_verified")
        is not False
        or residue["formal_registry"].get("build_authorized") is not False
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("residue/spurious blocker changed")
    residue_root = ROOT / "artifacts/phase3-h3-h4-functional-residue-spurious-hard-gate"
    if residue_root.exists():
        raise Phase3H3H4AmplitudeReadinessV3Error(
            "residue/spurious formal root unexpectedly exists"
        )

    gauge = _read_and_check_status(
        spec, "functional_gauge_spec", contract["functional_gauge"]["expected_status"]
    )
    gauge_claim = gauge["claim_boundary"]
    if (
        gauge["registration"].get("registration_state") != "PENDING_FINAL_CANDIDATE"
        or gauge_claim.get("H3_H4_functional_gauge_replacement_stream_count") != 0
        or gauge_claim.get("required_H3_H4_functional_gauge_replacement_stream_count")
        != 20
        or gauge_claim.get("exact_affine_MI_zero_slots_verified") != 0
        or gauge_claim.get("required_exact_affine_MI_zero_slots") != 440
        or gauge_claim.get("H3_H4_functional_gauge_gate") is not False
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error("functional gauge blocker changed")

    factor_record = contract["adjacent_soft_factorization"]
    factorization, factor_no_store = _verify_adjacent_soft_no_store(
        spec, factor_record
    )

    details = {
        BLOCKER_IDS[0]: {
            "upstream_stage_id": full["stage_id"],
            "scientific_spec_sha256": FULL_FUNCTIONAL_SCIENCE,
            "registration_state": full_registry["registration_state"],
            "missing_roots": ["manifest", "clean_replay", "total_root"],
        },
        BLOCKER_IDS[1]: {
            "upstream_stage_id": residue["stage_id"],
            "scientific_spec_sha256": RESIDUE_SCIENCE,
            "functional_residue_gate_verified": False,
        },
        BLOCKER_IDS[2]: {
            "upstream_stage_id": residue["stage_id"],
            "scientific_spec_sha256": RESIDUE_SCIENCE,
            "spurious_pole_cancellation_verified": False,
        },
        BLOCKER_IDS[3]: {
            "upstream_stage_id": gauge["stage_id"],
            "observed_stream_count": 0,
            "required_stream_count": 20,
            "observed_exact_zero_slots": 0,
            "required_exact_zero_slots": 440,
        },
        BLOCKER_IDS[4]: {
            "upstream_stage_id": factorization["stage_id"],
            "scientific_spec_sha256": ADJACENT_SOFT_SCIENCE,
            "no_store_total_root_sha256": ADJACENT_SOFT_NO_STORE,
            "adjacent_obligation_count": 20,
            "soft_obligation_count": 20,
            "holomorphic_soft_obligation_count": 12,
            "anti_holomorphic_soft_obligation_count": 8,
            "upstream_blocker_count": factor_no_store["blocker_count"],
            "factorization_hard_gate_complete": False,
            "formal_write_count": 0,
            "persistent_artifact_count": 0,
        },
    }
    return [
        {
            "blocker_ordinal": ordinal,
            "blocker_id": blocker_id,
            **details[blocker_id],
        }
        for ordinal, blocker_id in enumerate(BLOCKER_IDS)
    ]


def inspect_readiness(spec_path: Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    """Compose gates while preserving four upstream trees and absent own roots."""

    started = perf_counter()
    own_boundary_before = _assert_own_write_roots_absent()
    forbidden_before = {
        name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules
    }
    spec, raw_spec_hash, science = load_spec(spec_path)
    roots = [
        ROOT / spec["closed_gate_contract"][gate]["artifact_root"]
        for gate in ("physical_path", "finite_candidate", "target", "comparison")
    ]
    before = _snapshot(roots)
    expected_upstream_files = spec["read_boundary"][
        "upstream_registered_tree_snapshot_file_count"
    ]
    if len(roots) != 4 or len(before) != expected_upstream_files:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            "four-tree upstream snapshot inventory changed"
        )
    imports = audit_static_imports(
        tuple(
            ROOT / spec["source_pins"][pin_id]["path"]
            for pin_id in ("module", "script")
        )
    )
    closed = _verify_closed_gates(spec)
    blockers = _verify_blockers(spec)
    after = _snapshot(roots)
    if after != before:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            "read-only composition changed registered artifact bytes or timestamps"
        )
    own_boundary_after = _assert_own_write_roots_absent()
    if own_boundary_after != own_boundary_before:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            "own write-root boundary changed during inspection"
        )
    forbidden_after = {
        name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules
    }
    newly_loaded = sorted(forbidden_after - forbidden_before)
    if newly_loaded:
        raise Phase3H3H4AmplitudeReadinessV3Error(
            f"target producer loaded during V3 inspection: {newly_loaded}"
        )
    core = {
        "stage_id": STAGE_ID,
        "status": REGISTERED_STATUS,
        "scientific_stage_spec_sha256": science,
        "closed_gate_ids": list(CLOSED_GATE_IDS),
        "closed_gate_count": 4,
        "closed_gate_record_roots": [record["gate_record_sha256"] for record in closed],
        "remaining_blocker_ids": list(BLOCKER_IDS),
        "remaining_blocker_count": 5,
        "remaining_blockers_sha256": canonical_json_hash(blockers),
        "physical_point_branch_gate": True,
        "finite_candidate_formal_assembly_gate": True,
        "branch_aware_target_formal_production_gate": True,
        "postfreeze_target_comparison_gate": True,
        "full_functional_four_profile_roots_registered": False,
        "functional_residue_gate_verified": False,
        "spurious_pole_cancellation_verified": False,
        "H3_H4_functional_gauge_gate": False,
        "adjacent_and_soft_factorization_gate": False,
        "H3_H4_amplitude_finite_gate": False,
        "pointwise_comparison_promoted_to_function_theorem": False,
        "external_target_module_imported": False,
        "external_target_source_read": False,
        "heavy_functional_builder_called": False,
        "formal_artifacts_written": False,
        "persistent_artifact_count": 0,
        "superseded_root_read": False,
        "upstream_registered_tree_count": 4,
        "upstream_registered_tree_snapshot_file_count": len(before),
        "upstream_registered_trees_unchanged": True,
        "own_artifact_root_absent": True,
        "own_runtime_root_absent": True,
        "global_workspace_zero_write_claimed": False,
        "scientific_full_numerator_certificate": False,
    }
    readiness_root = canonical_json_hash(core)
    if (
        spec["status"] == REGISTERED_STATUS
        and spec["registration"]["registered_readiness_root_sha256"]
        != readiness_root
    ):
        raise Phase3H3H4AmplitudeReadinessV3Error(
            "registered no-store readiness root changed"
        )
    return {
        **core,
        "stage_spec_raw_sha256": raw_spec_hash,
        "readiness_root_sha256": readiness_root,
        "registered_no_store_readiness": spec["status"] == REGISTERED_STATUS,
        "closed_gate_records": closed,
        "remaining_blockers": blockers,
        "static_import_audit": imports,
        "newly_loaded_forbidden_target_modules": [],
        "preexisting_forbidden_target_modules": sorted(forbidden_before),
        "workspace_write_boundary": own_boundary_after,
        "wall_seconds": round(perf_counter() - started, 6),
    }


__all__ = [
    "BLOCKER_IDS",
    "CLOSED_GATE_IDS",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "FORBIDDEN_TARGET_MODULES",
    "Phase3H3H4AmplitudeReadinessV3Error",
    "REGISTERED_STATUS",
    "audit_static_imports",
    "inspect_readiness",
    "load_spec",
    "scientific_stage_spec_hash",
    "verify_artifact_pin",
]
