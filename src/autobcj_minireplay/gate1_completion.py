"""Compose Gate 1a and Gate 1b into the scoped Phase-2 entry decision."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Mapping

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .gate1a_completion import STATUS as GATE1A_STATUS
from .gate1b_completion import STATUS as GATE1B_STATUS


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/gate1_completion_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "gate1_completion_bundle.json"

STAGE_PATH = "gate1-completion/dag/stage_spec.json"
INPUT_PATH = "gate1-completion/dag/input_evidence.json"
CERTIFICATE_PATH = "gate1-completion/certificates/Gate1CompletionCertificate.json"

STAGE_TYPE = "Gate1CompletionStageSpec"
INPUT_TYPE = "Gate1CompletionInputEvidence"
CERTIFICATE_TYPE = "Gate1CompletionCertificate"
STATUS = "GATE1_COMPLETE_PHASE2_AUTHORIZED_WITHIN_DECLARED_BENCHMARK_SCOPE"
FUNCTION_CLASS_ID = (
    "C5_dimension_four_PT_stripped_no_extra_Mandelstam_denominator_bound_1e6"
)


class Gate1CompletionError(ValueError):
    """Raised when Gate 1a and Gate 1b cannot be composed safely."""


@dataclass(frozen=True)
class Gate1CompletionVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    status: str
    gate1_complete: bool
    phase2_authorized: bool
    global_unconditional_gate1a_complete: bool
    general_locality_theorem: bool


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise Gate1CompletionError(f"{label} must be a mapping")
    return value


def _hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Gate1CompletionError(f"{label} must be a lowercase SHA-256")
    return value


def _resolve(relative_path: str) -> Path:
    path = (ROOT / relative_path).resolve()
    if ROOT not in path.parents:
        raise Gate1CompletionError("upstream path escapes the repository")
    return path


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(parsed, Mapping):
        raise Gate1CompletionError("Gate1 completion StageSpec must be a mapping")
    spec = json.loads(canonical_json_bytes(dict(parsed)).decode("utf-8"))
    validate_stage_spec(spec)
    return spec


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    if set(spec) != {
        "schema_version",
        "stage_id",
        "upstream",
        "authorization_scope",
        "acceptance",
        "claim_boundary",
    }:
        raise Gate1CompletionError("Gate1 completion StageSpec schema changed")
    if spec["schema_version"] != 1 or spec["stage_id"] != "5pt-gate1-completion-v1":
        raise Gate1CompletionError("unexpected Gate1 completion identity")
    upstream = _mapping(spec["upstream"], "upstream")
    if set(upstream) != {"gate1a", "gate1b"}:
        raise Gate1CompletionError("Gate1 upstream schema changed")
    expected_keys = {
        "manifest_path",
        "manifest_sha256",
        "spec_sha256",
        "certificate_path",
        "certificate_sha256",
    }
    for name in ("gate1a", "gate1b"):
        record = _mapping(upstream[name], f"upstream.{name}")
        if set(record) != expected_keys:
            raise Gate1CompletionError(f"upstream.{name} schema changed")
        for key in expected_keys - {"manifest_path", "certificate_path"}:
            _hash(record[key], f"upstream.{name}.{key}")

    scope = _mapping(spec["authorization_scope"], "authorization_scope")
    if dict(scope) != {
        "decision_gate_id": "plan_v2_phase2_entry_after_gate1a_and_gate1b",
        "gate1a_function_class_id": FUNCTION_CLASS_ID,
        "gate1b_benchmark_scope": "adjacent_MHV_poles_scheme_and_one_Euclidean_finite_point",
        "phase2_authorization": "construct_and_solve_the_declared_full_contact_ansatz",
        "authorization_is_not_a_locality_or_full_numerator_theorem": True,
    }:
        raise Gate1CompletionError("Gate1 authorization scope changed")
    acceptance = _mapping(spec["acceptance"], "acceptance")
    if not acceptance or any(value is not True for value in acceptance.values()):
        raise Gate1CompletionError("every Gate1 acceptance condition must remain enabled")
    boundary = _mapping(spec["claim_boundary"], "claim_boundary")
    expected_boundary = {
        "gate1a_complete_within_declared_bounded_function_class": True,
        "gate1b_complete": True,
        "gate1_complete": True,
        "phase2_authorized_within_declared_plan_scope": True,
        "global_unconditional_gate1a_complete": False,
        "no_extra_denominator_assumption_proved_generally": False,
        "general_locality_theorem": False,
        "unbounded_Q_function_class_complete": False,
        "general_ansatz_complete": False,
        "full_numerator_reconstruction_complete": False,
        "phase2_result_complete": False,
        "phase3_complete": False,
    }
    if dict(boundary) != expected_boundary:
        raise Gate1CompletionError("Gate1 completion claim boundary changed")


def _load_upstream(
    record: Mapping[str, Any], *, expected_type: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest_path = _resolve(str(record["manifest_path"]))
    verify_bundle_manifest(
        manifest_path,
        bundle_root=manifest_path.parent,
        expected_manifest_hash=str(record["manifest_sha256"]),
    )
    manifest = read_artifact(
        manifest_path, expected_content_hash=str(record["manifest_sha256"])
    )
    certificate = read_artifact(
        _resolve(str(record["certificate_path"])),
        expected_content_hash=str(record["certificate_sha256"]),
    )
    if (
        certificate["artifact_type"] != expected_type
        or certificate["spec_hash"] != record["spec_sha256"]
        or manifest["spec_hash"] != record["spec_sha256"]
    ):
        raise Gate1CompletionError("upstream Gate identity changed")
    members = {
        member["path"]: member["content_hash"]
        for member in manifest["payload"]["members"]
    }
    try:
        logical_path = Path(record["certificate_path"]).relative_to("artifacts").as_posix()
    except ValueError as exc:
        raise Gate1CompletionError("upstream certificate lies outside artifacts/") from exc
    if members.get(logical_path) != record["certificate_sha256"]:
        raise Gate1CompletionError("upstream manifest does not bind its certificate")
    return manifest, certificate


def _input_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    upstream = spec["upstream"]
    gate1a_manifest, gate1a_certificate = _load_upstream(
        upstream["gate1a"], expected_type="Gate1aCompletionCertificate"
    )
    gate1b_manifest, gate1b_certificate = _load_upstream(
        upstream["gate1b"], expected_type="Gate1bCompletionCertificate"
    )
    gate1a = gate1a_certificate["payload"]
    gate1b = gate1b_certificate["payload"]
    boundary_a = _mapping(gate1a.get("claim_boundary"), "Gate1a claim boundary")
    boundary_b = _mapping(gate1b.get("claim_boundary"), "Gate1b claim boundary")
    if (
        gate1a.get("status") != GATE1A_STATUS
        or boundary_a.get("gate1a_complete_within_declared_bounded_function_class")
        is not True
        or boundary_a.get("global_unconditional_gate1a_complete") is not False
        or boundary_a.get("general_locality_theorem") is not False
        or boundary_a.get("unbounded_Q_function_class_complete") is not False
        or boundary_a.get("gate1_complete") is not False
        or gate1a.get("bounded_function_class", {}).get("class_id")
        != FUNCTION_CLASS_ID
    ):
        raise Gate1CompletionError("Gate1a boundary is not composable")
    if (
        gate1b.get("status") != GATE1B_STATUS
        or boundary_b.get("gate1b_complete") is not True
        or boundary_b.get("gate1a_complete") is not False
        or boundary_b.get("gate1_complete") is not False
        or boundary_b.get("phase2_authorized_by_this_certificate_alone") is not False
    ):
        raise Gate1CompletionError("Gate1b boundary is not composable")
    lineage_a = _mapping(gate1a.get("lineage"), "Gate1a lineage")
    lineage_b = _mapping(gate1b.get("lineage"), "Gate1b lineage")
    shared = {
        "formula_coefficient_sha256": lineage_a.get("formula_coefficient_sha256"),
        "symbolic_kira_table_sha256": lineage_a.get("symbolic_kira_table_sha256"),
        "convention_spec_sha256": lineage_a.get("convention_spec_sha256"),
    }
    if shared != {
        "formula_coefficient_sha256": lineage_b.get("formula_coefficient_sha256"),
        "symbolic_kira_table_sha256": lineage_b.get("symbolic_kira_table_sha256"),
        "convention_spec_sha256": lineage_b.get("convention_spec_sha256"),
    } or any(not isinstance(value, str) for value in shared.values()):
        raise Gate1CompletionError("Gate1a and Gate1b do not share formula lineage")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "upstream_manifests": {
            "gate1a": gate1a_manifest["content_hash"],
            "gate1b": gate1b_manifest["content_hash"],
        },
        "upstream_certificates": {
            "gate1a": gate1a_certificate["content_hash"],
            "gate1b": gate1b_certificate["content_hash"],
        },
        "shared_lineage": shared,
        "gate1a_summary": {
            "status": gate1a["status"],
            "function_class_id": FUNCTION_CLASS_ID,
            "bounded_completion": True,
            "global_unconditional_completion": False,
            "general_locality_theorem": False,
        },
        "gate1b_summary": {
            "status": gate1b["status"],
            "MHV_pole_scheme_and_Euclidean_finite_complete": True,
            "function_level_MHV_finite_reconstruction_complete": False,
        },
        "authorization_scope": dict(spec["authorization_scope"]),
        "all_acceptance_conditions_passed": True,
    }


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    spec = load_stage_spec(spec_path)
    spec_hash = canonical_json_hash(spec)
    stage = make_artifact(
        artifact_type=STAGE_TYPE,
        spec_hash=spec_hash,
        payload={"stage_spec": spec, "stage_spec_sha256": spec_hash},
        upstream_hashes=[],
    )
    evidence = make_artifact(
        artifact_type=INPUT_TYPE,
        spec_hash=spec_hash,
        payload=_input_payload(spec),
        upstream_hashes=[stage["content_hash"]],
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": spec["stage_id"],
            "status": STATUS,
            "lineage": {
                "input_evidence_sha256": evidence["content_hash"],
                "gate1a_completion_certificate_sha256": evidence["payload"][
                    "upstream_certificates"
                ]["gate1a"],
                "gate1b_completion_certificate_sha256": evidence["payload"][
                    "upstream_certificates"
                ]["gate1b"],
                **evidence["payload"]["shared_lineage"],
            },
            "authorization_scope": dict(spec["authorization_scope"]),
            "acceptance": {
                "Gate1a_bounded_all_plus_rational_gate_complete": True,
                "Gate1b_MHV_pole_scheme_and_Euclidean_finite_gate_complete": True,
                "same_formula_reduction_convention_lineage": True,
                "Phase2_entry_decision_authorized": True,
            },
            "claim_boundary": dict(spec["claim_boundary"]),
            "next_phase": "Phase2_declared_full_contact_ansatz_reconstruction",
        },
        upstream_hashes=[evidence["content_hash"]],
    )
    return {STAGE_PATH: stage, INPUT_PATH: evidence, CERTIFICATE_PATH: certificate}


def build_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(spec_path)
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-gate1-completion-v1"},
    )
    return artifacts, manifest


def write_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Path:
    artifacts, manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    return write_artifact(manifest_path, manifest)


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Gate1CompletionVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    actual = {path: read_artifact(root / path) for path in expected_artifacts}
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise Gate1CompletionError("Gate1 completion manifest differs from regeneration")
    for path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[path]) != canonical_json_bytes(expected):
            raise Gate1CompletionError(f"{path} differs from regeneration")
    certificate = actual[CERTIFICATE_PATH]
    boundary = certificate["payload"]["claim_boundary"]
    return Gate1CompletionVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        status=certificate["payload"]["status"],
        gate1_complete=boundary["gate1_complete"],
        phase2_authorized=boundary["phase2_authorized_within_declared_plan_scope"],
        global_unconditional_gate1a_complete=boundary[
            "global_unconditional_gate1a_complete"
        ],
        general_locality_theorem=boundary["general_locality_theorem"],
    )


__all__ = [
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "FUNCTION_CLASS_ID",
    "Gate1CompletionError",
    "Gate1CompletionVerification",
    "INPUT_PATH",
    "STAGE_PATH",
    "STATUS",
    "build_bundle",
    "build_bundle_artifacts",
    "load_stage_spec",
    "validate_stage_spec",
    "verify_bundle",
    "write_bundle",
]
