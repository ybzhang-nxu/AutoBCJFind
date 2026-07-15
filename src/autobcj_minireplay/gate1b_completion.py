"""Compose the independently certified MHV pole and Euclidean finite gates."""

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


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/gate1b_completion_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "gate1b_completion_bundle.json"

STAGE_PATH = "gate1b-completion/dag/stage_spec.json"
INPUT_PATH = "gate1b-completion/dag/input_evidence.json"
CERTIFICATE_PATH = "gate1b-completion/certificates/Gate1bCompletionCertificate.json"

STAGE_TYPE = "Gate1bCompletionStageSpec"
INPUT_TYPE = "Gate1bCompletionInputEvidence"
CERTIFICATE_TYPE = "Gate1bCompletionCertificate"
STATUS = "GATE1B_MHV_POLE_SCHEME_AND_EUCLIDEAN_FINITE_VERIFIED"


class Gate1bCompletionError(ValueError):
    """Raised when the two upstream gates cannot be composed."""


@dataclass(frozen=True)
class Gate1bCompletionVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    status: str
    gate1b_complete: bool
    gate1_complete: bool


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise Gate1bCompletionError(f"{label} must be a mapping")
    return value


def _hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Gate1bCompletionError(f"{label} must be a lowercase SHA-256")
    return value


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(parsed, Mapping):
        raise Gate1bCompletionError("Gate1b completion StageSpec must be a mapping")
    spec = json.loads(canonical_json_bytes(dict(parsed)).decode("utf-8"))
    validate_stage_spec(spec)
    return spec


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    if set(spec) != {"schema_version", "stage_id", "upstream", "acceptance", "claim_boundary"}:
        raise Gate1bCompletionError("Gate1b completion StageSpec schema changed")
    if spec["schema_version"] != 1 or spec["stage_id"] != "5pt-gate1b-mhv-completion-v1":
        raise Gate1bCompletionError("unexpected Gate1b completion identity")
    upstream = _mapping(spec["upstream"], "upstream")
    if set(upstream) != {
        "pole_scheme",
        "euclidean_finite",
        "shared_formula_coefficient_sha256",
        "shared_symbolic_kira_table_sha256",
        "shared_convention_spec_sha256",
    }:
        raise Gate1bCompletionError("Gate1b upstream schema changed")
    expected_stage_keys = {
        "manifest_path",
        "manifest_sha256",
        "spec_sha256",
        "certificate_path",
        "certificate_sha256",
        "prediction_sha256",
        "target_snapshot_sha256",
    }
    for name in ("pole_scheme", "euclidean_finite"):
        record = _mapping(upstream[name], f"upstream.{name}")
        if set(record) != expected_stage_keys:
            raise Gate1bCompletionError(f"upstream.{name} schema changed")
        for key in expected_stage_keys - {"manifest_path", "certificate_path"}:
            _hash(record[key], f"upstream.{name}.{key}")
    for key in (
        "shared_formula_coefficient_sha256",
        "shared_symbolic_kira_table_sha256",
        "shared_convention_spec_sha256",
    ):
        _hash(upstream[key], f"upstream.{key}")
    acceptance = _mapping(spec["acceptance"], "acceptance")
    if acceptance.get("helicity_class") != "adjacent_MHV_--+++" or any(
        value is not True for key, value in acceptance.items() if key != "helicity_class"
    ):
        raise Gate1bCompletionError("every Gate1b acceptance condition must remain enabled")
    boundary = _mapping(spec["claim_boundary"], "claim_boundary")
    expected_boundary = {
        "gate1b_complete": True,
        "gate1a_complete": False,
        "gate1_complete": False,
        "function_level_MHV_finite_reconstruction_complete": False,
        "non_Euclidean_branch_complete": False,
        "exact_in_epsilon_amplitude_complete": False,
        "general_ansatz_complete": False,
        "phase2_authorized_by_this_certificate_alone": False,
    }
    if dict(boundary) != expected_boundary:
        raise Gate1bCompletionError("Gate1b completion claim boundary changed")


def _resolve(relative_path: str) -> Path:
    path = (ROOT / relative_path).resolve()
    if ROOT not in path.parents:
        raise Gate1bCompletionError("upstream path escapes the repository")
    return path


def _load_bound_artifact(record: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest_path = _resolve(str(record["manifest_path"]))
    manifest = read_artifact(
        manifest_path, expected_content_hash=str(record["manifest_sha256"])
    )
    verify_bundle_manifest(manifest_path, bundle_root=manifest_path.parent)
    certificate = read_artifact(
        _resolve(str(record["certificate_path"])),
        expected_content_hash=str(record["certificate_sha256"]),
    )
    if manifest["spec_hash"] != record["spec_sha256"] or certificate["spec_hash"] != record["spec_sha256"]:
        raise Gate1bCompletionError("upstream spec binding changed")
    return manifest, certificate


def _input_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    upstream = spec["upstream"]
    pole_manifest, pole_certificate = _load_bound_artifact(upstream["pole_scheme"])
    finite_manifest, finite_certificate = _load_bound_artifact(upstream["euclidean_finite"])
    pole = pole_certificate["payload"]
    finite = finite_certificate["payload"]

    if pole.get("status") != "MHV_TEN_POINT_POLE_SCHEME_GATE_VERIFIED":
        raise Gate1bCompletionError("MHV pole/scheme status is not verified")
    pole_acceptance = _mapping(pole.get("acceptance"), "pole acceptance")
    if not pole_acceptance or any(value is not True for value in pole_acceptance.values()):
        raise Gate1bCompletionError("an MHV pole/scheme acceptance condition failed")
    pole_boundary = _mapping(pole.get("claim_boundary"), "pole claim boundary")
    if (
        pole_boundary.get("mhv_pole_gate_complete") is not True
        or pole_boundary.get("scheme_bridge_complete_at_poles_and_FDH_HV_finite_difference") is not True
        or pole_boundary.get("Euclidean_finite_smoke_complete") is not False
        or pole_boundary.get("gate1b_complete") is not False
    ):
        raise Gate1bCompletionError("MHV pole/scheme boundary changed")
    comparisons = pole.get("ten_point_comparisons")
    if not isinstance(comparisons, list) or len(comparisons) != 10 or not all(
        record.get("all_residuals_zero") is True for record in comparisons
    ):
        raise Gate1bCompletionError("the ten MHV pole comparisons are incomplete")
    pole_lineage = _mapping(pole.get("lineage"), "pole lineage")
    if pole_lineage.get("pre_target_prediction_sha256") != upstream["pole_scheme"]["prediction_sha256"]:
        raise Gate1bCompletionError("pole prediction hash changed")
    if pole_lineage.get("post_audit_target_snapshot_sha256") != upstream["pole_scheme"]["target_snapshot_sha256"]:
        raise Gate1bCompletionError("pole target snapshot hash changed")

    if finite.get("status") != "GATE1B_EUCLIDEAN_FINITE_SMOKE_VERIFIED":
        raise Gate1bCompletionError("Euclidean finite status is not verified")
    finite_boundary = _mapping(finite.get("claim_boundary"), "finite claim boundary")
    if (
        finite_boundary.get("euclidean_finite_smoke_complete") is not True
        or finite_boundary.get("gate1b_complete") is not False
        or finite.get("crt_prime_count") != 8
        or finite.get("fresh_prime_component_holdout_count") != 25
        or finite.get("coefficient_count") != 25
        or finite.get("full_472_c0_c1_inventory_at_every_prime") is not True
        or finite.get("p5_valuation_at_least_one_at_every_prime") is not True
        or finite.get("qcdloop_quadruple_and_double_evaluated") is not True
    ):
        raise Gate1bCompletionError("Euclidean finite acceptance evidence changed")
    comparison = _mapping(
        finite.get("post_freeze_target_comparison"), "finite target comparison"
    )
    if not all(
        comparison.get(key) is True
        for key in ("passed", "quadruple_passed", "double_independent_holdout_passed")
    ):
        raise Gate1bCompletionError("Euclidean finite target comparison failed")
    if finite.get("prediction_content_sha256") != upstream["euclidean_finite"]["prediction_sha256"]:
        raise Gate1bCompletionError("finite prediction hash changed")
    if finite.get("target_snapshot_content_sha256") != upstream["euclidean_finite"]["target_snapshot_sha256"]:
        raise Gate1bCompletionError("finite target snapshot hash changed")

    finite_input = read_artifact(
        DEFAULT_ARTIFACT_ROOT / "gate1b-euclidean-finite-smoke/dag/input_evidence.json"
    )["payload"]["upstream_artifacts"]
    shared = {
        "formula_coefficient_sha256": finite_input["formula_coefficient_sha256"],
        "symbolic_kira_table_sha256": finite_input["symbolic_reduction_table_sha256"],
        "convention_spec_sha256": finite_input["convention_canonical_sha256"],
    }
    expected_shared = {
        "formula_coefficient_sha256": upstream["shared_formula_coefficient_sha256"],
        "symbolic_kira_table_sha256": upstream["shared_symbolic_kira_table_sha256"],
        "convention_spec_sha256": upstream["shared_convention_spec_sha256"],
    }
    if shared != expected_shared:
        raise Gate1bCompletionError("Euclidean finite lineage differs from the Gate1b binding")
    if (
        pole_lineage.get("symbolic_kira_table_sha256") != shared["symbolic_kira_table_sha256"]
        or pole_lineage.get("convention_spec_sha256") != shared["convention_spec_sha256"]
    ):
        raise Gate1bCompletionError("pole and finite stages do not share reduction/conventions")

    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "upstream_manifests": {
            "pole_scheme": pole_manifest["content_hash"],
            "euclidean_finite": finite_manifest["content_hash"],
        },
        "upstream_certificates": {
            "pole_scheme": pole_certificate["content_hash"],
            "euclidean_finite": finite_certificate["content_hash"],
        },
        "shared_lineage": shared,
        "pole_scheme_summary": {
            "point_count": len(comparisons),
            "all_residuals_zero": True,
            "acceptance_sha256": canonical_json_hash(dict(pole_acceptance)),
            "comparison_manifest_sha256": pole["ten_point_comparisons_sha256"],
        },
        "euclidean_finite_summary": {
            "point_id": "bdk-adjacent-mhv-euclidean-q1",
            "crt_prime_count": finite["crt_prime_count"],
            "fresh_prime_component_holdout_count": finite[
                "fresh_prime_component_holdout_count"
            ],
            "quadruple_absolute_error": comparison["quadruple_absolute_error"],
            "quadruple_relative_error": comparison["quadruple_relative_error"],
            "double_relative_error": comparison["double_relative_error"],
            "comparison_passed": True,
        },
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
    certificate_payload = {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": STATUS,
        "lineage": {
            "input_evidence_sha256": evidence["content_hash"],
            "pole_scheme_certificate_sha256": evidence["payload"][
                "upstream_certificates"
            ]["pole_scheme"],
            "euclidean_finite_certificate_sha256": evidence["payload"][
                "upstream_certificates"
            ]["euclidean_finite"],
            **evidence["payload"]["shared_lineage"],
        },
        "acceptance": {
            "ten_point_MHV_poles_and_scheme_complete": True,
            "Euclidean_exact_rational_point_complete": True,
            "eight_prime_CRT_plus_fresh_prime_holdout_complete": True,
            "QCDLoop_quadruple_and_double_complete": True,
            "post_freeze_BDK_finite_comparison_complete": True,
            "same_formula_reduction_convention_lineage": True,
        },
        "claim_boundary": dict(spec["claim_boundary"]),
        "next_gate_condition": "Gate1a completion certificate is still required",
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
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
        metadata={"stage_id": "5pt-gate1b-mhv-completion-v1"},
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
) -> Gate1bCompletionVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    actual = {path: read_artifact(root / path) for path in expected_artifacts}
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise Gate1bCompletionError("Gate1b completion manifest differs from regeneration")
    for path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[path]) != canonical_json_bytes(expected):
            raise Gate1bCompletionError(f"{path} differs from regeneration")
    certificate = actual[CERTIFICATE_PATH]
    return Gate1bCompletionVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        status=certificate["payload"]["status"],
        gate1b_complete=certificate["payload"]["claim_boundary"]["gate1b_complete"],
        gate1_complete=certificate["payload"]["claim_boundary"]["gate1_complete"],
    )


__all__ = [
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "Gate1bCompletionError",
    "Gate1bCompletionVerification",
    "STATUS",
    "build_bundle",
    "build_bundle_artifacts",
    "load_stage_spec",
    "validate_stage_spec",
    "verify_bundle",
    "write_bundle",
]
