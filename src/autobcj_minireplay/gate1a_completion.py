"""Compose the bounded all-plus rational evidence into Gate 1a.

This stage is intentionally a composition certificate.  It does not rerun the
expensive multi-prime calculation, but it verifies the complete upstream bundle,
recomputes every selected artifact hash, checks the answer-blind pre-target DAG,
and re-audits the independent ten-point Path A/B and single-prime anchors.

The authorization is restricted to the predeclared bounded C5 function class.
In particular, this module never promotes that test class to a general locality
or unbounded rational-function theorem.
"""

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
DEFAULT_SPEC_PATH = ROOT / "specs/gate1a_completion_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "gate1a_completion_bundle.json"

STAGE_PATH = "gate1a-completion/dag/stage_spec.json"
INPUT_PATH = "gate1a-completion/dag/input_evidence.json"
CERTIFICATE_PATH = "gate1a-completion/certificates/Gate1aCompletionCertificate.json"

STAGE_TYPE = "Gate1aCompletionStageSpec"
INPUT_TYPE = "Gate1aCompletionInputEvidence"
CERTIFICATE_TYPE = "Gate1aCompletionCertificate"
STATUS = "GATE1A_ALL_PLUS_RATIONAL_VERIFIED_WITHIN_DECLARED_BOUNDED_FUNCTION_CLASS"
MULTI_STATUS = (
    "ALL_PLUS_C5_MULTI_PRIME_Q_LIFT_VERIFIED_WITHIN_DECLARED_BOUNDED_FUNCTION_CLASS"
)
PRETARGET_STATUS = "ALL_PLUS_C5_MULTI_PRIME_Q_LIFT_VALIDATED_TARGET_UNREAD"


class Gate1aCompletionError(ValueError):
    """Raised when the bounded Gate 1a evidence cannot be composed."""


@dataclass(frozen=True)
class Gate1aCompletionVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    status: str
    function_class_id: str
    gate1a_complete_within_class: bool
    global_unconditional_gate1a_complete: bool
    gate1_complete: bool


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise Gate1aCompletionError(f"{label} must be a mapping")
    return value


def _hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Gate1aCompletionError(f"{label} must be a lowercase SHA-256")
    return value


def _resolve(relative_path: str) -> Path:
    path = (ROOT / relative_path).resolve()
    if ROOT not in path.parents:
        raise Gate1aCompletionError("upstream path escapes the repository")
    return path


def _artifact_member_path(repository_path: str) -> str:
    path = Path(repository_path)
    try:
        return path.relative_to("artifacts").as_posix()
    except ValueError as exc:
        raise Gate1aCompletionError(
            f"bundle artifact is not below artifacts/: {repository_path}"
        ) from exc


def _read_bound_artifact(
    record: Mapping[str, Any], path_key: str, hash_key: str, spec_hash: str
) -> dict[str, Any]:
    artifact = read_artifact(
        _resolve(str(record[path_key])), expected_content_hash=str(record[hash_key])
    )
    if artifact["spec_hash"] != spec_hash:
        raise Gate1aCompletionError(f"{path_key} has a different StageSpec")
    return artifact


def _assert_manifest_members(
    manifest: Mapping[str, Any], record: Mapping[str, Any], bindings: tuple[tuple[str, str], ...]
) -> None:
    members = {
        member["path"]: member["content_hash"]
        for member in manifest["payload"]["members"]
    }
    for path_key, hash_key in bindings:
        logical_path = _artifact_member_path(str(record[path_key]))
        if members.get(logical_path) != record[hash_key]:
            raise Gate1aCompletionError(
                f"upstream manifest does not bind {record[path_key]}"
            )


def _collect_key(value: Any, key: str) -> list[Any]:
    found: list[Any] = []
    if isinstance(value, Mapping):
        if key in value:
            found.append(value[key])
        for child in value.values():
            found.extend(_collect_key(child, key))
    elif isinstance(value, list):
        for child in value:
            found.extend(_collect_key(child, key))
    return found


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(parsed, Mapping):
        raise Gate1aCompletionError("Gate1a completion StageSpec must be a mapping")
    spec = json.loads(canonical_json_bytes(dict(parsed)).decode("utf-8"))
    validate_stage_spec(spec)
    return spec


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    if set(spec) != {
        "schema_version",
        "stage_id",
        "upstream",
        "bounded_function_class",
        "acceptance",
        "claim_boundary",
    }:
        raise Gate1aCompletionError("Gate1a completion StageSpec schema changed")
    if spec["schema_version"] != 1 or spec["stage_id"] != (
        "5pt-gate1a-all-plus-rational-completion-v1"
    ):
        raise Gate1aCompletionError("unexpected Gate1a completion identity")

    upstream = _mapping(spec["upstream"], "upstream")
    if set(upstream) != {
        "multi_prime_Q_lift",
        "path_B_10pt",
        "single_prime_C5",
        "shared_lineage",
    }:
        raise Gate1aCompletionError("Gate1a upstream schema changed")
    multi = _mapping(upstream["multi_prime_Q_lift"], "upstream.multi_prime_Q_lift")
    multi_keys = {
        "manifest_path",
        "manifest_sha256",
        "spec_sha256",
        "input_evidence_path",
        "input_evidence_sha256",
        "final_certificate_path",
        "final_certificate_sha256",
        "pretarget_certificate_path",
        "pretarget_certificate_sha256",
        "training_path",
        "training_sha256",
        "holdout_path",
        "holdout_sha256",
        "CRT_path",
        "CRT_sha256",
        "validation_path",
        "validation_sha256",
        "post_audit_target_path",
        "post_audit_target_sha256",
    }
    if set(multi) != multi_keys:
        raise Gate1aCompletionError("multi-prime binding schema changed")
    for key in multi_keys - {
        "manifest_path",
        "input_evidence_path",
        "final_certificate_path",
        "pretarget_certificate_path",
        "training_path",
        "holdout_path",
        "CRT_path",
        "validation_path",
        "post_audit_target_path",
    }:
        _hash(multi[key], f"multi_prime_Q_lift.{key}")

    path_b = _mapping(upstream["path_B_10pt"], "upstream.path_B_10pt")
    single = _mapping(upstream["single_prime_C5"], "upstream.single_prime_C5")
    if set(path_b) != {"certificate_path", "certificate_sha256", "spec_sha256"}:
        raise Gate1aCompletionError("Path B binding schema changed")
    single_keys = {
        "manifest_path",
        "manifest_sha256",
        "spec_sha256",
        "final_certificate_path",
        "final_certificate_sha256",
        "pretarget_certificate_path",
        "pretarget_certificate_sha256",
        "target_snapshot_path",
        "target_snapshot_sha256",
    }
    if set(single) != single_keys:
        raise Gate1aCompletionError("single-prime binding schema changed")
    for record, ignored in (
        (path_b, {"certificate_path"}),
        (
            single,
            {
                "manifest_path",
                "final_certificate_path",
                "pretarget_certificate_path",
                "target_snapshot_path",
            },
        ),
    ):
        for key in set(record) - ignored:
            _hash(record[key], key)

    shared = _mapping(upstream["shared_lineage"], "upstream.shared_lineage")
    if set(shared) != {
        "formula_coefficient_sha256",
        "symbolic_kira_table_sha256",
        "convention_spec_sha256",
        "graph_color_assembly_certificate_path",
        "graph_color_assembly_certificate_sha256",
    }:
        raise Gate1aCompletionError("shared lineage schema changed")
    for key, value in shared.items():
        if key != "graph_color_assembly_certificate_path":
            _hash(value, f"shared_lineage.{key}")

    bounded = _mapping(spec["bounded_function_class"], "bounded_function_class")
    if (
        bounded.get("class_id")
        != "C5_dimension_four_PT_stripped_no_extra_Mandelstam_denominator_bound_1e6"
        or bounded.get("role") != "predeclared_Gate_test_function_class"
        or bounded.get("assumptions_promoted_to_general_locality_theorem") is not False
        or len(bounded.get("assumptions", ())) != 5
    ):
        raise Gate1aCompletionError("bounded function class changed")

    acceptance = _mapping(spec["acceptance"], "acceptance")
    if not acceptance or any(value is not True for value in acceptance.values()):
        raise Gate1aCompletionError("every Gate1a acceptance condition must remain enabled")
    boundary = _mapping(spec["claim_boundary"], "claim_boundary")
    expected_boundary = {
        "gate1a_complete_within_declared_bounded_function_class": True,
        "global_unconditional_gate1a_complete": False,
        "gate1b_complete": False,
        "gate1_complete": False,
        "phase2_authorized_by_this_certificate_alone": False,
        "no_extra_denominator_assumption_proved_generally": False,
        "general_locality_theorem": False,
        "unbounded_Q_function_class_complete": False,
        "general_ansatz_complete": False,
    }
    if dict(boundary) != expected_boundary:
        raise Gate1aCompletionError("Gate1a completion claim boundary changed")


def _load_multi_prime(spec: Mapping[str, Any]) -> dict[str, Any]:
    record = spec["upstream"]["multi_prime_Q_lift"]
    manifest_path = _resolve(record["manifest_path"])
    verify_bundle_manifest(
        manifest_path,
        bundle_root=manifest_path.parent,
        expected_manifest_hash=record["manifest_sha256"],
    )
    manifest = read_artifact(
        manifest_path, expected_content_hash=record["manifest_sha256"]
    )
    selected = {
        "input": _read_bound_artifact(
            record, "input_evidence_path", "input_evidence_sha256", record["spec_sha256"]
        ),
        "final": _read_bound_artifact(
            record, "final_certificate_path", "final_certificate_sha256", record["spec_sha256"]
        ),
        "pretarget": _read_bound_artifact(
            record,
            "pretarget_certificate_path",
            "pretarget_certificate_sha256",
            record["spec_sha256"],
        ),
        "training": _read_bound_artifact(
            record, "training_path", "training_sha256", record["spec_sha256"]
        ),
        "holdout": _read_bound_artifact(
            record, "holdout_path", "holdout_sha256", record["spec_sha256"]
        ),
        "crt": _read_bound_artifact(record, "CRT_path", "CRT_sha256", record["spec_sha256"]),
        "validation": _read_bound_artifact(
            record, "validation_path", "validation_sha256", record["spec_sha256"]
        ),
        "post": _read_bound_artifact(
            record,
            "post_audit_target_path",
            "post_audit_target_sha256",
            record["spec_sha256"],
        ),
    }
    expected_types = {
        "input": "AllPlusC5MultiPrimeInputEvidence",
        "final": "AllPlusC5MultiPrimeFinalCertificate",
        "pretarget": "AllPlusC5MultiPrimePreTargetCertificate",
        "training": "AllPlusC5ReconstructionTrainingSolutions",
        "holdout": "AllPlusC5ReconstructionSealedHoldouts",
        "crt": "AllPlusC5CRTQLift",
        "validation": "AllPlusC5ValidationPrimeAudit",
        "post": "AllPlusC5NewPointPostAuditTarget",
    }
    if any(selected[key]["artifact_type"] != value for key, value in expected_types.items()):
        raise Gate1aCompletionError("multi-prime artifact type changed")
    _assert_manifest_members(
        manifest,
        record,
        (
            ("input_evidence_path", "input_evidence_sha256"),
            ("final_certificate_path", "final_certificate_sha256"),
            ("pretarget_certificate_path", "pretarget_certificate_sha256"),
            ("training_path", "training_sha256"),
            ("holdout_path", "holdout_sha256"),
            ("CRT_path", "CRT_sha256"),
            ("validation_path", "validation_sha256"),
            ("post_audit_target_path", "post_audit_target_sha256"),
        ),
    )

    final = selected["final"]["payload"]
    pretarget = selected["pretarget"]["payload"]
    crt = selected["crt"]["payload"]
    validation = selected["validation"]["payload"]
    post = selected["post"]["payload"]
    if final.get("status") != MULTI_STATUS or pretarget.get("status") != PRETARGET_STATUS:
        raise Gate1aCompletionError("multi-prime status changed")
    lineage = _mapping(final.get("lineage"), "multi final lineage")
    expected_lineage = {
        "input_evidence_sha256": record["input_evidence_sha256"],
        "training_solutions_sha256": record["training_sha256"],
        "sealed_holdouts_sha256": record["holdout_sha256"],
        "CRT_Q_lift_sha256": record["CRT_sha256"],
        "validation_prime_audit_sha256": record["validation_sha256"],
        "pretarget_certificate_sha256": record["pretarget_certificate_sha256"],
        "post_audit_sha256": record["post_audit_target_sha256"],
    }
    if any(lineage.get(key) != value for key, value in expected_lineage.items()):
        raise Gate1aCompletionError("multi-prime final lineage changed")
    if (
        selected["holdout"]["upstream_hashes"] != [record["training_sha256"]]
        or selected["crt"]["upstream_hashes"] != [record["holdout_sha256"]]
        or selected["pretarget"]["upstream_hashes"] != [record["validation_sha256"]]
        or selected["post"]["upstream_hashes"] != [record["pretarget_certificate_sha256"]]
        or selected["final"]["upstream_hashes"] != [record["post_audit_target_sha256"]]
    ):
        raise Gate1aCompletionError("pretarget/target/final DAG ordering changed")

    blind = _mapping(pretarget.get("answer_blind_freeze"), "answer blind freeze")
    false_blind = {
        "post_audit_target_anchor_file_read",
        "post_audit_target_function_imported",
        "production_workers_consumed_known_answer",
    }
    if any(blind.get(key) is not False for key in false_blind) or any(
        value is not True for key, value in blind.items() if key not in false_blind
    ):
        raise Gate1aCompletionError("pretarget answer-blind freeze changed")
    if pretarget.get("bounded_function_class") != spec["bounded_function_class"]:
        raise Gate1aCompletionError("pretarget bounded function class changed")
    for boundary in (
        pretarget.get("claim_boundary"),
        final.get("claim_boundary"),
    ):
        boundary = _mapping(boundary, "multi-prime claim boundary")
        if (
            boundary.get("general_locality_theorem") is not False
            or boundary.get("unbounded_Q_function_class_complete") is not False
            or boundary.get("global_unconditional_gate1a_complete") is not False
            or boundary.get("gate1_complete") is not False
        ):
            raise Gate1aCompletionError("multi-prime theorem boundary was promoted")

    if (
        crt.get("status") != "THREE_PRIME_CRT_BOUNDED_Q_LIFT_VERIFIED"
        or crt.get("CRT_prime_order") != [1000033, 1000121, 1100009]
        or crt.get("validation_primes_excluded") != [2000081, 3000017]
        or crt.get("strict_uniqueness_inequality_2AB_less_than_M") is not True
        or crt.get("all_three_prime_congruences_passed") is not True
        or crt.get("validation_primes_participated_in_CRT_or_solve") is not False
        or crt.get("known_answer_consumed") is not False
        or len(crt.get("coefficient_records", ())) != 4
        or not all(
            item.get("within_declared_bounds") is True
            and all(audit.get("residual_mod_prime") == 0 for audit in item["prime_congruence_audits"])
            for item in crt["coefficient_records"]
        )
    ):
        raise Gate1aCompletionError("three-prime CRT audit changed")
    if (
        validation.get("status")
        != "TWO_DISJOINT_VALIDATION_PRIMES_BLINDLY_VERIFY_Q_LIFT"
        or validation.get("validation_prime_order") != [2000081, 3000017]
        or validation.get("point_count") != 20
        or validation.get("all_Q_function_residuals_zero") is not True
        or validation.get("all_Q_coefficient_reductions_verified") is not True
        or validation.get("validation_primes_participated_in_CRT_or_solve") is not False
        or validation.get("known_answer_consumed") is not False
    ):
        raise Gate1aCompletionError("independent validation-prime audit changed")
    read_order = _mapping(post.get("read_order_proof"), "target read order")
    if (
        post.get("status") != "FORTY_NEW_POINT_LOCAL_IMPORT_TARGET_POST_AUDIT_VERIFIED"
        or post.get("comparison_count") != 40
        or post.get("all_residuals_zero") is not True
        or post.get("target_used_for_prediction_reconstruction_CRT_or_validation") is not False
        or read_order.get("pretarget_certificate_sha256")
        != record["pretarget_certificate_sha256"]
        or any(value is not True for key, value in read_order.items() if key != "pretarget_certificate_sha256")
    ):
        raise Gate1aCompletionError("post-audit target lineage changed")
    authorization = _mapping(final.get("authorization"), "multi authorization")
    if (
        authorization.get("gate1a_criteria_satisfied_within_declared_bounded_class")
        is not True
        or authorization.get("global_unconditional_gate1a_complete") is not False
        or authorization.get("gate1_complete") is not False
    ):
        raise Gate1aCompletionError("multi-prime authorization changed")
    return {"manifest": manifest, **selected}


def _load_single_prime(spec: Mapping[str, Any]) -> dict[str, Any]:
    record = spec["upstream"]["single_prime_C5"]
    manifest_path = _resolve(record["manifest_path"])
    verify_bundle_manifest(
        manifest_path,
        bundle_root=manifest_path.parent,
        expected_manifest_hash=record["manifest_sha256"],
    )
    manifest = read_artifact(manifest_path, expected_content_hash=record["manifest_sha256"])
    final = _read_bound_artifact(
        record, "final_certificate_path", "final_certificate_sha256", record["spec_sha256"]
    )
    pretarget = _read_bound_artifact(
        record,
        "pretarget_certificate_path",
        "pretarget_certificate_sha256",
        record["spec_sha256"],
    )
    target = _read_bound_artifact(
        record, "target_snapshot_path", "target_snapshot_sha256", record["spec_sha256"]
    )
    _assert_manifest_members(
        manifest,
        record,
        (
            ("final_certificate_path", "final_certificate_sha256"),
            ("pretarget_certificate_path", "pretarget_certificate_sha256"),
            ("target_snapshot_path", "target_snapshot_sha256"),
        ),
    )
    payload = final["payload"]
    blind = pretarget["payload"].get("answer_blind_freeze", {})
    comparisons = payload.get("post_audit_comparisons", [])
    if (
        final["artifact_type"] != "AllPlusTenPointC5FinalCertificate"
        or pretarget["artifact_type"] != "AllPlusTenPointC5PreTargetCertificate"
        or payload.get("status")
        != "ALL_PLUS_TEN_POINT_C5_GF_RECONSTRUCTION_HOLDOUT_TARGET_VERIFIED"
        or payload.get("lineage", {}).get("pretarget_certificate_sha256")
        != record["pretarget_certificate_sha256"]
        or payload.get("lineage", {}).get("target_snapshot_sha256")
        != record["target_snapshot_sha256"]
        or len(comparisons) != 10
        or any(item.get("residual_mod_prime") != 0 for item in comparisons)
        or blind.get("post_audit_target_read") is not False
        or blind.get("known_coefficient_read") is not False
        or blind.get("production_module_imports_known_answer") is not False
    ):
        raise Gate1aCompletionError("single-prime C5 anchor changed")
    return {"manifest": manifest, "final": final, "pretarget": pretarget, "target": target}


def _load_path_b(spec: Mapping[str, Any]) -> dict[str, Any]:
    record = spec["upstream"]["path_B_10pt"]
    certificate = _read_bound_artifact(
        record, "certificate_path", "certificate_sha256", record["spec_sha256"]
    )
    payload = certificate["payload"]
    comparisons = payload.get("path_A_path_B_comparisons", [])
    component_count = sum(len(item.get("component_comparisons", ())) for item in comparisons)
    if (
        certificate["artifact_type"] != "PathAPathBRegularIBPAgreementCertificate"
        or payload.get("status")
        != "PATH_A_B_AGREE_REGULAR_IBP_QUOTIENT_EXTERNAL_GRAPH_BUBBLE_BLOCKED"
        or len(comparisons) != 10
        or component_count != 110
        or any(item.get("vectors_equal_componentwise") is not True for item in comparisons)
        or any(
            component.get("canonical_GFp_of_d_payload_equal") is not True
            for item in comparisons
            for component in item["component_comparisons"]
        )
        or payload.get("cut_extraction_summary", {}).get("all_cut_matrices_full_rank")
        is not True
        or payload.get("cut_extraction_summary", {}).get("all_holdouts_passed")
        is not True
    ):
        raise Gate1aCompletionError("ten-point Path A/B anchor changed")
    return certificate


def _exact_residual_policy(
    multi: Mapping[str, Any], single: Mapping[str, Any]
) -> dict[str, Any]:
    """Audit the plan's absolute/relative criterion in exact finite fields.

    A relative residual is asserted only for nonzero target residues.  A zero
    target would be judged by the exact absolute residual alone; the current
    frozen data happen to have no such targets.
    """

    answer_blind_records: list[tuple[int, int]] = []
    for solution in multi["training"]["payload"]["solutions"]:
        rows = solution["training_rows"]
        residuals = solution["training_residuals_mod_prime"]
        answer_blind_records.extend(
            (int(residual), int(row["PT_stripped_finite_value_mod_prime"]))
            for row, residual in zip(rows, residuals)
        )
    for audit in multi["holdout"]["payload"]["audits"]:
        answer_blind_records.extend(
            (
                int(comparison["residual_mod_prime"]),
                int(comparison["observed_PT_stripped_mod_prime"]),
            )
            for comparison in audit["comparisons"]
        )
    for audit in multi["validation"]["payload"]["prime_audits"]:
        answer_blind_records.extend(
            (
                int(comparison["function_residual_mod_prime"]),
                int(comparison["NLO_observed_PT_stripped_mod_prime"]),
            )
            for comparison in audit["comparisons"]
        )
    prior_posttarget_records = [
        (
            int(comparison["residual_mod_prime"]),
            int(comparison["post_audit_target_mod_prime"]),
        )
        for comparison in single["final"]["payload"]["post_audit_comparisons"]
    ]
    new_posttarget_records = [
        (
            int(comparison["residual_mod_prime"]),
            int(comparison["local_import_target_mod_prime"]),
        )
        for comparison in multi["post"]["payload"]["comparisons"]
    ]
    if (
        len(answer_blind_records) != 50
        or len(prior_posttarget_records) != 10
        or len(new_posttarget_records) != 40
    ):
        raise Gate1aCompletionError(
            "the declared 50 blind + 10 prior-target + 40 new-target inventory changed"
        )
    records = answer_blind_records + prior_posttarget_records + new_posttarget_records
    if any(residual != 0 for residual, _target in records):
        raise Gate1aCompletionError("an exact absolute residual is nonzero")
    nonzero = sum(target != 0 for _residual, target in records)
    zero = len(records) - nonzero
    # The frozen inventory proves all targets nonzero.  Retain an explicit
    # absolute-only rule so future zero targets cannot make a relative test ill-defined.
    if nonzero != 100 or zero != 0:
        raise Gate1aCompletionError("a frozen comparison target residue became zero")
    return {
        "field_semantics": "exact_finite_field_residuals_not_floating_point_errors",
        "answer_blind_exact_comparison_count": len(answer_blind_records),
        "prior_posttarget_anchor_exact_comparison_count": len(
            prior_posttarget_records
        ),
        "new_posttarget_exact_comparison_count": len(new_posttarget_records),
        "total_exact_comparison_count": len(records),
        "nonzero_target_residue_count": nonzero,
        "zero_target_residue_count": zero,
        "exact_absolute_residual_zero": True,
        "exact_relative_residual_zero_on_nonzero_targets": True,
        "zero_target_guard": "use_exact_absolute_residual_only",
        "zero_target_absolute_only_guard_enabled": True,
        "floating_point_absolute_error_claimed": False,
        "floating_point_relative_error_claimed": False,
    }


def _input_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    multi = _load_multi_prime(spec)
    single = _load_single_prime(spec)
    path_b = _load_path_b(spec)
    upstream = spec["upstream"]
    shared = upstream["shared_lineage"]

    multi_input = multi["input"]["payload"]
    input_lineage = _mapping(
        multi_input.get("upstream_artifact_lineage"), "multi input lineage"
    )
    path_b_lineage = _mapping(path_b["payload"].get("lineage"), "Path B lineage")
    if (
        multi_input.get("conventions_canonical_sha256")
        != shared["convention_spec_sha256"]
        or input_lineage.get("symbolic_reduction_table")
        != shared["symbolic_kira_table_sha256"]
        or input_lineage.get("graph_color_assembly")
        != shared["graph_color_assembly_certificate_sha256"]
        or path_b_lineage.get("symbolic_dynamic_kira_table_sha256")
        != shared["symbolic_kira_table_sha256"]
        or path_b_lineage.get("graph_color_assembly_certificate_sha256")
        != shared["graph_color_assembly_certificate_sha256"]
    ):
        raise Gate1aCompletionError("all-plus chains do not share reduction/conventions")
    graph = read_artifact(
        _resolve(shared["graph_color_assembly_certificate_path"]),
        expected_content_hash=shared["graph_color_assembly_certificate_sha256"],
    )
    coefficient_hashes = set(_collect_key(graph["payload"], "coefficient_hash"))
    if coefficient_hashes != {shared["formula_coefficient_sha256"]}:
        raise Gate1aCompletionError("graph assembly formula coefficient binding changed")

    final = multi["final"]["payload"]
    crt = multi["crt"]["payload"]
    residual_policy = _exact_residual_policy(multi, single)
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "upstream_manifests": {
            "multi_prime_Q_lift": multi["manifest"]["content_hash"],
            "single_prime_C5": single["manifest"]["content_hash"],
        },
        "upstream_certificates": {
            "multi_prime_final": multi["final"]["content_hash"],
            "multi_prime_pretarget": multi["pretarget"]["content_hash"],
            "path_B_10pt": path_b["content_hash"],
            "single_prime_C5_final": single["final"]["content_hash"],
            "single_prime_C5_pretarget": single["pretarget"]["content_hash"],
        },
        "shared_lineage": {
            "formula_coefficient_sha256": shared["formula_coefficient_sha256"],
            "symbolic_kira_table_sha256": shared["symbolic_kira_table_sha256"],
            "convention_spec_sha256": shared["convention_spec_sha256"],
            "graph_color_assembly_certificate_sha256": shared[
                "graph_color_assembly_certificate_sha256"
            ],
        },
        "multi_prime_Q_lift_summary": {
            "function_class_id": spec["bounded_function_class"]["class_id"],
            "reconstruction_prime_count": len(final["prime_plan"]["reconstruction_primes"]),
            "validation_prime_count": len(final["prime_plan"]["validation_primes"]),
            "Q_coefficients": crt["Q_coefficients"],
            "CRT_modulus": crt["CRT_modulus"],
            "reconstruction_sealed_holdout_residual_count": final[
                "verification_counts"
            ]["reconstruction_sealed_holdout_residuals"],
            "validation_residual_count": final["verification_counts"][
                "validation_prime_residuals"
            ],
            "post_audit_target_residual_count": final["verification_counts"][
                "final_post_audit_target_residuals"
            ],
            "all_residuals_zero": True,
        },
        "answer_blind_target_lineage": {
            "multi_prime_pretarget_sha256": multi["pretarget"]["content_hash"],
            "multi_prime_post_audit_target_sha256": multi["post"]["content_hash"],
            "single_prime_pretarget_sha256": single["pretarget"]["content_hash"],
            "single_prime_post_audit_target_sha256": single["target"]["content_hash"],
            "pretarget_nodes_have_no_target_upstream": True,
            "known_answers_not_consumed_by_production_or_solve": True,
        },
        "absolute_and_relative_residual_policy": residual_policy,
        "path_A_B_summary": {
            "point_count": 10,
            "canonical_component_comparison_count": 110,
            "all_components_equal": True,
            "regular_IBP_quotient_only": True,
            "external_graph_bubble_remains_outside_Path_B_claim": True,
        },
        "single_prime_anchor_summary": {
            "point_count": 10,
            "post_audit_target_residual_count": 10,
            "all_residuals_zero": True,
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
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": spec["stage_id"],
            "status": STATUS,
            "lineage": {
                "input_evidence_sha256": evidence["content_hash"],
                **evidence["payload"]["upstream_certificates"],
                **evidence["payload"]["shared_lineage"],
            },
            "bounded_function_class": spec["bounded_function_class"],
            "acceptance": {
                "ten_point_Path_A_B_canonical_MI_vectors_equal": True,
                "five_base_points_and_two_parity_sheets_complete": True,
                "three_prime_bounded_CRT_Q_lift_unique": True,
                "two_disjoint_validation_primes_complete": True,
                "absolute_exact_finite_field_residuals_zero": True,
                "relative_exact_finite_field_residuals_zero_on_nonzero_targets": True,
                "zero_target_absolute_only_guard_enabled": True,
                "target_read_only_after_pretarget_freeze": True,
                "single_prime_anchor_bound": True,
                "same_formula_reduction_convention_lineage": True,
            },
            "claim_boundary": dict(spec["claim_boundary"]),
            "next_gate_condition": "Gate1b completion certificate is also required",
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
        metadata={"stage_id": "5pt-gate1a-all-plus-rational-completion-v1"},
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
) -> Gate1aCompletionVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    actual = {path: read_artifact(root / path) for path in expected_artifacts}
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise Gate1aCompletionError("Gate1a completion manifest differs from regeneration")
    for path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[path]) != canonical_json_bytes(expected):
            raise Gate1aCompletionError(f"{path} differs from regeneration")
    certificate = actual[CERTIFICATE_PATH]
    boundary = certificate["payload"]["claim_boundary"]
    return Gate1aCompletionVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        status=certificate["payload"]["status"],
        function_class_id=certificate["payload"]["bounded_function_class"]["class_id"],
        gate1a_complete_within_class=boundary[
            "gate1a_complete_within_declared_bounded_function_class"
        ],
        global_unconditional_gate1a_complete=boundary[
            "global_unconditional_gate1a_complete"
        ],
        gate1_complete=boundary["gate1_complete"],
    )


__all__ = [
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "Gate1aCompletionError",
    "Gate1aCompletionVerification",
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
