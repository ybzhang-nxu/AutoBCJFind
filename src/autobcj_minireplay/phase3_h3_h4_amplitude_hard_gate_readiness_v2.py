"""Current read-only H3/H4 amplitude hard-gate readiness (v2).

The v1 readiness object remains a valid historical snapshot but predates the
registered adapter, source/MI, Laurent, scalar, and P5 successors.  This module
strictly reopens their StageSpecs and the new endpoint-assembly StageSpec.  It
writes nothing and does not import or inspect any external target module.
"""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence

from .artifact_dag import canonical_json_hash
from .phase3_h3_h4_finite_candidate_assembly import (
    _load_yaml_unique,
    load_spec as load_finite_candidate_assembly_spec,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_amplitude_hard_gate_readiness_v2_5pt.yaml"
)
STAGE_ID = "5pt-phase3-h3-h4-amplitude-hard-gate-readiness-v2"
STATUS = "BLOCKED_ON_FUNCTIONAL_RESIDUE_SPURIOUS_AND_POSTFREEZE_TARGET"
FINITE_REGISTERED_STATUS = (
    "PHASE3_H3_H4_FINITE_CANDIDATE_ASSEMBLY_FORMAL_REGISTERED"
)
FINITE_STAGE_SPEC_RAW_SHA256 = (
    "f7ecdc96532cff6eab99a980c05c9528e85256ecdc3617befbe2e72ecb61a901"
)
FINITE_SCIENTIFIC_STAGE_SPEC_SHA256 = (
    "9dba272472867fa4d324916831288bbbb9dffcbfeb8f19a79e1b06c1ef1446da"
)
FINITE_MANIFEST_SHA256 = (
    "a19428338e4c827f3ca61e7035a8e4390f28564569b38c66c63837e45de9b584"
)
FINITE_CLEAN_REPLAY_SHA256 = (
    "f4d0f67f862bfbc6d31a0e6debf31956e087040fefbbcf77d7fcd6b225a247c0"
)


class Phase3H3H4AmplitudeReadinessV2Error(RuntimeError):
    """A source pin, successor root, or bounded claim changed."""


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4AmplitudeReadinessV2Error(f"{label} keys changed")
    return value


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "successor_specs",
            "finite_registration_contract",
            "closed_capabilities",
            "remaining_blockers",
            "claim_boundary",
        ),
        "top-level V2 StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") != STATUS
        or spec.get("scope")
        != "read_only_current_H3_H4_endpoint_amplitude_hard_gate_readiness"
    ):
        raise Phase3H3H4AmplitudeReadinessV2Error("V2 StageSpec identity changed")
    pins = _exact_keys(
        spec["source_pins"],
        (
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "test_path",
            "test_sha256",
            "documentation_path",
            "documentation_sha256",
        ),
        "V2 source pins",
    )
    for path_key in ("module_path", "script_path", "test_path", "documentation_path"):
        hash_key = path_key.removesuffix("_path") + "_sha256"
        path = (ROOT / pins[path_key]).resolve(strict=True)
        expected = pins[hash_key]
        if expected != "DRAFT" and _sha256_file(path) != expected:
            raise Phase3H3H4AmplitudeReadinessV2Error(f"V2 source pin changed: {path_key}")
    successors = spec["successor_specs"]
    if not isinstance(successors, list) or [row.get("id") for row in successors] != [
        "adapter_522",
        "affine_u_HV_MI",
        "complex_scalar_inventory",
        "Laurent_pretarget",
        "P5_endpoint_holomorphy",
        "finite_candidate_assembly",
    ]:
        raise Phase3H3H4AmplitudeReadinessV2Error("V2 successor order changed")
    for row in successors:
        _exact_keys(
            row,
            ("id", "path", "raw_sha256", "expected_status", "root_key", "root_value"),
            f"successor {row.get('id')}",
        )
        path = (ROOT / row["path"]).resolve(strict=True)
        if _sha256_file(path) != row["raw_sha256"]:
            raise Phase3H3H4AmplitudeReadinessV2Error(
                f"successor StageSpec changed: {row['id']}"
            )
    contract = _exact_keys(
        spec["finite_registration_contract"],
        (
            "successor_id",
            "stage_spec_raw_sha256",
            "scientific_stage_spec_sha256",
            "registered_status",
            "registered_claim_key",
            "registered_claim_value",
            "manifest_key",
            "manifest_sha256",
            "clean_replay_key",
            "clean_replay_sha256",
            "formal_build_authorized",
            "formal_replay_authorized",
        ),
        "finite registration contract",
    )
    expected_contract = {
        "successor_id": "finite_candidate_assembly",
        "stage_spec_raw_sha256": FINITE_STAGE_SPEC_RAW_SHA256,
        "scientific_stage_spec_sha256": FINITE_SCIENTIFIC_STAGE_SPEC_SHA256,
        "registered_status": FINITE_REGISTERED_STATUS,
        "registered_claim_key": "claim_boundary.registered_formal_assembly",
        "registered_claim_value": True,
        "manifest_key": "formal_promotion_registry.manifest_sha256",
        "manifest_sha256": FINITE_MANIFEST_SHA256,
        "clean_replay_key": "formal_promotion_registry.clean_replay_sha256",
        "clean_replay_sha256": FINITE_CLEAN_REPLAY_SHA256,
        "formal_build_authorized": True,
        "formal_replay_authorized": True,
    }
    if dict(contract) != expected_contract:
        raise Phase3H3H4AmplitudeReadinessV2Error(
            "finite registration contract changed"
        )
    finite_row = successors[-1]
    if (
        finite_row["raw_sha256"] != contract["stage_spec_raw_sha256"]
        or finite_row["expected_status"] != contract["registered_status"]
        or finite_row["root_key"] != contract["registered_claim_key"]
        or finite_row["root_value"] != contract["registered_claim_value"]
    ):
        raise Phase3H3H4AmplitudeReadinessV2Error(
            "finite successor and registration contract disagree"
        )
    closed = _exact_keys(
        spec["closed_capabilities"],
        (
            "frozen_profile_adapter",
            "promoted_522_reader",
            "complete_31_graph_source_stream",
            "affine_u_FDH_HV_11MI",
            "complex_nonP5_scalar_inventory",
            "coefficient_Laurent_projection",
            "P5_endpoint_product_zero_through_epsilon0",
            "endpoint_finite_assembly_formal_replay",
        ),
        "closed capabilities",
    )
    if any(value is not True for value in closed.values()):
        raise Phase3H3H4AmplitudeReadinessV2Error("a closed capability was reopened")
    blockers = _exact_keys(
        spec["remaining_blockers"],
        (
            "ordered_ids",
            "blocker_count",
            "v1_readiness_is_historical_only",
        ),
        "remaining blockers",
    )
    expected_blockers = [
        "FUNCTIONAL_RESIDUE_GATE_PENDING",
        "SPURIOUS_POLE_CANCELLATION_PENDING",
        "POSTFREEZE_BRANCH_AWARE_TARGET_COMPARISON_PENDING",
    ]
    if (
        blockers["ordered_ids"] != expected_blockers
        or blockers["blocker_count"] != len(expected_blockers)
        or blockers["v1_readiness_is_historical_only"] is not True
    ):
        raise Phase3H3H4AmplitudeReadinessV2Error("remaining blocker registry changed")
    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "readiness_inspection_only",
            "endpoint_assembly_implemented",
            "endpoint_assembly_formally_registered",
            "residue_gate_executed",
            "spurious_pole_cancellation_verified",
            "postfreeze_target_read_authorized",
            "external_target_read",
            "H3_H4_amplitude_finite_gate",
            "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "V2 claim boundary",
    )
    if (
        claim["status"] != STATUS
        or claim["readiness_inspection_only"] is not True
        or claim["endpoint_assembly_implemented"] is not True
        or claim["endpoint_assembly_formally_registered"] is not True
        or claim["persistent_artifact_count"] != 0
        or any(
            claim[key] is not False
            for key in (
                "residue_gate_executed",
                "spurious_pole_cancellation_verified",
                "postfreeze_target_read_authorized",
                "external_target_read",
                "H3_H4_amplitude_finite_gate",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise Phase3H3H4AmplitudeReadinessV2Error("V2 claim boundary broadened")


def load_spec(path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str]:
    resolved = path.resolve(strict=True)
    spec = _load_yaml_unique(resolved)
    _validate_spec(spec)
    return spec, _sha256_file(resolved)


def _read_successor(row: Mapping[str, Any]) -> dict[str, Any]:
    payload = _load_yaml_unique((ROOT / row["path"]).resolve(strict=True))
    expected_status = row["expected_status"]
    if expected_status == "NO_TOP_LEVEL_STATUS":
        status_ok = "status" not in payload
        observed_status = "NO_TOP_LEVEL_STATUS"
    else:
        status_ok = payload.get("status") == expected_status
        observed_status = payload.get("status")
    if not status_ok:
        raise Phase3H3H4AmplitudeReadinessV2Error(
            f"successor status changed: {row['id']}"
        )
    root_value: Any = payload
    for key in str(row["root_key"]).split("."):
        if not isinstance(root_value, Mapping) or key not in root_value:
            raise Phase3H3H4AmplitudeReadinessV2Error(
                f"successor root path missing: {row['id']}"
            )
        root_value = root_value[key]
    if root_value != row["root_value"]:
        raise Phase3H3H4AmplitudeReadinessV2Error(
            f"successor root changed: {row['id']}"
        )
    return {
        "id": row["id"],
        "status": observed_status,
        "root_key": row["root_key"],
        "root_value": root_value,
    }


def _mapping_value(payload: Mapping[str, Any], key_path: str, label: str) -> Any:
    value: Any = payload
    for key in key_path.split("."):
        if not isinstance(value, Mapping) or key not in value:
            raise Phase3H3H4AmplitudeReadinessV2Error(
                f"{label} path missing: {key_path}"
            )
        value = value[key]
    return value


def _read_finite_registration(spec: Mapping[str, Any]) -> dict[str, Any]:
    contract = spec["finite_registration_contract"]
    row = next(
        row
        for row in spec["successor_specs"]
        if row["id"] == contract["successor_id"]
    )
    finite_spec, raw_hash, scientific_hash = load_finite_candidate_assembly_spec(
        (ROOT / row["path"]).resolve(strict=True)
    )
    observed = {
        "stage_spec_raw_sha256": raw_hash,
        "scientific_stage_spec_sha256": scientific_hash,
        "registered_status": finite_spec.get("status"),
        "registered_claim_value": _mapping_value(
            finite_spec, contract["registered_claim_key"], "registered claim"
        ),
        "manifest_sha256": _mapping_value(
            finite_spec, contract["manifest_key"], "registered manifest"
        ),
        "clean_replay_sha256": _mapping_value(
            finite_spec, contract["clean_replay_key"], "registered clean replay"
        ),
        "formal_build_authorized": _mapping_value(
            finite_spec,
            "formal_promotion_registry.formal_build_authorized",
            "formal build authorization",
        ),
        "formal_replay_authorized": _mapping_value(
            finite_spec,
            "formal_promotion_registry.formal_replay_authorized",
            "formal replay authorization",
        ),
    }
    expected = {key: contract[key] for key in observed}
    if observed != expected:
        raise Phase3H3H4AmplitudeReadinessV2Error(
            "live finite registration evidence changed"
        )
    return {
        "successor_id": contract["successor_id"],
        **observed,
        "endpoint_formal_replay_closed": True,
    }


def inspect_readiness(path: Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec, raw_hash = load_spec(path)
    records = [_read_successor(row) for row in spec["successor_specs"]]
    finite_registration = _read_finite_registration(spec)
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "stage_spec_raw_sha256": raw_hash,
        "ordered_successor_records": records,
        "finite_registration_record": finite_registration,
        "closed_capabilities": spec["closed_capabilities"],
        "remaining_blockers": spec["remaining_blockers"],
        "claim_boundary": spec["claim_boundary"],
        "external_target_module_or_payload_read": False,
        "formal_artifact_write_performed": False,
        "persistent_artifact_count": 0,
    }
    return {"ok": True, **core, "readiness_root_sha256": canonical_json_hash(core)}


__all__ = [
    "DEFAULT_SPEC_PATH",
    "Phase3H3H4AmplitudeReadinessV2Error",
    "STAGE_ID",
    "STATUS",
    "inspect_readiness",
    "load_spec",
]
