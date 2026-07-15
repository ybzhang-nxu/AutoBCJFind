"""Answer-blind affine M->B->T->D->S full-numerator solver framework.

The production boundary accepts only a sanitized ``FullBasisQuotient``
dictionary and rows evaluated from that dictionary.  Direct cut right-hand
sides must come from the independent T2 explicit-tree physical-state sum.
Known numerator vectors, current-formula coefficients, benchmark amplitudes,
and pre-solved weights are not accepted by any public schema.

Each layer constrains the affine solution space left by the previous layer.
No layer assumes nullity zero: a particular solution and every kernel vector
are substituted into the next system.  Symmetry orbit sums are an explicit
coordinate change, with an exact expansion back to the complete standard
basis.  In particular, integration-quotient columns remain visible as kernel
directions in a strict pointwise numerator solve; they are never silently
dropped or set to zero.

The checked-in StageSpec binds the real ``FullBasisQuotientCertificate``, its
detached basis interface/evaluator audit, and the immutable bundle.  This only
authorizes the production interface: it does not claim that the 60 logical
finite-field cells have already been solved.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence

import yaml

from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
    write_artifact,
)
from .linear_algebra import rank_mod_prime, solve_affine_mod
from .full_basis_cut_lhs import (
    CompiledFullBasisCutLHS,
    FrozenFullBasisCutLHSRow,
    FrozenGroupedSpinCutLHS,
    group_three_T2_spin_samples_compiled,
)
from .stage04i.dimension_cut import (
    DimensionCutSample,
    DimensionCutSeeds,
    FrozenDimensionKinematics,
    build_frozen_dimension_kinematics,
    evaluate_dimension_cut,
    hash_dimension_profile,
)
from .stage04i.dimensions import DimensionProfile
from .stage04i.explicit_tree import T2_BACKEND_ID
from .stage04i.full_cut import hash_full_cut_row

try:  # Optional hot path; the source pin covers this exact import boundary.
    from flint import nmod_mat as _layered_nmod_mat
except (ImportError, OSError):  # pragma: no cover - fallback is tested directly
    _layered_nmod_mat = None


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/layered_full_numerator_solver_5pt.yaml"

INTERFACE_ID = "sanitized-full-basis-quotient-v1"
STAGE_ID = "5pt-answer-blind-layered-full-numerator-solver-v1"
BOUND_PHASE = "REAL_FULL_BASIS_BOUND_PRODUCTION_INTERFACE_READY"
PENDING_PHASE = "INTERFACE_FROZEN_AWAITING_REAL_FULL_BASIS_QUOTIENT_BINDING"
PENDING_BLOCKER = "REAL_FULL_BASIS_QUOTIENT_CERTIFICATE_AND_BUNDLE_HASH_PENDING"
PRODUCTION_BLOCKER = "PRODUCTION_LAYERED_CUT_SOLVE_NOT_YET_EXECUTED"

LAYER_ORDER = ("M", "B", "T", "D", "S")
MODULE_ORDER = ("B0", "B1", "B2")
MODULE_VISIBILITY = {
    "M": frozenset(("B0",)),
    "B": frozenset(("B0", "B1", "B2")),
    "T": frozenset(("B0", "B1", "B2")),
    "D": frozenset(("B0", "B1", "B2")),
    "S": frozenset(MODULE_ORDER),
}
REQUIRED_NEW_VISIBILITY = {
    "M": frozenset(("B0",)),
    "B": frozenset(("B1", "B2")),
    "T": frozenset(("B1", "B2")),
    "D": frozenset(("B2",)),
    "S": frozenset(),
}
S_CLASSIFICATIONS = (
    "cut-constrained",
    "Jacobi",
    "canonical-gauge",
    "regulated-offshell",
    "integration-quotient",
)
PENDING_S_CLASSIFICATION = "UNCLASSIFIED_PENDING_SOLVE"
CLASSIFICATION_ORIGINS = {
    "cut-constrained": "DIRECT_T2_TREE_CUT",
    "Jacobi": "JACOBI_IDENTITY",
    "canonical-gauge": "CANONICAL_GAUGE_CONDITION",
    "regulated-offshell": "REGULATED_OFFSHELL_CONSTRAINT",
    "integration-quotient": "NO_STRICT_POINTWISE_CONSTRAINT_RETAIN_AS_AFFINE_KERNEL",
}
CONSTRAINT_ORIGINS = frozenset(
    (
        "DIRECT_T2_TREE_CUT",
        "JACOBI_IDENTITY",
        "CANONICAL_GAUGE_CONDITION",
        "REGULATED_OFFSHELL_CONSTRAINT",
    )
)
INTERNAL_LAYER_STATUSES = ("UNIQUE", "SOLVED_AFFINE", "INCONSISTENT")
FINAL_STATUSES = (
    "UNIQUE_NUMERATOR_VERIFIED",
    "VERIFIED_QUOTIENT",
    "SOLVED_AFFINE",
    "INCONSISTENT_ANSATZ",
)
PROFILE_RESULT_STATUSES = (
    "UNIQUE_PROFILE_SOLUTION",
    "QUOTIENT_PROFILE_SOLUTION",
    "SOLVED_AFFINE_PROFILE",
    "INCONSISTENT_PROFILE_ANSATZ",
)

RECONSTRUCTION_PRIMES = (1_000_033, 1_000_121, 1_100_009)
VALIDATION_PRIMES = (2_000_081, 3_000_017)
ALL_PRIMES = RECONSTRUCTION_PRIMES + VALIDATION_PRIMES

_HASH_LENGTH = 64
_FORBIDDEN_TOKENS = (
    "known_numerator",
    "current_formula",
    "formula_coefficients",
    "all_plus_benchmark",
    "benchmark_target",
    "post_audit_target",
    "pre_solved",
    "solved_coefficient_vector",
    "amplitude_profile_integrand_family",
    "dynamic_kira_reduction",
    "symbolic_dynamic_kira_reduction",
)


class LayeredFullNumeratorError(ValueError):
    """Base error for a stale interface or malformed layered system."""


class FullBasisBindingPendingError(LayeredFullNumeratorError):
    """Raised when a production action is attempted before the real hash exists."""


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise LayeredFullNumeratorError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise LayeredFullNumeratorError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise LayeredFullNumeratorError(f"{label} must be a sequence")
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != _HASH_LENGTH
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise LayeredFullNumeratorError(f"{label} must be a lowercase SHA-256")
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_prime(value: int) -> bool:
    if type(value) is not int or value < 2:
        return False
    if value in (2, 3):
        return True
    if value % 2 == 0 or value % 3 == 0:
        return False
    divisor = 5
    step = 2
    while divisor * divisor <= value:
        if value % divisor == 0:
            return False
        divisor += step
        step = 6 - step
    return True


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "implementation_phase",
            "upstream",
            "fixed_profile_schedule",
            "production_execution",
            "adaptive_sampling",
            "basis_consumer_interface",
            "layered_solve_contract",
            "multi_prime_and_dimension_lift",
            "S_column_contract",
            "answer_blind_boundary",
            "artifact_plan_after_real_basis_binding",
            "claim_boundary",
        },
        "LayeredFullNumeratorStageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["implementation_phase"] != BOUND_PHASE
    ):
        raise LayeredFullNumeratorError("unsupported layered solver StageSpec")
    upstream = _mapping(spec["upstream"], "upstream")
    _exact_keys(
        upstream,
        {
            "gate1_phase2_authorization",
            "full_basis_quotient",
            "conventions",
            "graph_registry",
            "raw_cut_boundary",
            "exact_linear_algebra",
        },
        "upstream",
    )
    gate1 = upstream["gate1_phase2_authorization"]
    if dict(gate1) != {
        "path": "artifacts/gate1-completion/certificates/Gate1CompletionCertificate.json",
        "artifact_type": "Gate1CompletionCertificate",
        "spec_sha256": "ca3391d3b5b2aa84364230b0827ce82011bbdf7f98c1be13713f8f4b46d8406b",
        "content_sha256": "dd470eb7ebdc02ac7ec42b714a6e808e6ac2e7374e27fc6192d0ec909766ea10",
        "bundle_path": "artifacts/gate1_completion_bundle.json",
        "bundle_sha256": "4741ee056a6cfd65a574e39a06f10f8221f41b885675fb74a5710caf0fa37a1b",
        "required_status": "GATE1_COMPLETE_PHASE2_AUTHORIZED_WITHIN_DECLARED_BENCHMARK_SCOPE",
        "required_phase2_authorized": True,
    }:
        raise LayeredFullNumeratorError("Gate1 Phase2 authorization pin changed")
    binding = _mapping(upstream["full_basis_quotient"], "full basis binding")
    _exact_keys(
        binding,
        {
            "binding_state",
            "expected_artifact_type",
            "expected_bundle_artifact_type",
            "expected_interface_artifact_type",
            "expected_evaluator_audit_artifact_type",
            "expected_path",
            "expected_bundle_path",
            "expected_interface_path",
            "expected_evaluator_audit_path",
            "spec_sha256",
            "content_sha256",
            "bundle_sha256",
            "interface_sha256",
            "evaluator_audit_sha256",
            "column_order_sha256",
            "basis_columns_sha256",
            "evaluator_source_sha256",
            "normalized_cut_lhs_descriptor_sha256",
            "compiled_cut_lhs_plan_sha256",
            "production_solve_authorized_while_pending",
        },
        "full basis binding",
    )
    bound = binding["binding_state"] == "BOUND_REAL_ARTIFACT"
    if bound:
        for key in (
            "spec_sha256",
            "content_sha256",
            "bundle_sha256",
            "interface_sha256",
            "evaluator_audit_sha256",
            "column_order_sha256",
            "basis_columns_sha256",
            "evaluator_source_sha256",
            "normalized_cut_lhs_descriptor_sha256",
            "compiled_cut_lhs_plan_sha256",
        ):
            _require_hash(binding[key], f"full basis binding.{key}")
        if binding["production_solve_authorized_while_pending"] is not False:
            raise LayeredFullNumeratorError("pending authorization flag changed")
    else:
        raise LayeredFullNumeratorError("unknown full basis binding state")
    if (
        binding["expected_artifact_type"] != "FullBasisQuotientCertificate"
        or binding["expected_bundle_artifact_type"] != "artifact_bundle_manifest"
        or binding["expected_interface_artifact_type"] != "FullBasisInterface"
        or binding["expected_evaluator_audit_artifact_type"]
        != "FullBasisEvaluatorAudit"
        or binding["spec_sha256"]
        != "0f0c4878fd57083e260a865fc4df4ee2db1025e921a75d9e04b800ce68cbd895"
        or binding["content_sha256"]
        != "3cc2bdd9ee314675c9eb06f50b98cee83a5a263e7b30ec9ba1964cb9718ef8a0"
        or binding["bundle_sha256"]
        != "d58589b746e3031133c04391ec583612385c17a89cceec02d1d532089ba38954"
        or binding["interface_sha256"]
        != "86b3adc508284aa4cba5d47868d6663f0fbdb18666824bc0a88d7a9f5e18372b"
        or binding["evaluator_audit_sha256"]
        != "cd3d499556d78ce7d29bada60b3a01c4b7e57c50f76eb9e3476c985bd427314c"
        or binding["column_order_sha256"]
        != "5c4dc39a79502535555f851904bffcd866dac84b8d0a54671aba456dd595e482"
        or binding["basis_columns_sha256"]
        != "0a928c9c26d7bf360a8045a90315a8d0bcf1cb48f6a819866418eb7503234192"
        or binding["evaluator_source_sha256"]
        != "6fb70039ac22700c2651a13a6eb7188347daeaab7c97eb4b19abe2a7167cf7f7"
        or binding["normalized_cut_lhs_descriptor_sha256"]
        != "277bb9ab018f935f97f4eb89752a7f551b6abaae6e2f4b7a37b2b605b6e9173a"
        or binding["compiled_cut_lhs_plan_sha256"]
        != "9d74eb7489c3c20cc7c63a5ff56fe330aa7b73f2538f1216c6fe345c43acdd66"
    ):
        raise LayeredFullNumeratorError("full basis artifact types changed")

    conventions = upstream["conventions"]
    if dict(conventions) != {
        "path": "specs/conventions_5pt.yaml",
        "raw_sha256": "1636132680b62ab3bf66b22a769fc21c447fc47c4d5ad7803d90a8eb16b3a1ff",
    }:
        raise LayeredFullNumeratorError("convention source pin changed")
    if dict(upstream["graph_registry"]) != {
        "spec_path": "specs/graph_color_registry_5pt.yaml",
        "spec_sha256": "1996003f1946605b991db136c6d7e4f1f9ad6cacb4fcdee75b6ef6c41ed8d217",
        "registry_sha256": "53952a1c42be539dfb90fee221d059dfb198fea543f8a03ca7b3ac3166883066",
    }:
        raise LayeredFullNumeratorError("graph registry pin changed")
    cut = upstream["raw_cut_boundary"]
    expected_cut_hashes = {
        "full_cut_source_sha256": "9e2073ff6d646062dd3522dd7b11cdf00411f2472affd6cd504e487b89e831e2",
        "dimension_cut_source_sha256": "5e0ea5b48db7110a64fb7939a265886169c67af4b1c4ff379dab6d2c7e297751",
        "dimensions_source_sha256": "108540a9e3388d0535b4d88cc84ba75b99544c7fea25bf826e13715041feb827",
        "explicit_tree_source_sha256": "7776baa3581e952da8bc5ad23d0b5e19710da6a6e1aad7648eaf0842d481f0fb",
        "color_ordered_cut_lhs_source_sha256": "9b9ad0aa5f4765ba438b8c9119d9917304f73e38b60c962cd09e7cb0c73756a1",
        "full_basis_cut_lhs_vectorizer_source_sha256": "c7da93c5fcd44496338e75a074284d43b0cdcc664e467ad3e8bd229c8d9456d5",
    }
    if (
        cut.get("target_backend") != "T2_EXPLICIT_TREE_PHYSICAL_STATE_SUM"
        or cut.get("target_definition")
        != "direct_T2_tree_product_physical_state_sum_without_known_numerator_subtraction"
        or cut.get("color_ordered_cut_lhs_module")
        != "src/autobcj_minireplay/stage04i/cuts.py"
        or cut.get("color_ordered_cut_lhs_symbols")
        != ["corner_graph_terms", "graph_numerator", "cut_lhs"]
        or cut.get("full_basis_cut_lhs_vectorizer_module")
        != "src/autobcj_minireplay/full_basis_cut_lhs.py"
        or cut.get("layered_solver_module")
        != "src/autobcj_minireplay/layered_full_numerator_solver.py"
        or cut.get("full_basis_cut_lhs_vectorizer_symbols")
        != [
            "compile_full_basis_cut_lhs",
            "CompiledFullBasisCutLHS.evaluate",
            "group_three_T2_spin_samples_compiled",
        ]
        or cut.get("compiled_basis_plan_reused_across_all_adaptive_rows")
        is not True
        or cut.get(
            "production_persistence_uses_compact_hash_manifest_not_full_per_row_ledgers"
        )
        is not True
        or cut.get("compatible_graph_selection")
        != "cartesian_product_of_planar_cubic_corner_resolutions"
        or cut.get("lhs_term")
        != "N_g_divided_by_product_of_exact_uncut_propagators"
        or cut.get("color_ordering_and_normalization")
        != "same_color_ordered_boundary_as_T2_target"
        or cut.get("color_dressed_297_graph_weights_or_symmetry_factors_used")
        is not False
        or cut.get("graph_registry_cut_descendants_role")
        != "structural_count_and_membership_cross_audit_only"
        or any(cut.get(key) != value for key, value in expected_cut_hashes.items())
    ):
        raise LayeredFullNumeratorError("raw T2 cut boundary changed")
    _require_hash(cut.get("layered_solver_source_sha256"), "layered solver source")
    linear = upstream["exact_linear_algebra"]
    if (
        linear.get("source_sha256")
        != "7031131720c12ab2b87c3f0fc90704b3ed403950130e2a86fc1082fd62f1e3b5"
        or linear.get("backend") != "auto_FLINT_else_exact_python"
    ):
        raise LayeredFullNumeratorError("exact linear-algebra boundary changed")

    schedule = spec["fixed_profile_schedule"]
    if (
        tuple(schedule.get("reconstruction_primes", ())) != RECONSTRUCTION_PRIMES
        or tuple(schedule.get("validation_primes", ())) != VALIDATION_PRIMES
        or schedule.get("validation_primes_participate_in_solve_or_CRT") is not False
        or schedule.get("required_prime_congruence_modulo") != 8
        or schedule.get("required_prime_congruence_residue") != 1
        or schedule.get("required_profiles_per_D_loop_per_prime") != 2
        or schedule.get("required_D_spin_samples_per_profile") != 3
        or schedule.get("required_reconstruction_profile_cells") != 36
        or schedule.get("required_validation_profile_cells") != 24
    ):
        raise LayeredFullNumeratorError("fixed prime/profile schedule changed")
    if any(not _is_prime(prime) or prime % 8 != 1 for prime in ALL_PRIMES):
        raise LayeredFullNumeratorError("a fixed solver prime is not prime and 1 mod 8")
    policy = schedule["fixed_bad_prime_policy"]
    if (
        policy.get("fixed_list_no_replacement") is not True
        or policy.get("silent_skip_or_substitution") is not False
        or policy.get("maximum_attempts_per_fixed_profile") != 128
    ):
        raise LayeredFullNumeratorError("fixed bad-prime policy changed")
    D_schedules = schedule["D_loop_schedules"]
    if len(D_schedules) != 2:
        raise LayeredFullNumeratorError("two D_loop schedules are required")
    expected_dimensions = (
        (6, 6, (6, 8, 10), ("Dl6-profile-A", "Dl6-profile-B")),
        (8, 8, (8, 10, 12), ("Dl8-profile-A", "Dl8-profile-B")),
    )
    for record, expected in zip(D_schedules, expected_dimensions):
        if (
            record.get("D_mom_ext") != 4
            or record.get("D_loop") != expected[0]
            or record.get("D_pol_ext") != expected[1]
            or tuple(record.get("D_spins", ())) != expected[2]
            or tuple(record.get("profile_ids", ())) != expected[3]
            or len(record.get("external_seed_offsets", ())) != 2
            or len(record.get("cut_seed_offsets", ())) != 2
        ):
            raise LayeredFullNumeratorError("D_loop/D_spin profile grid changed")
    execution = spec["production_execution"]
    if (
        execution.get(
            "runtime_execution_profile_is_external_to_mathematical_stage_spec"
        )
        is not True
        or execution.get("profile_cell_count") != 60
        or execution.get("unique_kinematics_group_count") != 20
        or execution.get("D_spin_cells_per_kinematics_group") != 3
        or execution.get(
            "standard_basis_row_evaluations_per_adaptive_sample_per_group"
        )
        != 1
        or execution.get("D_spin_row_recomputation_factor") != 1
        or execution.get("T2_RHS_evaluations_per_adaptive_sample_group") != 3
        or execution.get(
            "total_row_count_is_bound_by_adaptive_sample_manifest_not_predeclared"
        )
        is not True
        or execution.get(
            "reconstruction_and_sealed_validation_are_two_strict_phases"
        )
        is not True
        or execution.get("reconstruction_group_count") != 12
        or execution.get("sealed_validation_group_count") != 8
        or execution.get(
            "sealed_validation_requires_frozen_candidate_upstream_hash"
        )
        is not True
        or execution.get("sealed_validation_production_authorizer_status")
        != "hard_blocked_pending_dependency_closed_strict_candidate_replay"
        or execution.get(
            "self_reported_candidate_booleans_authorize_sealed_validation"
        )
        is not False
        or execution.get(
            "strict_candidate_replay_requires_all_36_reconstruction_cells_Q_lift_and_D_spin_holdout"
        )
        is not True
        or execution.get("combined_20_group_execution_before_candidate_freeze")
        != "forbidden"
        or execution.get("row_is_D_spin_independent_and_reused_for_three_RHS")
        is not True
        or execution.get("oversubscription_beyond_physical_worker_cap") is not False
        or execution.get("deterministic_order_independent_outputs") is not True
        or execution["immutable_cut_sample_cache"].get("mutable_index_or_overwrite")
        != "forbidden"
        or execution["immutable_cut_sample_cache"].get("request_envelope_root")
        != "requests"
        or execution["immutable_cut_sample_cache"].get(
            "request_envelope_artifact_type"
        )
        != "LayeredFullNumeratorT2RequestEnvelope"
        or execution["immutable_cut_sample_cache"].get("lookup")
        != "O1_verified_immutable_request_envelope_to_content_addressed_object"
        or execution["immutable_cut_sample_cache"].get(
            "request_envelope_create_once_atomic_hardlink"
        )
        is not True
        or execution["immutable_cut_sample_cache"].get(
            "frozen_kinematics_reused_across_three_D_spin_values"
        )
        is not True
        or execution["task_failure_policy"].get(
            "fixed_profile_skip_or_replacement"
        )
        is not False
    ):
        raise LayeredFullNumeratorError("production execution contract changed")
    adaptive = spec["adaptive_sampling"]
    if (
        set(adaptive["topology_orbits"]) != set(LAYER_ORDER)
        or adaptive.get("training_seed_namespace")
        == adaptive.get("sealed_holdout_seed_namespace")
        or adaptive.get("training_and_holdout_namespaces_disjoint") is not True
        or adaptive["rank_selection"].get(
            "accept_row_if_substituted_parameter_rank_increases"
        )
        is not True
        or adaptive["rank_selection"].get(
            "retain_first_dependent_inconsistent_row_as_obstruction"
        )
        is not True
        or adaptive["rank_selection"].get("maximum_trials_per_current_parameter")
        != 32
        or adaptive["rank_selection"].get(
            "rank_stagnation_window_after_all_orbits_visited"
        )
        != 64
        or adaptive["sealed_holdout"].get(
            "minimum_fresh_samples_per_physical_topology"
        )
        != 2
    ):
        raise LayeredFullNumeratorError("adaptive sampling contract changed")

    interface = spec["basis_consumer_interface"]
    if (
        interface.get("interface_id") != INTERFACE_ID
        or tuple(interface.get("module_order", ())) != MODULE_ORDER
        or interface.get("standard_basis_is_never_silently_reduced") is not True
        or interface.get("producer_basis_interface_path")
        != "artifacts/full-basis-quotient/dag/basis_interface.json"
        or interface["expected_provisional_counts"].get("standard_column_count")
        != 10_724
        or interface["expected_provisional_counts"].get("B0_column_count")
        != 5_124
        or interface["expected_provisional_counts"].get("B1_column_count")
        != 4_700
        or interface["expected_provisional_counts"].get("B2_column_count") != 900
        or interface["expected_provisional_counts"].get(
            "repeated_double_contact_count"
        )
        != 300
        or interface["evaluator_fields"].get("required_dimension_labels")
        != ["D_mom_ext", "D_pol_ext", "D_loop", "D_spin"]
        or interface["evaluator_fields"].get("D_spin_role")
        != "state_count_and_coefficient_interpolation_not_ambient_loop_support"
        or interface["evaluator_fields"].get(
            "legacy_single_ambient_or_two_label_dimension_schema_accepted"
        )
        is not False
        or interface["evaluator_fields"].get(
            "single_master_word_direct_evaluation_accepted"
        )
        is not False
        or "color_ordered_compatible_graph_cut_sum"
        not in interface["evaluator_fields"].get("required_capabilities", ())
        or "exact_uncut_propagator_denominators"
        not in interface["evaluator_fields"].get("required_capabilities", ())
        or interface["evaluator_fields"].get(
            "color_dressed_297_graph_assembly_accepted_for_T2_row"
        )
        is not False
        or interface["symmetry_coordinate_map"].get("coordinate_system")
        != "exact_required_character_cyclic_reflection_restriction"
        or interface["symmetry_coordinate_map"].get(
            "active_and_forced_orbits_partition_full_standard_basis"
        )
        is not True
        or interface["symmetry_coordinate_map"].get(
            "symmetry_is_hash_bound_constraint_not_silent_column_deletion"
        )
        is not True
    ):
        raise LayeredFullNumeratorError("basis consumer interface changed")
    solve = spec["layered_solve_contract"]
    if (
        tuple(solve.get("layer_order", ())) != LAYER_ORDER
        or tuple(solve.get("internal_layer_statuses", ()))
        != INTERNAL_LAYER_STATUSES
        or tuple(solve.get("final_machine_statuses", ())) != FINAL_STATUSES
        or tuple(solve.get("profile_result_statuses", ()))
        != PROFILE_RESULT_STATUSES
        or solve.get(
            "profile_results_never_authorize_scientific_certificate_before_aggregation"
        )
        is not True
        or any(
            frozenset(solve["allowed_module_visibility"].get(layer, ()))
            != MODULE_VISIBILITY[layer]
            for layer in LAYER_ORDER
        )
        or solve["nullspace_policy"].get("every_nullspace_parameter_propagated")
        is not True
        or solve["nullspace_policy"].get("nullity_zero_assumed_before_solve")
        is not False
        or solve["nullspace_policy"].get("final_nullity_zero_required") is not False
        or solve["contact_aware_box_visibility"].get(
            "repeated_B2_ii_visible_on_box_with_matching_single_uncut_Yi"
        )
        is not True
        or solve["contact_aware_box_visibility"].get(
            "distinct_B2_ij_i_less_than_j_visible_on_boxes"
        )
        is not False
        or solve["contact_aware_box_visibility"].get(
            "repeated_contact_numerator_factor"
        )
        != "Yu_squared_times_N_uu"
        or solve["contact_aware_box_visibility"].get(
            "compatible_box_graph_uncut_denominator"
        )
        != "Yu"
        or solve["contact_aware_box_visibility"].get(
            "cut_integrand_after_denominator_cancellation"
        )
        != "Yu_times_N_uu"
    ):
        raise LayeredFullNumeratorError("layered affine solve contract changed")
    lift = spec["multi_prime_and_dimension_lift"]
    if (
        tuple(lift.get("reconstruction_prime_order", ()))
        != RECONSTRUCTION_PRIMES
        or tuple(lift.get("validation_prime_order", ())) != VALIDATION_PRIMES
        or lift.get("CRT_numerator_bound_A") != 1_000_000
        or lift.get("CRT_denominator_bound_B") != 1_000_000
        or lift.get("CRT_modulus_M") != 1_100_178_405_778_335_937
        or lift.get("two_A_B") != 2_000_000_000_000
        or lift.get("require_M_strictly_greater_than_2AB") is not True
        or lift["D_spin_reconstruction"].get("maximum_polynomial_degree") != 2
        or lift["D_spin_reconstruction"].get(
            "D_loop_is_vector_support_not_a_coefficient_variable"
        )
        is not True
        or lift["D_spin_reconstruction"].get(
            "one_common_polynomial_required_across_D_loop_6_and_8_and_profiles_A_B"
        )
        is not True
        or lift["D_spin_reconstruction"].get(
            "exact_re_substitution_at_all_three_D_spin_values"
        )
        is not True
        or lift["D_spin_reconstruction"].get(
            "three_fit_point_re_substitution_is_interpolation_consistency_not_degree_proof"
        )
        is not True
        or lift["D_spin_reconstruction"].get(
            "overlapping_D_spin_8_10_must_agree_across_D_loop"
        )
        is not True
        or lift["D_spin_reconstruction"].get(
            "D_loop_8_D_spin_12_is_required_fourth_point_degree_holdout"
        )
        is not True
        or lift["D_spin_reconstruction"].get(
            "fourth_point_holdout_never_enters_three_point_fit"
        )
        is not True
        or lift["affine_nullity_nonzero_policy"].get(
            "coordinatewise_CRT_of_arbitrary_RREF_particular_or_kernel_forbidden"
        )
        is not True
        or lift["affine_nullity_nonzero_policy"].get(
            "cross_prime_and_profile_rank_stability_required"
        )
        is not True
        or lift["affine_nullity_nonzero_policy"].get(
            "cross_prime_and_profile_pivot_pattern_stability_required"
        )
        is not True
        or lift["affine_nullity_nonzero_policy"].get(
            "fresh_validation_prime_exact_kernel_check_required"
        )
        is not True
        or lift["validation"].get(
            "validation_primes_never_enter_solve_CRT_gauge_or_pivot_selection"
        )
        is not True
    ):
        raise LayeredFullNumeratorError("multi-prime/dimension-lift contract changed")
    S_contract = spec["S_column_contract"]
    if (
        tuple(S_contract.get("exhaustive_classifications", ()))
        != S_CLASSIFICATIONS
        or S_contract.get("S_is_a_classification_phase_not_an_extra_basis_module")
        is not True
        or S_contract.get(
            "coordinate_annotations_are_auxiliary_not_the_primary_quotient_object"
        )
        is not True
        or S_contract.get("primary_classification_object")
        != "final_canonical_affine_kernel_directions"
        or S_contract.get(
            "every_final_kernel_direction_has_full_vector_support_and_witness"
        )
        is not True
        or S_contract.get("mixed_kernel_directions_are_allowed") is not True
        or S_contract.get("coordinate_axis_alignment_assumed") is not False
        or S_contract.get(
            "mixed_kernel_may_not_be_forced_to_zero_gauged_or_dropped"
        )
        is not True
        or S_contract.get(
            "integration_quotient_columns_may_not_be_set_to_zero_or_dropped"
        )
        is not True
        or S_contract.get(
            "integration_quotient_columns_require_explicit_kernel_support_witness"
        )
        is not True
        or S_contract["regulated_offshell_policy"].get(
            "physical_massless_DimensionCut_may_not_impersonate_regulated_offshell"
        )
        is not True
        or S_contract["regulated_offshell_policy"].get(
            "unique_status_requires_hash_bound_regulated_offshell_provider"
        )
        is not True
        or S_contract["regulated_offshell_policy"].get(
            "provider_unavailable_status"
        )
        != "SOLVED_AFFINE"
        or S_contract["regulated_offshell_policy"].get(
            "VERIFIED_QUOTIENT_requires_each_residual_direction_exact_surface_scaleless_or_IBP_witness"
        )
        is not True
        or S_contract["regulated_offshell_policy"].get(
            "silent_zero_or_drop_when_provider_unavailable"
        )
        is not False
    ):
        raise LayeredFullNumeratorError("S-column classification contract changed")
    boundary = spec["answer_blind_boundary"]
    if (
        boundary.get("row_source")
        != "color_ordered_cut_lhs_of_FullBasisQuotient_column_evaluators"
        or boundary.get("production_AST_and_import_poison_tests_required") is not True
        or not all(
            token
            in (
                " ".join(boundary.get("forbidden_import_modules", ()))
                + " "
                + " ".join(boundary.get("forbidden_row_or_target_sources", ()))
            )
            for token in _FORBIDDEN_TOKENS[:6]
        )
    ):
        raise LayeredFullNumeratorError("answer-blind boundary changed")
    claim = spec["claim_boundary"]
    if (
        claim.get("interface_and_tiny_fixture_tests_complete_before_real_binding")
        is not True
        or claim.get("gate1_entry_certificate_bound") is not True
        or claim.get("gate1_complete") is not True
        or claim.get("phase2_authorized_within_declared_plan_scope") is not True
        or claim.get("production_full_numerator_solve_complete") is not False
        or claim.get("full_basis_quotient_real_hash_bound") is not True
        or claim.get("no_mock_fixture_may_authorize_a_scientific_certificate")
        is not True
        or claim.get("blocker") != PRODUCTION_BLOCKER
    ):
        raise LayeredFullNumeratorError("pending claim boundary changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise LayeredFullNumeratorError(f"cannot load layered StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise LayeredFullNumeratorError("layered StageSpec must be a mapping")
    spec = _plain(dict(parsed))
    validate_stage_spec(spec)
    return spec


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def production_binding_ready(spec: Mapping[str, Any]) -> bool:
    validate_stage_spec(spec)
    return spec["upstream"]["full_basis_quotient"]["binding_state"] == (
        "BOUND_REAL_ARTIFACT"
    )


def require_production_binding(spec: Mapping[str, Any]) -> None:
    if not production_binding_ready(spec):
        raise FullBasisBindingPendingError(PENDING_BLOCKER)


def verify_live_source_pins(spec: Mapping[str, Any]) -> dict[str, str]:
    """Recompute every safe source pin without importing forbidden modules."""

    validate_stage_spec(spec)
    paths = {
        "conventions": spec["upstream"]["conventions"]["path"],
        "full_cut": spec["upstream"]["raw_cut_boundary"]["full_cut_module"],
        "dimension_cut": spec["upstream"]["raw_cut_boundary"][
            "dimension_cut_module"
        ],
        "dimensions": spec["upstream"]["raw_cut_boundary"]["dimensions_module"],
        "explicit_tree": spec["upstream"]["raw_cut_boundary"][
            "explicit_tree_module"
        ],
        "color_ordered_cut_lhs": spec["upstream"]["raw_cut_boundary"][
            "color_ordered_cut_lhs_module"
        ],
        "full_basis_cut_lhs_vectorizer": spec["upstream"]["raw_cut_boundary"][
            "full_basis_cut_lhs_vectorizer_module"
        ],
        "layered_solver": spec["upstream"]["raw_cut_boundary"][
            "layered_solver_module"
        ],
        "full_basis_evaluator": "src/autobcj_minireplay/full_basis_evaluator.py",
        "linear_algebra": spec["upstream"]["exact_linear_algebra"]["module"],
    }
    expected = {
        "conventions": spec["upstream"]["conventions"]["raw_sha256"],
        "full_cut": spec["upstream"]["raw_cut_boundary"][
            "full_cut_source_sha256"
        ],
        "dimension_cut": spec["upstream"]["raw_cut_boundary"][
            "dimension_cut_source_sha256"
        ],
        "dimensions": spec["upstream"]["raw_cut_boundary"][
            "dimensions_source_sha256"
        ],
        "explicit_tree": spec["upstream"]["raw_cut_boundary"][
            "explicit_tree_source_sha256"
        ],
        "color_ordered_cut_lhs": spec["upstream"]["raw_cut_boundary"][
            "color_ordered_cut_lhs_source_sha256"
        ],
        "full_basis_cut_lhs_vectorizer": spec["upstream"]["raw_cut_boundary"][
            "full_basis_cut_lhs_vectorizer_source_sha256"
        ],
        "layered_solver": spec["upstream"]["raw_cut_boundary"][
            "layered_solver_source_sha256"
        ],
        "full_basis_evaluator": spec["upstream"]["full_basis_quotient"][
            "evaluator_source_sha256"
        ],
        "linear_algebra": spec["upstream"]["exact_linear_algebra"]["source_sha256"],
    }
    observed = {label: _sha256_file(ROOT / path) for label, path in paths.items()}
    if observed != expected:
        raise LayeredFullNumeratorError(
            f"live safe-source pins changed: expected={expected}, observed={observed}"
        )
    return observed


def verify_gate1_phase2_authorization(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Verify the pinned Gate1 root and its explicit Phase2 authorization."""

    validate_stage_spec(spec)
    record = spec["upstream"]["gate1_phase2_authorization"]
    certificate_path = ROOT / record["path"]
    bundle_path = ROOT / record["bundle_path"]
    try:
        certificate = json.loads(certificate_path.read_text(encoding="utf-8"))
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LayeredFullNumeratorError(f"cannot load Gate1 authorization: {exc}") from exc
    if (
        verify_artifact(certificate) != record["content_sha256"]
        or certificate["artifact_type"] != record["artifact_type"]
        or certificate["spec_hash"] != record["spec_sha256"]
        or verify_artifact(bundle) != record["bundle_sha256"]
        or certificate["payload"]["status"] != record["required_status"]
        or certificate["payload"]["acceptance"][
            "Phase2_entry_decision_authorized"
        ]
        is not True
        or certificate["payload"]["claim_boundary"][
            "phase2_authorized_within_declared_plan_scope"
        ]
        is not True
    ):
        raise LayeredFullNumeratorError("Gate1 Phase2 authorization verification failed")
    if certificate["content_hash"] not in bundle["payload"]["root_hashes"]:
        raise LayeredFullNumeratorError("Gate1 certificate is not the bundle root")
    return certificate


_BASIS_KEYS = {
    "schema_version",
    "interface_id",
    "provenance_kind",
    "source_binding",
    "module_order",
    "contact_labels",
    "standard_column_count",
    "standard_columns",
    "standard_columns_sha256",
    "orbit_coordinate_count",
    "orbit_coordinates",
    "orbit_coordinates_sha256",
    "symmetry_forced_zero_orbit_count",
    "symmetry_forced_zero_orbits",
    "symmetry_forced_zero_orbits_sha256",
    "standard_expansion_manifest_sha256",
    "evaluator_source_hashes",
    "cut_row_lineage",
    "answer_blind_boundary",
}
_STANDARD_COLUMN_KEYS = {
    "standard_column_id",
    "standard_index",
    "module",
    "contact_label",
    "module_order_index",
    "evaluator",
    "definition_sha256",
    "S_classification",
    "contact_degree",
    "contact_tag",
    "residual_factors",
    "canonical_image_monomial",
    "cut_visibility",
    "cyclic",
    "rooted_reflection",
    "producer_classification",
}
_EVALUATOR_KEYS = {
    "evaluator_id",
    "evaluator_kind",
    "implementation_module",
    "implementation_symbol",
    "source_sha256",
    "definition_sha256",
    "dimension_labels",
    "D_spin_role",
}
_ORBIT_KEYS = {
    "coordinate_id",
    "coordinate_index",
    "module",
    "contact_labels",
    "member_expansion",
    "member_expansion_sha256",
    "S_classification",
    "evaluator",
}
_FORCED_ORBIT_KEYS = {
    "forced_orbit_id",
    "forced_orbit_index",
    "module",
    "contact_labels",
    "member_standard_column_ids",
    "stabilizer_character_witness",
    "stabilizer_character_witness_sha256",
    "producer_forced_orbit_sha256",
    "forced_orbit_sha256",
}
_CUT_ROW_LINEAGE_KEYS = {
    "graph_registry_sha256",
    "basis_interface_sha256",
    "evaluator_audit_sha256",
    "evaluator_source_sha256",
    "color_ordered_cut_lhs_source_sha256",
    "compatible_graph_selection_semantics_sha256",
    "exact_uncut_denominator_semantics_sha256",
    "contact_denominator_cancellation_semantics_sha256",
    "color_ordered_T2_normalization_shared",
    "graph_registry_role",
    "color_dressed_graph_assembly_used",
    "single_master_word_direct_evaluation_allowed",
}


def _validate_evaluator(
    value: Any,
    *,
    label: str,
    source_hashes: Mapping[str, Any],
) -> dict[str, Any]:
    evaluator = dict(_mapping(value, label))
    _exact_keys(evaluator, _EVALUATOR_KEYS, label)
    for key in (
        "evaluator_id",
        "evaluator_kind",
        "implementation_module",
        "implementation_symbol",
    ):
        if not isinstance(evaluator[key], str) or not evaluator[key]:
            raise LayeredFullNumeratorError(f"{label}.{key} must be a nonempty string")
    if evaluator["dimension_labels"] != [
        "D_mom_ext",
        "D_pol_ext",
        "D_loop",
        "D_spin",
    ] or evaluator["D_spin_role"] != (
        "state_count_and_coefficient_interpolation_not_ambient_loop_support"
    ):
        raise LayeredFullNumeratorError(
            f"{label} uses a legacy ambient/two-label dimension schema"
        )
    _require_hash(evaluator["source_sha256"], f"{label}.source_sha256")
    _require_hash(evaluator["definition_sha256"], f"{label}.definition_sha256")
    if source_hashes.get(evaluator["implementation_module"]) != evaluator[
        "source_sha256"
    ]:
        raise LayeredFullNumeratorError(
            f"{label} evaluator source is outside the hash-bound source registry"
        )
    joined = " ".join(
        str(evaluator[key]).lower()
        for key in ("implementation_module", "implementation_symbol")
    )
    if any(token in joined for token in _FORBIDDEN_TOKENS):
        raise LayeredFullNumeratorError(f"{label} imports a forbidden answer source")
    return evaluator


def validate_sanitized_basis_interface(
    data: Mapping[str, Any],
    *,
    allow_test_fixture: bool = False,
) -> None:
    """Validate the frozen orbit interface without consulting any coefficients."""

    root = _mapping(data, "sanitized basis interface")
    _exact_keys(root, _BASIS_KEYS, "sanitized basis interface")
    if root["schema_version"] != 1 or root["interface_id"] != INTERFACE_ID:
        raise LayeredFullNumeratorError("unsupported sanitized basis interface")
    provenance = root["provenance_kind"]
    if provenance not in {"REAL_FULL_BASIS_QUOTIENT", "TEST_ONLY_TINY_FIXTURE"}:
        raise LayeredFullNumeratorError("unknown sanitized basis provenance")
    if provenance == "TEST_ONLY_TINY_FIXTURE" and not allow_test_fixture:
        raise LayeredFullNumeratorError(
            "test-only basis fixture cannot enter a production solve"
        )
    source_binding = _mapping(root["source_binding"], "basis source binding")
    _exact_keys(
        source_binding,
        {
            "artifact_type",
            "spec_sha256",
            "content_sha256",
            "bundle_sha256",
            "interface_artifact_type",
            "interface_content_sha256",
            "evaluator_audit_artifact_type",
            "evaluator_audit_content_sha256",
        },
        "basis source binding",
    )
    if not isinstance(source_binding["artifact_type"], str):
        raise LayeredFullNumeratorError("basis artifact type must be a string")
    for key in (
        "spec_sha256",
        "content_sha256",
        "bundle_sha256",
        "interface_content_sha256",
        "evaluator_audit_content_sha256",
    ):
        _require_hash(source_binding[key], f"basis source binding.{key}")
    if provenance == "REAL_FULL_BASIS_QUOTIENT" and source_binding[
        "artifact_type"
    ] != "FullBasisQuotientCertificate":
        raise LayeredFullNumeratorError("real basis has the wrong artifact type")
    if provenance == "REAL_FULL_BASIS_QUOTIENT" and (
        source_binding["interface_artifact_type"] != "FullBasisInterface"
        or source_binding["evaluator_audit_artifact_type"]
        != "FullBasisEvaluatorAudit"
    ):
        raise LayeredFullNumeratorError("real detached basis lineage has wrong types")
    if tuple(root["module_order"]) != MODULE_ORDER:
        raise LayeredFullNumeratorError("basis module order changed")
    contact_labels = list(_sequence(root["contact_labels"], "contact labels"))
    if (
        not contact_labels
        or any(not isinstance(label, str) or not label for label in contact_labels)
        or len(contact_labels) != len(set(contact_labels))
    ):
        raise LayeredFullNumeratorError("contact labels must be ordered unique strings")
    source_hashes = dict(
        _mapping(root["evaluator_source_hashes"], "evaluator source hashes")
    )
    if not source_hashes:
        raise LayeredFullNumeratorError("the evaluator source registry is empty")
    for module, content_hash in source_hashes.items():
        if not module:
            raise LayeredFullNumeratorError("empty evaluator source module")
        _require_hash(content_hash, f"evaluator source {module}")
        if any(token in module.lower() for token in _FORBIDDEN_TOKENS):
            raise LayeredFullNumeratorError("forbidden answer source in evaluator registry")
    graph_lineage = _mapping(root["cut_row_lineage"], "cut row lineage")
    _exact_keys(graph_lineage, _CUT_ROW_LINEAGE_KEYS, "cut row lineage")
    for key in (
        "graph_registry_sha256",
        "basis_interface_sha256",
        "evaluator_audit_sha256",
        "evaluator_source_sha256",
        "color_ordered_cut_lhs_source_sha256",
        "compatible_graph_selection_semantics_sha256",
        "exact_uncut_denominator_semantics_sha256",
        "contact_denominator_cancellation_semantics_sha256",
    ):
        _require_hash(graph_lineage[key], f"cut row lineage.{key}")
    if (
        graph_lineage["color_ordered_T2_normalization_shared"] is not True
        or graph_lineage["graph_registry_role"]
        != "structural_count_and_membership_cross_audit_only"
        or graph_lineage["color_dressed_graph_assembly_used"] is not False
        or graph_lineage["single_master_word_direct_evaluation_allowed"] is not False
    ):
        raise LayeredFullNumeratorError(
            "basis cut-row lineage changed color/order/descendant semantics"
        )

    columns = list(_sequence(root["standard_columns"], "standard columns"))
    if root["standard_column_count"] != len(columns) or not columns:
        raise LayeredFullNumeratorError("standard column count changed")
    if root["standard_columns_sha256"] != canonical_json_hash(columns):
        raise LayeredFullNumeratorError("standard column commitment is stale")
    column_by_id: dict[str, Mapping[str, Any]] = {}
    for index, raw_column in enumerate(columns):
        column = _mapping(raw_column, f"standard column {index}")
        _exact_keys(column, _STANDARD_COLUMN_KEYS, f"standard column {index}")
        column_id = column["standard_column_id"]
        if (
            not isinstance(column_id, str)
            or not column_id
            or column_id in column_by_id
            or column["standard_index"] != index
        ):
            raise LayeredFullNumeratorError("standard column IDs/order changed")
        module = column["module"]
        if module not in MODULE_ORDER or column["module_order_index"] != MODULE_ORDER.index(
            module
        ):
            raise LayeredFullNumeratorError("standard column module order changed")
        if column["contact_label"] not in contact_labels:
            raise LayeredFullNumeratorError("standard column has unknown contact label")
        classification = column["S_classification"]
        if classification != PENDING_S_CLASSIFICATION:
            raise LayeredFullNumeratorError(
                "basis columns must remain unclassified until the S solve phase"
            )
        degree = column["contact_degree"]
        tag = list(_sequence(column["contact_tag"], "contact tag"))
        required_degree = MODULE_ORDER.index(module)
        if (
            degree != required_degree
            or len(tag) != degree
            or any(type(entry) is not int or not 0 <= entry < 5 for entry in tag)
            or (degree == 2 and tag != sorted(tag))
        ):
            raise LayeredFullNumeratorError("contact degree/tag disagrees with B layer")
        if not isinstance(column["residual_factors"], Mapping):
            raise LayeredFullNumeratorError("residual factors must be a mapping")
        visibility = _mapping(column["cut_visibility"], "column cut visibility")
        if set(visibility) != set(LAYER_ORDER) or any(
            type(visibility[layer]) is not bool for layer in LAYER_ORDER
        ):
            raise LayeredFullNumeratorError("column cut visibility schema changed")
        repeated_B2 = module == "B2" and tag[0] == tag[1]
        expected_visible = {
            layer: (
                module in MODULE_VISIBILITY[layer]
                and not (
                    layer == "B"
                    and module == "B2"
                    and not repeated_B2
                )
            )
            for layer in LAYER_ORDER
        }
        if dict(visibility) != expected_visible:
            raise LayeredFullNumeratorError("column cut visibility disagrees with layer")
        for action_name in ("cyclic", "rooted_reflection"):
            action = _mapping(column[action_name], f"{action_name} action")
            _exact_keys(
                action,
                {"target_column_id", "sign"},
                f"{action_name} action",
            )
            if (
                not isinstance(action["target_column_id"], str)
                or action["sign"] not in (-1, 1)
            ):
                raise LayeredFullNumeratorError("signed symmetry action is invalid")
        producer_classification = _mapping(
            column["producer_classification"], "producer classification"
        )
        if set(producer_classification) != {"cut", "Jacobi", "gauge", "S"} or any(
            value != PENDING_S_CLASSIFICATION
            for value in producer_classification.values()
        ):
            raise LayeredFullNumeratorError(
                "producer basis must be unclassified before the S phase"
            )
        _require_hash(column["definition_sha256"], "standard column definition")
        evaluator = _validate_evaluator(
            column["evaluator"],
            label=f"standard column {index}.evaluator",
            source_hashes=source_hashes,
        )
        if evaluator["definition_sha256"] != column["definition_sha256"]:
            raise LayeredFullNumeratorError("column/evaluator definition hash mismatch")
        column_by_id[column_id] = column
    for column in columns:
        for action_name in ("cyclic", "rooted_reflection"):
            if column[action_name]["target_column_id"] not in column_by_id:
                raise LayeredFullNumeratorError("symmetry action targets an unknown column")

    coordinates = list(
        _sequence(root["orbit_coordinates"], "orbit coordinates")
    )
    if root["orbit_coordinate_count"] != len(coordinates) or not coordinates:
        raise LayeredFullNumeratorError("orbit coordinate count changed")
    if root["orbit_coordinates_sha256"] != canonical_json_hash(coordinates):
        raise LayeredFullNumeratorError("orbit coordinate commitment is stale")
    seen_coordinate_ids: set[str] = set()
    seen_standard_ids: set[str] = set()
    expansion_manifest = []
    for index, raw_coordinate in enumerate(coordinates):
        coordinate = _mapping(raw_coordinate, f"orbit coordinate {index}")
        _exact_keys(coordinate, _ORBIT_KEYS, f"orbit coordinate {index}")
        coordinate_id = coordinate["coordinate_id"]
        if (
            not isinstance(coordinate_id, str)
            or not coordinate_id
            or coordinate_id in seen_coordinate_ids
            or coordinate["coordinate_index"] != index
        ):
            raise LayeredFullNumeratorError("orbit coordinate IDs/order changed")
        seen_coordinate_ids.add(coordinate_id)
        module = coordinate["module"]
        if module not in MODULE_ORDER:
            raise LayeredFullNumeratorError("orbit coordinate has unknown module")
        classification = coordinate["S_classification"]
        if classification != PENDING_S_CLASSIFICATION:
            raise LayeredFullNumeratorError("orbit was classified before the S phase")
        members = list(
            _sequence(coordinate["member_expansion"], "orbit member expansion")
        )
        if not members or coordinate["member_expansion_sha256"] != canonical_json_hash(
            members
        ):
            raise LayeredFullNumeratorError("orbit member expansion is empty or stale")
        member_contacts = []
        for member_index, raw_member in enumerate(members):
            member = _mapping(raw_member, f"orbit member {member_index}")
            _exact_keys(
                member,
                {"standard_column_id", "coefficient"},
                f"orbit member {member_index}",
            )
            member_id = member["standard_column_id"]
            if member_id not in column_by_id or member_id in seen_standard_ids:
                raise LayeredFullNumeratorError(
                    "orbit expansions must partition the full standard basis"
                )
            coefficient = member["coefficient"]
            if type(coefficient) is not int or coefficient == 0:
                raise LayeredFullNumeratorError(
                    "orbit expansion coefficients must be explicit nonzero integers"
                )
            standard = column_by_id[member_id]
            if standard["module"] != module or standard["S_classification"] != classification:
                raise LayeredFullNumeratorError(
                    "an orbit mixes module or S-classification sectors"
                )
            seen_standard_ids.add(member_id)
            if standard["contact_label"] not in member_contacts:
                member_contacts.append(standard["contact_label"])
        expected_contacts = [
            label for label in contact_labels if label in set(member_contacts)
        ]
        if coordinate["contact_labels"] != expected_contacts:
            raise LayeredFullNumeratorError("orbit contact-label order changed")
        _validate_evaluator(
            coordinate["evaluator"],
            label=f"orbit coordinate {index}.evaluator",
            source_hashes=source_hashes,
        )
        expansion_manifest.append(
            {
                "orbit_kind": "ACTIVE_INVARIANT_COORDINATE",
                "coordinate_id": coordinate_id,
                "member_expansion": members,
            }
        )
    forced_orbits = list(
        _sequence(root["symmetry_forced_zero_orbits"], "forced-zero orbits")
    )
    if (
        root["symmetry_forced_zero_orbit_count"] != len(forced_orbits)
        or root["symmetry_forced_zero_orbits_sha256"]
        != canonical_json_hash(forced_orbits)
    ):
        raise LayeredFullNumeratorError("forced-zero orbit commitment is stale")
    forced_ids = set()
    for index, raw_forced in enumerate(forced_orbits):
        forced = _mapping(raw_forced, f"forced-zero orbit {index}")
        _exact_keys(forced, _FORCED_ORBIT_KEYS, f"forced-zero orbit {index}")
        forced_id = forced["forced_orbit_id"]
        if (
            not isinstance(forced_id, str)
            or not forced_id
            or forced_id in forced_ids
            or forced["forced_orbit_index"] != index
            or forced["module"] not in MODULE_ORDER
        ):
            raise LayeredFullNumeratorError("forced-zero orbit ID/order/module changed")
        forced_ids.add(forced_id)
        member_ids = list(
            _sequence(
                forced["member_standard_column_ids"],
                "forced-zero member IDs",
            )
        )
        if (
            not member_ids
            or len(member_ids) != len(set(member_ids))
            or any(
                member_id not in column_by_id or member_id in seen_standard_ids
                for member_id in member_ids
            )
            or any(
                column_by_id[member_id]["module"] != forced["module"]
                for member_id in member_ids
            )
        ):
            raise LayeredFullNumeratorError(
                "active and forced symmetry orbits must partition standard columns"
            )
        member_contacts = {
            column_by_id[member_id]["contact_label"] for member_id in member_ids
        }
        if forced["contact_labels"] != [
            label for label in contact_labels if label in member_contacts
        ]:
            raise LayeredFullNumeratorError("forced orbit contact labels changed")
        witness = _mapping(
            forced["stabilizer_character_witness"],
            "stabilizer character witness",
        )
        _exact_keys(
            witness,
            {
                "stabilizer_word",
                "representative_standard_column_id",
                "action_sign",
                "required_character",
                "character_mismatch",
                "exact_constraint",
                "invariant_coordinate_dimension",
            },
            "stabilizer character witness",
        )
        if (
            not isinstance(witness["stabilizer_word"], list)
            or not witness["stabilizer_word"]
            or witness["representative_standard_column_id"] not in member_ids
            or witness["action_sign"] not in (-1, 1)
            or witness["required_character"] not in (-1, 1)
            or witness["character_mismatch"]
            is not (witness["action_sign"] != witness["required_character"])
            or witness["character_mismatch"] is not True
            or witness["exact_constraint"]
            != "(action_sign-required_character)*c=0_over_Q"
            or witness["invariant_coordinate_dimension"] != 0
            or forced["stabilizer_character_witness_sha256"]
            != canonical_json_hash(dict(witness))
        ):
            raise LayeredFullNumeratorError(
                "forced-zero stabilizer character witness is invalid"
            )
        _require_hash(
            forced["producer_forced_orbit_sha256"],
            "forced-zero producer orbit",
        )
        science = {
            key: forced[key] for key in forced if key != "forced_orbit_sha256"
        }
        if forced["forced_orbit_sha256"] != canonical_json_hash(science):
            raise LayeredFullNumeratorError("forced-zero orbit hash is stale")
        seen_standard_ids.update(member_ids)
        expansion_manifest.append(
            {
                "orbit_kind": "SYMMETRY_FORCED_ZERO",
                "forced_orbit_id": forced_id,
                "member_standard_column_ids": member_ids,
                "stabilizer_character_witness_sha256": forced[
                    "stabilizer_character_witness_sha256"
                ],
            }
        )
    if seen_standard_ids != set(column_by_id):
        raise LayeredFullNumeratorError(
            "active plus forced symmetry ledger omitted standard basis columns"
        )
    if root["standard_expansion_manifest_sha256"] != canonical_json_hash(
        expansion_manifest
    ):
        raise LayeredFullNumeratorError("full standard expansion manifest is stale")
    answer_blind = _mapping(root["answer_blind_boundary"], "basis answer blind boundary")
    if dict(answer_blind) != {
        "known_numerator_coefficients_present": False,
        "current_formula_coefficients_present": False,
        "benchmark_targets_present": False,
        "pre_solved_weights_present": False,
        "symmetry_is_explicit_hash_bound_constraint": True,
        "all_standard_columns_retained_in_active_or_forced_ledger": True,
        "forced_zero_orbits_have_character_mismatch_witnesses": True,
    }:
        raise LayeredFullNumeratorError("basis answer-blind attestation changed")


def sanitize_full_basis_quotient_artifact(
    artifact: Mapping[str, Any],
    spec: Mapping[str, Any],
    *,
    basis_interface_artifact: Mapping[str, Any] | None = None,
    evaluator_audit_artifact: Mapping[str, Any] | None = None,
    bundle_artifact: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Adapt the real detached FullBasis schema into the solver-only boundary.

    The certificate, bundle, basis interface and evaluator audit are all
    independently verified against the StageSpec.  Only coefficient-free basis
    descriptors and symmetry data are copied.  No graph/color assembly payload
    or known numerator source is read by this adapter.
    """

    require_production_binding(spec)
    binding = spec["upstream"]["full_basis_quotient"]
    if basis_interface_artifact is None:
        basis_interface_artifact = read_artifact(ROOT / binding["expected_interface_path"])
    if evaluator_audit_artifact is None:
        evaluator_audit_artifact = read_artifact(
            ROOT / binding["expected_evaluator_audit_path"]
        )
    if bundle_artifact is None:
        bundle_artifact = read_artifact(ROOT / binding["expected_bundle_path"])
    try:
        certificate_hash = verify_artifact(artifact)
        interface_hash = verify_artifact(basis_interface_artifact)
        evaluator_audit_hash = verify_artifact(evaluator_audit_artifact)
        bundle_hash = verify_artifact(bundle_artifact)
    except ArtifactValidationError as exc:
        raise LayeredFullNumeratorError(
            f"real FullBasisQuotient binding mismatch: {exc}"
        ) from exc
    if (
        certificate_hash != binding["content_sha256"]
        or artifact["artifact_type"] != binding["expected_artifact_type"]
        or artifact["spec_hash"] != binding["spec_sha256"]
        or interface_hash != binding["interface_sha256"]
        or basis_interface_artifact["artifact_type"]
        != binding["expected_interface_artifact_type"]
        or basis_interface_artifact["spec_hash"] != binding["spec_sha256"]
        or evaluator_audit_hash != binding["evaluator_audit_sha256"]
        or evaluator_audit_artifact["artifact_type"]
        != binding["expected_evaluator_audit_artifact_type"]
        or evaluator_audit_artifact["spec_hash"] != binding["spec_sha256"]
        or bundle_hash != binding["bundle_sha256"]
        or bundle_artifact["artifact_type"]
        != binding["expected_bundle_artifact_type"]
        or bundle_artifact["spec_hash"] != binding["spec_sha256"]
    ):
        raise LayeredFullNumeratorError("real FullBasisQuotient binding mismatch")

    members = list(bundle_artifact["payload"]["members"])
    member_bindings = {
        (member["artifact_type"], member["content_hash"])
        for member in members
    }
    required_members = {
        (artifact["artifact_type"], artifact["content_hash"]),
        (
            basis_interface_artifact["artifact_type"],
            basis_interface_artifact["content_hash"],
        ),
        (
            evaluator_audit_artifact["artifact_type"],
            evaluator_audit_artifact["content_hash"],
        ),
    }
    if not required_members <= member_bindings or artifact["content_hash"] not in (
        bundle_artifact["payload"]["root_hashes"]
    ):
        raise LayeredFullNumeratorError("FullBasis bundle omits a bound detached member")
    if evaluator_audit_artifact["upstream_hashes"] != [
        basis_interface_artifact["content_hash"]
    ] or artifact["upstream_hashes"] != [evaluator_audit_artifact["content_hash"]]:
        raise LayeredFullNumeratorError("FullBasis detached DAG lineage changed")

    certificate_payload = _mapping(artifact["payload"], "FullBasis certificate payload")
    producer = _mapping(
        basis_interface_artifact["payload"], "FullBasis interface payload"
    )
    evaluator_audit = _mapping(
        evaluator_audit_artifact["payload"], "FullBasis evaluator audit payload"
    )
    if (
        certificate_payload.get("status")
        != "FULL_BASIS_CONTACT_QUOTIENT_WITH_REPEATED_DOUBLE_SECTOR_VERIFIED"
        or producer.get("status")
        != "FULL_BASIS_SANITIZED_SOLVER_INTERFACE_FROZEN"
        or evaluator_audit.get("status")
        != "FULL_BASIS_EXACT_EVALUATOR_ROUTING_DESCENDANT_VERIFIED"
        or evaluator_audit.get(
            "known_numerator_support_coefficients_or_targets_consumed"
        )
        is not False
    ):
        raise LayeredFullNumeratorError("FullBasis acceptance/answer-blind status changed")
    columns_raw = list(_sequence(producer["basis_columns"], "producer basis columns"))
    if (
        producer.get("basis_columns_sha256") != binding["basis_columns_sha256"]
        or producer.get("column_order_sha256") != binding["column_order_sha256"]
        or len(columns_raw) != 10_724
        or producer["evaluator"].get("source_sha256")
        != binding["evaluator_source_sha256"]
        or producer["evaluator"].get("dimension_labels")
        != ["D_mom_ext", "D_pol_ext", "D_loop", "D_spin"]
    ):
        raise LayeredFullNumeratorError("FullBasis column/evaluator ledger changed")

    contact_labels: list[str] = []
    standard_columns: list[dict[str, Any]] = []
    standard_by_id: dict[str, dict[str, Any]] = {}
    classification_map = {
        "cut": "cut_constrained",
        "Jacobi": "Jacobi_determined",
        "gauge": "canonical_gauge_fixed",
        "S": "integration_quotiented_S",
    }
    evaluator_source = binding["evaluator_source_sha256"]
    for index, raw in enumerate(columns_raw):
        column = dict(_mapping(raw, f"producer basis column {index}"))
        if column.get("basis_index") != index or column.get("layer") not in MODULE_ORDER:
            raise LayeredFullNumeratorError("producer basis order/module changed")
        module = column["layer"]
        tag = list(column["contact_tag"])
        contact_label = f"{module}:{json.dumps(tag, separators=(',', ':'))}"
        if contact_label not in contact_labels:
            contact_labels.append(contact_label)
        definition_sha256 = canonical_json_hash(column)
        visibility = {
            layer: bool(column["cut_visibility"][layer])
            for layer in LAYER_ORDER[:-1]
        }
        visibility["S"] = True
        producer_classification = {
            target: column["classification"][source]
            for target, source in classification_map.items()
        }
        sanitized_column = {
            "standard_column_id": column["column_id"],
            "standard_index": index,
            "module": module,
            "contact_label": contact_label,
            "module_order_index": MODULE_ORDER.index(module),
            "evaluator": {
                "evaluator_id": f"full-basis-standard:{column['column_id']}",
                "evaluator_kind": "FULL_BASIS_STANDARD_COLUMN_FOUR_DIMENSION_PROFILE_V1",
                "implementation_module": "autobcj_minireplay.full_basis_evaluator",
                "implementation_symbol": "evaluate_basis_columns",
                "source_sha256": evaluator_source,
                "definition_sha256": definition_sha256,
                "dimension_labels": ["D_mom_ext", "D_pol_ext", "D_loop", "D_spin"],
                "D_spin_role": "state_count_and_coefficient_interpolation_not_ambient_loop_support",
            },
            "definition_sha256": definition_sha256,
            "S_classification": PENDING_S_CLASSIFICATION,
            "contact_degree": column["contact_degree"],
            "contact_tag": tag,
            "residual_factors": column["residual_factors"],
            "canonical_image_monomial": column["canonical_image_monomial"],
            "cut_visibility": visibility,
            "cyclic": {
                "target_column_id": column["cyclic"]["target_column_id"],
                "sign": column["cyclic"]["sign"],
            },
            "rooted_reflection": {
                "target_column_id": column["rooted_reflection"]["target_column_id"],
                "sign": column["rooted_reflection"]["sign"],
            },
            "producer_classification": producer_classification,
        }
        standard_columns.append(sanitized_column)
        standard_by_id[sanitized_column["standard_column_id"]] = sanitized_column

    projection = _mapping(
        producer["symmetry_restricted_projection"],
        "producer symmetry-restricted projection",
    )
    active_raw = list(projection["active_required_character_orbit_expansions"])
    orbit_coordinates: list[dict[str, Any]] = []
    expansion_manifest: list[dict[str, Any]] = []
    for index, raw in enumerate(active_raw):
        active = dict(_mapping(raw, f"producer active orbit {index}"))
        members = [
            {
                "standard_column_id": member["column_id"],
                "coefficient": member["coefficient"],
            }
            for member in active["expansion"]
        ]
        modules = {standard_by_id[item["standard_column_id"]]["module"] for item in members}
        if len(modules) != 1:
            raise LayeredFullNumeratorError("producer symmetry orbit mixes contact modules")
        module = next(iter(modules))
        member_contacts = {
            standard_by_id[item["standard_column_id"]]["contact_label"]
            for item in members
        }
        definition_sha256 = canonical_json_hash(active)
        coordinate = {
            "coordinate_id": active["coordinate_id"],
            "coordinate_index": index,
            "module": module,
            "contact_labels": [
                label for label in contact_labels if label in member_contacts
            ],
            "member_expansion": members,
            "member_expansion_sha256": canonical_json_hash(members),
            "S_classification": PENDING_S_CLASSIFICATION,
            "evaluator": {
                "evaluator_id": f"full-basis-orbit:{active['coordinate_id']}",
                "evaluator_kind": "FULL_BASIS_ORBIT_SUM_FOUR_DIMENSION_PROFILE_V1",
                "implementation_module": "autobcj_minireplay.full_basis_evaluator",
                "implementation_symbol": "evaluate_descendant_basis_columns",
                "source_sha256": evaluator_source,
                "definition_sha256": definition_sha256,
                "dimension_labels": ["D_mom_ext", "D_pol_ext", "D_loop", "D_spin"],
                "D_spin_role": "state_count_and_coefficient_interpolation_not_ambient_loop_support",
            },
        }
        orbit_coordinates.append(coordinate)
        expansion_manifest.append(
            {
                "orbit_kind": "ACTIVE_INVARIANT_COORDINATE",
                "coordinate_id": coordinate["coordinate_id"],
                "member_expansion": members,
            }
        )

    forced_orbits: list[dict[str, Any]] = []
    for index, raw in enumerate(projection["symmetry_forced_zero_orbits"]):
        forced_raw = dict(_mapping(raw, f"producer forced orbit {index}"))
        member_ids = list(forced_raw["member_column_ids"])
        modules = {standard_by_id[column_id]["module"] for column_id in member_ids}
        if len(modules) != 1:
            raise LayeredFullNumeratorError("producer forced orbit mixes contact modules")
        module = next(iter(modules))
        member_contacts = {standard_by_id[column_id]["contact_label"] for column_id in member_ids}
        negative = forced_raw["negative_stabilizer_witness"]
        witness = {
            "stabilizer_word": [negative["stabilizer_group_word_witness"]],
            "representative_standard_column_id": negative["source_column_id"],
            # The producer has already combined the representation action,
            # coefficient transport and required group character along the
            # stabilizer word.  A negative combined sign is precisely the
            # obstruction to a +1 invariant coordinate.
            "action_sign": negative["required_character_mismatch_sign"],
            "required_character": 1,
            "character_mismatch": negative["character_mismatch"],
            "exact_constraint": "(action_sign-required_character)*c=0_over_Q",
            "invariant_coordinate_dimension": 0,
        }
        forced = {
            "forced_orbit_id": forced_raw["orbit_id"],
            "forced_orbit_index": index,
            "module": module,
            "contact_labels": [
                label for label in contact_labels if label in member_contacts
            ],
            "member_standard_column_ids": member_ids,
            "stabilizer_character_witness": witness,
            "stabilizer_character_witness_sha256": canonical_json_hash(witness),
            "producer_forced_orbit_sha256": canonical_json_hash(forced_raw),
        }
        forced["forced_orbit_sha256"] = canonical_json_hash(forced)
        forced_orbits.append(forced)
        expansion_manifest.append(
            {
                "orbit_kind": "SYMMETRY_FORCED_ZERO",
                "forced_orbit_id": forced["forced_orbit_id"],
                "member_standard_column_ids": member_ids,
                "stabilizer_character_witness_sha256": forced[
                    "stabilizer_character_witness_sha256"
                ],
            }
        )

    compatible_semantics = {
        "selection": "cartesian_product_of_planar_cubic_corner_resolutions",
        "ordering": "rooted_contiguous_color_ordered_blocks",
        "registry_use": "structural_count_and_membership_cross_audit_only",
    }
    denominator_semantics = {
        "term": "N_g/product(uncut cubic propagators)",
        "inversion": "exact_nonzero_finite_field_inverse_per_compatible_graph",
    }
    cancellation_semantics = {
        "repeated_B2_numerator_factor": "Y_u^2*N_uu",
        "compatible_box_uncut_denominator": "Y_u",
        "cut_integrand_after_cancellation": "Y_u*N_uu",
    }
    sanitized = {
        "schema_version": 1,
        "interface_id": INTERFACE_ID,
        "provenance_kind": "REAL_FULL_BASIS_QUOTIENT",
        "source_binding": {
            "artifact_type": artifact["artifact_type"],
            "spec_sha256": artifact["spec_hash"],
            "content_sha256": artifact["content_hash"],
            "bundle_sha256": bundle_artifact["content_hash"],
            "interface_artifact_type": basis_interface_artifact["artifact_type"],
            "interface_content_sha256": basis_interface_artifact["content_hash"],
            "evaluator_audit_artifact_type": evaluator_audit_artifact["artifact_type"],
            "evaluator_audit_content_sha256": evaluator_audit_artifact["content_hash"],
        },
        "module_order": list(MODULE_ORDER),
        "contact_labels": contact_labels,
        "standard_column_count": len(standard_columns),
        "standard_columns": standard_columns,
        "standard_columns_sha256": canonical_json_hash(standard_columns),
        "orbit_coordinate_count": len(orbit_coordinates),
        "orbit_coordinates": orbit_coordinates,
        "orbit_coordinates_sha256": canonical_json_hash(orbit_coordinates),
        "symmetry_forced_zero_orbit_count": len(forced_orbits),
        "symmetry_forced_zero_orbits": forced_orbits,
        "symmetry_forced_zero_orbits_sha256": canonical_json_hash(forced_orbits),
        "standard_expansion_manifest_sha256": canonical_json_hash(expansion_manifest),
        "evaluator_source_hashes": {
            "autobcj_minireplay.full_basis_evaluator": evaluator_source
        },
        "cut_row_lineage": {
            "graph_registry_sha256": spec["upstream"]["graph_registry"]["registry_sha256"],
            "basis_interface_sha256": basis_interface_artifact["content_hash"],
            "evaluator_audit_sha256": evaluator_audit_artifact["content_hash"],
            "evaluator_source_sha256": evaluator_source,
            "color_ordered_cut_lhs_source_sha256": spec["upstream"]["raw_cut_boundary"]["color_ordered_cut_lhs_source_sha256"],
            "compatible_graph_selection_semantics_sha256": canonical_json_hash(compatible_semantics),
            "exact_uncut_denominator_semantics_sha256": canonical_json_hash(denominator_semantics),
            "contact_denominator_cancellation_semantics_sha256": canonical_json_hash(cancellation_semantics),
            "color_ordered_T2_normalization_shared": True,
            "graph_registry_role": "structural_count_and_membership_cross_audit_only",
            "color_dressed_graph_assembly_used": False,
            "single_master_word_direct_evaluation_allowed": False,
        },
        "answer_blind_boundary": {
            "known_numerator_coefficients_present": False,
            "current_formula_coefficients_present": False,
            "benchmark_targets_present": False,
            "pre_solved_weights_present": False,
            "symmetry_is_explicit_hash_bound_constraint": True,
            "all_standard_columns_retained_in_active_or_forced_ledger": True,
            "forced_zero_orbits_have_character_mismatch_witnesses": True,
        },
    }
    validate_sanitized_basis_interface(sanitized)
    return sanitized


def collapse_standard_row_to_orbits(
    standard_row: Sequence[int],
    basis: Mapping[str, Any],
    prime: int,
    *,
    allow_test_fixture: bool = False,
) -> list[int]:
    """Evaluate exact signed orbit sums from a row on the full standard basis."""

    validate_sanitized_basis_interface(
        basis, allow_test_fixture=allow_test_fixture
    )
    if len(standard_row) != basis["standard_column_count"]:
        raise LayeredFullNumeratorError("standard row width differs from full basis")
    canonical = [int(value) % prime for value in standard_row]
    index_by_id = {
        column["standard_column_id"]: column["standard_index"]
        for column in basis["standard_columns"]
    }
    return [
        sum(
            member["coefficient"]
            * canonical[index_by_id[member["standard_column_id"]]]
            for member in coordinate["member_expansion"]
        )
        % prime
        for coordinate in basis["orbit_coordinates"]
    ]


def expand_orbit_vector_to_standard(
    orbit_vector: Sequence[int],
    basis: Mapping[str, Any],
    prime: int,
    *,
    allow_test_fixture: bool = False,
) -> list[int]:
    """Expand one orbit-coordinate coefficient vector to every standard column."""

    validate_sanitized_basis_interface(
        basis, allow_test_fixture=allow_test_fixture
    )
    if len(orbit_vector) != basis["orbit_coordinate_count"]:
        raise LayeredFullNumeratorError("orbit vector width changed")
    result = [0] * basis["standard_column_count"]
    index_by_id = {
        column["standard_column_id"]: column["standard_index"]
        for column in basis["standard_columns"]
    }
    for value, coordinate in zip(orbit_vector, basis["orbit_coordinates"]):
        canonical = int(value) % prime
        for member in coordinate["member_expansion"]:
            standard_index = index_by_id[member["standard_column_id"]]
            result[standard_index] = (
                result[standard_index]
                + canonical * member["coefficient"]
            ) % prime
    return result


@dataclass(frozen=True, slots=True)
class CompiledOrbitProjection:
    """Validated sparse standard-to-orbit projection reused for every row."""

    standard_column_count: int
    orbit_coordinate_count: int
    member_pairs: tuple[tuple[tuple[int, int], ...], ...]
    standard_columns_sha256: str
    orbit_coordinates_sha256: str
    projection_sha256: str

    def collapse(self, standard_row: Sequence[int], prime: int) -> list[int]:
        if len(standard_row) != self.standard_column_count:
            raise LayeredFullNumeratorError("compiled projection row width changed")
        canonical = [int(value) % prime for value in standard_row]
        return [
            sum(canonical[index] * coefficient for index, coefficient in members)
            % prime
            for members in self.member_pairs
        ]


def compile_orbit_projection(
    basis: Mapping[str, Any], *, allow_test_fixture: bool = False
) -> CompiledOrbitProjection:
    """Validate the full basis once and freeze its sparse orbit projection."""

    validate_sanitized_basis_interface(basis, allow_test_fixture=allow_test_fixture)
    index_by_id = {
        column["standard_column_id"]: column["standard_index"]
        for column in basis["standard_columns"]
    }
    member_pairs = tuple(
        tuple(
            (index_by_id[member["standard_column_id"]], member["coefficient"])
            for member in coordinate["member_expansion"]
        )
        for coordinate in basis["orbit_coordinates"]
    )
    science = {
        "standard_column_count": basis["standard_column_count"],
        "orbit_coordinate_count": basis["orbit_coordinate_count"],
        "member_pairs": [
            [list(pair) for pair in members] for members in member_pairs
        ],
        "standard_columns_sha256": basis["standard_columns_sha256"],
        "orbit_coordinates_sha256": basis["orbit_coordinates_sha256"],
    }
    return CompiledOrbitProjection(
        standard_column_count=basis["standard_column_count"],
        orbit_coordinate_count=basis["orbit_coordinate_count"],
        member_pairs=member_pairs,
        standard_columns_sha256=basis["standard_columns_sha256"],
        orbit_coordinates_sha256=basis["orbit_coordinates_sha256"],
        projection_sha256=canonical_json_hash(science),
    )


def collapse_standard_row_to_orbits_compiled(
    standard_row: Sequence[int],
    projection: CompiledOrbitProjection,
    prime: int,
) -> list[int]:
    """O(nnz) hot path after one strict basis validation."""

    if not isinstance(projection, CompiledOrbitProjection):
        raise LayeredFullNumeratorError("compiled orbit projection type changed")
    return projection.collapse(standard_row, prime)


def sanitized_basis_runtime_diagnostics(
    basis: Mapping[str, Any], *, allow_test_fixture: bool = False
) -> dict[str, Any]:
    """Derive non-normative active/forced/contact counts from the bound ledger."""

    validate_sanitized_basis_interface(basis, allow_test_fixture=allow_test_fixture)
    active_by_module = {
        module: sum(
            coordinate["module"] == module
            for coordinate in basis["orbit_coordinates"]
        )
        for module in MODULE_ORDER
    }
    forced_by_module = {
        module: sum(
            forced["module"] == module
            for forced in basis["symmetry_forced_zero_orbits"]
        )
        for module in MODULE_ORDER
    }
    standard_by_id = {
        column["standard_column_id"]: column for column in basis["standard_columns"]
    }
    repeated_B2 = 0
    distinct_B2 = 0
    for coordinate in basis["orbit_coordinates"]:
        if coordinate["module"] != "B2":
            continue
        tags = {
            tuple(standard_by_id[member["standard_column_id"]]["contact_tag"])
            for member in coordinate["member_expansion"]
        }
        is_repeated = {tag[0] == tag[1] for tag in tags}
        if len(is_repeated) != 1:
            raise LayeredFullNumeratorError("B2 orbit mixes repeated/distinct contacts")
        if next(iter(is_repeated)):
            repeated_B2 += 1
        else:
            distinct_B2 += 1
    diagnostics = {
        "active_orbits_by_module": active_by_module,
        "forced_zero_orbits_by_module": forced_by_module,
        "active_B2_repeated_orbits": repeated_B2,
        "active_B2_distinct_orbits": distinct_B2,
        "visibility_rank_upper_bounds_not_generic_rank_claims": {
            "M": active_by_module["B0"],
            "B_new": active_by_module["B1"] + repeated_B2,
            "T_remaining_distinct_B2": distinct_B2,
        },
        "diagnostic_counts_are_derived_not_stage_spec_acceptance_constants": True,
    }
    diagnostics["diagnostics_sha256"] = canonical_json_hash(diagnostics)
    return diagnostics


_PROFILE_INPUT_KEYS = {
    "schema_version",
    "interface_id",
    "provenance_kind",
    "basis_interface_sha256",
    "profile",
    "backend",
    "S_classifications",
    "S_classifications_sha256",
    "integration_quotient_subspace",
    "integration_quotient_subspace_sha256",
    "equations",
    "equation_manifest_sha256",
    "answer_blind_attestation",
}
_PROFILE_KEYS = {
    "prime",
    "prime_role",
    "profile_id",
    "D_mom_ext",
    "D_pol_ext",
    "D_loop",
    "D_spin",
    "kinematic_profile_ordinal",
}
_BACKEND_KEYS = {
    "backend_id",
    "target_definition",
    "full_cut_source_sha256",
    "dimension_cut_source_sha256",
    "explicit_tree_source_sha256",
}
_CLASSIFICATION_KEYS = {
    "coordinate_id",
    "classification",
    "witness",
    "witness_sha256",
}
_QUOTIENT_SUBSPACE_KEYS = {
    "subspace_id",
    "generator_coordinate_system",
    "generators",
    "mixed_support_allowed",
    "coordinate_axis_alignment_assumed",
    "exact_surface_scaleless_or_IBP_witness_required",
    "absent_regulated_provider_directions_are_unresolved_affine",
}
_QUOTIENT_GENERATOR_KEYS = {
    "generator_id",
    "vector_mod_prime",
    "vector_sha256",
    "support_coordinate_ids",
    "witness",
    "witness_sha256",
}
_EQUATION_KEYS = {
    "equation_id",
    "layer_id",
    "topology",
    "constraint_origin",
    "backend_id",
    "target_source",
    "row_source",
    "row_orbit_coordinates",
    "row_sha256",
    "target_mod_prime",
    "target_sha256",
    "target_D_spin",
    "target_profile_sha256",
    "kinematics_sha256",
    "cut_sample_sha256",
    "cut_sample_cache_object_sha256",
    "shared_orbit_cut_row_object_sha256",
    "color_ordered_cut_lhs_lineage_sha256",
    "compatible_graph_selection_sha256",
    "exact_uncut_denominators_sha256",
    "contact_denominator_cancellation_sha256",
    "descendant_evaluation_sha256",
    "graph_registry_structural_cross_audit_sha256",
    "row_D_spin_independent",
    "evaluator_manifest_sha256",
    "equation_sha256",
}


def _equation_science(equation: Mapping[str, Any]) -> dict[str, Any]:
    return {key: equation[key] for key in equation if key != "equation_sha256"}


def make_sanitized_equation(
    *,
    equation_id: str,
    layer_id: str,
    topology: Sequence[int],
    constraint_origin: str,
    row_orbit_coordinates: Sequence[int],
    target_mod_prime: int,
    prime: int,
    kinematics_sha256: str,
    evaluator_manifest_sha256: str,
    cut_sample_sha256: str | None = None,
    cut_sample_cache_object_sha256: str | None = None,
    shared_orbit_cut_row_object_sha256: str | None = None,
    color_ordered_cut_lhs_lineage_sha256: str | None = None,
    compatible_graph_selection_sha256: str | None = None,
    exact_uncut_denominators_sha256: str | None = None,
    contact_denominator_cancellation_sha256: str | None = None,
    descendant_evaluation_sha256: str | None = None,
    graph_registry_structural_cross_audit_sha256: str | None = None,
    target_D_spin: int | None = None,
    target_profile_sha256: str | None = None,
) -> dict[str, Any]:
    """Freeze one tiny-fixture or production equation in the strict schema."""

    if constraint_origin == "DIRECT_T2_TREE_CUT":
        backend_id = T2_BACKEND_ID
        target_source = "direct_T2_tree_product_physical_state_sum"
    elif constraint_origin == "JACOBI_IDENTITY":
        backend_id = "STRUCTURAL_IDENTITY"
        target_source = "zero_from_declared_Jacobi_identity"
    elif constraint_origin == "CANONICAL_GAUGE_CONDITION":
        backend_id = "STRUCTURAL_IDENTITY"
        target_source = "zero_from_hash_bound_canonical_gauge_condition"
    elif constraint_origin == "REGULATED_OFFSHELL_CONSTRAINT":
        backend_id = "REGULATED_OFFSHELL"
        target_source = "direct_hash_bound_regulated_offshell_constraint"
    else:
        raise LayeredFullNumeratorError("unknown sanitized equation origin")
    row = [int(value) % prime for value in row_orbit_coordinates]
    target = int(target_mod_prime) % prime
    equation = {
        "equation_id": equation_id,
        "layer_id": layer_id,
        "topology": list(topology),
        "constraint_origin": constraint_origin,
        "backend_id": backend_id,
        "target_source": target_source,
        "row_source": (
            "COLOR_ORDERED_COMPATIBLE_GRAPH_CUT_LHS"
            if constraint_origin == "DIRECT_T2_TREE_CUT"
            else "DECLARED_STRUCTURAL_FULL_BASIS_ROW"
        ),
        "row_orbit_coordinates": row,
        "row_sha256": hash_full_cut_row(row, prime),
        "target_mod_prime": target,
        "target_sha256": canonical_json_hash(
            {
                "prime": prime,
                "constraint_origin": constraint_origin,
                "target_mod_prime": target,
            }
        ),
        "target_D_spin": target_D_spin,
        "target_profile_sha256": target_profile_sha256
        or evaluator_manifest_sha256,
        "kinematics_sha256": kinematics_sha256,
        "cut_sample_sha256": cut_sample_sha256 or kinematics_sha256,
        "cut_sample_cache_object_sha256": (
            cut_sample_cache_object_sha256 or kinematics_sha256
        ),
        "shared_orbit_cut_row_object_sha256": shared_orbit_cut_row_object_sha256
        or evaluator_manifest_sha256,
        "color_ordered_cut_lhs_lineage_sha256": color_ordered_cut_lhs_lineage_sha256
        or evaluator_manifest_sha256,
        "compatible_graph_selection_sha256": compatible_graph_selection_sha256
        or evaluator_manifest_sha256,
        "exact_uncut_denominators_sha256": exact_uncut_denominators_sha256
        or evaluator_manifest_sha256,
        "contact_denominator_cancellation_sha256": contact_denominator_cancellation_sha256
        or evaluator_manifest_sha256,
        "descendant_evaluation_sha256": descendant_evaluation_sha256
        or evaluator_manifest_sha256,
        "graph_registry_structural_cross_audit_sha256": graph_registry_structural_cross_audit_sha256
        or evaluator_manifest_sha256,
        "row_D_spin_independent": constraint_origin == "DIRECT_T2_TREE_CUT",
        "evaluator_manifest_sha256": evaluator_manifest_sha256,
    }
    equation["equation_sha256"] = canonical_json_hash(equation)
    return equation


def _validate_classifications(
    raw_records: Any,
    basis: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    records = list(_sequence(raw_records, "S classifications"))
    coordinate_ids = [
        coordinate["coordinate_id"] for coordinate in basis["orbit_coordinates"]
    ]
    if len(records) != len(coordinate_ids):
        raise LayeredFullNumeratorError(
            "S phase must classify every orbit coordinate exactly once"
        )
    by_id: dict[str, str] = {}
    normalized = []
    for index, raw_record in enumerate(records):
        record = dict(_mapping(raw_record, f"S classification {index}"))
        _exact_keys(record, _CLASSIFICATION_KEYS, f"S classification {index}")
        coordinate_id = record["coordinate_id"]
        classification = record["classification"]
        if (
            coordinate_id != coordinate_ids[index]
            or coordinate_id in by_id
            or classification not in S_CLASSIFICATIONS
        ):
            raise LayeredFullNumeratorError("S classification order/type changed")
        witness = _mapping(record["witness"], "S classification witness")
        if not witness or record["witness_sha256"] != canonical_json_hash(dict(witness)):
            raise LayeredFullNumeratorError("S classification witness is empty or stale")
        expected_type = {
            "cut-constrained": "CUT_CONSTRAINT_WITNESS",
            "Jacobi": "JACOBI_RELATION_WITNESS",
            "canonical-gauge": "CANONICAL_GAUGE_WITNESS",
            "regulated-offshell": "REGULATED_OFFSHELL_WITNESS",
            "integration-quotient": "INTEGRATION_QUOTIENT_RETAINED_WITNESS",
        }[classification]
        if witness.get("witness_type") != expected_type:
            raise LayeredFullNumeratorError("S classification witness type changed")
        by_id[coordinate_id] = classification
        normalized.append(record)
    return normalized, by_id


def _validate_integration_quotient_subspace(
    raw: Any,
    basis: Mapping[str, Any],
    prime: int,
    *,
    allow_test_fixture: bool,
) -> tuple[dict[str, Any], list[list[int]]]:
    """Validate an explicit (possibly mixed-support) quotient subspace."""

    record = dict(_mapping(raw, "integration quotient subspace"))
    _exact_keys(record, _QUOTIENT_SUBSPACE_KEYS, "integration quotient subspace")
    if (
        not isinstance(record["subspace_id"], str)
        or not record["subspace_id"]
        or record["generator_coordinate_system"]
        != "canonical_orbit_coordinates"
        or record["mixed_support_allowed"] is not True
        or record["coordinate_axis_alignment_assumed"] is not False
        or record["exact_surface_scaleless_or_IBP_witness_required"] is not True
        or record["absent_regulated_provider_directions_are_unresolved_affine"]
        is not True
    ):
        raise LayeredFullNumeratorError("integration quotient subspace policy changed")
    coordinate_ids = [
        coordinate["coordinate_id"] for coordinate in basis["orbit_coordinates"]
    ]
    generators_raw = list(_sequence(record["generators"], "quotient generators"))
    if generators_raw and not allow_test_fixture:
        raise LayeredFullNumeratorError(
            "production integration-quotient generators require a strict replayable surface/scaleless/IBP artifact provider"
        )
    generators: list[list[int]] = []
    seen_ids: set[str] = set()
    allowed_witnesses = {
        "EXACT_SURFACE_TERM_IDENTITY",
        "EXACT_SCALELESS_INTEGRAL_IDENTITY",
        "EXACT_IBP_ZERO_IDENTITY",
    }
    if allow_test_fixture:
        allowed_witnesses.add("TEST_ONLY_EXACT_INTEGRATION_QUOTIENT")
    for index, raw_generator in enumerate(generators_raw):
        generator = _mapping(raw_generator, f"quotient generator {index}")
        _exact_keys(generator, _QUOTIENT_GENERATOR_KEYS, f"quotient generator {index}")
        generator_id = generator["generator_id"]
        vector = list(_sequence(generator["vector_mod_prime"], "quotient vector"))
        if (
            not isinstance(generator_id, str)
            or not generator_id
            or generator_id in seen_ids
            or len(vector) != len(coordinate_ids)
            or any(type(value) is not int or not 0 <= value < prime for value in vector)
            or not any(vector)
            or generator["vector_sha256"] != canonical_json_hash(vector)
        ):
            raise LayeredFullNumeratorError("quotient generator vector/ID changed")
        seen_ids.add(generator_id)
        support = [coordinate_ids[i] for i, value in enumerate(vector) if value]
        if generator["support_coordinate_ids"] != support:
            raise LayeredFullNumeratorError("quotient generator support ledger is stale")
        witness = dict(_mapping(generator["witness"], "quotient generator witness"))
        if (
            witness.get("witness_type") not in allowed_witnesses
            or not witness.get("source_ids")
            or generator["witness_sha256"] != canonical_json_hash(witness)
        ):
            raise LayeredFullNumeratorError(
                "quotient direction lacks an exact surface/scaleless/IBP witness"
            )
        generators.append(vector)
    if rank_mod_prime(generators, prime, backend="auto") != len(generators):
        raise LayeredFullNumeratorError("integration quotient generators are dependent")
    return record, generators


def validate_sanitized_profile_input(
    data: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    allow_test_fixture: bool = False,
    require_layer_coverage: bool = True,
) -> None:
    """Validate one prime/profile input and its complete answer-blind row set."""

    validate_sanitized_basis_interface(
        basis, allow_test_fixture=allow_test_fixture
    )
    root = _mapping(data, "sanitized profile input")
    _exact_keys(root, _PROFILE_INPUT_KEYS, "sanitized profile input")
    if root["schema_version"] != 1 or root["interface_id"] != (
        "layered-full-numerator-profile-input-v1"
    ):
        raise LayeredFullNumeratorError("unsupported sanitized profile input")
    provenance = root["provenance_kind"]
    if provenance not in {"REAL_T2_FULL_BASIS_ROWS", "TEST_ONLY_TINY_FIXTURE"}:
        raise LayeredFullNumeratorError("unknown profile input provenance")
    if provenance == "REAL_T2_FULL_BASIS_ROWS":
        raise LayeredFullNumeratorError(
            "dense per-D_spin production profile rows are forbidden; use shared-row references and the grouped streaming solver"
        )
    if provenance == "TEST_ONLY_TINY_FIXTURE" and not allow_test_fixture:
        raise LayeredFullNumeratorError("test-only rows cannot enter production")
    if root["basis_interface_sha256"] != canonical_json_hash(dict(basis)):
        raise LayeredFullNumeratorError("profile rows bind another basis interface")
    profile = _mapping(root["profile"], "profile")
    _exact_keys(profile, _PROFILE_KEYS, "profile")
    prime = profile["prime"]
    if not _is_prime(prime) or prime % 2 == 0:
        raise LayeredFullNumeratorError("profile prime must be an odd prime")
    if profile["prime_role"] not in {
        "RECONSTRUCTION",
        "SEALED_VALIDATION",
        "TEST_FIXTURE",
    }:
        raise LayeredFullNumeratorError("unknown profile prime role")
    if provenance != "TEST_ONLY_TINY_FIXTURE" and profile["prime_role"] == "TEST_FIXTURE":
        raise LayeredFullNumeratorError("production rows use a fixture prime role")
    if provenance == "TEST_ONLY_TINY_FIXTURE" and profile["prime_role"] != "TEST_FIXTURE":
        raise LayeredFullNumeratorError("fixture rows claim a production prime role")
    if (
        profile["D_mom_ext"] != 4
        or profile["D_pol_ext"] not in (6, 8)
        or profile["D_loop"] != profile["D_pol_ext"]
        or profile["D_spin"] not in (
            profile["D_loop"],
            profile["D_loop"] + 2,
            profile["D_loop"] + 4,
        )
        or profile["kinematic_profile_ordinal"] not in (0, 1)
        or not isinstance(profile["profile_id"], str)
    ):
        raise LayeredFullNumeratorError("profile dimensions/identity changed")
    typed_dimension_profile = DimensionProfile(
        profile["D_mom_ext"],
        profile["D_pol_ext"],
        profile["D_loop"],
        profile["D_spin"],
    )
    expected_dimension_profile_sha256 = hash_dimension_profile(
        typed_dimension_profile
    )
    backend = _mapping(root["backend"], "backend")
    _exact_keys(backend, _BACKEND_KEYS, "backend")
    if (
        backend["backend_id"] != T2_BACKEND_ID
        or backend["target_definition"]
        != "direct_T2_tree_product_physical_state_sum_without_known_numerator_subtraction"
    ):
        raise LayeredFullNumeratorError("profile targets are not direct independent T2 cuts")
    for key in (
        "full_cut_source_sha256",
        "dimension_cut_source_sha256",
        "explicit_tree_source_sha256",
    ):
        _require_hash(backend[key], f"backend.{key}")

    classifications, _classification_by_id = _validate_classifications(
        root["S_classifications"], basis
    )
    if root["S_classifications_sha256"] != canonical_json_hash(classifications):
        raise LayeredFullNumeratorError("S classification manifest is stale")
    quotient_subspace, quotient_generators = _validate_integration_quotient_subspace(
        root["integration_quotient_subspace"],
        basis,
        prime,
        allow_test_fixture=allow_test_fixture,
    )
    if root["integration_quotient_subspace_sha256"] != canonical_json_hash(
        quotient_subspace
    ):
        raise LayeredFullNumeratorError("integration quotient subspace commitment is stale")
    coordinates = basis["orbit_coordinates"]
    modules = [coordinate["module"] for coordinate in coordinates]
    coordinate_ids = [coordinate["coordinate_id"] for coordinate in coordinates]
    standard_by_id = {
        column["standard_column_id"]: column for column in basis["standard_columns"]
    }
    repeated_B2_by_coordinate = []
    for coordinate in coordinates:
        if coordinate["module"] != "B2":
            repeated_B2_by_coordinate.append(False)
            continue
        repeated_flags = {
            (
                standard_by_id[member["standard_column_id"]]["contact_tag"][0]
                == standard_by_id[member["standard_column_id"]]["contact_tag"][1]
            )
            for member in coordinate["member_expansion"]
        }
        if len(repeated_flags) != 1:
            raise LayeredFullNumeratorError(
                "a symmetry orbit mixes repeated and distinct B2 contacts"
            )
        repeated_B2_by_coordinate.append(next(iter(repeated_flags)))
    equations = list(_sequence(root["equations"], "equations"))
    if not equations or root["equation_manifest_sha256"] != canonical_json_hash(
        equations
    ):
        raise LayeredFullNumeratorError("equation manifest is empty or stale")
    equation_ids: set[str] = set()
    observed_modules = {layer: set() for layer in LAYER_ORDER}
    previous_key: tuple[int, str] | None = None
    for index, raw_equation in enumerate(equations):
        equation = _mapping(raw_equation, f"equation {index}")
        _exact_keys(equation, _EQUATION_KEYS, f"equation {index}")
        equation_id = equation["equation_id"]
        layer = equation["layer_id"]
        if (
            not isinstance(equation_id, str)
            or not equation_id
            or equation_id in equation_ids
            or layer not in LAYER_ORDER
        ):
            raise LayeredFullNumeratorError("equation ID/layer changed")
        key = (LAYER_ORDER.index(layer), equation_id)
        if previous_key is not None and key <= previous_key:
            raise LayeredFullNumeratorError("equations must be ordered by layer then ID")
        previous_key = key
        equation_ids.add(equation_id)
        row = list(_sequence(equation["row_orbit_coordinates"], "equation row"))
        if (
            len(row) != len(coordinates)
            or any(type(value) is not int or not 0 <= value < prime for value in row)
            or equation["row_sha256"] != hash_full_cut_row(row, prime)
        ):
            raise LayeredFullNumeratorError("equation row width/residues/hash changed")
        nonzero_modules = {
            modules[column] for column, value in enumerate(row) if value
        }
        if not nonzero_modules <= MODULE_VISIBILITY[layer]:
            raise LayeredFullNumeratorError(
                f"{layer} equation violates module visibility"
            )
        if layer == "B" and any(
            value
            and modules[column] == "B2"
            and not repeated_B2_by_coordinate[column]
            for column, value in enumerate(row)
        ):
            raise LayeredFullNumeratorError(
                "box row exposes a distinct B2[i,j] contact; only repeated B2[i,i] is visible"
            )
        observed_modules[layer].update(nonzero_modules)
        origin = equation["constraint_origin"]
        if origin not in CONSTRAINT_ORIGINS:
            raise LayeredFullNumeratorError("unknown equation constraint origin")
        if layer != "S" and origin != "DIRECT_T2_TREE_CUT":
            raise LayeredFullNumeratorError("M/B/T/D accept only direct T2 cut equations")
        topology = list(_sequence(equation["topology"], "equation topology"))
        if origin == "DIRECT_T2_TREE_CUT":
            allowed_topologies = {
                "M": {(1, 1, 1, 1, 1)},
                "B": {
                    (2, 1, 1, 1),
                    (1, 2, 1, 1),
                    (1, 1, 2, 1),
                    (1, 1, 1, 2),
                },
                "T": {
                    (1, 1, 3),
                    (1, 3, 1),
                    (3, 1, 1),
                    (1, 2, 2),
                    (2, 1, 2),
                    (2, 2, 1),
                },
                "D": {(2, 3), (3, 2)},
                "S": {(2, 3), (3, 2)} if allow_test_fixture else set(),
            }
            if (
                equation["backend_id"] != T2_BACKEND_ID
                or equation["target_source"]
                != "direct_T2_tree_product_physical_state_sum"
                or not topology
                or sum(topology) != 5
                or any(type(value) is not int or value <= 0 for value in topology)
                or tuple(topology) not in allowed_topologies[layer]
            ):
                raise LayeredFullNumeratorError("direct cut target lineage changed")
        else:
            if equation["backend_id"] not in {
                "STRUCTURAL_IDENTITY",
                "REGULATED_OFFSHELL",
            }:
                raise LayeredFullNumeratorError("structural constraint backend changed")
            if origin == "REGULATED_OFFSHELL_CONSTRAINT" and tuple(topology) not in {
                (1, 4),
                (4, 1),
            }:
                raise LayeredFullNumeratorError(
                    "regulated offshell constraint has the wrong topology"
                )
            if origin in {"JACOBI_IDENTITY", "CANONICAL_GAUGE_CONDITION"} and equation[
                "target_mod_prime"
            ] != 0:
                raise LayeredFullNumeratorError("homogeneous identity has nonzero target")
        target = equation["target_mod_prime"]
        if type(target) is not int or not 0 <= target < prime:
            raise LayeredFullNumeratorError("target is not a canonical field residue")
        if equation["target_D_spin"] != profile["D_spin"]:
            raise LayeredFullNumeratorError("equation target binds another D_spin cell")
        _require_hash(equation["target_profile_sha256"], "equation target profile")
        if equation["target_profile_sha256"] != expected_dimension_profile_sha256:
            raise LayeredFullNumeratorError("equation target profile hash changed")
        if equation["target_sha256"] != canonical_json_hash(
            {
                "prime": prime,
                "constraint_origin": origin,
                "target_mod_prime": target,
            }
        ):
            raise LayeredFullNumeratorError("target commitment is stale")
        _require_hash(equation["kinematics_sha256"], "equation kinematics")
        _require_hash(equation["cut_sample_sha256"], "equation cut sample")
        _require_hash(
            equation["cut_sample_cache_object_sha256"],
            "equation cut sample cache object",
        )
        for hash_field in (
            "shared_orbit_cut_row_object_sha256",
            "color_ordered_cut_lhs_lineage_sha256",
            "compatible_graph_selection_sha256",
            "exact_uncut_denominators_sha256",
            "contact_denominator_cancellation_sha256",
            "descendant_evaluation_sha256",
            "graph_registry_structural_cross_audit_sha256",
        ):
            _require_hash(equation[hash_field], f"equation {hash_field}")
        if equation["evaluator_manifest_sha256"] != basis[
            "orbit_coordinates_sha256"
        ]:
            raise LayeredFullNumeratorError("equation used another evaluator manifest")
        expected_row_source = (
            "COLOR_ORDERED_COMPATIBLE_GRAPH_CUT_LHS"
            if origin == "DIRECT_T2_TREE_CUT"
            else "DECLARED_STRUCTURAL_FULL_BASIS_ROW"
        )
        if equation["row_source"] != expected_row_source:
            raise LayeredFullNumeratorError("equation row came from a forbidden source")
        if equation["row_D_spin_independent"] is not (
            origin == "DIRECT_T2_TREE_CUT"
        ):
            raise LayeredFullNumeratorError("equation D_spin row-reuse claim changed")
        if (
            provenance == "REAL_T2_FULL_BASIS_ROWS"
            and origin == "DIRECT_T2_TREE_CUT"
            and equation["shared_orbit_cut_row_object_sha256"]
            == equation["evaluator_manifest_sha256"]
        ):
            raise LayeredFullNumeratorError(
                "production direct row lacks a detached shared-row object"
            )
        if equation["equation_sha256"] != canonical_json_hash(
            _equation_science(equation)
        ):
            raise LayeredFullNumeratorError("equation commitment is stale")
        # Coordinate annotations are deliberately non-authoritative here:
        # Jacobi, gauge and quotient directions may have mixed coordinate
        # support.  The exact full-vector quotient check follows below.
    for generator in quotient_generators:
        if any(
            _dot(equation["row_orbit_coordinates"], generator, prime)
            for equation in equations
        ):
            raise LayeredFullNumeratorError(
                "integration-quotient direction was constrained, gauged or dropped"
            )
    if require_layer_coverage:
        for layer in LAYER_ORDER:
            if not REQUIRED_NEW_VISIBILITY[layer] <= observed_modules[layer]:
                raise LayeredFullNumeratorError(
                    f"{layer} layer lacks required joint module visibility"
                )
        # The triple layer must contain B1 and B2 in the same joint matrix,
        # not two disconnected calls that discard cross-layer parameters.
        triple_rows = [
            equation["row_orbit_coordinates"]
            for equation in equations
            if equation["layer_id"] == "T"
        ]
        if not triple_rows or not {
            modules[index]
            for row in triple_rows
            for index, value in enumerate(row)
            if value
        } >= {"B1", "B2"}:
            raise LayeredFullNumeratorError("triples do not jointly expose B1+B2")
    attestation = _mapping(root["answer_blind_attestation"], "answer blind attestation")
    if dict(attestation) != {
        "known_numerator_consumed": False,
        "current_formula_coefficients_consumed": False,
        "benchmark_target_consumed": False,
        "pre_solved_weights_consumed": False,
        "rows_from_full_basis_evaluator_only": True,
        "targets_from_direct_T2_or_declared_structural_constraints_only": True,
    }:
        raise LayeredFullNumeratorError("profile answer-blind attestation changed")


def _dot(left: Sequence[int], right: Sequence[int], prime: int) -> int:
    return sum(a * b for a, b in zip(left, right)) % prime


def _coordinates_in_span(
    vector: Sequence[int], generators: Sequence[Sequence[int]], prime: int
) -> list[int] | None:
    """Return exact generator coefficients, or ``None`` outside the span."""

    if not generators:
        return [] if not any(int(value) % prime for value in vector) else None
    matrix = [
        [int(generator[index]) % prime for generator in generators]
        for index in range(len(vector))
    ]
    try:
        coefficients, _kernel, _pivots = solve_affine_mod(
            matrix,
            [int(value) % prime for value in vector],
            prime,
            variable_count=len(generators),
            backend="auto",
        )
    except ValueError as exc:
        if "inconsistent" in str(exc):
            return None
        raise
    return coefficients


def _matrix_times_vector(
    matrix: Sequence[Sequence[int]], vector: Sequence[int], prime: int
) -> list[int]:
    return [_dot(row, vector, prime) for row in matrix]


def _compose_kernel(
    ambient_kernel: Sequence[Sequence[int]],
    parameter_kernel: Sequence[Sequence[int]],
    prime: int,
) -> list[list[int]]:
    if not parameter_kernel:
        return []
    ambient_width = len(ambient_kernel[0]) if ambient_kernel else 0
    return [
        [
            sum(
                parameter_vector[index] * ambient_kernel[index][coordinate]
                for index in range(len(ambient_kernel))
            )
            % prime
            for coordinate in range(ambient_width)
        ]
        for parameter_vector in parameter_kernel
    ]


def _translate_particular(
    particular: Sequence[int],
    kernel: Sequence[Sequence[int]],
    parameters: Sequence[int],
    prime: int,
) -> list[int]:
    return [
        (
            particular[coordinate]
            + sum(
                parameters[index] * kernel[index][coordinate]
                for index in range(len(kernel))
            )
        )
        % prime
        for coordinate in range(len(particular))
    ]


def _inconsistency_witness(
    matrix: Sequence[Sequence[int]],
    target: Sequence[int],
    prime: int,
    *,
    variable_count: int,
    equation_ids: Sequence[str],
) -> dict[str, Any]:
    rank = rank_mod_prime(matrix, prime, backend="auto")
    augmented = [list(row) + [value] for row, value in zip(matrix, target)]
    augmented_rank = rank_mod_prime(augmented, prime, backend="auto")
    if augmented_rank <= rank:
        raise LayeredFullNumeratorError(
            "requested inconsistency witness for a consistent system"
        )
    transpose = [
        [matrix[row][column] for row in range(len(matrix))]
        for column in range(variable_count)
    ]
    _zero, left_kernel, _pivots = solve_affine_mod(
        transpose,
        [0] * variable_count,
        prime,
        variable_count=len(matrix),
        backend="auto",
    )
    relation = next(
        (vector for vector in left_kernel if _dot(vector, target, prime)),
        None,
    )
    if relation is None:
        raise LayeredFullNumeratorError("failed to derive left-kernel obstruction")
    row_contraction = [
        sum(relation[row] * matrix[row][column] for row in range(len(matrix)))
        % prime
        for column in range(variable_count)
    ]
    target_contraction = _dot(relation, target, prime)
    if any(row_contraction) or target_contraction == 0:
        raise LayeredFullNumeratorError("invalid left-kernel obstruction witness")
    return {
        "rank_A": rank,
        "rank_Augmented": augmented_rank,
        "rank_Augmented_strictly_greater_than_rank_A": True,
        "matrix_sha256": canonical_json_hash([list(row) for row in matrix]),
        "target_sha256": canonical_json_hash(list(target)),
        "equation_ids": list(equation_ids),
        "left_kernel_relation": relation,
        "left_kernel_relation_sha256": canonical_json_hash(relation),
        "left_relation_row_contraction_mod_prime": row_contraction,
        "left_relation_target_contraction_mod_prime": target_contraction,
    }


def _same_affine_space(
    left_particular: Sequence[int],
    left_kernel: Sequence[Sequence[int]],
    right_particular: Sequence[int],
    right_kernel: Sequence[Sequence[int]],
    prime: int,
) -> bool:
    if len(left_particular) != len(right_particular):
        return False
    left_rank = rank_mod_prime(left_kernel, prime, backend="auto")
    right_rank = rank_mod_prime(right_kernel, prime, backend="auto")
    if left_rank != right_rank:
        return False
    combined_rank = rank_mod_prime(
        [*left_kernel, *right_kernel], prime, backend="auto"
    )
    if combined_rank != left_rank:
        return False
    difference = [
        (left - right) % prime
        for left, right in zip(left_particular, right_particular)
    ]
    return rank_mod_prime([*left_kernel, difference], prime, backend="auto") == (
        left_rank
    )


def _standard_expansion_payload(
    particular: Sequence[int],
    kernel: Sequence[Sequence[int]],
    basis: Mapping[str, Any],
    prime: int,
    *,
    allow_test_fixture: bool,
) -> dict[str, Any]:
    standard_particular = expand_orbit_vector_to_standard(
        particular,
        basis,
        prime,
        allow_test_fixture=allow_test_fixture,
    )
    forced_ids = [
        member_id
        for forced in basis["symmetry_forced_zero_orbits"]
        for member_id in forced["member_standard_column_ids"]
    ]
    standard_index = {
        column["standard_column_id"]: column["standard_index"]
        for column in basis["standard_columns"]
    }
    if any(standard_particular[standard_index[column_id]] for column_id in forced_ids):
        raise LayeredFullNumeratorError("forced-zero standard column acquired a coefficient")
    sparse_kernel_rows = []
    fixture_dense_kernel = []
    for row_index, vector in enumerate(kernel):
        standard_vector = expand_orbit_vector_to_standard(
            vector,
            basis,
            prime,
            allow_test_fixture=allow_test_fixture,
        )
        if any(standard_vector[standard_index[column_id]] for column_id in forced_ids):
            raise LayeredFullNumeratorError("forced-zero standard column acquired a coefficient")
        sparse = [
            {"standard_index": index, "value_mod_prime": value}
            for index, value in enumerate(standard_vector)
            if value
        ]
        sparse_kernel_rows.append(
            {
                "row_index": row_index,
                "sparse_entries": sparse,
                "sparse_entries_sha256": canonical_json_hash(sparse),
                "dense_row_sha256": canonical_json_hash(standard_vector),
            }
        )
        if allow_test_fixture:
            fixture_dense_kernel.append(standard_vector)
    result = {
        "coordinate_restriction": (
            "exact_required_character_active_orbits_plus_explicit_forced_zero_orbits"
        ),
        "standard_column_count": basis["standard_column_count"],
        "orbit_coordinate_count": basis["orbit_coordinate_count"],
        "standard_expansion_manifest_sha256": basis[
            "standard_expansion_manifest_sha256"
        ],
        "particular_standard_basis": standard_particular,
        "particular_standard_basis_sha256": canonical_json_hash(
            standard_particular
        ),
        "kernel_basis_standard_basis_storage": "CONTENT_ADDRESSED_SPARSE_ROWS_V1",
        "kernel_basis_standard_basis_shape": [
            len(kernel),
            basis["standard_column_count"],
        ],
        "kernel_basis_standard_basis_sparse_rows": sparse_kernel_rows,
        "kernel_basis_standard_basis_sparse_rows_sha256": canonical_json_hash(
            sparse_kernel_rows
        ),
        "sparse_rows_are_complete_and_exactly_dense_reconstructible": True,
        "all_dense_rows_were_stream_verified_before_discard": True,
        "symmetry_forced_zero_orbit_count": basis[
            "symmetry_forced_zero_orbit_count"
        ],
        "symmetry_forced_zero_orbits_sha256": basis[
            "symmetry_forced_zero_orbits_sha256"
        ],
        "forced_zero_standard_column_ids": forced_ids,
        "forced_zero_standard_coefficients_verified": True,
        "all_standard_columns_retained_in_active_or_forced_ledger": True,
        "symmetry_was_hash_bound_constraint_not_silent_column_deletion": True,
    }
    if allow_test_fixture:
        result["kernel_basis_standard_basis"] = fixture_dense_kernel
        result["kernel_basis_standard_basis_sha256"] = canonical_json_hash(
            fixture_dense_kernel
        )
    return result


def solve_layered_profile(
    data: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    allow_test_fixture: bool = False,
    require_layer_coverage: bool = True,
) -> dict[str, Any]:
    """Solve one exact profile while propagating and normalizing every kernel."""

    validate_sanitized_profile_input(
        data,
        basis,
        allow_test_fixture=allow_test_fixture,
        require_layer_coverage=require_layer_coverage,
    )
    prime = data["profile"]["prime"]
    coordinate_count = basis["orbit_coordinate_count"]
    equations = list(data["equations"])
    classifications = {
        record["coordinate_id"]: record["classification"]
        for record in data["S_classifications"]
    }
    coordinate_ids = [
        coordinate["coordinate_id"] for coordinate in basis["orbit_coordinates"]
    ]
    quotient_subspace, quotient_generators = _validate_integration_quotient_subspace(
        data["integration_quotient_subspace"],
        basis,
        prime,
        allow_test_fixture=allow_test_fixture,
    )

    particular = [0] * coordinate_count
    kernel = [
        [1 if row == column else 0 for row in range(coordinate_count)]
        for column in range(coordinate_count)
    ]
    accumulated_matrix: list[list[int]] = []
    accumulated_target: list[int] = []
    accumulated_ids: list[str] = []
    layer_records = []
    obstruction = None
    inconsistent_layer = None

    for layer in LAYER_ORDER:
        layer_equations = [
            equation for equation in equations if equation["layer_id"] == layer
        ]
        layer_matrix = [
            list(equation["row_orbit_coordinates"])
            for equation in layer_equations
        ]
        layer_target = [equation["target_mod_prime"] for equation in layer_equations]
        parameter_count_before = len(kernel)
        substituted_matrix = [
            [_dot(row, direction, prime) for direction in kernel]
            for row in layer_matrix
        ]
        substituted_target = [
            (target - _dot(row, particular, prime)) % prime
            for row, target in zip(layer_matrix, layer_target)
        ]
        accumulated_matrix.extend(layer_matrix)
        accumulated_target.extend(layer_target)
        accumulated_ids.extend(
            equation["equation_id"] for equation in layer_equations
        )
        try:
            parameter_particular, parameter_kernel, parameter_pivots = (
                solve_affine_mod(
                    substituted_matrix,
                    substituted_target,
                    prime,
                    variable_count=parameter_count_before,
                    backend="auto",
                )
            )
        except ValueError as exc:
            if "inconsistent" not in str(exc):
                raise
            obstruction = _inconsistency_witness(
                accumulated_matrix,
                accumulated_target,
                prime,
                variable_count=coordinate_count,
                equation_ids=accumulated_ids,
            )
            inconsistent_layer = layer
            layer_records.append(
                {
                    "layer_id": layer,
                    "internal_status": "INCONSISTENT",
                    "equation_count": len(layer_equations),
                    "parameter_count_before": parameter_count_before,
                    "substituted_matrix_sha256": canonical_json_hash(
                        substituted_matrix
                    ),
                    "substituted_target_sha256": canonical_json_hash(
                        substituted_target
                    ),
                    "obstruction": obstruction,
                    "all_prior_nullspace_parameters_substituted": True,
                }
            )
            break

        propagated_particular = _translate_particular(
            particular, kernel, parameter_particular, prime
        )
        propagated_kernel = _compose_kernel(kernel, parameter_kernel, prime)
        canonical_particular, canonical_kernel, canonical_pivots = solve_affine_mod(
            accumulated_matrix,
            accumulated_target,
            prime,
            variable_count=coordinate_count,
            backend="auto",
        )
        if not _same_affine_space(
            propagated_particular,
            propagated_kernel,
            canonical_particular,
            canonical_kernel,
            prime,
        ):
            raise LayeredFullNumeratorError(
                f"{layer} propagated and canonical affine spaces differ"
            )
        particular = canonical_particular
        kernel = canonical_kernel
        residuals = [
            (_dot(row, particular, prime) - target) % prime
            for row, target in zip(accumulated_matrix, accumulated_target)
        ]
        kernel_residuals = [
            [_dot(row, vector, prime) for row in accumulated_matrix]
            for vector in kernel
        ]
        if any(residuals) or any(
            value for vector in kernel_residuals for value in vector
        ):
            raise LayeredFullNumeratorError("canonical affine space fails accumulated rows")
        internal_status = "UNIQUE" if not kernel else "SOLVED_AFFINE"
        layer_records.append(
            {
                "layer_id": layer,
                "internal_status": internal_status,
                "equation_count": len(layer_equations),
                "constraint_origins": sorted(
                    {equation["constraint_origin"] for equation in layer_equations}
                ),
                "parameter_count_before": parameter_count_before,
                "parameter_count_after": len(kernel),
                "parameter_reduction": parameter_count_before - len(kernel),
                "substituted_matrix_shape": [
                    len(substituted_matrix),
                    parameter_count_before,
                ],
                "substituted_matrix_rank": rank_mod_prime(
                    substituted_matrix, prime, backend="auto"
                ),
                "substituted_matrix_sha256": canonical_json_hash(
                    substituted_matrix
                ),
                "substituted_target_sha256": canonical_json_hash(
                    substituted_target
                ),
                "parameter_pivots": parameter_pivots,
                "canonical_accumulated_pivots": canonical_pivots,
                "particular_orbit_sha256": canonical_json_hash(particular),
                "canonical_kernel_basis_orbit_sha256": canonical_json_hash(kernel),
                "canonical_kernel_normalization": (
                    "RREF_free_columns_in_frozen_orbit_coordinate_order"
                ),
                "all_prior_nullspace_parameters_substituted": True,
                "propagated_to_canonical_affine_space_verified": True,
                "accumulated_particular_residuals_zero": True,
                "accumulated_kernel_residuals_zero": True,
            }
        )

    expansion = _standard_expansion_payload(
        particular,
        kernel,
        basis,
        prime,
        allow_test_fixture=allow_test_fixture,
    )
    classification_records = []
    for index, coordinate_id in enumerate(coordinate_ids):
        classification = classifications[coordinate_id]
        constraints = [
            equation["equation_id"]
            for equation in equations
            if equation["row_orbit_coordinates"][index]
        ]
        kernel_support = [
            kernel_index
            for kernel_index, vector in enumerate(kernel)
            if vector[index]
        ]
        record = {
            "coordinate_id": coordinate_id,
            "classification": classification,
            "annotation_role": "AUXILIARY_COORDINATE_LABEL_NOT_A_KERNEL_AXIS_CLAIM",
            "expected_constraint_origin": CLASSIFICATION_ORIGINS[classification],
            "constraint_equation_count": len(constraints),
            "constraint_equation_ids_sha256": canonical_json_hash(constraints),
            "particular_value_mod_prime": particular[index],
            "kernel_support_count": len(kernel_support),
            "kernel_support_indices_sha256": canonical_json_hash(kernel_support),
            "retained_in_strict_full_numerator_coordinate_space": True,
            "silently_dropped_or_set_to_zero": False,
        }
        if allow_test_fixture:
            record["constraint_equation_ids"] = constraints
            record["kernel_support_indices"] = kernel_support
        if classification == "integration-quotient":
            record["coordinate_annotation_non_authority"] = {
                "individual_coordinate_may_appear_in_cut_rows": True,
                "quotient_is_decided_only_on_full_kernel_directions": True,
            }
        classification_records.append(record)

    kernel_direction_records = []
    all_kernel_directions_quotiented = bool(kernel)
    for direction_index, vector in enumerate(kernel):
        coefficients = _coordinates_in_span(vector, quotient_generators, prime)
        quotiented = coefficients is not None
        all_kernel_directions_quotiented = (
            all_kernel_directions_quotiented and quotiented
        )
        sparse_support = [
            {"coordinate_index": index, "value_mod_prime": value}
            for index, value in enumerate(vector)
            if value
        ]
        kernel_direction_records.append(
            {
                "direction_index": direction_index,
                "canonical_vector_sha256": canonical_json_hash(vector),
                "sparse_full_vector_support": sparse_support,
                "sparse_full_vector_support_sha256": canonical_json_hash(
                    sparse_support
                ),
                "classification": (
                    "integration-quotient" if quotiented else "unresolved-affine"
                ),
                "quotient_generator_coefficients_mod_prime": coefficients,
                "quotient_subspace_sha256": data[
                    "integration_quotient_subspace_sha256"
                ],
                "mixed_coordinate_support_allowed": True,
                "silently_gauged_dropped_or_set_to_zero": False,
            }
        )

    orbit_kernel_sparse_rows = [
        {
            "row_index": row_index,
            "sparse_entries": [
                {"coordinate_index": index, "value_mod_prime": value}
                for index, value in enumerate(vector)
                if value
            ],
        }
        for row_index, vector in enumerate(kernel)
    ]
    for record in orbit_kernel_sparse_rows:
        record["sparse_entries_sha256"] = canonical_json_hash(
            record["sparse_entries"]
        )

    if obstruction is not None:
        final_status = "INCONSISTENT_PROFILE_ANSATZ"
    elif not kernel:
        final_status = "UNIQUE_PROFILE_SOLUTION"
    elif all_kernel_directions_quotiented:
        final_status = "QUOTIENT_PROFILE_SOLUTION"
    else:
        # In particular, absence of a regulated off-shell provider cannot be
        # promoted to a quotient claim without exact direction witnesses.
        final_status = "SOLVED_AFFINE_PROFILE"
    result = {
        "schema_version": 1,
        "interface_id": "layered-full-numerator-profile-result-v1",
        "status": final_status,
        "scientific_certificate_authorized": False,
        "profile_result_requires_multi_prime_Ds12_and_sealed_aggregation": True,
        "profile": data["profile"],
        "basis_interface_sha256": data["basis_interface_sha256"],
        "layer_order": list(LAYER_ORDER),
        "layer_records": layer_records,
        "layer_records_sha256": canonical_json_hash(layer_records),
        "last_consistent_particular_orbit_coordinates": particular,
        "last_consistent_kernel_basis_orbit_storage": "CONTENT_ADDRESSED_SPARSE_ROWS_V1",
        "last_consistent_kernel_basis_orbit_shape": [len(kernel), coordinate_count],
        "last_consistent_kernel_basis_orbit_sparse_rows": orbit_kernel_sparse_rows,
        "last_consistent_kernel_basis_orbit_sparse_rows_sha256": canonical_json_hash(
            orbit_kernel_sparse_rows
        ),
        "last_consistent_kernel_dimension": len(kernel),
        "canonical_kernel_basis_orbit_sha256": canonical_json_hash(kernel),
        "standard_basis_expansion": expansion,
        "S_classification_records": classification_records,
        "S_classification_records_sha256": canonical_json_hash(
            classification_records
        ),
        "integration_quotient_subspace": quotient_subspace,
        "integration_quotient_subspace_sha256": data[
            "integration_quotient_subspace_sha256"
        ],
        "final_kernel_direction_classifications": kernel_direction_records,
        "final_kernel_direction_classifications_sha256": canonical_json_hash(
            kernel_direction_records
        ),
        "quotient_status_was_decided_on_full_kernel_directions_not_coordinate_axes": True,
        "missing_regulated_offshell_provider_defaulted_to_SOLVED_AFFINE": (
            final_status == "SOLVED_AFFINE_PROFILE"
        ),
        "inconsistent_layer": inconsistent_layer,
        "obstruction": obstruction,
        "nullity_zero_was_assumed": False,
        "all_nullspace_parameters_propagated_layer_to_layer": True,
        "arbitrary_RREF_affine_coordinates_authorized_for_CRT": False,
    }
    if allow_test_fixture:
        result["last_consistent_kernel_basis_orbit_coordinates"] = kernel
    result["profile_result_sha256"] = canonical_json_hash(result)
    return result


def expected_profile_cells(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return the frozen 60-cell schedule in deterministic role/prime order."""

    validate_stage_spec(spec)
    schedule = spec["fixed_profile_schedule"]
    cells = []
    for role, primes in (
        ("RECONSTRUCTION", RECONSTRUCTION_PRIMES),
        ("SEALED_VALIDATION", VALIDATION_PRIMES),
    ):
        for prime in primes:
            for D_record in schedule["D_loop_schedules"]:
                for ordinal, profile_id in enumerate(D_record["profile_ids"]):
                    for D_spin in D_record["D_spins"]:
                        cells.append(
                            {
                                "prime": prime,
                                "prime_role": role,
                                "profile_id": profile_id,
                                "D_mom_ext": 4,
                                "D_pol_ext": D_record["D_pol_ext"],
                                "D_loop": D_record["D_loop"],
                                "D_spin": D_spin,
                                "kinematic_profile_ordinal": ordinal,
                            }
                        )
    if len(cells) != 60:
        raise LayeredFullNumeratorError("internal fixed schedule is not 36+24 cells")
    return cells


def validate_complete_profile_schedule(
    profile_inputs: Sequence[Mapping[str, Any]],
    basis: Mapping[str, Any],
    spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate all 36 solve cells and 24 sealed validation commitments."""

    require_production_binding(spec)
    expected = expected_profile_cells(spec)
    if len(profile_inputs) != len(expected):
        raise LayeredFullNumeratorError("complete production schedule requires 60 cells")
    input_by_key = {}
    for data in profile_inputs:
        validate_sanitized_profile_input(data, basis)
        profile = data["profile"]
        key = tuple(profile[field] for field in (
            "prime",
            "prime_role",
            "profile_id",
            "D_mom_ext",
            "D_pol_ext",
            "D_loop",
            "D_spin",
            "kinematic_profile_ordinal",
        ))
        if key in input_by_key:
            raise LayeredFullNumeratorError("duplicate production profile cell")
        input_by_key[key] = data
    expected_keys = {
        tuple(cell[field] for field in (
            "prime",
            "prime_role",
            "profile_id",
            "D_mom_ext",
            "D_pol_ext",
            "D_loop",
            "D_spin",
            "kinematic_profile_ordinal",
        ))
        for cell in expected
    }
    if set(input_by_key) != expected_keys:
        missing = sorted(expected_keys - set(input_by_key))
        extra = sorted(set(input_by_key) - expected_keys)
        raise LayeredFullNumeratorError(
            f"production profile schedule mismatch: missing={missing}, extra={extra}"
        )
    reconstruction = [
        data
        for data in profile_inputs
        if data["profile"]["prime_role"] == "RECONSTRUCTION"
    ]
    validation = [
        data
        for data in profile_inputs
        if data["profile"]["prime_role"] == "SEALED_VALIDATION"
    ]
    return {
        "cell_count": len(profile_inputs),
        "reconstruction_cell_count": len(reconstruction),
        "sealed_validation_cell_count": len(validation),
        "reconstruction_commitment_sha256": canonical_json_hash(reconstruction),
        "sealed_validation_commitment_sha256": canonical_json_hash(validation),
        "validation_rows_participated_in_solve_CRT_gauge_or_pivot_selection": False,
        "fixed_bad_prime_policy": spec["fixed_profile_schedule"][
            "fixed_bad_prime_policy"
        ],
    }


def audit_cross_prime_profile_stability(
    reconstruction_results: Sequence[Mapping[str, Any]],
    *,
    spec: Mapping[str, Any],
    basis: Mapping[str, Any],
    allow_test_fixture: bool = False,
) -> dict[str, Any]:
    """Require frozen rank/pivot/kernel patterns before any affine Q lift."""

    require_production_binding(spec)
    validate_sanitized_basis_interface(
        basis, allow_test_fixture=allow_test_fixture
    )
    if not reconstruction_results or any(
        result["profile"]["prime_role"] != "RECONSTRUCTION"
        for result in reconstruction_results
    ):
        raise LayeredFullNumeratorError("stability audit accepts reconstruction results only")
    expected_profiles = [
        cell
        for cell in expected_profile_cells(spec)
        if cell["prime_role"] == "RECONSTRUCTION"
    ]
    profile_fields = (
        "prime",
        "prime_role",
        "profile_id",
        "D_mom_ext",
        "D_pol_ext",
        "D_loop",
        "D_spin",
        "kinematic_profile_ordinal",
    )
    expected_keys = {
        tuple(cell[field] for field in profile_fields) for cell in expected_profiles
    }
    observed_keys = []
    expected_basis_hash = canonical_json_hash(dict(basis))
    for result in reconstruction_results:
        profile = result["profile"]
        observed_keys.append(tuple(profile[field] for field in profile_fields))
        if (
            result.get("profile_result_sha256")
            != canonical_json_hash(
                {
                    key: value
                    for key, value in result.items()
                    if key != "profile_result_sha256"
                }
            )
            or result.get("basis_interface_sha256") != expected_basis_hash
            or result.get("status") not in PROFILE_RESULT_STATUSES
            or result.get("scientific_certificate_authorized") is not False
        ):
            raise LayeredFullNumeratorError(
                "cross-prime result commitment/basis/status changed"
            )
    if len(observed_keys) != 36 or len(set(observed_keys)) != 36 or set(observed_keys) != expected_keys:
        raise LayeredFullNumeratorError(
            "cross-prime audit requires the exact 3-prime x A/B x D_loop x D_spin Cartesian schedule"
        )
    groups: dict[tuple[int, int], list[Mapping[str, Any]]] = {}
    records = []
    for result in reconstruction_results:
        profile = result["profile"]
        key = (profile["D_loop"], profile["D_spin"])
        groups.setdefault(key, []).append(result)
    for (D_loop, D_spin), group in sorted(groups.items()):
        signatures = []
        for result in group:
            if result["status"] == "INCONSISTENT_PROFILE_ANSATZ":
                raise LayeredFullNumeratorError(
                    "an inconsistent ansatz cannot enter cross-prime stability"
                )
            signature = {
                "prime": result["profile"]["prime"],
                "profile_id": result["profile"]["profile_id"],
                "layer_rank_and_pivots": [
                    {
                        "layer_id": layer["layer_id"],
                        "substituted_matrix_rank": layer[
                            "substituted_matrix_rank"
                        ],
                        "canonical_accumulated_pivots": layer[
                            "canonical_accumulated_pivots"
                        ],
                        "parameter_count_after": layer["parameter_count_after"],
                    }
                    for layer in result["layer_records"]
                ],
                "final_kernel_dimension": result[
                    "last_consistent_kernel_dimension"
                ],
            }
            signatures.append(signature)
        patterns = [
            {
                "layers": signature["layer_rank_and_pivots"],
                "nullity": signature["final_kernel_dimension"],
            }
            for signature in signatures
        ]
        stable = all(pattern == patterns[0] for pattern in patterns[1:])
        records.append(
            {
                "D_loop": D_loop,
                "D_spin": D_spin,
                "result_count": len(group),
                "expected_three_primes_times_two_profiles": 6,
                "signatures": signatures,
                "signatures_sha256": canonical_json_hash(signatures),
                "rank_pivot_and_nullity_stable": stable,
            }
        )
    passed = len(records) == 6 and all(
        record["result_count"] == 6
        and record["rank_pivot_and_nullity_stable"]
        for record in records
    )
    return {
        "stage_spec_sha256": stage_spec_hash(spec),
        "basis_interface_sha256": expected_basis_hash,
        "exact_reconstruction_schedule_keys_sha256": canonical_json_hash(
            [list(key) for key in sorted(expected_keys)]
        ),
        "group_count": len(records),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "cross_prime_and_profile_rank_stable": passed,
        "cross_prime_and_profile_pivot_pattern_stable": passed,
        "cross_prime_and_profile_nullity_stable": passed,
    }


def authorize_affine_Q_lift_strategy(
    reconstruction_results: Sequence[Mapping[str, Any]],
    *,
    stability_audit: Mapping[str, Any],
    canonical_affine_gauge: Mapping[str, Any] | None = None,
    quotient_invariants: Mapping[str, Any] | None = None,
    allow_test_fixture: bool = False,
) -> dict[str, Any]:
    """Exercise fixture Q-lift logic; production remains replay-gated."""

    if not allow_test_fixture:
        raise LayeredFullNumeratorError(
            "production Q lift remains closed: strict replayable aggregation "
            "of the exact 36-cell reconstruction schedule is not implemented"
        )

    if not all(
        stability_audit.get(key) is True
        for key in (
            "cross_prime_and_profile_rank_stable",
            "cross_prime_and_profile_pivot_pattern_stable",
            "cross_prime_and_profile_nullity_stable",
        )
    ):
        raise LayeredFullNumeratorError(
            "affine Q lift requires cross-prime/profile rank-pivot stability"
        )
    nonzero_nullity = any(
        result["last_consistent_kernel_dimension"] > 0
        for result in reconstruction_results
    )
    if not nonzero_nullity:
        if canonical_affine_gauge is not None or quotient_invariants is not None:
            raise LayeredFullNumeratorError("unique solve does not need an affine gauge")
        strategy = "UNIQUE_COORDINATEWISE_BOUNDED_CRT"
        commitment = None
    else:
        if (canonical_affine_gauge is None) == (quotient_invariants is None):
            raise LayeredFullNumeratorError(
                "nonzero nullity requires exactly one canonical gauge or quotient invariant strategy"
            )
        if canonical_affine_gauge is not None:
            gauge = _mapping(canonical_affine_gauge, "canonical affine gauge")
            _exact_keys(
                gauge,
                {
                    "gauge_id",
                    "frozen_orbit_coordinate_order_sha256",
                    "constraint_matrix_sha256",
                    "canonical_RREF_rule",
                    "gauge_sha256",
                },
                "canonical affine gauge",
            )
            if (
                gauge["canonical_RREF_rule"]
                != "row_reduced_normalized_in_frozen_orbit_coordinate_order"
                or gauge["gauge_sha256"]
                != canonical_json_hash(
                    {key: gauge[key] for key in gauge if key != "gauge_sha256"}
                )
            ):
                raise LayeredFullNumeratorError("canonical affine gauge is stale")
            strategy = "HASH_BOUND_RATIONAL_CANONICAL_AFFINE_GAUGE"
            commitment = dict(gauge)
        else:
            invariants = _mapping(quotient_invariants, "quotient invariants")
            _exact_keys(
                invariants,
                {
                    "quotient_id",
                    "invariant_ids",
                    "projection_matrix_sha256",
                    "kernel_annihilation_verified",
                    "quotient_sha256",
                },
                "quotient invariants",
            )
            if (
                invariants["kernel_annihilation_verified"] is not True
                or invariants["quotient_sha256"]
                != canonical_json_hash(
                    {
                        key: invariants[key]
                        for key in invariants
                        if key != "quotient_sha256"
                    }
                )
            ):
                raise LayeredFullNumeratorError("quotient invariant commitment is stale")
            strategy = "RECONSTRUCT_QUOTIENT_INVARIANTS_ONLY"
            commitment = dict(invariants)
    return {
        "nonzero_nullity_present": nonzero_nullity,
        "strategy": strategy,
        "strategy_commitment": commitment,
        "arbitrary_RREF_particular_or_kernel_componentwise_CRT_forbidden": True,
        "canonical_kernel_rule": (
            "row_reduced_normalized_in_frozen_orbit_coordinate_order"
        ),
        "fresh_validation_prime_exact_kernel_check_required": True,
        "validation_primes_participated_in_strategy_selection": False,
        "test_fixture_only": True,
        "scientific_certificate_authorized": False,
    }


def reconstruct_quadratic_in_D_spin_mod_prime(
    D_spin_values: Sequence[int],
    values: Sequence[int],
    prime: int,
) -> dict[str, Any]:
    """Interpolate three points; this alone is not a degree-two proof."""

    if len(D_spin_values) != 3 or len(values) != 3 or len(set(D_spin_values)) != 3:
        raise LayeredFullNumeratorError("Q[D_spin] reconstruction needs three values")
    matrix = [
        [1, D_spin % prime, D_spin * D_spin % prime]
        for D_spin in D_spin_values
    ]
    coefficients, kernel, pivots = solve_affine_mod(
        matrix,
        values,
        prime,
        variable_count=3,
        backend="auto",
    )
    if kernel or pivots != [0, 1, 2]:
        raise LayeredFullNumeratorError("D_spin interpolation matrix is singular")
    reconstructed = _matrix_times_vector(matrix, coefficients, prime)
    residuals = [
        (left - right) % prime for left, right in zip(reconstructed, values)
    ]
    if any(residuals):
        raise LayeredFullNumeratorError("Q[D_spin] exact re-substitution failed")
    return {
        "coefficient_order": ["1", "D_spin", "D_spin^2"],
        "coefficients_mod_prime": coefficients,
        "D_spin_values": list(D_spin_values),
        "input_values_mod_prime": [value % prime for value in values],
        "exact_re_substitution_values_mod_prime": reconstructed,
        "exact_re_substitution_residuals_mod_prime": residuals,
        "all_three_exact_re_substitutions_passed": True,
        "three_point_resubstitution_proves_degree_bound": False,
        "required_degree_holdout": "common_D_loop_8_D_spin_12_fourth_point",
    }


def validate_common_quadratic_D_spin_across_D_loop(
    records: Sequence[Mapping[str, Any]],
    prime: int,
) -> dict[str, Any]:
    """Fit Dl6/A at 6,8,10 and hold out the common Dl8 value at 12."""

    normalized = []
    by_key: dict[tuple[int, str], dict[int, int]] = {}
    for raw in records:
        record = _mapping(raw, "D_spin common-polynomial record")
        if set(record) != {"D_loop", "profile_id", "samples"}:
            raise LayeredFullNumeratorError("D_spin record schema changed")
        D_loop = record["D_loop"]
        profile_id = record["profile_id"]
        samples_raw = _mapping(record["samples"], "D_spin samples")
        samples = {int(key): int(value) % prime for key, value in samples_raw.items()}
        expected_spins = {6, 8, 10} if D_loop == 6 else {8, 10, 12}
        if (
            D_loop not in (6, 8)
            or profile_id not in ("A", "B")
            or set(samples) != expected_spins
            or (D_loop, profile_id) in by_key
        ):
            raise LayeredFullNumeratorError("D_loop/profile D_spin grid changed")
        by_key[(D_loop, profile_id)] = samples
        normalized.append(
            {
                "D_loop": D_loop,
                "profile_id": profile_id,
                "samples": {str(key): samples[key] for key in sorted(samples)},
            }
        )
    if set(by_key) != {(6, "A"), (6, "B"), (8, "A"), (8, "B")}:
        raise LayeredFullNumeratorError("four D_loop/profile grids are required")
    anchor = by_key[(6, "A")]
    fit = reconstruct_quadratic_in_D_spin_mod_prime(
        [6, 8, 10], [anchor[6], anchor[8], anchor[10]], prime
    )
    coefficients = fit["coefficients_mod_prime"]
    residual_records = []
    for (D_loop, profile_id), samples in sorted(by_key.items()):
        for D_spin, value in sorted(samples.items()):
            predicted = (
                coefficients[0]
                + coefficients[1] * D_spin
                + coefficients[2] * D_spin * D_spin
            ) % prime
            residual_records.append(
                {
                    "D_loop": D_loop,
                    "profile_id": profile_id,
                    "D_spin": D_spin,
                    "observed_mod_prime": value,
                    "predicted_mod_prime": predicted,
                    "residual_mod_prime": (predicted - value) % prime,
                    "entered_three_point_fit": D_loop == 6
                    and profile_id == "A"
                    and D_spin in (6, 8, 10),
                    "fourth_point_degree_holdout": D_loop == 8 and D_spin == 12,
                }
            )
    if any(record["residual_mod_prime"] for record in residual_records):
        raise LayeredFullNumeratorError(
            "one common quadratic failed cross-D_loop/profile fourth-point validation"
        )
    return {
        "coefficient_domain": "GF(prime)[D_spin]",
        "D_loop_is_not_a_coefficient_variable": True,
        "coefficients_mod_prime": coefficients,
        "fit_grid": {"D_loop": 6, "profile_id": "A", "D_spins": [6, 8, 10]},
        "fourth_point_holdout_grid": {
            "D_loop": 8,
            "profiles": ["A", "B"],
            "D_spin": 12,
        },
        "residual_records": residual_records,
        "residual_records_sha256": canonical_json_hash(residual_records),
        "all_cross_D_loop_profile_and_fourth_point_residuals_zero": True,
        "three_point_resubstitution_alone_was_not_used_as_degree_proof": True,
    }


def CRT_bound_contract(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Expose the frozen bounded-CRT inequality without selecting an affine gauge."""

    validate_stage_spec(spec)
    lift = spec["multi_prime_and_dimension_lift"]
    M = lift["CRT_modulus_M"]
    two_A_B = lift["two_A_B"]
    if M != RECONSTRUCTION_PRIMES[0] * RECONSTRUCTION_PRIMES[1] * RECONSTRUCTION_PRIMES[2]:
        raise LayeredFullNumeratorError("CRT modulus is not the fixed prime product")
    if M <= two_A_B:
        raise LayeredFullNumeratorError("bounded CRT uniqueness requires M > 2AB")
    return {
        "reconstruction_prime_order": list(RECONSTRUCTION_PRIMES),
        "A": lift["CRT_numerator_bound_A"],
        "B": lift["CRT_denominator_bound_B"],
        "M": M,
        "two_A_B": two_A_B,
        "M_strictly_greater_than_2AB": True,
        "affine_strategy_must_be_authorized_before_componentwise_CRT": True,
    }


T2_CACHE_ARTIFACT_TYPE = "LayeredFullNumeratorT2CutSampleCacheObject"
_STRICT_ARTIFACT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}
_T2_CACHE_PAYLOAD_KEYS = {
    "schema_version",
    "cache_type",
    "request",
    "request_sha256",
    "frozen_kinematics",
    "frozen_kinematics_reused_across_three_D_spin_values",
    "sample_count",
    "samples",
    "samples_sha256",
    "known_numerator_or_formula_coefficients_consumed",
}
_T2_CACHE_REQUEST_KEYS = {
    "prime",
    "profile_id",
    "D_mom_ext",
    "D_pol_ext",
    "D_loop",
    "D_spins",
    "topology",
    "external_seed",
    "cut_seed",
    "backend_id",
    "source_hashes",
}
_T2_CACHE_SOURCE_HASH_KEYS = {
    "dimension_cut_source_sha256",
    "dimensions_source_sha256",
    "explicit_tree_source_sha256",
}
_T2_FROZEN_KINEMATICS_KEYS = {
    "prime",
    "D_mom_ext",
    "D_pol_ext",
    "D_loop",
    "topology",
    "seeds",
    "momenta",
    "polarizations",
    "blocks",
    "cuts",
    "references",
    "kinematics_sha256",
}
_T2_SAMPLE_KEYS = {
    "D_spin",
    "backend_id",
    "target_mod_prime",
    "profile_sha256",
    "seed_sha256",
    "backend_sha256",
    "kinematics_sha256",
    "sample_sha256",
}


def _frozen_kinematics_payload(
    kinematics: FrozenDimensionKinematics,
) -> dict[str, Any]:
    return {
        "prime": kinematics.prime,
        "D_mom_ext": kinematics.D_mom_ext,
        "D_pol_ext": kinematics.D_pol_ext,
        "D_loop": kinematics.D_loop,
        "topology": list(kinematics.topology),
        "seeds": {
            "external": kinematics.seeds.external,
            "cut": kinematics.seeds.cut,
        },
        "momenta": [list(vector) for vector in kinematics.momenta],
        "polarizations": [list(vector) for vector in kinematics.polarizations],
        "blocks": [list(block) for block in kinematics.blocks],
        "cuts": [list(vector) for vector in kinematics.cuts],
        "references": [list(vector) for vector in kinematics.references],
        "kinematics_sha256": kinematics.kinematics_hash,
    }


def _frozen_kinematics_from_payload(
    payload: Mapping[str, Any],
) -> FrozenDimensionKinematics:
    return FrozenDimensionKinematics(
        prime=payload["prime"],
        D_mom_ext=payload["D_mom_ext"],
        D_pol_ext=payload["D_pol_ext"],
        D_loop=payload["D_loop"],
        topology=tuple(payload["topology"]),
        seeds=DimensionCutSeeds(
            external=payload["seeds"]["external"],
            cut=payload["seeds"]["cut"],
        ),
        momenta=tuple(tuple(vector) for vector in payload["momenta"]),
        polarizations=tuple(
            tuple(vector) for vector in payload["polarizations"]
        ),
        blocks=tuple(tuple(block) for block in payload["blocks"]),
        cuts=tuple(tuple(vector) for vector in payload["cuts"]),
        references=tuple(tuple(vector) for vector in payload["references"]),
        kinematics_hash=payload["kinematics_sha256"],
    )


def _T2_sample_metadata(sample: DimensionCutSample) -> dict[str, Any]:
    return {
        "D_spin": sample.profile.D_spin,
        "backend_id": sample.backend_id,
        "target_mod_prime": sample.target,
        "profile_sha256": sample.profile_hash,
        "seed_sha256": sample.seed_hash,
        "backend_sha256": sample.backend_hash,
        "kinematics_sha256": sample.kinematics_hash,
        "sample_sha256": sample.sample_hash,
    }


def _cache_request(
    *,
    prime: int,
    profile_id: str,
    D_mom_ext: int,
    D_pol_ext: int,
    D_loop: int,
    D_spins: Sequence[int],
    topology: Sequence[int],
    external_seed: int,
    cut_seed: int,
    source_hashes: Mapping[str, str],
) -> dict[str, Any]:
    return {
        "prime": prime,
        "profile_id": profile_id,
        "D_mom_ext": D_mom_ext,
        "D_pol_ext": D_pol_ext,
        "D_loop": D_loop,
        "D_spins": list(D_spins),
        "topology": list(topology),
        "external_seed": external_seed,
        "cut_seed": cut_seed,
        "backend_id": T2_BACKEND_ID,
        "source_hashes": dict(source_hashes),
    }


def build_T2_cut_cache_object(
    spec: Mapping[str, Any],
    *,
    prime: int,
    profile_id: str,
    D_mom_ext: int,
    D_pol_ext: int,
    D_loop: int,
    D_spins: Sequence[int],
    topology: Sequence[int],
    external_seed: int,
    cut_seed: int,
) -> dict[str, Any]:
    """Build one immutable T2 object, reusing kinematics across three D_spin."""

    require_production_binding(spec)
    if (
        D_mom_ext != 4
        or D_pol_ext != D_loop
        or tuple(D_spins) != (D_loop, D_loop + 2, D_loop + 4)
    ):
        raise LayeredFullNumeratorError("T2 cache request violates the split profile")
    cut = spec["upstream"]["raw_cut_boundary"]
    source_hashes = {
        "dimension_cut_source_sha256": cut["dimension_cut_source_sha256"],
        "dimensions_source_sha256": cut["dimensions_source_sha256"],
        "explicit_tree_source_sha256": cut["explicit_tree_source_sha256"],
    }
    request = _cache_request(
        prime=prime,
        profile_id=profile_id,
        D_mom_ext=D_mom_ext,
        D_pol_ext=D_pol_ext,
        D_loop=D_loop,
        D_spins=D_spins,
        topology=topology,
        external_seed=external_seed,
        cut_seed=cut_seed,
        source_hashes=source_hashes,
    )
    request_hash = canonical_json_hash(request)
    base_profile = DimensionProfile(D_mom_ext, D_pol_ext, D_loop, D_loop)
    kinematics = build_frozen_dimension_kinematics(
        prime=prime,
        profile=base_profile,
        topology=topology,
        external_seed=external_seed,
        cut_seed=cut_seed,
    )
    samples = [
        evaluate_dimension_cut(
            kinematics,
            profile=DimensionProfile(D_mom_ext, D_pol_ext, D_loop, D_spin),
            backend_id=T2_BACKEND_ID,
        )
        for D_spin in D_spins
    ]
    sample_records = [_T2_sample_metadata(sample) for sample in samples]
    payload = {
        "schema_version": 1,
        "cache_type": "immutable_content_addressed_T2_dimension_cut_samples_v1",
        "request": request,
        "request_sha256": request_hash,
        "frozen_kinematics": _frozen_kinematics_payload(kinematics),
        "frozen_kinematics_reused_across_three_D_spin_values": True,
        "sample_count": len(samples),
        "samples": sample_records,
        "samples_sha256": canonical_json_hash(sample_records),
        "known_numerator_or_formula_coefficients_consumed": False,
    }
    artifact = make_artifact(
        artifact_type=T2_CACHE_ARTIFACT_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
    )
    return artifact


def samples_from_T2_cut_cache_object(
    artifact: Mapping[str, Any],
) -> dict[int, DimensionCutSample]:
    """Strictly reconstruct typed samples from a verified immutable object."""

    verify_artifact(artifact)
    _exact_keys(
        artifact,
        _STRICT_ARTIFACT_ENVELOPE_KEYS,
        "T2 cache artifact envelope",
    )
    if (
        artifact["artifact_type"] != T2_CACHE_ARTIFACT_TYPE
        or artifact["upstream_hashes"] != []
    ):
        raise LayeredFullNumeratorError("wrong T2 cache artifact type")
    payload = _mapping(artifact["payload"], "T2 cache payload")
    _exact_keys(payload, _T2_CACHE_PAYLOAD_KEYS, "T2 cache payload")
    request = _mapping(payload["request"], "T2 cache request")
    _exact_keys(request, _T2_CACHE_REQUEST_KEYS, "T2 cache request")
    source_hashes = _mapping(request["source_hashes"], "T2 cache source hashes")
    _exact_keys(
        source_hashes,
        _T2_CACHE_SOURCE_HASH_KEYS,
        "T2 cache source hashes",
    )
    frozen = _mapping(payload["frozen_kinematics"], "T2 frozen kinematics")
    _exact_keys(
        frozen,
        _T2_FROZEN_KINEMATICS_KEYS,
        "T2 frozen kinematics",
    )
    seeds = _mapping(frozen["seeds"], "T2 frozen kinematics seeds")
    _exact_keys(seeds, {"external", "cut"}, "T2 frozen kinematics seeds")
    sample_records = list(_sequence(payload["samples"], "T2 cache samples"))
    for index, raw_record in enumerate(sample_records):
        _exact_keys(
            _mapping(raw_record, f"T2 cache sample {index}"),
            _T2_SAMPLE_KEYS,
            f"T2 cache sample {index}",
        )
    if (
        payload["schema_version"] != 1
        or payload["cache_type"]
        != "immutable_content_addressed_T2_dimension_cut_samples_v1"
        or payload["known_numerator_or_formula_coefficients_consumed"] is not False
        or payload["request_sha256"] != canonical_json_hash(request)
        or payload["samples_sha256"] != canonical_json_hash(sample_records)
        or payload["sample_count"] != len(sample_records)
        or payload["frozen_kinematics_reused_across_three_D_spin_values"]
        is not True
        or payload["sample_count"] != 3
        or [record["D_spin"] for record in sample_records]
        != request["D_spins"]
    ):
        raise LayeredFullNumeratorError("T2 cache payload commitment changed")
    kinematics = _frozen_kinematics_from_payload(frozen)
    if (
        kinematics.prime != request["prime"]
        or kinematics.D_mom_ext != request["D_mom_ext"]
        or kinematics.D_pol_ext != request["D_pol_ext"]
        or kinematics.D_loop != request["D_loop"]
        or list(kinematics.topology) != request["topology"]
        or kinematics.seeds.external != request["external_seed"]
        or kinematics.seeds.cut != request["cut_seed"]
    ):
        raise LayeredFullNumeratorError("T2 cache request/kinematics binding changed")
    result = {}
    for record in sample_records:
        profile = DimensionProfile(
            kinematics.D_mom_ext,
            kinematics.D_pol_ext,
            kinematics.D_loop,
            record["D_spin"],
        )
        sample = DimensionCutSample(
            profile=profile,
            kinematics=kinematics,
            backend_id=record["backend_id"],
            target=record["target_mod_prime"],
            profile_hash=record["profile_sha256"],
            seed_hash=record["seed_sha256"],
            backend_hash=record["backend_sha256"],
            kinematics_hash=record["kinematics_sha256"],
            sample_hash=record["sample_sha256"],
        )
        if sample.backend_id != T2_BACKEND_ID or profile.D_spin in result:
            raise LayeredFullNumeratorError("T2 cache sample order/backend changed")
        recomputed = evaluate_dimension_cut(
            kinematics,
            profile=profile,
            backend_id=T2_BACKEND_ID,
        )
        if sample != recomputed:
            raise LayeredFullNumeratorError(
                "T2 cache target/sample metadata failed live exact recomputation"
            )
        result[profile.D_spin] = sample
    return result


def validate_T2_cut_cache_object_for_stage(
    artifact: Mapping[str, Any],
    spec: Mapping[str, Any],
    *,
    expected_request: Mapping[str, Any] | None = None,
) -> dict[int, DimensionCutSample]:
    """Join a live-recomputed cache object to the bound spec and fixed schedule."""

    samples = samples_from_T2_cut_cache_object(artifact)
    if (
        verify_artifact(artifact) != artifact["content_hash"]
        or artifact["artifact_type"] != T2_CACHE_ARTIFACT_TYPE
        or artifact["spec_hash"] != stage_spec_hash(spec)
    ):
        raise LayeredFullNumeratorError("T2 cache artifact type/spec binding changed")
    request = artifact["payload"]["request"]
    cut = spec["upstream"]["raw_cut_boundary"]
    expected_sources = {
        "dimension_cut_source_sha256": cut["dimension_cut_source_sha256"],
        "dimensions_source_sha256": cut["dimensions_source_sha256"],
        "explicit_tree_source_sha256": cut["explicit_tree_source_sha256"],
    }
    schedule = next(
        (
            record
            for record in spec["fixed_profile_schedule"]["D_loop_schedules"]
            if record["D_loop"] == request["D_loop"]
        ),
        None,
    )
    allowed_topologies = {
        tuple(topology)
        for layer in ("M", "B", "T", "D")
        for topology in layer_topologies(spec, layer)
    }
    if (
        request["prime"] not in ALL_PRIMES
        or schedule is None
        or request["profile_id"] not in schedule["profile_ids"]
        or request["D_mom_ext"] != 4
        or request["D_pol_ext"] != request["D_loop"]
        or request["D_spins"] != schedule["D_spins"]
        or tuple(request["topology"]) not in allowed_topologies
        or request["backend_id"] != T2_BACKEND_ID
        or request["source_hashes"] != expected_sources
        or type(request["external_seed"]) is not int
        or type(request["cut_seed"]) is not int
    ):
        raise LayeredFullNumeratorError("T2 cache request violates fixed stage schedule/source")
    if expected_request is not None and dict(request) != dict(expected_request):
        raise LayeredFullNumeratorError("T2 cache request differs from its deterministic task")
    return samples


def _atomic_create_once_artifact(
    destination: Path,
    artifact: Mapping[str, Any],
    *,
    conflict_message: str,
) -> Path:
    """Publish a verified JSON artifact without an overwrite race."""

    verify_artifact(artifact)
    destination.parent.mkdir(parents=True, exist_ok=True)
    serialized = (
        json.dumps(
            artifact,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError:
            existing = read_artifact(destination)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise LayeredFullNumeratorError(conflict_message)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


@dataclass(frozen=True)
class ImmutableT2CutSampleCache:
    """Dual-CAS cache with O(1) immutable request-to-content lookup."""

    root: Path
    spec_hash: str

    @property
    def request_root(self) -> Path:
        return self.root / "requests"

    def find(self, request_sha256: str) -> dict[str, Any] | None:
        _require_hash(request_sha256, "T2 cache request")
        envelope_path = self.request_root / f"{request_sha256}.json"
        if not envelope_path.exists():
            return None
        envelope = read_artifact(envelope_path)
        _exact_keys(
            envelope,
            _STRICT_ARTIFACT_ENVELOPE_KEYS,
            "T2 request envelope",
        )
        payload = _mapping(envelope["payload"], "T2 request envelope payload")
        _exact_keys(
            payload,
            {
                "schema_version",
                "request_sha256",
                "scientific_content_sha256",
                "scientific_object_filename",
            },
            "T2 request envelope payload",
        )
        content_hash = payload["scientific_content_sha256"]
        _require_hash(content_hash, "T2 request envelope content")
        if (
            envelope["artifact_type"]
            != "LayeredFullNumeratorT2RequestEnvelope"
            or envelope["spec_hash"] != self.spec_hash
            or envelope["upstream_hashes"] != [content_hash]
            or payload["schema_version"] != 1
            or payload["request_sha256"] != request_sha256
            or payload["scientific_object_filename"] != f"{content_hash}.json"
        ):
            raise LayeredFullNumeratorError(
                "immutable T2 request envelope changed"
            )
        artifact = read_artifact(
            self.root / payload["scientific_object_filename"],
            expected_content_hash=content_hash,
        )
        if (
            artifact["artifact_type"] != T2_CACHE_ARTIFACT_TYPE
            or artifact["spec_hash"] != self.spec_hash
            or artifact["payload"]["request_sha256"] != request_sha256
        ):
            raise LayeredFullNumeratorError(
                "T2 request envelope points to a foreign scientific object"
            )
        samples_from_T2_cut_cache_object(artifact)
        return artifact

    def store(self, artifact: Mapping[str, Any]) -> Path:
        verify_artifact(artifact)
        if (
            artifact["artifact_type"] != T2_CACHE_ARTIFACT_TYPE
            or artifact["spec_hash"] != self.spec_hash
        ):
            raise LayeredFullNumeratorError("cannot store a foreign T2 cache object")
        samples_from_T2_cut_cache_object(artifact)
        self.root.mkdir(parents=True, exist_ok=True)
        destination = self.root / f"{artifact['content_hash']}.json"
        _atomic_create_once_artifact(
            destination,
            artifact,
            conflict_message="immutable T2 cache overwrite rejected",
        )
        request_sha256 = artifact["payload"]["request_sha256"]
        request_envelope = make_artifact(
            artifact_type="LayeredFullNumeratorT2RequestEnvelope",
            spec_hash=self.spec_hash,
            upstream_hashes=[artifact["content_hash"]],
            payload={
                "schema_version": 1,
                "request_sha256": request_sha256,
                "scientific_content_sha256": artifact["content_hash"],
                "scientific_object_filename": f"{artifact['content_hash']}.json",
            },
        )
        _atomic_create_once_artifact(
            self.request_root / f"{request_sha256}.json",
            request_envelope,
            conflict_message=(
                "immutable T2 request already maps to another scientific object"
            ),
        )
        return destination

    def get_or_build(
        self,
        spec: Mapping[str, Any],
        **request_arguments: Any,
    ) -> dict[str, Any]:
        require_production_binding(spec)
        cut = spec["upstream"]["raw_cut_boundary"]
        request = _cache_request(
            source_hashes={
                "dimension_cut_source_sha256": cut[
                    "dimension_cut_source_sha256"
                ],
                "dimensions_source_sha256": cut["dimensions_source_sha256"],
                "explicit_tree_source_sha256": cut[
                    "explicit_tree_source_sha256"
                ],
            },
            **request_arguments,
        )
        cached = self.find(canonical_json_hash(request))
        if cached is not None:
            return cached
        artifact = build_T2_cut_cache_object(spec, **request_arguments)
        self.store(artifact)
        stored = self.find(canonical_json_hash(request))
        if stored is None:  # pragma: no cover - create-once invariant
            raise LayeredFullNumeratorError("T2 request envelope vanished after store")
        return stored


SHARED_ORBIT_CUT_ROW_ARTIFACT_TYPE = "FrozenColorOrderedOrbitCutRow"
SHARED_ROW_REFERENCE_ID = "layered-full-numerator-shared-row-reference-v1"
_SHARED_ROW_PAYLOAD_KEYS = {
    "schema_version",
    "row_object_id",
    "kinematics_sha256",
    "topology",
    "prime",
    "standard_column_count",
    "standard_row_sha256",
    "standard_row_serialized_in_shared_object",
    "orbit_coordinate_count",
    "orbit_row_mod_prime",
    "orbit_row_sha256",
    "basis_orbit_manifest_sha256",
    "compiled_orbit_projection_sha256",
    "source_interface_content_sha256",
    "producer_basis_columns_sha256",
    "normalized_descriptor_sha256",
    "compiled_plan_sha256",
    "compatible_graph_count",
    "compatible_graph_selection_sha256",
    "exact_uncut_denominators_sha256",
    "denominator_inverse_weights_sha256",
    "descendant_evaluation_sha256",
    "contact_denominator_cancellation_sha256",
    "color_ordered_cut_lhs_lineage_sha256",
    "graph_registry_structural_cross_audit_sha256",
    "contact_cancellation_flags",
    "compact_ledger_counts",
    "detailed_graph_denominator_descendant_contact_ledgers_serialized",
    "strict_verifier_can_recompute_detailed_ledgers_from_kinematics_and_compiled_plan",
    "row_D_spin_independent",
    "color_dressed_graph_assembly_used",
    "T2_cut_sample_cache_object_sha256",
    "grouped_three_RHS_manifest_sha256",
    "row_evaluation_count",
    "T2_RHS_evaluation_count",
}
_SHARED_ROW_REFERENCE_KEYS = {
    "schema_version",
    "interface_id",
    "equation_id",
    "layer_id",
    "topology",
    "prime",
    "D_spin",
    "shared_orbit_cut_row_object_sha256",
    "target_mod_prime",
    "target_sha256",
    "profile_sha256",
    "backend_sha256",
    "kinematics_sha256",
    "cut_sample_sha256",
    "cut_sample_cache_object_sha256",
    "row_D_spin_independent",
    "standard_or_orbit_row_duplicated_in_reference",
    "reference_sha256",
}


def validate_shared_orbit_cut_row_object(
    artifact: Mapping[str, Any],
    spec: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    orbit_projection: CompiledOrbitProjection | None = None,
) -> str:
    """Verify the compact row object without requiring its detailed audit ledger."""

    if orbit_projection is None:
        orbit_projection = compile_orbit_projection(basis)
    elif (
        orbit_projection.standard_column_count != basis["standard_column_count"]
        or orbit_projection.orbit_coordinate_count != basis["orbit_coordinate_count"]
        or orbit_projection.standard_columns_sha256 != basis["standard_columns_sha256"]
        or orbit_projection.orbit_coordinates_sha256 != basis["orbit_coordinates_sha256"]
    ):
        raise LayeredFullNumeratorError("shared row projection/basis binding changed")
    try:
        content_hash = verify_artifact(artifact)
    except ArtifactValidationError as exc:
        raise LayeredFullNumeratorError(f"shared row artifact is invalid: {exc}") from exc
    if (
        artifact["artifact_type"] != SHARED_ORBIT_CUT_ROW_ARTIFACT_TYPE
        or artifact["spec_hash"] != stage_spec_hash(spec)
    ):
        raise LayeredFullNumeratorError("shared row artifact type/spec changed")
    payload = _mapping(artifact["payload"], "shared orbit row payload")
    _exact_keys(payload, _SHARED_ROW_PAYLOAD_KEYS, "shared orbit row payload")
    for field in (
        "kinematics_sha256",
        "standard_row_sha256",
        "orbit_row_sha256",
        "basis_orbit_manifest_sha256",
        "compiled_orbit_projection_sha256",
        "source_interface_content_sha256",
        "producer_basis_columns_sha256",
        "normalized_descriptor_sha256",
        "compiled_plan_sha256",
        "compatible_graph_selection_sha256",
        "exact_uncut_denominators_sha256",
        "denominator_inverse_weights_sha256",
        "descendant_evaluation_sha256",
        "contact_denominator_cancellation_sha256",
        "color_ordered_cut_lhs_lineage_sha256",
        "graph_registry_structural_cross_audit_sha256",
        "T2_cut_sample_cache_object_sha256",
        "grouped_three_RHS_manifest_sha256",
    ):
        _require_hash(payload[field], f"shared row {field}")
    row = list(_sequence(payload["orbit_row_mod_prime"], "shared orbit row"))
    expected_upstreams = sorted(
        {
            basis["source_binding"]["content_sha256"],
            basis["source_binding"]["interface_content_sha256"],
            payload["T2_cut_sample_cache_object_sha256"],
        }
    )
    allowed_physical_topologies = {
        (1, 1, 1, 1, 1),
        (2, 1, 1, 1),
        (1, 2, 1, 1),
        (1, 1, 2, 1),
        (1, 1, 1, 2),
        (1, 1, 3),
        (1, 3, 1),
        (3, 1, 1),
        (1, 2, 2),
        (2, 1, 2),
        (2, 2, 1),
        (2, 3),
        (3, 2),
    }
    if (
        payload["schema_version"] != 1
        or payload["row_object_id"] != "frozen-color-ordered-orbit-cut-row-v1"
        or payload["standard_column_count"] != basis["standard_column_count"]
        or payload["orbit_coordinate_count"] != basis["orbit_coordinate_count"]
        or len(row) != basis["orbit_coordinate_count"]
        or payload["prime"] not in ALL_PRIMES
        or any(type(value) is not int or not 0 <= value < payload["prime"] for value in row)
        or tuple(payload["topology"]) not in allowed_physical_topologies
        or artifact["upstream_hashes"] != expected_upstreams
        or payload["basis_orbit_manifest_sha256"]
        != basis["orbit_coordinates_sha256"]
        or payload["compiled_orbit_projection_sha256"]
        != orbit_projection.projection_sha256
        or payload["source_interface_content_sha256"]
        != basis["source_binding"]["interface_content_sha256"]
        or payload["producer_basis_columns_sha256"]
        != spec["upstream"]["full_basis_quotient"]["basis_columns_sha256"]
        or payload["normalized_descriptor_sha256"]
        != spec["upstream"]["full_basis_quotient"][
            "normalized_cut_lhs_descriptor_sha256"
        ]
        or payload["compiled_plan_sha256"]
        != spec["upstream"]["full_basis_quotient"]["compiled_cut_lhs_plan_sha256"]
        or payload["orbit_row_sha256"]
        != hash_full_cut_row(row, payload["prime"])
        or payload["standard_row_serialized_in_shared_object"] is not False
        or payload[
            "detailed_graph_denominator_descendant_contact_ledgers_serialized"
        ]
        is not False
        or payload[
            "strict_verifier_can_recompute_detailed_ledgers_from_kinematics_and_compiled_plan"
        ]
        is not True
        or payload["row_D_spin_independent"] is not True
        or payload["color_dressed_graph_assembly_used"] is not False
        or payload["row_evaluation_count"] != 1
        or payload["T2_RHS_evaluation_count"] != 3
    ):
        raise LayeredFullNumeratorError("shared row compact/scientific contract changed")
    return content_hash


@dataclass(frozen=True)
class ImmutableSharedOrbitCutRowStore:
    """Content-addressed compact row store with no mutable index or overwrite."""

    root: Path
    spec_hash: str

    def store(
        self,
        artifact: Mapping[str, Any],
        spec: Mapping[str, Any],
        basis: Mapping[str, Any],
        *,
        orbit_projection: CompiledOrbitProjection,
        compiler: CompiledFullBasisCutLHS,
        cache_object: Mapping[str, Any],
    ) -> Path:
        content_hash = strict_recompute_shared_orbit_cut_row_object(
            artifact,
            spec,
            basis,
            cache_object=cache_object,
            compiler=compiler,
            orbit_projection=orbit_projection,
        )
        if self.spec_hash != artifact["spec_hash"]:
            raise LayeredFullNumeratorError("shared row store spec changed")
        self.root.mkdir(parents=True, exist_ok=True)
        destination = self.root / f"{content_hash}.json"
        if destination.exists():
            existing = read_artifact(destination)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise LayeredFullNumeratorError("immutable shared row overwrite rejected")
            return destination
        return write_artifact(destination, artifact)

    def read(
        self,
        content_hash: str,
        spec: Mapping[str, Any],
        basis: Mapping[str, Any],
        *,
        orbit_projection: CompiledOrbitProjection,
        compiler: CompiledFullBasisCutLHS,
        cache_object: Mapping[str, Any],
    ) -> dict[str, Any]:
        _require_hash(content_hash, "shared row object")
        artifact = read_artifact(self.root / f"{content_hash}.json")
        if strict_recompute_shared_orbit_cut_row_object(
            artifact,
            spec,
            basis,
            cache_object=cache_object,
            compiler=compiler,
            orbit_projection=orbit_projection,
        ) != content_hash:
            raise LayeredFullNumeratorError("shared row object filename/hash changed")
        return artifact


def _validate_compiled_cut_lhs(
    compiler: CompiledFullBasisCutLHS,
    basis: Mapping[str, Any],
    spec: Mapping[str, Any],
) -> None:
    if not isinstance(compiler, CompiledFullBasisCutLHS):
        raise LayeredFullNumeratorError("production row compiler has the wrong type")
    source = basis["source_binding"]
    expected_ids = tuple(
        column["standard_column_id"] for column in basis["standard_columns"]
    )
    if (
        compiler.standard_column_count != basis["standard_column_count"]
        or compiler.standard_column_ids != expected_ids
        or compiler.source_interface_content_sha256
        != source["interface_content_sha256"]
        or compiler.producer_basis_columns_sha256 is None
        or compiler.graph_registry_sha256
        != basis["cut_row_lineage"]["graph_registry_sha256"]
        or compiler.normalized_descriptor_sha256
        != spec["upstream"]["full_basis_quotient"][
            "normalized_cut_lhs_descriptor_sha256"
        ]
        or compiler.compilation_sha256
        != spec["upstream"]["full_basis_quotient"][
            "compiled_cut_lhs_plan_sha256"
        ]
    ):
        raise LayeredFullNumeratorError("compiled cut-LHS plan binds another basis/registry")
    _require_hash(compiler.compilation_sha256, "compiled cut-LHS plan")


def build_shared_orbit_cut_row_object(
    spec: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    grouped: FrozenGroupedSpinCutLHS,
    cache_object_sha256: str,
    compiler: CompiledFullBasisCutLHS,
    prime: int,
    orbit_projection: CompiledOrbitProjection | None = None,
) -> dict[str, Any]:
    """Publish one compact shared orbit row; detailed ledgers stay recomputable."""

    require_production_binding(spec)
    if orbit_projection is None:
        orbit_projection = compile_orbit_projection(basis)
    elif (
        orbit_projection.standard_column_count != basis["standard_column_count"]
        or orbit_projection.orbit_coordinate_count != basis["orbit_coordinate_count"]
        or orbit_projection.standard_columns_sha256 != basis["standard_columns_sha256"]
        or orbit_projection.orbit_coordinates_sha256 != basis["orbit_coordinates_sha256"]
    ):
        raise LayeredFullNumeratorError("compiled orbit projection binds another basis")
    _validate_compiled_cut_lhs(compiler, basis, spec)
    _require_hash(cache_object_sha256, "T2 cache object")
    row = grouped.row
    if (
        grouped.row_evaluation_count != 1
        or grouped.T2_RHS_evaluation_count != 3
        or len(grouped.T2_RHS) != 3
        or row.row_D_spin_independent is not True
        or row.color_dressed_graph_assembly_used is not False
        or row.source_interface_content_sha256
        != basis["source_binding"]["interface_content_sha256"]
        or row.producer_basis_columns_sha256
        != compiler.producer_basis_columns_sha256
        or tuple(row.standard_column_ids) != compiler.standard_column_ids
        or len(row.standard_row) != basis["standard_column_count"]
        or row.graph_registry_cross_audit.registry_sha256
        != basis["cut_row_lineage"]["graph_registry_sha256"]
    ):
        raise LayeredFullNumeratorError("grouped vectorized cut row lineage changed")
    if not _is_prime(prime):
        raise LayeredFullNumeratorError("shared row prime is invalid")
    standard_row = [int(value) % prime for value in row.standard_row]
    if row.standard_row_sha256 != hash_full_cut_row(standard_row, prime):
        raise LayeredFullNumeratorError("vectorized standard row commitment changed")
    orbit_row = collapse_standard_row_to_orbits_compiled(
        standard_row, orbit_projection, prime
    )
    compact = {
        "schema_version": 1,
        "row_object_id": "frozen-color-ordered-orbit-cut-row-v1",
        "kinematics_sha256": row.kinematics_sha256,
        "topology": list(row.topology),
        "prime": prime,
        "standard_column_count": len(standard_row),
        "standard_row_sha256": row.standard_row_sha256,
        "standard_row_serialized_in_shared_object": False,
        "orbit_coordinate_count": len(orbit_row),
        "orbit_row_mod_prime": orbit_row,
        "orbit_row_sha256": hash_full_cut_row(orbit_row, prime),
        "basis_orbit_manifest_sha256": basis["orbit_coordinates_sha256"],
        "compiled_orbit_projection_sha256": orbit_projection.projection_sha256,
        "source_interface_content_sha256": row.source_interface_content_sha256,
        "producer_basis_columns_sha256": row.producer_basis_columns_sha256,
        "normalized_descriptor_sha256": row.normalized_descriptor_sha256,
        "compiled_plan_sha256": compiler.compilation_sha256,
        "compatible_graph_count": row.compatible_graph_count,
        "compatible_graph_selection_sha256": row.compatible_graph_selection_sha256,
        "exact_uncut_denominators_sha256": row.exact_uncut_denominators_sha256,
        "denominator_inverse_weights_sha256": row.denominator_inverse_weights_sha256,
        "descendant_evaluation_sha256": row.descendant_evaluation_sha256,
        "contact_denominator_cancellation_sha256": row.contact_denominator_cancellation_sha256,
        "color_ordered_cut_lhs_lineage_sha256": row.color_ordered_cut_lhs_lineage_sha256,
        "graph_registry_structural_cross_audit_sha256": row.graph_registry_structural_cross_audit_sha256,
        "contact_cancellation_flags": {
            "repeated_B2_box_Yu2_over_Yu_to_Yu_verified": row.contact_cancellation.repeated_B2_box_Yu2_over_Yu_to_Yu_verified,
            "distinct_B2_box_cut_vanishing_verified": row.contact_cancellation.distinct_B2_box_cut_vanishing_verified,
        },
        "compact_ledger_counts": {
            "compatible_graphs": row.compatible_graph_count,
            "denominator_records": len(row.denominators.graph_denominators),
            "descendant_terms": row.evaluation_stats.raw_descendant_term_count,
            "unique_master_words": row.evaluation_stats.unique_master_word_count,
            "contact_cancellation_records": len(row.contact_cancellation.records),
        },
        "detailed_graph_denominator_descendant_contact_ledgers_serialized": False,
        "strict_verifier_can_recompute_detailed_ledgers_from_kinematics_and_compiled_plan": True,
        "row_D_spin_independent": True,
        "color_dressed_graph_assembly_used": False,
        "T2_cut_sample_cache_object_sha256": cache_object_sha256,
        "grouped_three_RHS_manifest_sha256": grouped.grouped_manifest_sha256,
        "row_evaluation_count": 1,
        "T2_RHS_evaluation_count": 3,
    }
    artifact = make_artifact(
        artifact_type=SHARED_ORBIT_CUT_ROW_ARTIFACT_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=compact,
        upstream_hashes=[
            basis["source_binding"]["content_sha256"],
            basis["source_binding"]["interface_content_sha256"],
            cache_object_sha256,
        ],
    )
    validate_shared_orbit_cut_row_object(
        artifact, spec, basis, orbit_projection=orbit_projection
    )
    return artifact


def strict_recompute_shared_orbit_cut_row_object(
    artifact: Mapping[str, Any],
    spec: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    cache_object: Mapping[str, Any],
    compiler: CompiledFullBasisCutLHS,
    orbit_projection: CompiledOrbitProjection,
) -> str:
    """Recompute T2 RHS, full standard row, manifests and orbit projection."""

    content_hash = validate_shared_orbit_cut_row_object(
        artifact, spec, basis, orbit_projection=orbit_projection
    )
    if (
        verify_artifact(cache_object)
        != artifact["payload"]["T2_cut_sample_cache_object_sha256"]
    ):
        raise LayeredFullNumeratorError("shared row strict replay binds another cache")
    samples = validate_T2_cut_cache_object_for_stage(cache_object, spec)
    ordered = [samples[D_spin] for D_spin in sorted(samples)]
    grouped = group_three_T2_spin_samples_compiled(ordered, compiler)
    expected = build_shared_orbit_cut_row_object(
        spec,
        basis,
        grouped=grouped,
        cache_object_sha256=cache_object["content_hash"],
        compiler=compiler,
        prime=ordered[0].kinematics.prime,
        orbit_projection=orbit_projection,
    )
    if canonical_json_bytes(expected) != canonical_json_bytes(dict(artifact)):
        raise LayeredFullNumeratorError(
            "shared row failed strict compiler/cache/projection replay"
        )
    return content_hash


def make_shared_row_equation_reference(
    *,
    row_object: Mapping[str, Any],
    sample: DimensionCutSample,
    cache_object_sha256: str,
    equation_id: str,
    layer_id: str,
) -> dict[str, Any]:
    """Create a tiny D_spin-specific RHS reference to one shared orbit row."""

    verify_artifact(row_object)
    payload = row_object["payload"]
    if (
        row_object["artifact_type"] != SHARED_ORBIT_CUT_ROW_ARTIFACT_TYPE
        or sample.backend_id != T2_BACKEND_ID
        or sample.kinematics_hash != payload["kinematics_sha256"]
        or list(sample.kinematics.topology) != payload["topology"]
        or sample.kinematics.prime != payload["prime"]
        or layer_id not in ("M", "B", "T", "D")
    ):
        raise LayeredFullNumeratorError("shared row equation reference lineage changed")
    reference = {
        "schema_version": 1,
        "interface_id": SHARED_ROW_REFERENCE_ID,
        "equation_id": equation_id,
        "layer_id": layer_id,
        "topology": list(sample.kinematics.topology),
        "prime": sample.kinematics.prime,
        "D_spin": sample.profile.D_spin,
        "shared_orbit_cut_row_object_sha256": row_object["content_hash"],
        "target_mod_prime": sample.target,
        "target_sha256": canonical_json_hash(
            {
                "prime": sample.kinematics.prime,
                "constraint_origin": "DIRECT_T2_TREE_CUT",
                "target_mod_prime": sample.target,
            }
        ),
        "kinematics_sha256": sample.kinematics_hash,
        "profile_sha256": sample.profile_hash,
        "backend_sha256": sample.backend_hash,
        "cut_sample_sha256": sample.sample_hash,
        "cut_sample_cache_object_sha256": cache_object_sha256,
        "row_D_spin_independent": True,
        "standard_or_orbit_row_duplicated_in_reference": False,
    }
    reference["reference_sha256"] = canonical_json_hash(reference)
    return reference


def hydrate_shared_row_equation(
    spec: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    row_object: Mapping[str, Any],
    reference: Mapping[str, Any],
    cache_object: Mapping[str, Any],
    compiler: CompiledFullBasisCutLHS,
    orbit_projection: CompiledOrbitProjection,
) -> dict[str, Any]:
    """Strict stream join of a compact RHS reference with its immutable row."""

    require_production_binding(spec)
    validate_sanitized_basis_interface(basis)
    strict_recompute_shared_orbit_cut_row_object(
        row_object,
        spec,
        basis,
        cache_object=cache_object,
        compiler=compiler,
        orbit_projection=orbit_projection,
    )
    ref = dict(_mapping(reference, "shared row equation reference"))
    _exact_keys(ref, _SHARED_ROW_REFERENCE_KEYS, "shared row equation reference")
    if ref.get("reference_sha256") != canonical_json_hash(
        {key: value for key, value in ref.items() if key != "reference_sha256"}
    ) or ref.get("shared_orbit_cut_row_object_sha256") != row_object["content_hash"]:
        raise LayeredFullNumeratorError("shared row reference commitment changed")
    payload = row_object["payload"]
    if (
        verify_artifact(cache_object) != ref["cut_sample_cache_object_sha256"]
        or cache_object["content_hash"]
        != payload["T2_cut_sample_cache_object_sha256"]
    ):
        raise LayeredFullNumeratorError("shared row reference binds another T2 cache")
    samples = validate_T2_cut_cache_object_for_stage(cache_object, spec)
    sample = samples.get(ref["D_spin"])
    if sample is None or (
        ref["prime"] != sample.kinematics.prime
        or ref["target_mod_prime"] != sample.target
        or ref["target_sha256"]
        != canonical_json_hash(
            {
                "prime": sample.kinematics.prime,
                "constraint_origin": "DIRECT_T2_TREE_CUT",
                "target_mod_prime": sample.target,
            }
        )
        or ref["profile_sha256"] != sample.profile_hash
        or ref["backend_sha256"] != sample.backend_hash
        or ref["kinematics_sha256"] != sample.kinematics_hash
        or ref["cut_sample_sha256"] != sample.sample_hash
        or ref["topology"] != list(sample.kinematics.topology)
        or ref["row_D_spin_independent"] is not True
        or ref["standard_or_orbit_row_duplicated_in_reference"] is not False
    ):
        raise LayeredFullNumeratorError(
            "shared row reference target/profile/sample failed live cache binding"
        )
    if (
        ref["kinematics_sha256"] != payload["kinematics_sha256"]
        or ref["topology"] != payload["topology"]
        or payload["basis_orbit_manifest_sha256"] != basis["orbit_coordinates_sha256"]
        or len(payload["orbit_row_mod_prime"]) != basis["orbit_coordinate_count"]
        or payload["orbit_row_sha256"]
        != hash_full_cut_row(payload["orbit_row_mod_prime"], payload["prime"])
    ):
        raise LayeredFullNumeratorError("shared row/reference/basis stream join failed")
    return make_sanitized_equation(
        equation_id=ref["equation_id"],
        layer_id=ref["layer_id"],
        topology=ref["topology"],
        constraint_origin="DIRECT_T2_TREE_CUT",
        row_orbit_coordinates=payload["orbit_row_mod_prime"],
        target_mod_prime=ref["target_mod_prime"],
        prime=payload["prime"],
        kinematics_sha256=ref["kinematics_sha256"],
        evaluator_manifest_sha256=basis["orbit_coordinates_sha256"],
        cut_sample_sha256=ref["cut_sample_sha256"],
        cut_sample_cache_object_sha256=ref["cut_sample_cache_object_sha256"],
        shared_orbit_cut_row_object_sha256=row_object["content_hash"],
        color_ordered_cut_lhs_lineage_sha256=payload[
            "color_ordered_cut_lhs_lineage_sha256"
        ],
        compatible_graph_selection_sha256=payload[
            "compatible_graph_selection_sha256"
        ],
        exact_uncut_denominators_sha256=payload[
            "exact_uncut_denominators_sha256"
        ],
        contact_denominator_cancellation_sha256=payload[
            "contact_denominator_cancellation_sha256"
        ],
        descendant_evaluation_sha256=payload["descendant_evaluation_sha256"],
        graph_registry_structural_cross_audit_sha256=payload[
            "graph_registry_structural_cross_audit_sha256"
        ],
        target_D_spin=ref["D_spin"],
        target_profile_sha256=ref["profile_sha256"],
    )


def stream_join_shared_row_reference_group(
    spec: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    row_object: Mapping[str, Any],
    references: Sequence[Mapping[str, Any]],
    cache_object: Mapping[str, Any],
    compiler: CompiledFullBasisCutLHS,
    orbit_projection: CompiledOrbitProjection,
) -> dict[str, Any]:
    """Strictly replay one row once, then join its three RHS without row copies."""

    strict_recompute_shared_orbit_cut_row_object(
        row_object,
        spec,
        basis,
        cache_object=cache_object,
        compiler=compiler,
        orbit_projection=orbit_projection,
    )
    samples = validate_T2_cut_cache_object_for_stage(cache_object, spec)
    if len(references) != 3 or len(samples) != 3:
        raise LayeredFullNumeratorError("shared row group needs exactly three references")
    normalized = []
    seen_spins: set[int] = set()
    for raw_reference in references:
        ref = dict(_mapping(raw_reference, "shared row equation reference"))
        _exact_keys(ref, _SHARED_ROW_REFERENCE_KEYS, "shared row equation reference")
        science = {key: value for key, value in ref.items() if key != "reference_sha256"}
        sample = samples.get(ref["D_spin"])
        if (
            ref["reference_sha256"] != canonical_json_hash(science)
            or ref["D_spin"] in seen_spins
            or sample is None
            or ref["shared_orbit_cut_row_object_sha256"]
            != row_object["content_hash"]
            or ref["cut_sample_cache_object_sha256"] != cache_object["content_hash"]
            or ref["prime"] != sample.kinematics.prime
            or ref["target_mod_prime"] != sample.target
            or ref["target_sha256"]
            != canonical_json_hash(
                {
                    "prime": sample.kinematics.prime,
                    "constraint_origin": "DIRECT_T2_TREE_CUT",
                    "target_mod_prime": sample.target,
                }
            )
            or ref["profile_sha256"] != sample.profile_hash
            or ref["backend_sha256"] != sample.backend_hash
            or ref["kinematics_sha256"] != sample.kinematics_hash
            or ref["cut_sample_sha256"] != sample.sample_hash
            or ref["topology"] != list(sample.kinematics.topology)
            or ref["row_D_spin_independent"] is not True
            or ref["standard_or_orbit_row_duplicated_in_reference"] is not False
        ):
            raise LayeredFullNumeratorError(
                "shared row group reference failed strict T2 cache join"
            )
        seen_spins.add(ref["D_spin"])
        normalized.append(ref)
    payload = row_object["payload"]
    normalized.sort(key=lambda ref: ref["D_spin"])
    return {
        "sample_id": row_object["content_hash"],
        "row_orbit_coordinates": payload["orbit_row_mod_prime"],
        "row_sha256": payload["orbit_row_sha256"],
        "targets_by_D_spin": {
            str(ref["D_spin"]): ref["target_mod_prime"] for ref in normalized
        },
        "reference_sha256_by_D_spin": {
            str(ref["D_spin"]): ref["reference_sha256"] for ref in normalized
        },
        "row_object_sha256": row_object["content_hash"],
        "row_materialization_count": 1,
        "RHS_count": 3,
        "persisted_dense_row_copy_count": 0,
        "strict_full_row_replay_count": 1,
    }


def build_production_T2_equation_group(
    spec: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    cache_object: Mapping[str, Any],
    compiler: CompiledFullBasisCutLHS,
    equation_id_prefix: str,
    layer_id: str,
    orbit_projection: CompiledOrbitProjection | None = None,
) -> dict[str, Any]:
    """Evaluate one shared row and emit three compact D_spin RHS references."""

    require_production_binding(spec)
    samples_by_spin = validate_T2_cut_cache_object_for_stage(cache_object, spec)
    requested_spins = cache_object["payload"]["request"]["D_spins"]
    samples = [samples_by_spin[D_spin] for D_spin in requested_spins]
    cache_object_sha256 = cache_object["content_hash"]
    if orbit_projection is None:
        orbit_projection = compile_orbit_projection(basis)
    _validate_compiled_cut_lhs(compiler, basis, spec)
    grouped = group_three_T2_spin_samples_compiled(samples, compiler)
    row_object = build_shared_orbit_cut_row_object(
        spec,
        basis,
        grouped=grouped,
        cache_object_sha256=cache_object_sha256,
        compiler=compiler,
        prime=samples[0].kinematics.prime,
        orbit_projection=orbit_projection,
    )
    by_spin = {sample.profile.D_spin: sample for sample in samples}
    references = [
        make_shared_row_equation_reference(
            row_object=row_object,
            sample=by_spin[rhs.D_spin],
            cache_object_sha256=cache_object_sha256,
            equation_id=f"{equation_id_prefix}-Ds{rhs.D_spin}",
            layer_id=layer_id,
        )
        for rhs in grouped.T2_RHS
    ]
    return {
        "schema_version": 1,
        "group_id": equation_id_prefix,
        "layer_id": layer_id,
        "shared_row_object": row_object,
        "shared_row_object_sha256": row_object["content_hash"],
        "equation_references": references,
        "equation_references_sha256": canonical_json_hash(references),
        "logical_D_spin_cell_count": 3,
        "row_evaluation_count": 1,
        "T2_RHS_evaluation_count": 3,
        "standard_row_serialization_count": 0,
        "orbit_row_serialization_count": 1,
        "detailed_vectorizer_ledgers_serialized_per_row": False,
        "sealed_holdout_opened": False,
    }


def build_production_T2_equation(
    spec: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    row_object: Mapping[str, Any],
    reference: Mapping[str, Any],
    cache_object: Mapping[str, Any],
    compiler: CompiledFullBasisCutLHS,
    orbit_projection: CompiledOrbitProjection,
) -> dict[str, Any]:
    """Compatibility name for strict hydration, never direct column evaluation."""

    return hydrate_shared_row_equation(
        spec,
        basis,
        row_object=row_object,
        reference=reference,
        cache_object=cache_object,
        compiler=compiler,
        orbit_projection=orbit_projection,
    )


@dataclass(slots=True)
class ProductionGroupBuilder:
    """Fixed answer-blind production builder; no injectable callback boundary."""

    spec: Mapping[str, Any]
    basis: Mapping[str, Any]
    compiler: CompiledFullBasisCutLHS
    orbit_projection: CompiledOrbitProjection
    T2_cache: ImmutableT2CutSampleCache
    row_store: ImmutableSharedOrbitCutRowStore

    @classmethod
    def from_bound_workspace(
        cls,
        *,
        spec_path: str | Path = DEFAULT_SPEC_PATH,
        T2_cache_root: str | Path,
        row_store_root: str | Path,
    ) -> "ProductionGroupBuilder":
        """Strictly load the real basis and compile both reusable hot paths once."""

        from .full_basis_cut_lhs import (  # safe, source-pinned production module
            compile_full_basis_cut_lhs,
            load_frozen_full_basis_columns,
        )

        spec = load_stage_spec(spec_path)
        binding = spec["upstream"]["full_basis_quotient"]
        certificate = read_artifact(ROOT / binding["expected_path"])
        basis = sanitize_full_basis_quotient_artifact(certificate, spec)
        frozen_columns = load_frozen_full_basis_columns(
            ROOT / binding["expected_interface_path"]
        )
        compiler = compile_full_basis_cut_lhs(
            frozen_columns,
            graph_registry_sha256=spec["upstream"]["graph_registry"][
                "registry_sha256"
            ],
        )
        projection = compile_orbit_projection(basis)
        _validate_compiled_cut_lhs(compiler, basis, spec)
        spec_hash = stage_spec_hash(spec)
        return cls(
            spec=spec,
            basis=basis,
            compiler=compiler,
            orbit_projection=projection,
            T2_cache=ImmutableT2CutSampleCache(Path(T2_cache_root), spec_hash),
            row_store=ImmutableSharedOrbitCutRowStore(Path(row_store_root), spec_hash),
        )

    def build_training_sample_group(
        self,
        *,
        prime: int,
        profile_id: str,
        D_mom_ext: int,
        D_pol_ext: int,
        D_loop: int,
        D_spins: Sequence[int],
        topology: Sequence[int],
        seed_record: Mapping[str, Any],
        equation_id_prefix: str,
        layer_id: str,
        sealed_holdout: bool = False,
    ) -> dict[str, Any]:
        """Build one non-sealed shared row plus three independently bound RHS."""

        if sealed_holdout:
            raise LayeredFullNumeratorError(
                "sealed holdout remains closed until a frozen candidate artifact is supplied"
            )
        if prime not in RECONSTRUCTION_PRIMES:
            raise LayeredFullNumeratorError(
                "training builder accepts reconstruction primes only"
            )
        seed = dict(_mapping(seed_record, "production training seed record"))
        schedule = next(
            record
            for record in self.spec["fixed_profile_schedule"]["D_loop_schedules"]
            if record["D_loop"] == D_loop
        )
        profile_ordinal = schedule["profile_ids"].index(profile_id)
        cell = {
            "prime": prime,
            "prime_role": "RECONSTRUCTION",
            "profile_id": profile_id,
            "D_mom_ext": D_mom_ext,
            "D_pol_ext": D_pol_ext,
            "D_loop": D_loop,
            "D_spin": list(D_spins)[0],
            "kinematic_profile_ordinal": profile_ordinal,
        }
        expected_seed = deterministic_sample_seed_record(
            self.spec,
            cell,
            layer=layer_id,
            topology_ordinal=seed.get("topology_ordinal"),
            sample_ordinal=seed.get("sample_ordinal"),
            bad_point_attempt=seed.get("bad_point_attempt"),
            sealed_holdout=False,
        )
        if seed != expected_seed or list(topology) != layer_topologies(
            self.spec, layer_id
        )[seed["topology_ordinal"]]:
            raise LayeredFullNumeratorError(
                "production training seed is outside the deterministic non-sealed namespace"
            )
        cache_object = self.T2_cache.get_or_build(
            self.spec,
            prime=prime,
            profile_id=profile_id,
            D_mom_ext=D_mom_ext,
            D_pol_ext=D_pol_ext,
            D_loop=D_loop,
            D_spins=D_spins,
            topology=topology,
            external_seed=seed["external_seed"],
            cut_seed=seed["cut_seed"],
        )
        group = build_production_T2_equation_group(
            self.spec,
            self.basis,
            cache_object=cache_object,
            compiler=self.compiler,
            equation_id_prefix=equation_id_prefix,
            layer_id=layer_id,
            orbit_projection=self.orbit_projection,
        )
        self.row_store.store(
            group["shared_row_object"],
            self.spec,
            self.basis,
            orbit_projection=self.orbit_projection,
            compiler=self.compiler,
            cache_object=cache_object,
        )
        compact = {
            key: value
            for key, value in group.items()
            if key != "shared_row_object"
        }
        compact.update(
            {
                "T2_cache_object_sha256": cache_object["content_hash"],
                "builder_kind": "FIXED_SOURCE_PINNED_PRODUCTION_GROUP_BUILDER",
                "deterministic_training_seed_record": seed,
                "deterministic_training_seed_record_sha256": seed[
                    "seed_record_sha256"
                ],
                "arbitrary_callback_consumed": False,
                "answer_source_consumed": False,
                "sealed_holdout_opened": False,
            }
        )
        compact["compact_group_sha256"] = canonical_json_hash(compact)
        return compact

    def stream_join_training_group(
        self, compact_group: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Load a compact group and expose one transient row with three RHS."""

        compact = dict(_mapping(compact_group, "compact production group"))
        if compact.get("compact_group_sha256") != canonical_json_hash(
            {key: value for key, value in compact.items() if key != "compact_group_sha256"}
        ):
            raise LayeredFullNumeratorError("compact production group hash changed")
        cache_hash = compact["T2_cache_object_sha256"]
        row_hash = compact["shared_row_object_sha256"]
        _require_hash(cache_hash, "compact group T2 cache")
        _require_hash(row_hash, "compact group shared row")
        cache_object = read_artifact(
            self.T2_cache.root / f"{cache_hash}.json"
        )
        row_object = read_artifact(
            self.row_store.root / f"{row_hash}.json"
        )
        request = cache_object["payload"]["request"]
        seed = compact["deterministic_training_seed_record"]
        schedule = next(
            record
            for record in self.spec["fixed_profile_schedule"]["D_loop_schedules"]
            if record["D_loop"] == request["D_loop"]
        )
        cell = {
            "prime": request["prime"],
            "prime_role": "RECONSTRUCTION",
            "profile_id": request["profile_id"],
            "D_mom_ext": request["D_mom_ext"],
            "D_pol_ext": request["D_pol_ext"],
            "D_loop": request["D_loop"],
            "D_spin": request["D_spins"][0],
            "kinematic_profile_ordinal": schedule["profile_ids"].index(
                request["profile_id"]
            ),
        }
        expected_seed = deterministic_sample_seed_record(
            self.spec,
            cell,
            layer=compact["layer_id"],
            topology_ordinal=seed["topology_ordinal"],
            sample_ordinal=seed["sample_ordinal"],
            bad_point_attempt=seed["bad_point_attempt"],
            sealed_holdout=False,
        )
        if (
            seed != expected_seed
            or compact["deterministic_training_seed_record_sha256"]
            != seed["seed_record_sha256"]
            or request["external_seed"] != seed["external_seed"]
            or request["cut_seed"] != seed["cut_seed"]
        ):
            raise LayeredFullNumeratorError(
                "compact group escaped the deterministic training namespace"
            )
        joined = stream_join_shared_row_reference_group(
            self.spec,
            self.basis,
            row_object=row_object,
            references=compact["equation_references"],
            cache_object=cache_object,
            compiler=self.compiler,
            orbit_projection=self.orbit_projection,
        )
        joined["compact_group_sha256"] = compact["compact_group_sha256"]
        joined["transient_row_must_not_be_persisted_per_D_spin"] = True
        return joined

    def select_rank_increasing_training_groups(
        self,
        compact_groups: Sequence[Mapping[str, Any]],
        *,
        D_spins: Sequence[int],
        current_particular_by_D_spin: Mapping[int, Sequence[int]],
        current_kernel: Sequence[Sequence[int]],
        prime: int,
        stagnation_window: int = 64,
    ) -> dict[str, Any]:
        """Stream compact rows into one multi-RHS incremental echelon."""

        consumed_hashes: list[str] = []

        def joined_groups() -> Iterable[dict[str, Any]]:
            for group in compact_groups:
                joined = self.stream_join_training_group(group)
                consumed_hashes.append(group["compact_group_sha256"])
                yield joined

        selected = select_grouped_D_spin_rank_increasing_equations(
            joined_groups(),
            D_spins=D_spins,
            current_particular_by_D_spin=current_particular_by_D_spin,
            current_kernel=current_kernel,
            prime=prime,
            stagnation_window=stagnation_window,
        )
        selected["offered_compact_group_count"] = len(compact_groups)
        selected["consumed_compact_group_sha256s"] = consumed_hashes
        selected["unconsumed_groups_were_never_loaded_or_strictly_replayed"] = True
        selected["shared_row_objects_were_streamed_not_triplicated"] = True
        selected["transient_dense_rows_authorized_for_persistence"] = False
        return selected


class _IncrementalModularRREF:
    """Incremental exact RREF used by adaptive sampling (one reduction/row)."""

    def __init__(self, width: int, prime: int) -> None:
        self.width = width
        self.prime = prime
        self._rows: dict[int, tuple[list[int], int]] = {}

    @property
    def rank(self) -> int:
        return len(self._rows)

    @property
    def pivots(self) -> list[int]:
        return sorted(self._rows)

    def add(self, raw_row: Sequence[int], raw_target: int) -> dict[str, Any]:
        if len(raw_row) != self.width:
            raise LayeredFullNumeratorError("incremental row has wrong width")
        row = [int(value) % self.prime for value in raw_row]
        target = int(raw_target) % self.prime
        rank_before = self.rank
        for pivot in self.pivots:
            pivot_row, pivot_target = self._rows[pivot]
            factor = row[pivot]
            if factor:
                row = [
                    (value - factor * basis_value) % self.prime
                    for value, basis_value in zip(row, pivot_row)
                ]
                target = (target - factor * pivot_target) % self.prime
        nonzero = [index for index, value in enumerate(row) if value]
        if not nonzero:
            return {
                "kind": "DEPENDENT_INCONSISTENT" if target else "DEPENDENT_CONSISTENT",
                "rank_before": rank_before,
                "rank_after": rank_before,
                "augmented_rank": rank_before + bool(target),
                "reduced_row": row,
                "reduced_target": target,
            }
        pivot = nonzero[0]
        inverse = pow(row[pivot], -1, self.prime)
        row = [(value * inverse) % self.prime for value in row]
        target = target * inverse % self.prime
        for old_pivot in self.pivots:
            old_row, old_target = self._rows[old_pivot]
            factor = old_row[pivot]
            if factor:
                old_row = [
                    (value - factor * new_value) % self.prime
                    for value, new_value in zip(old_row, row)
                ]
                old_target = (old_target - factor * target) % self.prime
                self._rows[old_pivot] = (old_row, old_target)
        self._rows[pivot] = (row, target)
        return {
            "kind": "INDEPENDENT",
            "rank_before": rank_before,
            "rank_after": rank_before + 1,
            "augmented_rank": rank_before + 1,
            "pivot": pivot,
            "reduced_row": row,
            "reduced_target": target,
        }

    def manifest(self) -> dict[str, Any]:
        rows = [
            {
                "pivot": pivot,
                "row": self._rows[pivot][0],
                "target": self._rows[pivot][1],
            }
            for pivot in self.pivots
        ]
        return {
            "rank": self.rank,
            "pivots": self.pivots,
            "normalized_rows_sha256": canonical_json_hash(rows),
        }


class _IncrementalModularMultiRHSRREF:
    """One shared row echelon with a small vector of RHS columns."""

    def __init__(self, width: int, rhs_count: int, prime: int) -> None:
        self.width = width
        self.rhs_count = rhs_count
        self.prime = prime
        self._rows: dict[int, tuple[list[int], list[int]]] = {}

    @property
    def rank(self) -> int:
        return len(self._rows)

    @property
    def pivots(self) -> list[int]:
        return sorted(self._rows)

    def add(
        self, raw_row: Sequence[int], raw_targets: Sequence[int]
    ) -> dict[str, Any]:
        if len(raw_row) != self.width or len(raw_targets) != self.rhs_count:
            raise LayeredFullNumeratorError("multi-RHS incremental row shape changed")
        row = [int(value) % self.prime for value in raw_row]
        targets = [int(value) % self.prime for value in raw_targets]
        rank_before = self.rank
        for pivot in self.pivots:
            pivot_row, pivot_targets = self._rows[pivot]
            factor = row[pivot]
            if factor:
                row = [
                    (value - factor * basis_value) % self.prime
                    for value, basis_value in zip(row, pivot_row)
                ]
                targets = [
                    (value - factor * basis_value) % self.prime
                    for value, basis_value in zip(targets, pivot_targets)
                ]
        nonzero = [index for index, value in enumerate(row) if value]
        if not nonzero:
            inconsistent = [index for index, value in enumerate(targets) if value]
            return {
                "kind": "DEPENDENT",
                "rank_before": rank_before,
                "rank_after": rank_before,
                "inconsistent_RHS_indices": inconsistent,
                "reduced_targets": targets,
            }
        pivot = nonzero[0]
        inverse = pow(row[pivot], -1, self.prime)
        row = [(value * inverse) % self.prime for value in row]
        targets = [(value * inverse) % self.prime for value in targets]
        for old_pivot in self.pivots:
            old_row, old_targets = self._rows[old_pivot]
            factor = old_row[pivot]
            if factor:
                old_row = [
                    (value - factor * new_value) % self.prime
                    for value, new_value in zip(old_row, row)
                ]
                old_targets = [
                    (value - factor * new_value) % self.prime
                    for value, new_value in zip(old_targets, targets)
                ]
                self._rows[old_pivot] = (old_row, old_targets)
        self._rows[pivot] = (row, targets)
        return {
            "kind": "INDEPENDENT",
            "rank_before": rank_before,
            "rank_after": rank_before + 1,
            "inconsistent_RHS_indices": [],
            "pivot": pivot,
        }

    def manifest(self) -> dict[str, Any]:
        rows = [
            {"pivot": pivot, "row": self._rows[pivot][0], "target": self._rows[pivot][1]}
            for pivot in self.pivots
        ]
        return {
            "rank": self.rank,
            "pivots": self.pivots,
            "normalized_rows_sha256": canonical_json_hash(rows),
        }


def solve_affine_multi_rhs_mod(
    matrix: Sequence[Sequence[int]],
    targets_by_RHS: Sequence[Sequence[int]],
    prime: int,
    *,
    variable_count: int | None = None,
    backend: str = "auto",
) -> dict[str, Any]:
    """Solve ``A X = B`` with one RREF of ``[A|B]`` over ``GF(prime)``.

    The coefficient pivots and kernel are computed once and shared by every
    RHS.  A coefficient-zero row with a nonzero RHS entry is an explicit
    per-column inconsistency witness; RHS columns are never treated as
    coefficient pivots for a purported solution.
    """

    if type(prime) is not int or prime < 2:
        raise LayeredFullNumeratorError("multi-RHS prime must be an integer above one")
    if backend not in {"auto", "flint", "python"}:
        raise LayeredFullNumeratorError("multi-RHS backend must be auto, flint, or python")
    rows = [list(row) for row in matrix]
    if variable_count is None:
        variable_count = len(rows[0]) if rows else 0
    if type(variable_count) is not int or variable_count < 0:
        raise LayeredFullNumeratorError("multi-RHS variable count is invalid")
    if any(len(row) != variable_count for row in rows):
        raise LayeredFullNumeratorError("multi-RHS coefficient matrix is not rectangular")
    targets = [list(target) for target in targets_by_RHS]
    if not targets:
        raise LayeredFullNumeratorError("multi-RHS solve requires at least one RHS")
    if any(len(target) != len(rows) for target in targets):
        raise LayeredFullNumeratorError("multi-RHS target height changed")
    coefficient_rows = [
        [int(value) % prime for value in row]
        for row in rows
    ]
    canonical_targets = [
        [int(value) % prime for value in target]
        for target in targets
    ]
    rhs_count = len(canonical_targets)
    augmented = [
        coefficient_rows[row_index]
        + [canonical_targets[rhs_index][row_index] for rhs_index in range(rhs_count)]
        for row_index in range(len(coefficient_rows))
    ]

    selected_backend = (
        "flint"
        if backend != "python" and _layered_nmod_mat is not None
        else "python"
    )
    if backend == "flint" and _layered_nmod_mat is None:
        raise LayeredFullNumeratorError("requested FLINT multi-RHS backend is unavailable")
    if not augmented:
        reduced: list[list[int]] = []
    elif selected_backend == "flint":
        assert _layered_nmod_mat is not None
        flint_reduced, _rank = _layered_nmod_mat(augmented, prime).rref()
        raw = flint_reduced.tolist()
        reduced = [
            [int(value) % prime for value in row]
            for row in raw
        ]
    else:
        reduced = [list(row) for row in augmented]
        pivot_row = 0
        # Deliberately pivot only in A.  Nonzero entries remaining in B on an
        # A-zero row are inconsistency witnesses, not variables.
        for column in range(variable_count):
            pivot = next(
                (
                    row_index
                    for row_index in range(pivot_row, len(reduced))
                    if reduced[row_index][column]
                ),
                None,
            )
            if pivot is None:
                continue
            reduced[pivot_row], reduced[pivot] = reduced[pivot], reduced[pivot_row]
            inverse = pow(reduced[pivot_row][column], -1, prime)
            reduced[pivot_row] = [
                value * inverse % prime for value in reduced[pivot_row]
            ]
            for row_index in range(len(reduced)):
                if row_index == pivot_row:
                    continue
                factor = reduced[row_index][column]
                if factor:
                    reduced[row_index] = [
                        (value - factor * pivot_value) % prime
                        for value, pivot_value in zip(
                            reduced[row_index], reduced[pivot_row]
                        )
                    ]
            pivot_row += 1
            if pivot_row == len(reduced):
                break

    inconsistent_RHS_indices = sorted(
        {
            rhs_index
            for row in reduced
            if not any(row[:variable_count])
            for rhs_index, value in enumerate(row[variable_count:])
            if value
        }
    )
    pivot_rows: dict[int, list[int]] = {}
    for row in reduced:
        pivot = next(
            (column for column in range(variable_count) if row[column]),
            None,
        )
        if pivot is not None:
            pivot_rows[pivot] = row
    pivots = sorted(pivot_rows)
    pivot_set = set(pivots)
    free_columns = [
        column for column in range(variable_count) if column not in pivot_set
    ]
    kernel = []
    for free_column in free_columns:
        vector = [0] * variable_count
        vector[free_column] = 1
        for pivot, row in pivot_rows.items():
            vector[pivot] = (-row[free_column]) % prime
        kernel.append(vector)

    particulars: list[list[int]] = []
    if not inconsistent_RHS_indices:
        for rhs_index in range(rhs_count):
            vector = [0] * variable_count
            for pivot, row in pivot_rows.items():
                vector[pivot] = row[variable_count + rhs_index] % prime
            particulars.append(vector)
    particular_residuals_zero = True
    kernel_residuals_zero = True
    witness_vectors = [*particulars, *kernel]
    if (
        selected_backend == "flint"
        and coefficient_rows
        and variable_count
        and witness_vectors
    ):
        assert _layered_nmod_mat is not None
        right_matrix = [
            [vector[coordinate] for vector in witness_vectors]
            for coordinate in range(variable_count)
        ]
        product = (
            _layered_nmod_mat(coefficient_rows, prime)
            * _layered_nmod_mat(right_matrix, prime)
        ).tolist()
        residual_rows = [
            [int(value) % prime for value in row]
            for row in product
        ]
        particular_residuals_zero = all(
            residual_rows[row_index][rhs_index]
            == canonical_targets[rhs_index][row_index]
            for row_index in range(len(coefficient_rows))
            for rhs_index in range(len(particulars))
        )
        kernel_residuals_zero = all(
            residual_rows[row_index][len(particulars) + kernel_index] == 0
            for row_index in range(len(coefficient_rows))
            for kernel_index in range(len(kernel))
        )
    else:
        particular_residuals_zero = all(
            _dot(row, particular, prime) == target[row_index]
            for particular, target in zip(particulars, canonical_targets)
            for row_index, row in enumerate(coefficient_rows)
        )
        kernel_residuals_zero = all(
            _dot(row, direction, prime) == 0
            for direction in kernel
            for row in coefficient_rows
        )
    if not particular_residuals_zero:
        raise LayeredFullNumeratorError("multi-RHS particular residual is nonzero")
    if not kernel_residuals_zero:
        raise LayeredFullNumeratorError("multi-RHS kernel residual is nonzero")
    return {
        "status": "INCONSISTENT" if inconsistent_RHS_indices else "SOLVED_AFFINE",
        "backend": selected_backend,
        "single_augmented_RREF_count": 1,
        "coefficient_rank": len(pivots),
        "coefficient_pivots": pivots,
        "inconsistent_RHS_indices": inconsistent_RHS_indices,
        "particulars_by_RHS": particulars,
        "shared_kernel_basis": kernel,
        "all_particular_residuals_zero": (
            not inconsistent_RHS_indices and particular_residuals_zero
        ),
        "all_shared_kernel_residuals_zero": kernel_residuals_zero,
        "residual_crosscheck_backend": (
            "FLINT_BATCH_MATRIX_MULTIPLY"
            if selected_backend == "flint" and coefficient_rows and variable_count
            else "PYTHON_REFERENCE"
        ),
    }


def select_adaptive_rank_increasing_equations(
    candidates: Sequence[Mapping[str, Any]],
    *,
    current_particular: Sequence[int],
    current_kernel: Sequence[Sequence[int]],
    prime: int,
    stagnation_window: int = 64,
) -> dict[str, Any]:
    """Select rows in current affine parameters and retain inconsistency blockers."""

    if stagnation_window < 1:
        raise LayeredFullNumeratorError("rank stagnation window must be positive")
    parameter_count = len(current_kernel)
    selected = []
    selected_matrix: list[list[int]] = []
    selected_target: list[int] = []
    rejected = []
    stagnation = 0
    obstruction = None
    echelon = _IncrementalModularRREF(parameter_count, prime)
    for trial, equation in enumerate(candidates):
        row = equation["row_orbit_coordinates"]
        parameter_row = [
            _dot(row, direction, prime) for direction in current_kernel
        ]
        parameter_target = (
            equation["target_mod_prime"] - _dot(row, current_particular, prime)
        ) % prime
        update = echelon.add(parameter_row, parameter_target)
        rank_before = update["rank_before"]
        rank_after = update["rank_after"]
        augmented_rank = update["augmented_rank"]
        if update["kind"] == "DEPENDENT_INCONSISTENT":
            selected.append(dict(equation))
            selected_matrix.append(parameter_row)
            selected_target.append(parameter_target)
            obstruction = _inconsistency_witness(
                selected_matrix,
                selected_target,
                prime,
                variable_count=parameter_count,
                equation_ids=[record["equation_id"] for record in selected],
            )
            break
        if update["kind"] == "INDEPENDENT":
            selected.append(dict(equation))
            selected_matrix.append(parameter_row)
            selected_target.append(parameter_target)
            stagnation = 0
        else:
            rejected.append(
                {
                    "trial_ordinal": trial,
                    "equation_id": equation["equation_id"],
                    "equation_sha256": equation["equation_sha256"],
                    "substituted_row_sha256": canonical_json_hash(parameter_row),
                    "rank_before": rank_before,
                    "rank_after": rank_after,
                    "augmented_rank": augmented_rank,
                    "reason": "DEPENDENT_AND_CONSISTENT_WITH_CURRENT_AFFINE_SPACE",
                }
            )
            stagnation += 1
            if stagnation >= stagnation_window:
                break
    batch_rank = rank_mod_prime(selected_matrix, prime, backend="auto")
    if batch_rank != echelon.rank:
        raise LayeredFullNumeratorError("incremental and batch modular ranks differ")
    batch_pivots: list[int] = []
    if obstruction is None:
        _particular, _kernel, batch_pivots = solve_affine_mod(
            selected_matrix,
            selected_target,
            prime,
            variable_count=parameter_count,
            backend="auto",
        )
        if batch_pivots != echelon.pivots:
            raise LayeredFullNumeratorError("incremental and batch pivot patterns differ")
    incremental_manifest = echelon.manifest()
    return {
        "parameter_count_before": parameter_count,
        "candidate_count_consumed": len(selected) + len(rejected),
        "selected_equations": selected,
        "selected_equation_count": len(selected),
        "selected_equations_sha256": canonical_json_hash(selected),
        "selected_substituted_matrix_rank": batch_rank,
        "incremental_echelon_manifest": incremental_manifest,
        "incremental_echelon_manifest_sha256": canonical_json_hash(
            incremental_manifest
        ),
        "per_candidate_batch_rank_recomputations": 0,
        "final_batch_FLINT_rank_crosscheck_count": 1,
        "final_batch_FLINT_rank_and_pivots_agree": True,
        "rejected_dependent_rows": rejected,
        "rejected_dependent_rows_sha256": canonical_json_hash(rejected),
        "stagnation_window": stagnation_window,
        "rank_stagnation_reached": stagnation >= stagnation_window,
        "inconsistency_obstruction": obstruction,
        "first_dependent_inconsistent_row_was_retained": obstruction is not None,
    }


def select_grouped_D_spin_rank_increasing_equations(
    candidate_groups: Iterable[Mapping[str, Any]],
    *,
    D_spins: Sequence[int],
    current_particular_by_D_spin: Mapping[int, Sequence[int]],
    current_kernel: Sequence[Sequence[int]],
    prime: int,
    stagnation_window: int = 64,
) -> dict[str, Any]:
    """Select one shared LHS row set while auditing all three RHS vectors."""

    spins = tuple(int(value) for value in D_spins)
    if len(spins) != 3 or len(set(spins)) != 3 or set(current_particular_by_D_spin) != set(spins):
        raise LayeredFullNumeratorError("grouped adaptive selection needs three D_spin states")
    parameter_count = len(current_kernel)
    echelon = _IncrementalModularMultiRHSRREF(
        parameter_count, len(spins), prime
    )
    selected_groups = []
    selected_matrix: list[list[int]] = []
    selected_targets = {D_spin: [] for D_spin in spins}
    rejected = []
    obstructions: dict[str, Any] = {}
    stagnation = 0
    for trial, raw_group in enumerate(candidate_groups):
        group = _mapping(raw_group, f"D_spin candidate group {trial}")
        if set(group) == {"sample_id", "equations_by_D_spin"}:
            equations_raw = _mapping(group["equations_by_D_spin"], "equations by D_spin")
            equations = {int(key): _mapping(value, "grouped equation") for key, value in equations_raw.items()}
            if set(equations) != set(spins):
                raise LayeredFullNumeratorError("a grouped row omitted a D_spin RHS")
            rows = [list(equations[D_spin]["row_orbit_coordinates"]) for D_spin in spins]
            if any(row != rows[0] for row in rows[1:]):
                raise LayeredFullNumeratorError("D_spin grouped equations recomputed/differed in LHS row")
            common_row = rows[0]
            direct_targets = {
                D_spin: equations[D_spin]["target_mod_prime"] for D_spin in spins
            }
        elif {
            "sample_id",
            "row_orbit_coordinates",
            "targets_by_D_spin",
        } <= set(group):
            common_row = list(group["row_orbit_coordinates"])
            direct_targets = {
                int(key): int(value) % prime
                for key, value in _mapping(
                    group["targets_by_D_spin"], "compact targets by D_spin"
                ).items()
            }
            if set(direct_targets) != set(spins):
                raise LayeredFullNumeratorError("compact grouped row omitted a D_spin RHS")
        else:
            raise LayeredFullNumeratorError("grouped D_spin candidate schema changed")
        group_ledger = {
            "sample_id": group["sample_id"],
            "row_sha256": group.get(
                "row_sha256", hash_full_cut_row(common_row, prime)
            ),
            "row_object_sha256": group.get("row_object_sha256"),
            "reference_sha256_by_D_spin": group.get(
                "reference_sha256_by_D_spin"
            ),
            "compact_group_sha256": group.get("compact_group_sha256"),
            "targets_by_D_spin": {
                str(D_spin): direct_targets[D_spin] for D_spin in spins
            },
            "dense_row_serialized_in_selected_ledger": False,
        }
        parameter_row = [
            _dot(common_row, direction, prime) for direction in current_kernel
        ]
        parameter_targets = {
            D_spin: (
                direct_targets[D_spin]
                - _dot(common_row, current_particular_by_D_spin[D_spin], prime)
            )
            % prime
            for D_spin in spins
        }
        update = echelon.add(
            parameter_row, [parameter_targets[D_spin] for D_spin in spins]
        )
        if update["kind"] == "INDEPENDENT":
            selected_groups.append(group_ledger)
            selected_matrix.append(parameter_row)
            for D_spin in spins:
                selected_targets[D_spin].append(parameter_targets[D_spin])
            stagnation = 0
            continue
        inconsistent_spins = [
            spins[index] for index in update["inconsistent_RHS_indices"]
        ]
        if inconsistent_spins:
            selected_groups.append(group_ledger)
            obstruction_matrix = [*selected_matrix, parameter_row]
            equation_ids = [
                selected["sample_id"] for selected in selected_groups
            ]
            for D_spin in inconsistent_spins:
                obstruction_target = [
                    *selected_targets[D_spin],
                    parameter_targets[D_spin],
                ]
                obstructions[str(D_spin)] = _inconsistency_witness(
                    obstruction_matrix,
                    obstruction_target,
                    prime,
                    variable_count=parameter_count,
                    equation_ids=equation_ids,
                )
            break
        rejected.append(
            {
                "trial_ordinal": trial,
                "sample_id": group["sample_id"],
                "row_sha256": group_ledger["row_sha256"],
                "row_object_sha256": group_ledger["row_object_sha256"],
                "compact_group_sha256": group_ledger["compact_group_sha256"],
                "reason": "DEPENDENT_AND_CONSISTENT_FOR_ALL_THREE_D_SPIN_RHS",
                "substituted_row_sha256": canonical_json_hash(parameter_row),
            }
        )
        stagnation += 1
        if stagnation >= stagnation_window:
            break
    batch_solution = solve_affine_multi_rhs_mod(
        selected_matrix,
        [selected_targets[D_spin] for D_spin in spins],
        prime,
        variable_count=parameter_count,
        backend="auto",
    )
    if batch_solution["inconsistent_RHS_indices"]:
        raise LayeredFullNumeratorError(
            "grouped final batch solve found an inconsistency missed incrementally"
        )
    batch_rank = batch_solution["coefficient_rank"]
    if batch_rank != echelon.rank:
        raise LayeredFullNumeratorError("grouped incremental/batch rank mismatch")
    if batch_solution["coefficient_pivots"] != echelon.pivots:
        raise LayeredFullNumeratorError("grouped incremental/batch pivots differ")
    particular_hashes = {
        str(D_spin): canonical_json_hash(particular)
        for D_spin, particular in zip(
            spins, batch_solution["particulars_by_RHS"]
        )
    }
    return {
        "D_spins": list(spins),
        "shared_LHS_row_selection": True,
        "row_evaluation_count_per_sample": 1,
        "RHS_evaluation_count_per_sample": 3,
        "selected_sample_groups": selected_groups,
        "selected_sample_groups_sha256": canonical_json_hash(selected_groups),
        "selected_shared_matrix_rank": batch_rank,
        "rejected_dependent_groups": rejected,
        "inconsistency_obstructions_by_D_spin": obstructions,
        "any_D_spin_dependent_inconsistency_was_retained": bool(obstructions),
        "all_three_augmented_consistency_checks_per_dependent_row": True,
        "per_candidate_batch_rank_recomputations": 0,
        "shared_row_echelon_count": 1,
        "three_RHS_columns_reduced_with_same_row_operations": True,
        "final_batch_backend": batch_solution["backend"],
        "final_batch_augmented_RREF_count": 1,
        "final_batch_coefficient_pivots": batch_solution["coefficient_pivots"],
        "final_batch_three_particular_parameter_hashes": particular_hashes,
        "final_batch_shared_kernel_basis_sha256": canonical_json_hash(
            batch_solution["shared_kernel_basis"]
        ),
        "final_batch_all_three_Ax_equals_b": batch_solution[
            "all_particular_residuals_zero"
        ],
        "final_batch_AK_equals_zero": batch_solution[
            "all_shared_kernel_residuals_zero"
        ],
    }


def layer_topologies(spec: Mapping[str, Any], layer: str) -> list[list[int]]:
    validate_stage_spec(spec)
    if layer not in LAYER_ORDER:
        raise LayeredFullNumeratorError("unknown topology layer")
    record = spec["adaptive_sampling"]["topology_orbits"][layer]
    key = (
        "regulated_offshell_topologies"
        if layer == "S"
        else "physical_cut_topologies"
    )
    return [list(topology) for topology in record[key]]


def deterministic_sample_seed_record(
    spec: Mapping[str, Any],
    cell: Mapping[str, Any],
    *,
    layer: str,
    topology_ordinal: int,
    sample_ordinal: int,
    bad_point_attempt: int,
    sealed_holdout: bool,
) -> dict[str, Any]:
    """Derive a fixed, namespace-separated seed and bind every retry."""

    validate_stage_spec(spec)
    if bad_point_attempt not in range(
        spec["fixed_profile_schedule"]["fixed_bad_prime_policy"][
            "maximum_attempts_per_fixed_profile"
        ]
    ):
        raise LayeredFullNumeratorError("bad-point attempt is outside the frozen limit")
    schedule = next(
        record
        for record in spec["fixed_profile_schedule"]["D_loop_schedules"]
        if record["D_loop"] == cell["D_loop"]
    )
    profile_ordinal = cell["kinematic_profile_ordinal"]
    namespace = spec["adaptive_sampling"][
        "sealed_holdout_seed_namespace"
        if sealed_holdout
        else "training_seed_namespace"
    ]
    namespace_offset = int.from_bytes(sha256(namespace.encode("ascii")).digest()[:8], "big")
    topology_stride = spec["adaptive_sampling"]["topology_seed_stride"]
    sample_stride = spec["adaptive_sampling"]["sample_seed_stride"]
    attempt_stride = spec["adaptive_sampling"]["bad_point_attempt_stride"]
    common = (
        cell["prime"]
        + namespace_offset
        + LAYER_ORDER.index(layer) * 10_000_019
        + topology_ordinal * topology_stride
        + sample_ordinal * sample_stride
        + bad_point_attempt * attempt_stride
    )
    record = {
        "namespace": namespace,
        "prime": cell["prime"],
        "profile_id": cell["profile_id"],
        "D_loop": cell["D_loop"],
        "D_spin": cell["D_spin"],
        "layer": layer,
        "topology_ordinal": topology_ordinal,
        "sample_ordinal": sample_ordinal,
        "bad_point_attempt": bad_point_attempt,
        "external_seed": common
        + schedule["external_seed_offsets"][profile_ordinal],
        "cut_seed": common + schedule["cut_seed_offsets"][profile_ordinal],
        "sealed_holdout": sealed_holdout,
        "fixed_profile_skip_or_replacement": False,
    }
    record["seed_record_sha256"] = canonical_json_hash(record)
    return record


def build_60_profile_execution_plan(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Group 60 logical D_spin cells into 20 shared-kinematics jobs."""

    cells = expected_profile_cells(spec)
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for cell in cells:
        key = (
            cell["prime_role"],
            cell["prime"],
            cell["D_loop"],
            cell["profile_id"],
            cell["kinematic_profile_ordinal"],
        )
        grouped.setdefault(key, []).append(cell)
    tasks = []
    logical_index = 0
    for group_index, group_cells in enumerate(grouped.values()):
        if len(group_cells) != 3 or len({cell["D_spin"] for cell in group_cells}) != 3:
            raise LayeredFullNumeratorError("a kinematics group must contain three D_spin cells")
        logical_indices = list(range(logical_index, logical_index + 3))
        logical_index += 3
        tasks.append(
            {
                "group_index": group_index,
                "logical_cell_indices": logical_indices,
                "cells": group_cells,
                "shared_kinematics_key": {
                    key: group_cells[0][key]
                    for key in (
                        "prime_role",
                        "prime",
                        "D_loop",
                        "D_mom_ext",
                        "D_pol_ext",
                        "profile_id",
                        "kinematic_profile_ordinal",
                    )
                },
                "D_spins": [cell["D_spin"] for cell in group_cells],
                "physical_topology_orbits": {
                    layer: layer_topologies(spec, layer) for layer in LAYER_ORDER
                },
                "training_seed_namespace": spec["adaptive_sampling"][
                    "training_seed_namespace"
                ],
                "sealed_holdout_seed_namespace": spec["adaptive_sampling"][
                    "sealed_holdout_seed_namespace"
                ],
                "minimum_sealed_holdouts_per_topology": spec[
                    "adaptive_sampling"
                ]["sealed_holdout"]["minimum_fresh_samples_per_physical_topology"],
                "standard_basis_row_evaluations_per_adaptive_sample": 1,
                "T2_RHS_evaluations_per_adaptive_sample": 3,
                "D_spin_row_recomputation_factor": 1,
            }
        )
    if len(tasks) != 20 or logical_index != 60:
        raise LayeredFullNumeratorError("60-cell schedule did not form 20 groups")
    reconstruction_tasks = [
        task
        for task in tasks
        if task["shared_kinematics_key"]["prime_role"] == "RECONSTRUCTION"
    ]
    sealed_validation_tasks = [
        task
        for task in tasks
        if task["shared_kinematics_key"]["prime_role"] == "SEALED_VALIDATION"
    ]
    if len(reconstruction_tasks) != 12 or len(sealed_validation_tasks) != 8:
        raise LayeredFullNumeratorError("two-phase grouped schedule split changed")
    return {
        "schema_version": 1,
        "task_count": len(tasks),
        "logical_cell_count": len(cells),
        "unique_kinematics_group_count": len(tasks),
        "runtime_execution_profile_external_to_mathematical_spec": True,
        "oversubscription_beyond_physical_worker_cap": False,
        "task_order": spec["production_execution"]["task_order"],
        "reconstruction_tasks": reconstruction_tasks,
        "reconstruction_tasks_sha256": canonical_json_hash(reconstruction_tasks),
        "sealed_validation_tasks": sealed_validation_tasks,
        "sealed_validation_tasks_sha256": canonical_json_hash(
            sealed_validation_tasks
        ),
        "all_tasks_commitment_sha256": canonical_json_hash(tasks),
        "sealed_validation_tasks_are_not_executable_before_frozen_candidate": True,
        "immutable_cache_contract": spec["production_execution"][
            "immutable_cut_sample_cache"
        ],
        "fixed_bad_prime_policy": spec["fixed_profile_schedule"][
            "fixed_bad_prime_policy"
        ],
    }


FROZEN_RECONSTRUCTION_CANDIDATE_TYPE = "LayeredFullNumeratorFrozenCandidate"


def authorize_sealed_validation_plan(
    spec: Mapping[str, Any],
    frozen_candidate: Mapping[str, Any],
    *,
    allow_test_fixture: bool = False,
) -> dict[str, Any]:
    """Keep production validation sealed until candidate replay is implemented.

    ``allow_test_fixture`` exercises task partitioning only.  It cannot produce
    a scientific certificate and it requires an exact fixture-only payload.
    """

    require_production_binding(spec)
    if not allow_test_fixture:
        raise LayeredFullNumeratorError(
            "sealed validation remains closed: dependency-closed strict replay "
            "of all 36 reconstruction cells, the Q lift, and the D_spin holdout "
            "is not implemented"
        )
    try:
        candidate_hash = verify_artifact(frozen_candidate)
    except ArtifactValidationError as exc:
        raise LayeredFullNumeratorError(f"frozen candidate is invalid: {exc}") from exc
    payload = _mapping(frozen_candidate["payload"], "frozen candidate payload")
    expected_fixture_keys = {
        "status",
        "reconstruction_group_count",
        "reconstruction_profile_cell_count",
        "Q_lift_strategy_frozen",
        "common_D_spin_polynomial_with_Ds12_holdout_frozen",
        "sealed_validation_opened",
        "test_fixture_only",
    }
    if (
        set(payload) != expected_fixture_keys
        or frozen_candidate["artifact_type"]
        != FROZEN_RECONSTRUCTION_CANDIDATE_TYPE
        or frozen_candidate["spec_hash"] != stage_spec_hash(spec)
        or payload.get("status")
        != "FROZEN_RECONSTRUCTION_CANDIDATE_AWAITING_SEALED_VALIDATION"
        or payload.get("reconstruction_group_count") != 12
        or payload.get("reconstruction_profile_cell_count") != 36
        or payload.get("Q_lift_strategy_frozen") is not True
        or payload.get("common_D_spin_polynomial_with_Ds12_holdout_frozen")
        is not True
        or payload.get("sealed_validation_opened") is not False
        or payload.get("test_fixture_only") is not True
    ):
        raise LayeredFullNumeratorError(
            "sealed validation cannot open before reconstruction/Q-lift/D_spin freeze"
        )
    plan = build_60_profile_execution_plan(spec)
    return {
        "schema_version": 1,
        "phase": "SEALED_VALIDATION_AFTER_FROZEN_CANDIDATE",
        "frozen_candidate_sha256": candidate_hash,
        "tasks": plan["sealed_validation_tasks"],
        "task_count": len(plan["sealed_validation_tasks"]),
        "tasks_sha256": plan["sealed_validation_tasks_sha256"],
        "frozen_candidate_is_upstream_of_every_validation_artifact": True,
        "validation_rows_never_participate_in_solve_CRT_gauge_or_pivot_selection": True,
        "test_fixture_only": True,
        "scientific_certificate_authorized": False,
    }


def load_local_execution_profile(
    path: str | Path = ROOT / "config/local_performance.json",
    *,
    profile_name: str = "balanced",
) -> dict[str, Any]:
    """Load runtime-only tuning; its hash is never a mathematical spec input."""

    source = Path(path)
    try:
        raw = source.read_bytes()
        config = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LayeredFullNumeratorError(f"cannot load local execution profile: {exc}") from exc
    profile = dict(_mapping(config.get("profiles", {}).get(profile_name), "local profile"))
    machine = dict(_mapping(config.get("machine"), "local machine profile"))
    if (
        config.get("schema_version") != 1
        or type(profile.get("workers")) is not int
        or profile["workers"] < 1
        or type(machine.get("physical_cores")) is not int
        or profile["workers"] > machine["physical_cores"]
        or profile.get("cpus_per_task") != 1
        or profile.get("pin") is not True
        or profile.get("env", {}).get("FLINT_NUM_THREADS") != "1"
    ):
        raise LayeredFullNumeratorError("local execution profile oversubscribes or nests threads")
    result = {
        "profile_name": profile_name,
        "source_path": str(source),
        "source_raw_sha256": sha256(raw).hexdigest(),
        "physical_cores": machine["physical_cores"],
        "configured_total_concurrency_ceiling": profile["workers"],
        "outer_group_worker_ceiling": min(20, profile["workers"]),
        "cpu_set": profile["cpu_set"],
        "pin": True,
        "FLINT_NUM_THREADS": 1,
        "mathematical_stage_spec_hash_input": False,
    }
    result["execution_profile_sha256"] = canonical_json_hash(result)
    return result


def _physical_worker_count(task_count: int, cap: int) -> int:
    physical = None
    try:
        import psutil  # type: ignore[import-not-found]

        physical = psutil.cpu_count(logical=False)
    except ImportError:
        pass
    if not physical:
        try:
            physical = len(os.sched_getaffinity(0))
        except AttributeError:  # pragma: no cover
            physical = os.cpu_count() or 1
    return max(1, min(task_count, cap, int(physical)))


def orchestrate_60_profile_cells(
    spec: Mapping[str, Any],
    basis: Mapping[str, Any],
    *,
    cell_builder: Callable[
        [Sequence[Mapping[str, Any]], Mapping[str, Any], Mapping[str, Any], Path],
        Mapping[str, Any],
    ],
    cache_root: str | Path | None = None,
    execution_profile_path: str | Path = ROOT / "config/local_performance.json",
) -> dict[str, Any]:
    """Disabled legacy callback boundary; use the fixed ProductionGroupBuilder."""

    raise LayeredFullNumeratorError(
        "arbitrary cell_builder callbacks are TEST_ONLY and cannot enter a production certificate; use ProductionGroupBuilder reconstruction phase"
    )
