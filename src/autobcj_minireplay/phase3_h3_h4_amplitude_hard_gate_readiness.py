"""Answer-blind, read-only readiness audit for the Phase-3 H3/H4 hard gate.

This module deliberately has no amplitude builder, target adapter, scalar
backend call, Kira invocation, or artifact writer.  It verifies the reusable
frozen inputs and reports the exact interfaces still missing between the
31-graph source stream, the promoted 522-row reduction, and complex-valued
master-integral evaluation.
"""

from __future__ import annotations

import ast
from hashlib import sha256
import inspect
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import canonical_json_hash, read_artifact


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_amplitude_hard_gate_readiness_5pt.yaml"
)
STAGE_ID = "5pt-phase3-h3-h4-amplitude-hard-gate-readiness-v1"
BLOCKED_STATUS = (
    "BLOCKED_ON_H3_H4_SOURCE_TO_522_11MI_AND_COMPLEX_MASTER_EVALUATION"
)

BLOCKER_IDS = (
    "H3_H4_FROZEN_POINT_PROFILE_ADAPTER_MISSING",
    "PROMOTION_ROOT_522_CHARACTERISTIC_ZERO_READER_MISSING",
    "COMPLETE_31_GRAPH_522_SOURCE_COEFFICIENT_STREAM_MISSING",
    "GENERIC_COMPLEX_KINEMATICS_MASTER_EVALUATOR_MISSING",
    "SHIFTED_DPLUS2_PENTAGON_EVALUATOR_OR_CERTIFIED_OMISSION_MISSING",
    "CANDIDATE_11MI_FREEZE_RESIDUE_SPURIOUS_AND_BRANCH_ASSEMBLY_PENDING",
)


class Phase3H3H4AmplitudeHardGateReadinessError(RuntimeError):
    """Fail-closed source, lineage, or claim-boundary error."""


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            f"invalid {label} hash"
        )
    return value


def _require_exact_keys(
    value: Any, expected_keys: Sequence[str], label: str
) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected_keys):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            f"{label} keys changed"
        )
    return value


def _require_exact_mapping(
    value: Any, expected: Mapping[str, Any], label: str
) -> Mapping[str, Any]:
    mapping = _require_exact_keys(value, tuple(expected), label)
    if dict(mapping) != dict(expected):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            f"{label} values changed"
        )
    return mapping


def _audit_import_tree(source: str, forbidden_modules: Sequence[str]) -> None:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "readiness source AST is invalid"
        ) from exc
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
        suffix = forbidden.rsplit(".", 1)[-1]
        for module in imported:
            if (
                module == forbidden
                or module.startswith(forbidden + ".")
                or module == suffix
                or module.endswith("." + suffix)
            ):
                raise Phase3H3H4AmplitudeHardGateReadinessError(
                    f"forbidden production import present: {module}"
                )


def _source_audit(spec: Mapping[str, Any]) -> None:
    pins = spec["source_pins"]
    entries = (
        ("module_path", "module_sha256", Path(__file__).resolve(), "module"),
        ("script_path", "script_sha256", None, "script"),
        ("test_path", "test_sha256", None, "test"),
        (
            "documentation_path",
            "documentation_sha256",
            None,
            "documentation",
        ),
        ("artifact_dag_path", "artifact_dag_sha256", None, "artifact DAG"),
        (
            "current_streaming_path",
            "current_streaming_sha256",
            None,
            "current streaming engine",
        ),
        (
            "current_theorem_spec_path",
            "current_theorem_spec_raw_sha256",
            None,
            "current theorem StageSpec",
        ),
        (
            "scalar_adapter_path",
            "scalar_adapter_sha256",
            None,
            "scalar adapter",
        ),
        (
            "qcdloop_adapter_source_path",
            "qcdloop_adapter_source_sha256",
            None,
            "QCDLoop adapter source",
        ),
    )
    for path_key, hash_key, expected_path, label in entries:
        path = (ROOT / pins[path_key]).resolve(strict=True)
        if expected_path is not None and path != expected_path:
            raise Phase3H3H4AmplitudeHardGateReadinessError(
                f"{label} path pin changed"
            )
        expected_hash = pins[hash_key]
        if expected_hash != "DRAFT" and _sha256_file(path) != expected_hash:
            raise Phase3H3H4AmplitudeHardGateReadinessError(
                f"{label} source pin changed"
            )

    forbidden = pins["forbidden_production_imports"]
    module_source = inspect.getsource(inspect.getmodule(_source_audit))
    script_source = (ROOT / pins["script_path"]).read_text(encoding="utf-8")
    _audit_import_tree(module_source, forbidden)
    _audit_import_tree(script_source, forbidden)


def _validate_spec_contract(spec: Mapping[str, Any]) -> None:
    _require_exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "read_boundary",
            "frozen_validation_protocol",
            "prior_mhv_benchmarks",
            "affine_472_profile_evidence",
            "promoted_522_reduction",
            "current_31_graph_pipeline_audit",
            "scalar_master_evaluation",
            "mhv_observable_authorization",
            "minimal_blockers",
            "successor_data_flow",
            "artifact_plan",
            "claim_boundary",
        ),
        "top-level StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "answer_blind_readiness_audit_for_frozen_adjacent_and_nonadjacent_MHV_hard_gate"
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "StageSpec identity/schema changed"
        )
    if spec.get("status") != BLOCKED_STATUS:
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "readiness status changed"
        )
    source_pins = _require_exact_keys(
        spec.get("source_pins"),
        (
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "test_path",
            "test_sha256",
            "documentation_path",
            "documentation_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "current_streaming_path",
            "current_streaming_sha256",
            "current_theorem_spec_path",
            "current_theorem_spec_raw_sha256",
            "scalar_adapter_path",
            "scalar_adapter_sha256",
            "qcdloop_adapter_source_path",
            "qcdloop_adapter_source_sha256",
            "forbidden_production_imports",
        ),
        "source pins",
    )
    if source_pins.get("forbidden_production_imports") != [
        "autobcj_minireplay.bdk_adjacent_mhv_target",
        "autobcj_minireplay.bdk_nonadjacent_mhv_target",
        "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
        "autobcj_minireplay.all_plus_benchmark",
        "autobcj_minireplay.single_minus_bdk_target",
        "autobcj_minireplay.current_formula",
        "autobcj_minireplay.dynamic_kira_reduction",
        "autobcj_minireplay.symbolic_dynamic_kira_reduction",
    ]:
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "forbidden production import registry changed"
        )
    read_boundary = _require_exact_mapping(
        spec.get("read_boundary"),
        {
            "readiness_inspection_only": True,
            "external_target_module_read": False,
            "external_target_value_read": False,
            "external_target_payload_read": False,
            "post_freeze_target_artifact_read": False,
            "q5_pre_target_manifest_read": True,
            "prior_closed_benchmark_certificate_metadata_read": True,
            "candidate_numerator_or_Q_lift_map_read": False,
            "amplitude_or_MI_vector_recomputed": False,
            "Kira_or_IBP_recomputed": False,
            "scalar_backend_executed": False,
            "formal_CAS_written": False,
            "target_first_read_order_preserved": True,
        },
        "read boundary",
    )

    protocol = _require_exact_keys(
        spec.get("frozen_validation_protocol"),
        (
            "selection_artifact_root",
            "selection_spec_sha256",
            "selection_type",
            "selection_sha256",
            "selection_bundle_type",
            "selection_bundle_sha256",
            "selection_clean_type",
            "selection_clean_sha256",
            "complex_base_count",
            "extra_parity_record_count",
            "physical_request_count",
            "no_retry_or_reselection",
            "physical_artifact_root",
            "physical_spec_sha256",
            "physical_type",
            "physical_sha256",
            "physical_clean_type",
            "physical_clean_sha256",
            "physical_materialized_count",
            "kinematic_factor_path_count",
            "Gram_path_count",
            "composition_artifact_root",
            "composition_spec_sha256",
            "composition_type",
            "composition_sha256",
            "composition_clean_type",
            "composition_clean_sha256",
            "physical_point_branch_gate",
            "candidate_MI_frozen",
            "residue_gate_executed",
            "spurious_pole_cancellation_verified",
            "H3_H4_amplitude_finite_gate",
        ),
        "frozen validation protocol",
    )
    expected_protocol = {
        "complex_base_count": 5,
        "extra_parity_record_count": 2,
        "physical_request_count": 5,
        "physical_materialized_count": 5,
        "kinematic_factor_path_count": 75,
        "Gram_path_count": 5,
        "physical_point_branch_gate": True,
        "candidate_MI_frozen": False,
        "residue_gate_executed": False,
        "spurious_pole_cancellation_verified": False,
        "H3_H4_amplitude_finite_gate": False,
    }
    if not isinstance(protocol, Mapping) or any(
        protocol.get(key) != value for key, value in expected_protocol.items()
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "frozen point/path protocol changed"
        )

    prior = _require_exact_keys(
        spec.get("prior_mhv_benchmarks"),
        ("adjacent_gate1b", "nonadjacent_q5", "reuse_boundary"),
        "prior MHV benchmark registry",
    )
    _require_exact_keys(
        prior.get("adjacent_gate1b"),
        (
            "certificate_path",
            "certificate_type",
            "certificate_spec_sha256",
            "certificate_sha256",
            "gate1b_complete",
            "function_level_MHV_finite_reconstruction_complete",
            "non_Euclidean_branch_complete",
        ),
        "adjacent Gate1b binding",
    )
    _require_exact_keys(
        prior.get("nonadjacent_q5"),
        (
            "pre_target_manifest_path",
            "pre_target_manifest_type",
            "pre_target_manifest_spec_sha256",
            "pre_target_manifest_sha256",
            "certificate_path",
            "certificate_type",
            "certificate_spec_sha256",
            "certificate_sha256",
            "point_level_Euclidean_FDH_HV_complete",
            "function_level_reconstruction_complete",
            "non_Euclidean_branch_verified",
            "shifted_pentagon_coefficient_reconstructed_over_Q",
        ),
        "nonadjacent q5 binding",
    )
    _require_exact_mapping(
        prior.get("reuse_boundary"),
        {
            "prior_points_may_not_replace_any_frozen_new_point": True,
            "point_level_precedents_only": True,
            "five_physical_point_hard_gate_discharged": False,
            "H3_H4_function_level_gate_discharged": False,
        },
        "prior benchmark reuse boundary",
    )

    _require_exact_keys(
        spec.get("affine_472_profile_evidence"),
        (
            "artifact_root",
            "spec_sha256",
            "ready_type",
            "ready_sha256",
            "clean_type",
            "clean_sha256",
            "finite_profile_count",
            "includes_H3_and_H4_at_two_primes_and_two_parity_sheets",
            "source_count_per_vector",
            "canonical_shifted_master_count",
            "affine_intercept_and_slope_reduced_to_11_MI_pairs",
            "master_integrals_evaluated",
            "partial_amplitude_assembled",
            "direct_reuse_for_frozen_5_complex_5_physical_2_parity_suite",
        ),
        "affine 472 profile evidence",
    )
    reduction = _require_exact_keys(
        spec.get("promoted_522_reduction"),
        (
            "artifact_root",
            "source_spec_sha256",
            "promotion_spec_sha256",
            "table_type",
            "table_sha256",
            "certificate_type",
            "certificate_sha256",
            "ready_type",
            "ready_sha256",
            "clean_type",
            "clean_sha256",
            "source_count",
            "frozen_472_count",
            "promoted_extension_count",
            "symbolic_zero_count",
            "ordinary_nonzero_count",
            "master_count",
            "output_basis_id",
            "exact_overlap_472_components",
            "exact_all522_components",
            "table_ready_for_read_only_downstream_consumption",
            "H3_H4_characteristic_zero_promotion_root_reader_implemented",
        ),
        "promoted 522 reduction",
    )
    if not isinstance(reduction, Mapping) or any(
        reduction.get(key) != value
        for key, value in {
            "source_count": 522,
            "frozen_472_count": 472,
            "promoted_extension_count": 50,
            "symbolic_zero_count": 296,
            "ordinary_nonzero_count": 226,
            "master_count": 11,
            "exact_overlap_472_components": 5192,
            "exact_all522_components": 5742,
            "table_ready_for_read_only_downstream_consumption": True,
            "H3_H4_characteristic_zero_promotion_root_reader_implemented": False,
        }.items()
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "promoted 522 reduction boundary changed"
        )

    pipeline = _require_exact_keys(
        spec.get("current_31_graph_pipeline_audit"),
        (
            "graph_object",
            "reusable_graph_source_core",
            "current_profile_ids",
            "H3_H4_profile_ids_present",
            "current_Kira_reader_inventory_count",
            "current_Kira_reader_uses_immutable_old_472_path",
            "current_source_union_count",
            "full_522_source_coefficient_stream_present",
            "promoted_50_rows_are_reduction_inventory_not_amplitude_coefficients",
            "direct_extension_to_frozen_H3_H4_hard_gate",
            "required_adapter_contract",
        ),
        "31-graph pipeline audit",
    )
    if not isinstance(pipeline, Mapping) or any(
        pipeline.get(key) != value
        for key, value in {
            "reusable_graph_source_core": True,
            "H3_H4_profile_ids_present": False,
            "current_Kira_reader_inventory_count": 472,
            "current_source_union_count": 472,
            "full_522_source_coefficient_stream_present": False,
            "promoted_50_rows_are_reduction_inventory_not_amplitude_coefficients": True,
            "direct_extension_to_frozen_H3_H4_hard_gate": False,
        }.items()
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "31-graph direct-extension audit changed"
        )
    if pipeline.get("required_adapter_contract") != [
        "add_H3_adjacent_and_H4_nonadjacent_helicity_profiles_without_changing_graph_or_color_order",
        "consume_the_frozen_5_complex_plus_2_extra_parity_plus_5_physical_records_in_declared_order",
        "read_only_load_the_promoted_522_table_and_require_exact_522_coverage_before_reduction",
        "emit_complete_31_graph_522_source_coefficients_and_canonical_11MI_vectors",
        "keep_candidate_freeze_and_all_target_reads_in_separate_processes",
    ]:
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "31-graph adapter contract changed"
        )
    _require_exact_keys(
        spec.get("scalar_master_evaluation"),
        (
            "manifest_path",
            "manifest_type",
            "manifest_spec_sha256",
            "manifest_sha256",
            "certificate_path",
            "certificate_type",
            "certificate_sha256",
            "backend",
            "version",
            "real_invariants_only_in_repository_adapter",
            "topologies",
            "laurent_powers",
            "physical_real_kinematics_plus_i0_supported_for_four_or_fewer_legs",
            "generic_complex_external_invariants_supported",
            "direct_shifted_Dplus2_pentagon_supported",
            "complete_complex_11MI_vector_supported",
        ),
        "scalar master evaluation boundary",
    )
    _require_exact_keys(
        spec.get("mhv_observable_authorization"),
        (
            "artifact_root",
            "spec_sha256",
            "authorization_type",
            "authorization_sha256",
            "clean_type",
            "clean_sha256",
            "scoped_observable",
            "scoped_observable_authorized",
            "additional_numeric_delta_Z_required_or_authorized",
            "explicit_MHV_external_field_delta_Z_decomposition_complete",
            "general_scheme_MHV_physical_amplitude_authorized",
            "hard_gate_action",
        ),
        "MHV observable authorization boundary",
    )

    _require_exact_mapping(
        spec.get("minimal_blockers"),
        {
            "ordered_ids": list(BLOCKER_IDS),
            "blocker_count": len(BLOCKER_IDS),
            "delta_Z_is_not_a_blocker_inside_scoped_amputated_observable": True,
        },
        "minimal blocker set",
    )
    _require_exact_mapping(
        spec.get("successor_data_flow"),
        {
            "ordered_steps": [
                "frozen_selection_and_physical_plus_i0_path",
                "H3_H4_frozen_point_profile_adapter",
                "complete_31_graph_source_coefficients_in_exact_522_inventory",
                "promoted_522_to_canonical_11MI_reader",
                "candidate_MI_freeze_then_exact_residue_and_spurious_pole_gates",
                "complex_and_physical_scalar_master_evaluation_including_P5_Dplus2",
                "freeze_all_candidate_predictions_hashes_and_branch_records",
                "only_then_read_external_finite_targets",
                "compare_H3_H4_in_scoped_amputated_observable_without_extra_delta_Z",
            ]
        },
        "successor data flow",
    )
    _require_exact_mapping(
        spec.get("artifact_plan"),
        {
            "readiness_artifact_type": "Phase3H3H4AmplitudeHardGateReadiness",
            "future_candidate_freeze_type": "Phase3H3H4Candidate11MIFreeze",
            "future_residue_gate_type": "Phase3H3H4ResidueAndSpuriousPoleGate",
            "future_scalar_evaluation_type": "Phase3H3H4ComplexScalarMasterEvaluation",
            "future_certificate_type": "Phase3H3H4AmplitudeFiniteGateCertificate",
            "readiness_stage_writes_no_artifacts": True,
            "formal_build_entry_point_present": False,
            "formal_replay_entry_point_present": False,
        },
        "readiness-only artifact plan",
    )
    _require_exact_mapping(
        spec.get("claim_boundary"),
        {
            "status": BLOCKED_STATUS,
            "readiness_inspection_complete": True,
            "frozen_point_and_branch_inputs_ready": True,
            "prior_adjacent_and_nonadjacent_point_benchmarks_reusable": True,
            "promoted_522_reduction_table_ready": True,
            "H3_H4_adapter_complete": False,
            "complete_31_graph_522_source_stream_complete": False,
            "candidate_MI_frozen": False,
            "residue_gate_executed": False,
            "spurious_pole_cancellation_verified": False,
            "complex_master_vector_evaluated": False,
            "shifted_pentagon_evaluated_or_omitted_by_certificate": False,
            "external_target_read": False,
            "H3_H4_amplitude_finite_gate": False,
            "partial_amplitude_assembled": False,
            "integration_complete": False,
            "general_scheme_MHV_physical_amplitude_authorized": False,
            "scientific_full_numerator_certificate": False,
            "formal_CAS_written": False,
        },
        "hard-gate claim boundary",
    )


def load_spec(
    path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    raw = path.read_bytes()
    spec = yaml.safe_load(raw)
    if not isinstance(spec, dict) or spec.get("stage_id") != STAGE_ID:
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "wrong or invalid H3/H4 readiness StageSpec"
        )
    _validate_spec_contract(spec)
    _source_audit(spec)
    return spec, sha256(raw).hexdigest(), canonical_json_hash(spec)


def _read_pinned_path(
    path: Path,
    *,
    artifact_type: str,
    digest: str,
    spec_hash: str,
) -> dict[str, Any]:
    digest = _require_hash(digest, artifact_type)
    artifact = read_artifact(path, expected_content_hash=digest)
    if (
        artifact.get("artifact_type") != artifact_type
        or artifact.get("spec_hash") != spec_hash
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            f"typed artifact lineage changed for {artifact_type}"
        )
    return artifact


def _read_typed_root(
    root: Path,
    *,
    artifact_type: str,
    digest: str,
    spec_hash: str,
) -> dict[str, Any]:
    return _read_pinned_path(
        root / artifact_type / f"{digest}.json",
        artifact_type=artifact_type,
        digest=digest,
        spec_hash=spec_hash,
    )


def _audit_frozen_protocol(spec: Mapping[str, Any]) -> dict[str, Any]:
    binding = spec["frozen_validation_protocol"]
    selection_root = (ROOT / binding["selection_artifact_root"]).resolve(
        strict=True
    )
    bundle = _read_typed_root(
        selection_root,
        artifact_type=binding["selection_bundle_type"],
        digest=binding["selection_bundle_sha256"],
        spec_hash=binding["selection_spec_sha256"],
    )
    clean = _read_typed_root(
        selection_root,
        artifact_type=binding["selection_clean_type"],
        digest=binding["selection_clean_sha256"],
        spec_hash=binding["selection_spec_sha256"],
    )
    selection = _read_typed_root(
        selection_root,
        artifact_type=binding["selection_type"],
        digest=binding["selection_sha256"],
        spec_hash=binding["selection_spec_sha256"],
    )
    bundle_payload = bundle["payload"]
    clean_payload = clean["payload"]
    selection_boundary = selection["payload"].get("claim_boundary", {})
    if (
        bundle_payload.get("complex_generic_materialized") != 5
        or bundle_payload.get("parity_record_count") != 2
        or bundle_payload.get("physical_requests") != 5
        or bundle_payload.get("external_target_module_value_or_artifact_read")
        is not False
        or clean_payload.get("byte_identical_live_scientific_rebuild") is not True
        or clean_payload.get("bundle_sha256") != bundle["content_hash"]
        or selection_boundary.get("external_target_read") is not False
        or selection_boundary.get("amplitude_evaluated") is not False
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "frozen complex/parity selection closure changed"
        )

    physical_root = (ROOT / binding["physical_artifact_root"]).resolve(
        strict=True
    )
    physical = _read_typed_root(
        physical_root,
        artifact_type=binding["physical_type"],
        digest=binding["physical_sha256"],
        spec_hash=binding["physical_spec_sha256"],
    )
    physical_clean = _read_typed_root(
        physical_root,
        artifact_type=binding["physical_clean_type"],
        digest=binding["physical_clean_sha256"],
        spec_hash=binding["physical_spec_sha256"],
    )
    physical_payload = physical["payload"]
    if (
        physical_payload.get("physical_materialized") != 5
        or physical_payload.get("kinematic_factor_path_count") != 75
        or physical_payload.get("Gram_path_count") != 5
        or physical_payload.get("retry_replacement_or_parameter_adjustment")
        is not False
        or physical_payload.get("all_path_endpoints_nonzero") is not True
        or physical_payload.get(
            "continuous_parity_sqrt_sheet_pair_transport_certified"
        )
        is not True
        or physical_payload.get("claim_boundary", {}).get(
            "external_target_read"
        )
        is not False
        or physical_clean["payload"].get("certificate_sha256")
        != physical["content_hash"]
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "physical point/+i0 path closure changed"
        )

    composition_root = (ROOT / binding["composition_artifact_root"]).resolve(
        strict=True
    )
    composition = _read_typed_root(
        composition_root,
        artifact_type=binding["composition_type"],
        digest=binding["composition_sha256"],
        spec_hash=binding["composition_spec_sha256"],
    )
    composition_clean = _read_typed_root(
        composition_root,
        artifact_type=binding["composition_clean_type"],
        digest=binding["composition_clean_sha256"],
        spec_hash=binding["composition_spec_sha256"],
    )
    gate = composition["payload"].get("gate_decision", {})
    if (
        gate.get("physical_point_branch_gate") is not True
        or any(
            gate.get(key) is not False
            for key in (
                "candidate_MI_frozen",
                "residue_gate_executed",
                "spurious_pole_cancellation_verified",
                "H3_H4_amplitude_finite_gate",
            )
        )
        or composition_clean["payload"].get("composition_sha256")
        != composition["content_hash"]
        or composition_clean["payload"].get("byte_identical_live_scientific_rebuild")
        is not True
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "physical gate composition boundary changed"
        )
    return {
        "complex_base_count": 5,
        "extra_parity_record_count": 2,
        "physical_request_count": 5,
        "physical_materialized_count": 5,
        "physical_point_branch_gate": True,
        "external_target_read": False,
    }


def _audit_prior_benchmarks(spec: Mapping[str, Any]) -> dict[str, Any]:
    bindings = spec["prior_mhv_benchmarks"]
    adjacent_binding = bindings["adjacent_gate1b"]
    adjacent = _read_pinned_path(
        (ROOT / adjacent_binding["certificate_path"]).resolve(strict=True),
        artifact_type=adjacent_binding["certificate_type"],
        digest=adjacent_binding["certificate_sha256"],
        spec_hash=adjacent_binding["certificate_spec_sha256"],
    )
    adjacent_boundary = adjacent["payload"].get("claim_boundary", {})
    if (
        adjacent_boundary.get("gate1b_complete") is not True
        or adjacent_boundary.get("function_level_MHV_finite_reconstruction_complete")
        is not False
        or adjacent_boundary.get("non_Euclidean_branch_complete") is not False
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "adjacent Gate1b boundary changed"
        )

    q5_binding = bindings["nonadjacent_q5"]
    pretarget = _read_pinned_path(
        (ROOT / q5_binding["pre_target_manifest_path"]).resolve(strict=True),
        artifact_type=q5_binding["pre_target_manifest_type"],
        digest=q5_binding["pre_target_manifest_sha256"],
        spec_hash=q5_binding["pre_target_manifest_spec_sha256"],
    )
    if (
        pretarget.get("metadata", {}).get("target_module_imported") is not False
        or pretarget.get("metadata", {}).get("phase")
        != "pre_target_prediction_frozen"
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "q5 pre-target freeze boundary changed"
        )
    q5 = _read_pinned_path(
        (ROOT / q5_binding["certificate_path"]).resolve(strict=True),
        artifact_type=q5_binding["certificate_type"],
        digest=q5_binding["certificate_sha256"],
        spec_hash=q5_binding["certificate_spec_sha256"],
    )
    q5_boundary = q5["payload"].get("claim_boundary", {})
    if (
        q5_boundary.get("FDH_and_HV_generic_point_finite_comparisons_complete")
        is not True
        or q5_boundary.get("function_level_reconstruction_complete") is not False
        or q5_boundary.get("non_euclidean_branch_verified") is not False
        or q5_boundary.get("shifted_pentagon_coefficient_reconstructed_over_Q")
        is not False
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "nonadjacent q5 benchmark boundary changed"
        )
    return {
        "adjacent_gate1b_point_precedent": True,
        "nonadjacent_q5_point_precedent": True,
        "q5_pre_target_freeze_verified_without_target_payload_read": True,
        "function_level_or_new_physical_suite_discharged": False,
    }


def _audit_affine_472_evidence(spec: Mapping[str, Any]) -> dict[str, Any]:
    binding = spec["affine_472_profile_evidence"]
    root = (ROOT / binding["artifact_root"]).resolve(strict=True)
    ready = _read_typed_root(
        root,
        artifact_type=binding["ready_type"],
        digest=binding["ready_sha256"],
        spec_hash=binding["spec_sha256"],
    )
    clean = _read_typed_root(
        root,
        artifact_type=binding["clean_type"],
        digest=binding["clean_sha256"],
        spec_hash=binding["spec_sha256"],
    )
    payload = ready["payload"]
    audit = payload.get("live_successor_audit", {})
    boundary = payload.get("promoted_claim_boundary", {})
    if (
        audit.get("v1_profile_reduction_count") != 16
        or audit.get("source_count_per_vector") != 472
        or audit.get("canonical_shifted_master_count") != 11
        or boundary.get("affine_intercept_and_slope_reduced_to_11_MI_pairs")
        is not True
        or boundary.get("master_integrals_evaluated") is not False
        or boundary.get("partial_amplitude_assembled") is not False
        or clean["payload"].get("READY_sha256") != ready["content_hash"]
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "finite affine 472/11MI evidence changed"
        )
    return {
        "finite_profile_count": 16,
        "H3_H4_finite_field_profiles_present": True,
        "source_count": 472,
        "master_count": 11,
        "master_integrals_evaluated": False,
        "directly_matches_frozen_validation_suite": False,
    }


def _audit_promoted_522(spec: Mapping[str, Any]) -> dict[str, Any]:
    binding = spec["promoted_522_reduction"]
    root = (ROOT / binding["artifact_root"]).resolve(strict=True)
    table = _read_typed_root(
        root,
        artifact_type=binding["table_type"],
        digest=binding["table_sha256"],
        spec_hash=binding["source_spec_sha256"],
    )
    certificate = _read_typed_root(
        root,
        artifact_type=binding["certificate_type"],
        digest=binding["certificate_sha256"],
        spec_hash=binding["source_spec_sha256"],
    )
    ready = _read_typed_root(
        root,
        artifact_type=binding["ready_type"],
        digest=binding["ready_sha256"],
        spec_hash=binding["promotion_spec_sha256"],
    )
    clean = _read_typed_root(
        root,
        artifact_type=binding["clean_type"],
        digest=binding["clean_sha256"],
        spec_hash=binding["promotion_spec_sha256"],
    )

    table_payload = table["payload"]
    coverage = table_payload.get("source_coverage", {})
    rows = table_payload.get("rows")
    if not isinstance(rows, list) or len(rows) != 522:
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "promoted reduction row inventory changed"
        )
    origin_counts: dict[str, int] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise Phase3H3H4AmplitudeHardGateReadinessError(
                "promoted reduction row schema changed"
            )
        origin = row.get("inventory_origin")
        origin_counts[origin] = origin_counts.get(origin, 0) + 1
    if (
        origin_counts != {"FROZEN_472": 472, "PROMOTED_OUTSIDE_50": 50}
        or coverage.get("source_count") != 522
        or coverage.get("symbolic_zero_count") != 296
        or coverage.get("ordinary_nonzero_count") != 226
        or table_payload.get("bases", {}).get("shifted_basis_id")
        != "exact_shifted_scalar_5pt_v2"
        or len(table_payload.get("bases", {}).get("shifted_master_ids", ())) != 11
        or table_payload.get("reuse_boundary", {}).get(
            "exact_522_inventory_required"
        )
        is not True
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "promoted 522 table contract changed"
        )

    certificate_payload = certificate["payload"]
    ready_payload = ready["payload"]
    clean_payload = clean["payload"]
    if (
        certificate_payload.get("table_sha256") != table["content_hash"]
        or certificate_payload.get("ordered_source_count") != 522
        or certificate_payload.get("old_overlap_same_D_component_checks") != 5192
        or certificate_payload.get("old_overlap_shifted_component_checks") != 5192
        or certificate_payload.get("composition_component_checks") != 5742
        or ready_payload.get("source_table_sha256") != table["content_hash"]
        or ready_payload.get("downstream_consumes_only_promotion_root") is not True
        or clean_payload.get("READY_sha256") != ready["content_hash"]
        or clean_payload.get("source_table_sha256") != table["content_hash"]
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "promoted 522 certificate/READY/clean closure changed"
        )
    return {
        "promotion_root_verified": True,
        "source_count": 522,
        "frozen_472_count": 472,
        "promoted_extension_count": 50,
        "master_count": 11,
        "exact_overlap_component_count_per_basis": 5192,
        "all522_component_count": 5742,
        "H3_H4_characteristic_zero_reader_present": False,
    }


def _audit_current_pipeline_source(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    theorem_source = (ROOT / pins["current_theorem_spec_path"]).read_text(
        encoding="utf-8"
    )
    streaming_source = (ROOT / pins["current_streaming_path"]).read_text(
        encoding="utf-8"
    )
    required_profile_tokens = (
        "H1_positive",
        "H1_parity_swap",
        "H2_positive",
        "H2_parity_swap",
    )
    if any(token not in streaming_source for token in required_profile_tokens):
        # PROFILE_IDS are imported; the StageSpec remains an independent pin.
        if any(token not in theorem_source for token in required_profile_tokens):
            raise Phase3H3H4AmplitudeHardGateReadinessError(
                "current H1/H2 profile inventory changed"
            )
    if (
        "Lazy FLINT pullback of the frozen 472x11 shifted-basis table"
        not in streaming_source
        or "len(self._raw_by_indices) != 472" not in streaming_source
        or "H3_positive" in theorem_source
        or "H4_positive" in theorem_source
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "current 31-graph/472 reader boundary changed"
        )
    return {
        "regular_graph_count": 31,
        "reusable_graph_source_core": True,
        "current_profile_count": 4,
        "H3_H4_profiles_present": False,
        "current_reader_source_count": 472,
        "promoted_522_reader_present": False,
        "direct_extension_possible": False,
    }


def _audit_scalar_toolchain(spec: Mapping[str, Any]) -> dict[str, Any]:
    binding = spec["scalar_master_evaluation"]
    manifest = _read_pinned_path(
        (ROOT / binding["manifest_path"]).resolve(strict=True),
        artifact_type=binding["manifest_type"],
        digest=binding["manifest_sha256"],
        spec_hash=binding["manifest_spec_sha256"],
    )
    certificate = _read_pinned_path(
        (ROOT / binding["certificate_path"]).resolve(strict=True),
        artifact_type=binding["certificate_type"],
        digest=binding["certificate_sha256"],
        spec_hash=binding["manifest_spec_sha256"],
    )
    if certificate["content_hash"] not in manifest["payload"].get(
        "root_hashes", ()
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "scalar toolchain manifest root changed"
        )
    payload = certificate["payload"]
    capabilities = payload.get("capabilities", {})
    if (
        payload.get("runtime_version") != "2.1.0"
        or capabilities.get("topologies")
        != ["tadpole", "bubble", "triangle", "box"]
        or capabilities.get("laurent_powers_returned") != [-2, -1, 0]
        or capabilities.get("direct_shifted_Dplus2_pentagon") is not False
        or capabilities.get("direct_pentagon") is not False
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "QCDLoop capability boundary changed"
        )
    adapter_source = (
        ROOT / spec["source_pins"]["qcdloop_adapter_source_path"]
    ).read_text(encoding="utf-8")
    if "supports real masses and real invariants only" not in adapter_source:
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "repository QCDLoop real-invariant boundary changed"
        )
    return {
        "QCDLoop_ready_for_real_physical_tadpole_through_box": True,
        "laurent_powers": [-2, -1, 0],
        "generic_complex_external_invariants_supported": False,
        "P5_Dplus2_supported": False,
        "complete_complex_11MI_vector_supported": False,
        "backend_executed": False,
    }


def _audit_delta_z_authorization(spec: Mapping[str, Any]) -> dict[str, Any]:
    binding = spec["mhv_observable_authorization"]
    root = (ROOT / binding["artifact_root"]).resolve(strict=True)
    authorization = _read_typed_root(
        root,
        artifact_type=binding["authorization_type"],
        digest=binding["authorization_sha256"],
        spec_hash=binding["spec_sha256"],
    )
    clean = _read_typed_root(
        root,
        artifact_type=binding["clean_type"],
        digest=binding["clean_sha256"],
        spec_hash=binding["spec_sha256"],
    )
    payload = authorization["payload"]
    claim = payload.get("claim_boundary", {})
    treatment = payload.get("observable_treatment", {})
    if (
        claim.get("scoped_MHV_amputated_observable_authorized") is not True
        or claim.get("additional_numeric_delta_Z_required_or_authorized")
        is not False
        or claim.get("explicit_MHV_external_field_delta_Z_decomposition_complete")
        is not False
        or claim.get("general_scheme_MHV_physical_amplitude_authorized")
        is not False
        or treatment.get("graph_object") != "31_regular_LSZ_amputated_graphs"
        or treatment.get("scoped_BDK_action_appends_external_field_term")
        is not False
        or clean["payload"].get("authorization_sha256")
        != authorization["content_hash"]
        or clean["payload"].get("delta_Z_formula_or_UV_IR_split_injected")
        is not False
    ):
        raise Phase3H3H4AmplitudeHardGateReadinessError(
            "MHV amputated observable/delta-Z boundary changed"
        )
    return {
        "scoped_MHV_amputated_observable_authorized": True,
        "graph_object": "31_regular_LSZ_amputated_graphs",
        "append_additional_numeric_delta_Z": False,
        "explicit_delta_Z_decomposition_complete": False,
        "general_scheme_physical_amplitude_authorized": False,
    }


def inspect_phase3_h3_h4_amplitude_hard_gate_readiness(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    """Verify reusable inputs and return a fail-closed readiness report."""

    spec, raw_hash, spec_hash = load_spec(spec_path)
    frozen = _audit_frozen_protocol(spec)
    benchmarks = _audit_prior_benchmarks(spec)
    affine = _audit_affine_472_evidence(spec)
    reduction = _audit_promoted_522(spec)
    pipeline = _audit_current_pipeline_source(spec)
    scalar = _audit_scalar_toolchain(spec)
    delta_z = _audit_delta_z_authorization(spec)
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": BLOCKED_STATUS,
        "stage_spec_raw_sha256": raw_hash,
        "stage_spec_sha256": spec_hash,
        "frozen_validation_protocol": frozen,
        "prior_MHV_benchmarks": benchmarks,
        "affine_472_profile_evidence": affine,
        "promoted_522_reduction": reduction,
        "current_31_graph_pipeline": pipeline,
        "scalar_master_evaluation": scalar,
        "MHV_observable_authorization": delta_z,
        "minimal_blocker_ids": list(BLOCKER_IDS),
        "successor_data_flow": list(
            spec["successor_data_flow"]["ordered_steps"]
        ),
        "reusable_31_graph_source_core": True,
        "promoted_522_reduction_table_ready": True,
        "current_pipeline_can_directly_extend_H3_H4": False,
        "H3_H4_adapter_complete": False,
        "complete_31_graph_522_source_stream_complete": False,
        "candidate_MI_frozen": False,
        "residue_gate_executed": False,
        "spurious_pole_cancellation_verified": False,
        "complex_master_vector_evaluated": False,
        "shifted_pentagon_evaluated_or_omitted_by_certificate": False,
        "external_target_read": False,
        "H3_H4_amplitude_finite_gate": False,
        "partial_amplitude_assembled": False,
        "integration_complete": False,
        "scientific_full_numerator_certificate": False,
        "amplitude_or_MI_vector_recomputed": False,
        "scalar_backend_executed": False,
        "Kira_or_IBP_recomputed": False,
        "formal_CAS_written": False,
    }


__all__ = [
    "BLOCKED_STATUS",
    "BLOCKER_IDS",
    "DEFAULT_SPEC_PATH",
    "Phase3H3H4AmplitudeHardGateReadinessError",
    "inspect_phase3_h3_h4_amplitude_hard_gate_readiness",
    "load_spec",
]
