"""Reconstruction-only production runner for the frozen layered 5-point solver.

This module deliberately lives outside ``layered_full_numerator_solver.py`` so
the frozen answer-blind framework remains byte-for-byte unchanged.  It opens
only the twelve reconstruction groups (three primes, two loop dimensions, two
kinematic profiles), builds one shared orbit row with three T2 right-hand
sides, and stops at a modular affine candidate.  Q lifting, the sealed phase,
and the S layer are not executable here.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import tempfile
from time import perf_counter
from typing import Any, Iterable, Mapping, Sequence

from flint import nmod_mat
import yaml

from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from .full_basis_cut_lhs import FullBasisCutBadPoint
from .linear_algebra import rank_mod_prime
from .stage04i.dimension_cut import build_frozen_dimension_kinematics
from .stage04i.dimensions import DimensionProfile
from . import layered_full_numerator_solver as frozen


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PRODUCTION_SPEC_PATH = (
    ROOT / "specs/layered_full_numerator_production_5pt.yaml"
)

STAGE_ID = "5pt-layered-full-numerator-reconstruction-production-v1"
ALLOWED_STATUS = "MODULAR_AFFINE_CANDIDATE_Q_LIFT_S_PENDING"
LAYERS = ("M", "B", "T", "D")
STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

COMPACT_REFERENCE_TYPE = "LayeredReconstructionCompactReference"
BAD_POINT_TYPE = "LayeredReconstructionBadPoint"
TRIAL_MANIFEST_TYPE = "LayeredReconstructionTrialManifest"
SPARSE_VECTOR_TYPE = "LayeredReconstructionSparseVector"
VECTOR_MANIFEST_TYPE = "LayeredReconstructionVectorManifest"
LAYER_RESULT_TYPE = "LayeredReconstructionLayerResult"
GROUP_CANDIDATE_TYPE = "LayeredReconstructionModularAffineCandidate"
BATCH_MANIFEST_TYPE = "LayeredReconstructionBatchManifest"
CLEAN_REPLAY_TYPE = "LayeredReconstructionCleanReplay"
BATCH_CLEAN_REPLAY_TYPE = "LayeredReconstructionBatchCleanReplay"

COMPACT_GROUP_KEYS = {
    "schema_version",
    "group_id",
    "layer_id",
    "shared_row_object_sha256",
    "equation_references",
    "equation_references_sha256",
    "logical_D_spin_cell_count",
    "row_evaluation_count",
    "T2_RHS_evaluation_count",
    "standard_row_serialization_count",
    "orbit_row_serialization_count",
    "detailed_vectorizer_ledgers_serialized_per_row",
    "sealed_holdout_opened",
    "T2_cache_object_sha256",
    "builder_kind",
    "deterministic_training_seed_record",
    "deterministic_training_seed_record_sha256",
    "arbitrary_callback_consumed",
    "answer_source_consumed",
    "compact_group_sha256",
}
TRIAL_PAYLOAD_KEYS = {
    "schema_version",
    "job_sha256",
    "layer",
    "prime",
    "D_spins",
    "parameter_count_before",
    "topology_round_robin",
    "minimum_successful_trials_per_topology",
    "topology_successful_trial_counts",
    "all_topologies_visited_before_stagnation_stop",
    "stagnation_window",
    "final_stagnation_count",
    "stop_reason",
    "successful_trial_count",
    "selected_rank_increasing_count",
    "dependent_consistent_count",
    "records",
    "records_sha256",
    "incremental_rank",
    "incremental_pivots",
    "normalized_incremental_echelon_sha256",
    "expected_rank_or_nullity_was_hardcoded",
    "dense_orbit_rows_serialized",
}
TRIAL_RECORD_KEYS = {
    "successful_trial_ordinal",
    "topology_ordinal",
    "topology",
    "sample_ordinal",
    "bad_point_artifact_sha256s",
    "compact_reference_sha256",
    "compact_group_sha256",
    "decision",
    "rank_before",
    "rank_after",
    "pivot",
    "all_three_augmented_RHS_consistent",
    "stagnation_after",
}
LAYER_PAYLOAD_KEYS = {
    "schema_version",
    "job_sha256",
    "layer",
    "prime",
    "D_spins",
    "trial_manifest_sha256",
    "vector_manifest_sha256",
    "parameter_count_before",
    "substituted_matrix_rank",
    "parameter_pivots",
    "parameter_count_after",
    "cumulative_ambient_rank",
    "shared_kernel_dimension",
    "all_three_augmented_systems_consistent",
    "single_multi_RHS_RREF_count",
    "layer_transition_used_three_particulars_and_one_shared_kernel",
    "scientific_full_numerator_certificate",
}
CANDIDATE_PAYLOAD_KEYS = {
    "schema_version",
    "interface_id",
    "status",
    "job",
    "job_sha256",
    "base_stage_spec_sha256",
    "frozen_solver_source_sha256",
    "layer_order",
    "layer_result_sha256s",
    "layer_summaries",
    "layer_summaries_sha256",
    "final_vector_manifest_sha256",
    "final_accumulated_selected_row_count",
    "final_accumulated_rank",
    "final_accumulated_pivots",
    "final_shared_kernel_dimension",
    "all_three_augmented_systems_consistent",
    "final_FLINT_single_multi_RHS_RREF_count",
    "final_all_three_Ax_equals_b",
    "final_AK_equals_zero",
    "compact_references_and_sparse_kernel_stored_in_independent_CAS",
    "persisted_dense_row_copy_count_per_D_spin",
    "expected_rank_or_nullity_was_hardcoded",
    "Q_lift_authorized",
    "sealed_validation_opened",
    "S_layer_opened",
    "scientific_full_numerator_certificate",
    "known_numerator_formula_or_benchmark_consumed",
}
BAD_POINT_PAYLOAD_KEYS = {
    "schema_version",
    "job_sha256",
    "layer",
    "topology_ordinal",
    "topology",
    "sample_ordinal",
    "bad_point_attempt",
    "seed_record",
    "error_kind",
    "error_message",
    "bad_point_manifest",
    "fixed_profile_skip_or_replacement",
}
BATCH_PAYLOAD_KEYS = {
    "schema_version",
    "status",
    "group_count",
    "logical_cell_count",
    "group_results",
    "group_results_sha256",
    "rank_pivot_nullity_signatures",
    "rank_pivot_nullity_signatures_sha256",
    "all_groups_have_identical_rank_pivot_nullity_signature",
    "outer_process_worker_limit",
    "child_thread_count",
    "runtime_profile_excluded_from_scientific_hash",
    "Q_lift_authorized",
    "sealed_validation_opened",
    "S_layer_opened",
    "scientific_full_numerator_certificate",
}
BATCH_GROUP_RESULT_KEYS = {
    "group_index",
    "candidate_sha256",
    "clean_replay_artifact_sha256",
    "status",
    "layer_summaries",
    "final_rank",
    "final_nullity",
}
BATCH_LAYER_SUMMARY_KEYS = {
    "layer",
    "substituted_matrix_rank",
    "parameter_pivots",
    "parameter_count_after",
    "cumulative_ambient_rank",
    "shared_kernel_dimension",
    "all_three_augmented_systems_consistent",
}


class LayeredProductionError(ValueError):
    """A production binding, schedule, cache, or affine replay failed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise LayeredProductionError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise LayeredProductionError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise LayeredProductionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise LayeredProductionError(f"{label} is not a lowercase SHA-256")
    return value


def _source_sha256(relative_path: str) -> str:
    path = ROOT / relative_path
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise LayeredProductionError(f"cannot read pinned source {path}: {exc}") from exc


def production_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    # CPU affinity and worker tuning are operational, never mathematical.
    return canonical_json_hash(
        {key: value for key, value in spec.items() if key != "execution"}
    )


def _expected_jobs(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    schedule = spec["reconstruction_schedule"]
    jobs = []
    for prime in schedule["prime_order"]:
        for dimension_record in schedule["dimension_profiles"]:
            for profile_ordinal, profile_id in enumerate(
                dimension_record["profile_ids"]
            ):
                job = {
                    "group_index": len(jobs),
                    "prime_role": "RECONSTRUCTION",
                    "prime": prime,
                    "D_loop": dimension_record["D_loop"],
                    "D_mom_ext": dimension_record["D_mom_ext"],
                    "D_pol_ext": dimension_record["D_pol_ext"],
                    "profile_id": profile_id,
                    "kinematic_profile_ordinal": profile_ordinal,
                    "D_spins": list(dimension_record["D_spins"]),
                }
                job["job_sha256"] = canonical_json_hash(job)
                jobs.append(job)
    return jobs


def validate_production_stage_spec(spec: Mapping[str, Any]) -> None:
    required_top = {
        "schema_version",
        "stage_id",
        "scope",
        "frozen_framework",
        "reconstruction_schedule",
        "layers",
        "adaptive_sampling",
        "content_addressed_storage",
        "execution",
        "claim_boundary",
    }
    _exact_keys(spec, required_top, "production StageSpec")
    framework = _mapping(spec["frozen_framework"], "frozen framework")
    schedule = _mapping(spec["reconstruction_schedule"], "reconstruction schedule")
    adaptive = _mapping(spec["adaptive_sampling"], "adaptive sampling")
    storage = _mapping(spec["content_addressed_storage"], "CAS contract")
    execution = _mapping(spec["execution"], "execution contract")
    claim = _mapping(spec["claim_boundary"], "claim boundary")
    _exact_keys(
        framework,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "solver_module",
            "solver_source_sha256",
            "production_module",
            "production_source_sha256",
            "artifact_dag_module",
            "artifact_dag_source_sha256",
            "linear_algebra_module",
            "linear_algebra_source_sha256",
            "answer_blind_dependency_closure",
        },
        "frozen framework",
    )
    _exact_keys(
        schedule,
        {
            "grouped_job_count",
            "logical_cell_count",
            "D_spin_cells_per_group",
            "prime_order",
            "dimension_profiles",
            "job_order",
            "only_training_seed_namespace_is_consumed",
            "non_reconstruction_prime_or_seed_namespace_access",
        },
        "reconstruction schedule",
    )
    for record in schedule["dimension_profiles"]:
        _exact_keys(
            _mapping(record, "dimension profile"),
            {
                "D_loop",
                "D_mom_ext",
                "D_pol_ext",
                "profile_ids",
                "D_spins",
            },
            "dimension profile",
        )
    _exact_keys(
        _mapping(spec["layers"], "layers"),
        {"order", "topology_round_robin", "S_layer_opened"},
        "layers",
    )
    _exact_keys(
        _mapping(spec["layers"]["topology_round_robin"], "topology round robin"),
        set(LAYERS),
        "topology round robin",
    )
    _exact_keys(
        adaptive,
        {
            "selection",
            "topology_order",
            "minimum_successful_trials_per_topology",
            "rank_stagnation_window_after_all_topologies_visited",
            "maximum_successful_trials_per_current_parameter",
            "maximum_bad_point_attempts_per_fixed_sample",
            "accept_only_parameter_rank_increase",
            "retain_any_dependent_augmented_inconsistency_as_blocker",
            "no_expected_rank_or_nullity_is_frozen",
            "final_crosscheck",
            "layer_transition",
        },
        "adaptive sampling",
    )
    _exact_keys(
        storage,
        {
            "root_is_runtime_only",
            "T2_cache_subdir",
            "shared_row_subdir",
            "compact_reference_artifact_type",
            "bad_point_artifact_type",
            "trial_manifest_artifact_type",
            "sparse_vector_artifact_type",
            "vector_manifest_artifact_type",
            "layer_result_artifact_type",
            "group_candidate_artifact_type",
            "batch_manifest_artifact_type",
            "batch_clean_replay_artifact_type",
            "clean_replay_artifact_type",
            "object_filename",
            "create_once_atomic_hardlink",
            "compact_references_contain_no_dense_row",
            "sparse_kernel_is_independent_CAS",
            "three_D_spin_dense_row_copies_persisted",
        },
        "CAS contract",
    )
    _exact_keys(
        execution,
        {
            "outer_process_workers",
            "child_threads",
            "FLINT_NUM_THREADS",
            "OMP_NUM_THREADS",
            "OPENBLAS_NUM_THREADS",
            "cpu_affinity_from",
            "cpu_affinity_profile",
            "local_performance_file_is_not_stage_spec_hash_input",
            "runtime_profile_hash_is_not_scientific",
        },
        "execution contract",
    )
    _exact_keys(
        claim,
        {
            "only_allowed_candidate_status",
            "scientific_full_numerator_certificate",
            "sealed_validation_opened",
            "Q_lift_authorized",
            "S_layer_opened",
            "known_numerator_formula_or_benchmark_consumed",
            "answer_blind_direct_T2_targets_only",
        },
        "claim boundary",
    )
    base_spec_path = framework["stage_spec_path"]
    base_spec = frozen.load_stage_spec(ROOT / base_spec_path)
    frozen.verify_live_source_pins(base_spec)
    base_raw = sha256((ROOT / base_spec_path).read_bytes()).hexdigest()
    jobs = _expected_jobs(spec)
    topologies = spec["layers"]["topology_round_robin"]
    expected_dimensions = [
        {
            "D_loop": 6,
            "D_mom_ext": 4,
            "D_pol_ext": 6,
            "profile_ids": ["Dl6-profile-A", "Dl6-profile-B"],
            "D_spins": [6, 8, 10],
        },
        {
            "D_loop": 8,
            "D_mom_ext": 4,
            "D_pol_ext": 8,
            "profile_ids": ["Dl8-profile-A", "Dl8-profile-B"],
            "D_spins": [8, 10, 12],
        },
    ]
    expected_dependency_paths = {
        "src/autobcj_minireplay/__init__.py",
        "src/autobcj_minireplay/artifact_dag.py",
        "src/autobcj_minireplay/linear_algebra.py",
        "src/autobcj_minireplay/full_basis_cut_lhs.py",
        "src/autobcj_minireplay/full_basis_evaluator.py",
        "src/autobcj_minireplay/graph_color_registry.py",
        "src/autobcj_minireplay/conventions.py",
        "src/autobcj_minireplay/stage04i/finite_field.py",
        "src/autobcj_minireplay/stage04i/__init__.py",
        "src/autobcj_minireplay/stage04i/dimensions.py",
        "src/autobcj_minireplay/stage04i/dimension_cut.py",
        "src/autobcj_minireplay/stage04i/explicit_tree.py",
        "src/autobcj_minireplay/stage04i/cuts.py",
        "src/autobcj_minireplay/stage04i/full_cut.py",
        "scripts/run_layered_full_numerator_reconstruction.py",
    }
    dependency_closure = _mapping(
        framework["answer_blind_dependency_closure"],
        "answer-blind dependency closure",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"] != "reconstruction_only_12_grouped_jobs_36_dimension_cells"
        or framework["stage_spec_path"]
        != "specs/layered_full_numerator_solver_5pt.yaml"
        or framework["solver_module"]
        != "src/autobcj_minireplay/layered_full_numerator_solver.py"
        or framework["production_module"]
        != "src/autobcj_minireplay/layered_full_numerator_production.py"
        or framework["artifact_dag_module"]
        != "src/autobcj_minireplay/artifact_dag.py"
        or framework["linear_algebra_module"]
        != "src/autobcj_minireplay/linear_algebra.py"
        or set(dependency_closure) != expected_dependency_paths
        or any(
            _source_sha256(path) != dependency_closure[path]
            for path in sorted(expected_dependency_paths)
        )
        or base_raw != framework["stage_spec_raw_sha256"]
        or frozen.stage_spec_hash(base_spec) != framework["stage_spec_sha256"]
        or _source_sha256(framework["solver_module"])
        != framework["solver_source_sha256"]
        or _source_sha256(framework["production_module"])
        != framework["production_source_sha256"]
        or _source_sha256(framework["artifact_dag_module"])
        != framework["artifact_dag_source_sha256"]
        or _source_sha256(framework["linear_algebra_module"])
        != framework["linear_algebra_source_sha256"]
        or tuple(schedule["prime_order"]) != frozen.RECONSTRUCTION_PRIMES
        or schedule["dimension_profiles"] != expected_dimensions
        or schedule["job_order"] != "prime_then_D_loop_then_profile"
        or schedule["grouped_job_count"] != 12
        or schedule["logical_cell_count"] != 36
        or schedule["D_spin_cells_per_group"] != 3
        or len(jobs) != 12
        or schedule["only_training_seed_namespace_is_consumed"] is not True
        or schedule["non_reconstruction_prime_or_seed_namespace_access"]
        != "forbidden"
        or tuple(spec["layers"]["order"]) != LAYERS
        or spec["layers"]["S_layer_opened"] is not False
        or any(
            topologies[layer] != frozen.layer_topologies(base_spec, layer)
            for layer in LAYERS
        )
        or adaptive["selection"]
        != "substituted_parameter_row_incremental_multi_RHS_RREF"
        or adaptive["topology_order"] != "strict_round_robin"
        or adaptive["minimum_successful_trials_per_topology"] != 3
        or adaptive["rank_stagnation_window_after_all_topologies_visited"] != 64
        or adaptive["maximum_successful_trials_per_current_parameter"] != 32
        or adaptive["maximum_bad_point_attempts_per_fixed_sample"] != 128
        or adaptive["accept_only_parameter_rank_increase"] is not True
        or adaptive["retain_any_dependent_augmented_inconsistency_as_blocker"]
        is not True
        or adaptive["no_expected_rank_or_nullity_is_frozen"] is not True
        or adaptive["final_crosscheck"] != "one_FLINT_RREF_of_A_with_three_RHS"
        or adaptive["layer_transition"]
        != "three_particulars_plus_one_shared_kernel"
        or storage["root_is_runtime_only"] is not True
        or storage["compact_reference_artifact_type"] != COMPACT_REFERENCE_TYPE
        or storage["bad_point_artifact_type"] != BAD_POINT_TYPE
        or storage["trial_manifest_artifact_type"] != TRIAL_MANIFEST_TYPE
        or storage["sparse_vector_artifact_type"] != SPARSE_VECTOR_TYPE
        or storage["vector_manifest_artifact_type"] != VECTOR_MANIFEST_TYPE
        or storage["layer_result_artifact_type"] != LAYER_RESULT_TYPE
        or storage["group_candidate_artifact_type"] != GROUP_CANDIDATE_TYPE
        or storage["batch_manifest_artifact_type"] != BATCH_MANIFEST_TYPE
        or storage["batch_clean_replay_artifact_type"] != BATCH_CLEAN_REPLAY_TYPE
        or storage["clean_replay_artifact_type"] != CLEAN_REPLAY_TYPE
        or storage["create_once_atomic_hardlink"] is not True
        or storage["T2_cache_subdir"] != "base-cache/T2-cut-objects"
        or storage["shared_row_subdir"] != "base-cache/shared-orbit-rows"
        or storage["object_filename"] != "scientific_content_sha256_dot_json"
        or storage["compact_references_contain_no_dense_row"] is not True
        or storage["sparse_kernel_is_independent_CAS"] is not True
        or storage["three_D_spin_dense_row_copies_persisted"] != 0
        or execution["outer_process_workers"] != 20
        or execution["child_threads"] != 1
        or execution["FLINT_NUM_THREADS"] != "1"
        or execution["OMP_NUM_THREADS"] != "1"
        or execution["OPENBLAS_NUM_THREADS"] != "1"
        or execution["cpu_affinity_from"] != "config/local_performance.json"
        or execution["cpu_affinity_profile"] != "balanced"
        or execution["local_performance_file_is_not_stage_spec_hash_input"]
        is not True
        or execution["runtime_profile_hash_is_not_scientific"] is not True
        or claim["only_allowed_candidate_status"] != ALLOWED_STATUS
        or claim["scientific_full_numerator_certificate"] is not False
        or claim["sealed_validation_opened"] is not False
        or claim["Q_lift_authorized"] is not False
        or claim["S_layer_opened"] is not False
        or claim["known_numerator_formula_or_benchmark_consumed"] is not False
        or claim["answer_blind_direct_T2_targets_only"] is not True
    ):
        raise LayeredProductionError("production StageSpec contract changed")
    max_orbits = max(len(topologies[layer]) for layer in LAYERS)
    if adaptive["rank_stagnation_window_after_all_topologies_visited"] < (
        adaptive["minimum_successful_trials_per_topology"] * max_orbits
    ):
        raise LayeredProductionError(
            "stagnation could occur before every topology receives minimum coverage"
        )


def load_production_stage_spec(
    path: str | Path = DEFAULT_PRODUCTION_SPEC_PATH,
) -> dict[str, Any]:
    source = Path(path)
    try:
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise LayeredProductionError(f"cannot read production StageSpec: {exc}") from exc
    spec = dict(_mapping(value, "production StageSpec"))
    validate_production_stage_spec(spec)
    return spec


def reconstruction_jobs(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    validate_production_stage_spec(spec)
    return _expected_jobs(spec)


def _atomic_publish(path: Path, artifact: Mapping[str, Any]) -> Path:
    verify_artifact(artifact)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (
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
        except FileExistsError:
            existing = read_artifact(path)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise LayeredProductionError(f"immutable CAS conflict at {path}")
    finally:
        temporary.unlink(missing_ok=True)
    return path


@dataclass(frozen=True, slots=True)
class ReconstructionCAS:
    root: Path
    spec_hash: str

    def store(self, artifact: Mapping[str, Any]) -> Path:
        content_hash = verify_artifact(artifact)
        if artifact["spec_hash"] != self.spec_hash:
            raise LayeredProductionError("cannot store an artifact for another StageSpec")
        artifact_type = artifact["artifact_type"]
        return _atomic_publish(
            self.root / artifact_type / f"{content_hash}.json", artifact
        )

    def read(self, artifact_type: str, content_hash: str) -> dict[str, Any]:
        _require_hash(content_hash, f"{artifact_type} content hash")
        artifact = read_artifact(
            self.root / artifact_type / f"{content_hash}.json",
            expected_content_hash=content_hash,
        )
        _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
        if (
            artifact["artifact_type"] != artifact_type
            or artifact["spec_hash"] != self.spec_hash
        ):
            raise LayeredProductionError(f"foreign {artifact_type} artifact")
        return artifact


def _dot(left: Sequence[int], right: Sequence[int], prime: int) -> int:
    return sum(a * b for a, b in zip(left, right)) % prime


class IncrementalMultiRHSRREF:
    """Exact incremental RREF for one parameter row and three RHS values."""

    def __init__(self, width: int, prime: int, rhs_count: int = 3) -> None:
        self.width = width
        self.prime = prime
        self.rhs_count = rhs_count
        self._rows: dict[int, tuple[list[int], list[int]]] = {}

    @property
    def rank(self) -> int:
        return len(self._rows)

    @property
    def pivots(self) -> list[int]:
        return sorted(self._rows)

    def add(self, raw_row: Sequence[int], raw_targets: Sequence[int]) -> dict[str, Any]:
        if len(raw_row) != self.width or len(raw_targets) != self.rhs_count:
            raise LayeredProductionError("incremental multi-RHS shape changed")
        row = [int(value) % self.prime for value in raw_row]
        targets = [int(value) % self.prime for value in raw_targets]
        before = self.rank
        for pivot in self.pivots:
            pivot_row, pivot_targets = self._rows[pivot]
            factor = row[pivot]
            if factor:
                row = [
                    (value - factor * basis) % self.prime
                    for value, basis in zip(row, pivot_row)
                ]
                targets = [
                    (value - factor * basis) % self.prime
                    for value, basis in zip(targets, pivot_targets)
                ]
        pivot = next((index for index, value in enumerate(row) if value), None)
        if pivot is None:
            inconsistent = [index for index, value in enumerate(targets) if value]
            return {
                "decision": (
                    "DEPENDENT_INCONSISTENT"
                    if inconsistent
                    else "DEPENDENT_CONSISTENT"
                ),
                "rank_before": before,
                "rank_after": before,
                "pivot": None,
                "inconsistent_RHS_indices": inconsistent,
                "reduced_targets": targets,
            }
        inverse = pow(row[pivot], -1, self.prime)
        row = [value * inverse % self.prime for value in row]
        targets = [value * inverse % self.prime for value in targets]
        for old_pivot in self.pivots:
            old_row, old_targets = self._rows[old_pivot]
            factor = old_row[pivot]
            if factor:
                old_row = [
                    (value - factor * basis) % self.prime
                    for value, basis in zip(old_row, row)
                ]
                old_targets = [
                    (value - factor * basis) % self.prime
                    for value, basis in zip(old_targets, targets)
                ]
                self._rows[old_pivot] = (old_row, old_targets)
        self._rows[pivot] = (row, targets)
        return {
            "decision": "INDEPENDENT",
            "rank_before": before,
            "rank_after": before + 1,
            "pivot": pivot,
            "inconsistent_RHS_indices": [],
            "reduced_targets": targets,
        }

    def normalized_sha256(self) -> str:
        return canonical_json_hash(
            [
                {
                    "pivot": pivot,
                    "row": self._rows[pivot][0],
                    "targets": self._rows[pivot][1],
                }
                for pivot in self.pivots
            ]
        )


@dataclass(slots=True)
class SharedAffineState:
    prime: int
    D_spins: tuple[int, int, int]
    coordinate_count: int
    particulars: list[list[int]]
    kernel: list[list[int]]
    identity_kernel: bool = True
    _kernel_matrix: Any = None
    _kernel_transpose: Any = None

    @classmethod
    def initial(
        cls, prime: int, D_spins: Sequence[int], coordinate_count: int
    ) -> "SharedAffineState":
        spins = tuple(int(value) for value in D_spins)
        if len(spins) != 3 or len(set(spins)) != 3:
            raise LayeredProductionError("one group requires three distinct D_spin values")
        return cls(
            prime=prime,
            D_spins=spins,  # type: ignore[arg-type]
            coordinate_count=coordinate_count,
            particulars=[[0] * coordinate_count for _ in spins],
            kernel=[],
            identity_kernel=True,
        )

    @property
    def parameter_count(self) -> int:
        return self.coordinate_count if self.identity_kernel else len(self.kernel)

    def parameter_row(self, ambient_row: Sequence[int]) -> list[int]:
        if len(ambient_row) != self.coordinate_count:
            raise LayeredProductionError("ambient orbit row width changed")
        if self.identity_kernel:
            return [int(value) % self.prime for value in ambient_row]
        if not self.kernel:
            return []
        if self._kernel_transpose is None:
            self._kernel_matrix = nmod_mat(self.kernel, self.prime)
            self._kernel_transpose = self._kernel_matrix.transpose()
        product = nmod_mat([list(ambient_row)], self.prime) * self._kernel_transpose
        return [int(value) % self.prime for value in product.tolist()[0]]

    def substituted_targets(
        self, ambient_row: Sequence[int], direct_targets: Sequence[int]
    ) -> list[int]:
        if len(direct_targets) != 3:
            raise LayeredProductionError("three direct RHS values are required")
        return [
            (int(target) - _dot(ambient_row, particular, self.prime)) % self.prime
            for target, particular in zip(direct_targets, self.particulars)
        ]

    def propagate(self, parameter_solution: Mapping[str, Any]) -> None:
        parameter_particulars = [
            list(vector) for vector in parameter_solution["particulars_by_RHS"]
        ]
        parameter_kernel = [
            list(vector) for vector in parameter_solution["shared_kernel_basis"]
        ]
        if len(parameter_particulars) != 3:
            raise LayeredProductionError("parameter solve did not return three particulars")
        if self.identity_kernel:
            self.particulars = parameter_particulars
            self.kernel = parameter_kernel
        elif self.kernel:
            if self._kernel_matrix is None:
                self._kernel_matrix = nmod_mat(self.kernel, self.prime)
            delta = (
                nmod_mat(parameter_particulars, self.prime) * self._kernel_matrix
            ).tolist()
            self.particulars = [
                [
                    (old + int(change)) % self.prime
                    for old, change in zip(particular, delta_row)
                ]
                for particular, delta_row in zip(self.particulars, delta)
            ]
            if parameter_kernel:
                composed = (
                    nmod_mat(parameter_kernel, self.prime) * self._kernel_matrix
                ).tolist()
                self.kernel = [
                    [int(value) % self.prime for value in row]
                    for row in composed
                ]
            else:
                self.kernel = []
        else:
            if any(any(vector) for vector in parameter_particulars):
                raise LayeredProductionError("zero-dimensional affine space moved")
            self.kernel = []
        self.identity_kernel = False
        self._kernel_matrix = None
        self._kernel_transpose = None


def _job_id(job: Mapping[str, Any]) -> str:
    return (
        f"recon-g{job['group_index']:02d}-p{job['prime']}-"
        f"Dl{job['D_loop']}-{job['profile_id']}"
    )


def _builder_for_root(
    spec: Mapping[str, Any], artifact_root: str | Path
) -> frozen.ProductionGroupBuilder:
    storage = spec["content_addressed_storage"]
    root = Path(artifact_root)
    return frozen.ProductionGroupBuilder.from_bound_workspace(
        spec_path=ROOT / spec["frozen_framework"]["stage_spec_path"],
        T2_cache_root=root / storage["T2_cache_subdir"],
        row_store_root=root / storage["shared_row_subdir"],
    )


def _compact_reference_artifact(
    *,
    spec_hash: str,
    job: Mapping[str, Any],
    layer: str,
    topology_ordinal: int,
    topology: Sequence[int],
    sample_ordinal: int,
    compact_group: Mapping[str, Any],
) -> dict[str, Any]:
    compact = dict(compact_group)
    _exact_keys(compact, COMPACT_GROUP_KEYS, "compact production group")
    forbidden = {
        "shared_row_object",
        "shared_row_object_path",
        "row_orbit_coordinates",
        "standard_row",
    }
    if forbidden & set(compact):
        raise LayeredProductionError("compact reference contains a dense row or path")
    if compact["compact_group_sha256"] != canonical_json_hash(
        {key: value for key, value in compact.items() if key != "compact_group_sha256"}
    ) or (
        compact["schema_version"] != 1
        or compact["builder_kind"]
        != "FIXED_SOURCE_PINNED_PRODUCTION_GROUP_BUILDER"
        or compact["layer_id"] != layer
        or compact["equation_references_sha256"]
        != canonical_json_hash(compact["equation_references"])
        or compact["logical_D_spin_cell_count"] != 3
        or compact["row_evaluation_count"] != 1
        or compact["T2_RHS_evaluation_count"] != 3
        or compact["standard_row_serialization_count"] != 0
        or compact["orbit_row_serialization_count"] != 1
        or compact["detailed_vectorizer_ledgers_serialized_per_row"] is not False
        or compact["sealed_holdout_opened"] is not False
        or compact["arbitrary_callback_consumed"] is not False
        or compact["answer_source_consumed"] is not False
    ):
        raise LayeredProductionError("compact group self-hash changed")
    payload = {
        "schema_version": 1,
        "interface_id": "layered-reconstruction-compact-reference-v1",
        "job_sha256": job["job_sha256"],
        "layer": layer,
        "topology_ordinal": topology_ordinal,
        "topology": list(topology),
        "sample_ordinal": sample_ordinal,
        "compact_group": compact,
        "compact_group_sha256": compact["compact_group_sha256"],
        "dense_row_serialized": False,
        "absolute_path_serialized": False,
        "three_RHS_share_one_row": True,
    }
    return make_artifact(
        artifact_type=COMPACT_REFERENCE_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            compact["T2_cache_object_sha256"],
            compact["shared_row_object_sha256"],
        ],
    )


def _strict_join_compact_reference(
    artifact: Mapping[str, Any],
    *,
    cas: ReconstructionCAS,
    builder: frozen.ProductionGroupBuilder,
    job: Mapping[str, Any],
    layer: str,
) -> dict[str, Any]:
    content_hash = verify_artifact(artifact)
    if artifact != cas.read(COMPACT_REFERENCE_TYPE, content_hash):
        raise LayeredProductionError("compact reference changed after CAS read")
    payload = _mapping(artifact["payload"], "compact reference payload")
    _exact_keys(
        payload,
        {
            "schema_version",
            "interface_id",
            "job_sha256",
            "layer",
            "topology_ordinal",
            "topology",
            "sample_ordinal",
            "compact_group",
            "compact_group_sha256",
            "dense_row_serialized",
            "absolute_path_serialized",
            "three_RHS_share_one_row",
        },
        "compact reference payload",
    )
    compact = dict(_mapping(payload["compact_group"], "compact group"))
    _exact_keys(compact, COMPACT_GROUP_KEYS, "compact production group")
    seed = _mapping(
        compact["deterministic_training_seed_record"], "compact training seed"
    )
    layer_topologies = frozen.layer_topologies(builder.spec, layer)
    expected_group_id = (
        f"{_job_id(job)}-{layer}-top{payload['topology_ordinal']:02d}-"
        f"sample{payload['sample_ordinal']:06d}-"
        f"attempt{seed['bad_point_attempt']:03d}"
    )
    references = list(
        _sequence(compact["equation_references"], "compact equation references")
    )
    if (
        payload["schema_version"] != 1
        or payload["interface_id"] != "layered-reconstruction-compact-reference-v1"
        or payload["job_sha256"] != job["job_sha256"]
        or payload["layer"] != layer
        or payload["dense_row_serialized"] is not False
        or payload["absolute_path_serialized"] is not False
        or payload["three_RHS_share_one_row"] is not True
        or payload["compact_group_sha256"] != compact["compact_group_sha256"]
        or compact["compact_group_sha256"]
        != canonical_json_hash(
            {
                key: value
                for key, value in compact.items()
                if key != "compact_group_sha256"
            }
        )
        or compact["layer_id"] != layer
        or compact["schema_version"] != 1
        or compact["builder_kind"]
        != "FIXED_SOURCE_PINNED_PRODUCTION_GROUP_BUILDER"
        or compact["group_id"] != expected_group_id
        or compact["equation_references_sha256"]
        != canonical_json_hash(references)
        or [reference["equation_id"] for reference in references]
        != [f"{expected_group_id}-Ds{D_spin}" for D_spin in job["D_spins"]]
        or [reference["D_spin"] for reference in references] != job["D_spins"]
        or compact["logical_D_spin_cell_count"] != 3
        or compact["row_evaluation_count"] != 1
        or compact["T2_RHS_evaluation_count"] != 3
        or compact["standard_row_serialization_count"] != 0
        or compact["orbit_row_serialization_count"] != 1
        or compact["detailed_vectorizer_ledgers_serialized_per_row"] is not False
        or compact["sealed_holdout_opened"] is not False
        or compact["arbitrary_callback_consumed"] is not False
        or compact["answer_source_consumed"] is not False
        or type(payload["topology_ordinal"]) is not int
        or not 0 <= payload["topology_ordinal"] < len(layer_topologies)
        or payload["topology"] != layer_topologies[payload["topology_ordinal"]]
        or payload["sample_ordinal"] != seed["sample_ordinal"]
        or payload["topology_ordinal"] != seed["topology_ordinal"]
        or seed["prime"] != job["prime"]
        or seed["profile_id"] != job["profile_id"]
        or seed["D_loop"] != job["D_loop"]
        or seed["D_spin"] != job["D_spins"][0]
        or seed["layer"] != layer
        or seed["sealed_holdout"] is not False
        or compact["deterministic_training_seed_record_sha256"]
        != seed["seed_record_sha256"]
        or artifact["upstream_hashes"]
        != sorted(
            {
                compact["T2_cache_object_sha256"],
                compact["shared_row_object_sha256"],
            }
        )
    ):
        raise LayeredProductionError("compact reference binding changed")
    cache_object = read_artifact(
        builder.T2_cache.root / f"{compact['T2_cache_object_sha256']}.json",
        expected_content_hash=compact["T2_cache_object_sha256"],
    )
    _strict_seed_to_kinematics_binding(
        cache_object,
        base_spec=builder.spec,
        job=job,
        topology=payload["topology"],
        seed_record=seed,
    )
    joined = builder.stream_join_training_group(compact)
    if (
        joined["row_materialization_count"] != 1
        or joined["RHS_count"] != 3
        or joined["persisted_dense_row_copy_count"] != 0
        or joined["compact_group_sha256"] != compact["compact_group_sha256"]
    ):
        raise LayeredProductionError("strict compact reference join changed")
    return joined


def _typed_frozen_kinematics_payload(kinematics: Any) -> dict[str, Any]:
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


def _strict_seed_to_kinematics_binding(
    cache_object: Mapping[str, Any],
    *,
    base_spec: Mapping[str, Any],
    job: Mapping[str, Any],
    topology: Sequence[int],
    seed_record: Mapping[str, Any],
) -> None:
    if (
        verify_artifact(cache_object) != cache_object["content_hash"]
        or cache_object["spec_hash"] != frozen.stage_spec_hash(base_spec)
    ):
        raise LayeredProductionError("T2 cache object/base spec binding changed")
    payload = _mapping(cache_object["payload"], "T2 cache payload")
    request = _mapping(payload["request"], "T2 cache request")
    if (
        request["prime"] != job["prime"]
        or request["profile_id"] != job["profile_id"]
        or request["D_mom_ext"] != job["D_mom_ext"]
        or request["D_pol_ext"] != job["D_pol_ext"]
        or request["D_loop"] != job["D_loop"]
        or request["D_spins"] != job["D_spins"]
        or request["topology"] != list(topology)
        or request["external_seed"] != seed_record["external_seed"]
        or request["cut_seed"] != seed_record["cut_seed"]
    ):
        raise LayeredProductionError("T2 request escaped its deterministic training seed")
    regenerated = build_frozen_dimension_kinematics(
        prime=request["prime"],
        profile=DimensionProfile(
            request["D_mom_ext"],
            request["D_pol_ext"],
            request["D_loop"],
            request["D_loop"],
        ),
        topology=request["topology"],
        external_seed=request["external_seed"],
        cut_seed=request["cut_seed"],
    )
    expected_payload = _typed_frozen_kinematics_payload(regenerated)
    if canonical_json_bytes(payload["frozen_kinematics"]) != canonical_json_bytes(
        expected_payload
    ):
        raise LayeredProductionError(
            "T2 frozen kinematics were not regenerated by the declared training seed"
        )


def _bad_point_kind(exc: BaseException) -> tuple[str, dict[str, Any] | None] | None:
    if isinstance(exc, FullBasisCutBadPoint):
        return "ZERO_EXACT_UNCUT_PROPAGATOR", exc.manifest.as_manifest()
    if isinstance(exc, ZeroDivisionError):
        return "FINITE_FIELD_ZERO_DENOMINATOR", None
    if isinstance(exc, ValueError) and str(exc) in {
        "singular finite-field matrix",
        "failed to span the physical polarization space",
    }:
        return "FINITE_FIELD_DEGENERATE_KINEMATICS", None
    return None


def _publish_sparse_vector(
    *,
    cas: ReconstructionCAS,
    job: Mapping[str, Any],
    layer: str,
    prime: int,
    vector_kind: str,
    vector_index: int,
    D_spin: int | None,
    vector: Sequence[int],
    upstream_hash: str,
) -> str:
    sparse = [
        {"coordinate_index": index, "value_mod_prime": int(value) % prime}
        for index, value in enumerate(vector)
        if int(value) % prime
    ]
    payload = {
        "schema_version": 1,
        "job_sha256": job["job_sha256"],
        "layer": layer,
        "prime": prime,
        "vector_kind": vector_kind,
        "vector_index": vector_index,
        "D_spin": D_spin,
        "coordinate_count": len(vector),
        "sparse_entries": sparse,
        "sparse_entries_sha256": canonical_json_hash(sparse),
        "dense_vector_sha256": canonical_json_hash(
            [int(value) % prime for value in vector]
        ),
        "dense_vector_serialized": False,
    }
    artifact = make_artifact(
        artifact_type=SPARSE_VECTOR_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[upstream_hash],
    )
    cas.store(artifact)
    return artifact["content_hash"]


def _load_sparse_vector(
    cas: ReconstructionCAS,
    content_hash: str,
    *,
    expected_upstream: str,
    expected_job_sha256: str,
    expected_layer: str,
    expected_prime: int,
    expected_vector_kind: str,
    expected_vector_index: int,
    expected_D_spin: int | None,
) -> list[int]:
    artifact = cas.read(SPARSE_VECTOR_TYPE, content_hash)
    payload = _mapping(artifact["payload"], "sparse vector payload")
    _exact_keys(
        payload,
        {
            "schema_version",
            "job_sha256",
            "layer",
            "prime",
            "vector_kind",
            "vector_index",
            "D_spin",
            "coordinate_count",
            "sparse_entries",
            "sparse_entries_sha256",
            "dense_vector_sha256",
            "dense_vector_serialized",
        },
        "sparse vector payload",
    )
    entries = list(_sequence(payload["sparse_entries"], "sparse vector entries"))
    if (
        artifact["upstream_hashes"] != [expected_upstream]
        or payload["schema_version"] != 1
        or payload["job_sha256"] != expected_job_sha256
        or payload["layer"] != expected_layer
        or payload["prime"] != expected_prime
        or payload["vector_kind"] != expected_vector_kind
        or payload["vector_index"] != expected_vector_index
        or payload["D_spin"] != expected_D_spin
        or payload["dense_vector_serialized"] is not False
        or payload["sparse_entries_sha256"] != canonical_json_hash(entries)
        or type(payload["coordinate_count"]) is not int
        or payload["coordinate_count"] < 0
    ):
        raise LayeredProductionError("sparse vector commitment changed")
    vector = [0] * payload["coordinate_count"]
    previous = -1
    for raw_entry in entries:
        entry = _mapping(raw_entry, "sparse vector entry")
        _exact_keys(entry, {"coordinate_index", "value_mod_prime"}, "sparse entry")
        index = entry["coordinate_index"]
        value = entry["value_mod_prime"]
        if (
            type(index) is not int
            or not previous < index < len(vector)
            or type(value) is not int
            or not 0 < value < payload["prime"]
        ):
            raise LayeredProductionError("sparse vector entry changed")
        vector[index] = value
        previous = index
    if canonical_json_hash(vector) != payload["dense_vector_sha256"]:
        raise LayeredProductionError("sparse vector does not reconstruct its dense hash")
    return vector


def _publish_vector_manifest(
    *,
    cas: ReconstructionCAS,
    job: Mapping[str, Any],
    layer: str,
    state: SharedAffineState,
    upstream_hash: str,
) -> str:
    particular_hashes = {}
    vector_upstreams = []
    for index, (D_spin, vector) in enumerate(zip(state.D_spins, state.particulars)):
        vector_hash = _publish_sparse_vector(
            cas=cas,
            job=job,
            layer=layer,
            prime=state.prime,
            vector_kind="PARTICULAR",
            vector_index=index,
            D_spin=D_spin,
            vector=vector,
            upstream_hash=upstream_hash,
        )
        particular_hashes[str(D_spin)] = vector_hash
        vector_upstreams.append(vector_hash)
    kernel_hashes = []
    for index, vector in enumerate(state.kernel):
        vector_hash = _publish_sparse_vector(
            cas=cas,
            job=job,
            layer=layer,
            prime=state.prime,
            vector_kind="SHARED_KERNEL_DIRECTION",
            vector_index=index,
            D_spin=None,
            vector=vector,
            upstream_hash=upstream_hash,
        )
        kernel_hashes.append(vector_hash)
        vector_upstreams.append(vector_hash)
    payload = {
        "schema_version": 1,
        "job_sha256": job["job_sha256"],
        "layer": layer,
        "prime": state.prime,
        "D_spins": list(state.D_spins),
        "coordinate_count": state.coordinate_count,
        "particular_vector_sha256_by_D_spin": particular_hashes,
        "shared_kernel_vector_sha256s": kernel_hashes,
        "shared_kernel_dimension": len(state.kernel),
        "particular_matrix_sha256": canonical_json_hash(state.particulars),
        "shared_kernel_matrix_sha256": canonical_json_hash(state.kernel),
        "dense_particular_or_kernel_serialized": False,
    }
    artifact = make_artifact(
        artifact_type=VECTOR_MANIFEST_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[upstream_hash, *vector_upstreams],
    )
    cas.store(artifact)
    return artifact["content_hash"]


def _load_vector_manifest(
    cas: ReconstructionCAS,
    content_hash: str,
    *,
    expected_upstream: str,
    job: Mapping[str, Any],
    layer: str,
) -> tuple[list[list[int]], list[list[int]]]:
    artifact = cas.read(VECTOR_MANIFEST_TYPE, content_hash)
    payload = _mapping(artifact["payload"], "vector manifest payload")
    _exact_keys(
        payload,
        {
            "schema_version",
            "job_sha256",
            "layer",
            "prime",
            "D_spins",
            "coordinate_count",
            "particular_vector_sha256_by_D_spin",
            "shared_kernel_vector_sha256s",
            "shared_kernel_dimension",
            "particular_matrix_sha256",
            "shared_kernel_matrix_sha256",
            "dense_particular_or_kernel_serialized",
        },
        "vector manifest payload",
    )
    particular_map = _mapping(
        payload["particular_vector_sha256_by_D_spin"], "particular vector map"
    )
    kernel_hashes = list(
        _sequence(payload["shared_kernel_vector_sha256s"], "kernel hashes")
    )
    expected_spin_keys = {str(D_spin) for D_spin in payload["D_spins"]}
    vector_hashes = [*particular_map.values(), *kernel_hashes]
    if (
        payload["schema_version"] != 1
        or payload["job_sha256"] != job["job_sha256"]
        or payload["layer"] != layer
        or payload["prime"] != job["prime"]
        or payload["D_spins"] != job["D_spins"]
        or payload["coordinate_count"] <= 0
        or set(particular_map) != expected_spin_keys
        or len(set(vector_hashes)) != len(vector_hashes)
        or payload["dense_particular_or_kernel_serialized"] is not False
        or payload["shared_kernel_dimension"] != len(kernel_hashes)
        or artifact["upstream_hashes"] != sorted({expected_upstream, *vector_hashes})
    ):
        raise LayeredProductionError("vector manifest binding changed")
    particulars = [
        _load_sparse_vector(
            cas,
            particular_map[str(D_spin)],
            expected_upstream=expected_upstream,
            expected_job_sha256=job["job_sha256"],
            expected_layer=layer,
            expected_prime=job["prime"],
            expected_vector_kind="PARTICULAR",
            expected_vector_index=index,
            expected_D_spin=D_spin,
        )
        for index, D_spin in enumerate(payload["D_spins"])
    ]
    kernel = [
        _load_sparse_vector(
            cas,
            vector_hash,
            expected_upstream=expected_upstream,
            expected_job_sha256=job["job_sha256"],
            expected_layer=layer,
            expected_prime=job["prime"],
            expected_vector_kind="SHARED_KERNEL_DIRECTION",
            expected_vector_index=index,
            expected_D_spin=None,
        )
        for index, vector_hash in enumerate(kernel_hashes)
    ]
    if any(len(vector) != payload["coordinate_count"] for vector in [*particulars, *kernel]):
        raise LayeredProductionError("vector manifest coordinate count changed")
    if (
        canonical_json_hash(particulars) != payload["particular_matrix_sha256"]
        or canonical_json_hash(kernel) != payload["shared_kernel_matrix_sha256"]
    ):
        raise LayeredProductionError("vector manifest dense hashes changed")
    return particulars, kernel


@dataclass(slots=True)
class _AcceptedRow:
    compact_reference_sha256: str
    ambient_row: list[int]
    direct_targets: list[int]
    parameter_row: list[int]
    parameter_targets: list[int]


def _make_seed(
    builder: frozen.ProductionGroupBuilder,
    job: Mapping[str, Any],
    *,
    layer: str,
    topology_ordinal: int,
    sample_ordinal: int,
    bad_point_attempt: int,
) -> dict[str, Any]:
    cell = {
        "prime": job["prime"],
        "prime_role": "RECONSTRUCTION",
        "profile_id": job["profile_id"],
        "D_mom_ext": job["D_mom_ext"],
        "D_pol_ext": job["D_pol_ext"],
        "D_loop": job["D_loop"],
        "D_spin": job["D_spins"][0],
        "kinematic_profile_ordinal": job["kinematic_profile_ordinal"],
    }
    return frozen.deterministic_sample_seed_record(
        builder.spec,
        cell,
        layer=layer,
        topology_ordinal=topology_ordinal,
        sample_ordinal=sample_ordinal,
        bad_point_attempt=bad_point_attempt,
        sealed_holdout=False,
    )


def _run_layer(
    *,
    spec: Mapping[str, Any],
    job: Mapping[str, Any],
    layer: str,
    builder: frozen.ProductionGroupBuilder,
    cas: ReconstructionCAS,
    state: SharedAffineState,
) -> tuple[dict[str, Any], list[_AcceptedRow]]:
    adaptive = spec["adaptive_sampling"]
    topologies = spec["layers"]["topology_round_robin"][layer]
    minimum_per_topology = adaptive["minimum_successful_trials_per_topology"]
    stagnation_window = adaptive[
        "rank_stagnation_window_after_all_topologies_visited"
    ]
    maximum_bad_attempts = adaptive["maximum_bad_point_attempts_per_fixed_sample"]
    parameter_count_before = state.parameter_count
    maximum_successful_trials = max(
        minimum_per_topology * len(topologies) + stagnation_window,
        adaptive["maximum_successful_trials_per_current_parameter"]
        * max(1, parameter_count_before),
    )
    echelon = IncrementalMultiRHSRREF(parameter_count_before, state.prime)
    records = []
    accepted: list[_AcceptedRow] = []
    upstream_hashes = []
    topology_counts = [0] * len(topologies)
    stagnation = 0
    successful_trial = 0
    while True:
        if successful_trial >= maximum_successful_trials:
            raise LayeredProductionError(
                f"{layer} exhausted its dynamic trial cap without audited stagnation"
            )
        topology_ordinal = successful_trial % len(topologies)
        topology = topologies[topology_ordinal]
        sample_ordinal = successful_trial // len(topologies)
        compact = None
        bad_hashes = []
        for bad_attempt in range(maximum_bad_attempts):
            seed = _make_seed(
                builder,
                job,
                layer=layer,
                topology_ordinal=topology_ordinal,
                sample_ordinal=sample_ordinal,
                bad_point_attempt=bad_attempt,
            )
            try:
                compact = builder.build_training_sample_group(
                    prime=job["prime"],
                    profile_id=job["profile_id"],
                    D_mom_ext=job["D_mom_ext"],
                    D_pol_ext=job["D_pol_ext"],
                    D_loop=job["D_loop"],
                    D_spins=job["D_spins"],
                    topology=topology,
                    seed_record=seed,
                    equation_id_prefix=(
                        f"{_job_id(job)}-{layer}-top{topology_ordinal:02d}-"
                        f"sample{sample_ordinal:06d}-attempt{bad_attempt:03d}"
                    ),
                    layer_id=layer,
                    sealed_holdout=False,
                )
                break
            except (FullBasisCutBadPoint, ZeroDivisionError, ValueError) as exc:
                classified = _bad_point_kind(exc)
                if classified is None:
                    raise
                kind, manifest = classified
                payload = {
                    "schema_version": 1,
                    "job_sha256": job["job_sha256"],
                    "layer": layer,
                    "topology_ordinal": topology_ordinal,
                    "topology": list(topology),
                    "sample_ordinal": sample_ordinal,
                    "bad_point_attempt": bad_attempt,
                    "seed_record": seed,
                    "error_kind": kind,
                    "error_message": str(exc),
                    "bad_point_manifest": manifest,
                    "fixed_profile_skip_or_replacement": False,
                }
                artifact = make_artifact(
                    artifact_type=BAD_POINT_TYPE,
                    spec_hash=cas.spec_hash,
                    payload=payload,
                )
                cas.store(artifact)
                bad_hashes.append(artifact["content_hash"])
                upstream_hashes.append(artifact["content_hash"])
        if compact is None:
            raise LayeredProductionError(
                f"{layer} exhausted all bad-point attempts for a fixed sample"
            )
        compact_artifact = _compact_reference_artifact(
            spec_hash=cas.spec_hash,
            job=job,
            layer=layer,
            topology_ordinal=topology_ordinal,
            topology=topology,
            sample_ordinal=sample_ordinal,
            compact_group=compact,
        )
        cas.store(compact_artifact)
        compact_hash = compact_artifact["content_hash"]
        upstream_hashes.append(compact_hash)
        joined = _strict_join_compact_reference(
            compact_artifact,
            cas=cas,
            builder=builder,
            job=job,
            layer=layer,
        )
        ambient_row = list(joined["row_orbit_coordinates"])
        direct_targets = [
            joined["targets_by_D_spin"][str(D_spin)]
            for D_spin in state.D_spins
        ]
        parameter_row = state.parameter_row(ambient_row)
        parameter_targets = state.substituted_targets(ambient_row, direct_targets)
        update = echelon.add(parameter_row, parameter_targets)
        topology_counts[topology_ordinal] += 1
        if update["decision"] == "DEPENDENT_INCONSISTENT":
            raise LayeredProductionError(
                f"{layer} found a dependent augmented inconsistency for RHS "
                f"{update['inconsistent_RHS_indices']}"
            )
        if update["decision"] == "INDEPENDENT":
            accepted.append(
                _AcceptedRow(
                    compact_reference_sha256=compact_hash,
                    ambient_row=ambient_row,
                    direct_targets=direct_targets,
                    parameter_row=parameter_row,
                    parameter_targets=parameter_targets,
                )
            )
            stagnation = 0
        else:
            stagnation += 1
        records.append(
            {
                "successful_trial_ordinal": successful_trial,
                "topology_ordinal": topology_ordinal,
                "topology": list(topology),
                "sample_ordinal": sample_ordinal,
                "bad_point_artifact_sha256s": bad_hashes,
                "compact_reference_sha256": compact_hash,
                "compact_group_sha256": compact["compact_group_sha256"],
                "decision": update["decision"],
                "rank_before": update["rank_before"],
                "rank_after": update["rank_after"],
                "pivot": update["pivot"],
                "all_three_augmented_RHS_consistent": True,
                "stagnation_after": stagnation,
            }
        )
        successful_trial += 1
        coverage_complete = all(
            count >= minimum_per_topology for count in topology_counts
        )
        if coverage_complete and stagnation >= stagnation_window:
            break

    selected_matrix = [record.parameter_row for record in accepted]
    selected_targets_by_RHS = [
        [record.parameter_targets[index] for record in accepted]
        for index in range(3)
    ]
    parameter_solution = frozen.solve_affine_multi_rhs_mod(
        selected_matrix,
        selected_targets_by_RHS,
        state.prime,
        variable_count=parameter_count_before,
        backend="flint",
    )
    if (
        parameter_solution["status"] != "SOLVED_AFFINE"
        or parameter_solution["inconsistent_RHS_indices"]
        or parameter_solution["coefficient_rank"] != echelon.rank
        or parameter_solution["coefficient_pivots"] != echelon.pivots
        or parameter_solution["single_augmented_RREF_count"] != 1
        or parameter_solution["all_particular_residuals_zero"] is not True
        or parameter_solution["all_shared_kernel_residuals_zero"] is not True
    ):
        raise LayeredProductionError(f"{layer} final multi-RHS solve disagrees with selection")
    trial_payload = {
        "schema_version": 1,
        "job_sha256": job["job_sha256"],
        "layer": layer,
        "prime": state.prime,
        "D_spins": list(state.D_spins),
        "parameter_count_before": parameter_count_before,
        "topology_round_robin": topologies,
        "minimum_successful_trials_per_topology": minimum_per_topology,
        "topology_successful_trial_counts": topology_counts,
        "all_topologies_visited_before_stagnation_stop": True,
        "stagnation_window": stagnation_window,
        "final_stagnation_count": stagnation,
        "stop_reason": "ALL_TOPOLOGIES_COVERED_AND_64_CONSECUTIVE_DEPENDENT_ROWS",
        "successful_trial_count": successful_trial,
        "selected_rank_increasing_count": len(accepted),
        "dependent_consistent_count": successful_trial - len(accepted),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "incremental_rank": echelon.rank,
        "incremental_pivots": echelon.pivots,
        "normalized_incremental_echelon_sha256": echelon.normalized_sha256(),
        "expected_rank_or_nullity_was_hardcoded": False,
        "dense_orbit_rows_serialized": False,
    }
    trial_artifact = make_artifact(
        artifact_type=TRIAL_MANIFEST_TYPE,
        spec_hash=cas.spec_hash,
        payload=trial_payload,
        upstream_hashes=upstream_hashes,
    )
    cas.store(trial_artifact)
    state.propagate(parameter_solution)
    vector_manifest_hash = _publish_vector_manifest(
        cas=cas,
        job=job,
        layer=layer,
        state=state,
        upstream_hash=trial_artifact["content_hash"],
    )
    layer_payload = {
        "schema_version": 1,
        "job_sha256": job["job_sha256"],
        "layer": layer,
        "prime": state.prime,
        "D_spins": list(state.D_spins),
        "trial_manifest_sha256": trial_artifact["content_hash"],
        "vector_manifest_sha256": vector_manifest_hash,
        "parameter_count_before": parameter_count_before,
        "substituted_matrix_rank": parameter_solution["coefficient_rank"],
        "parameter_pivots": parameter_solution["coefficient_pivots"],
        "parameter_count_after": len(state.kernel),
        "cumulative_ambient_rank": state.coordinate_count - len(state.kernel),
        "shared_kernel_dimension": len(state.kernel),
        "all_three_augmented_systems_consistent": True,
        "single_multi_RHS_RREF_count": 1,
        "layer_transition_used_three_particulars_and_one_shared_kernel": True,
        "scientific_full_numerator_certificate": False,
    }
    layer_artifact = make_artifact(
        artifact_type=LAYER_RESULT_TYPE,
        spec_hash=cas.spec_hash,
        payload=layer_payload,
        upstream_hashes=[trial_artifact["content_hash"], vector_manifest_hash],
    )
    cas.store(layer_artifact)
    return layer_artifact, accepted


def _final_crosscheck(
    state: SharedAffineState,
    accumulated: Sequence[_AcceptedRow],
) -> dict[str, Any]:
    matrix = [record.ambient_row for record in accumulated]
    targets = [
        [record.direct_targets[index] for record in accumulated]
        for index in range(3)
    ]
    result = frozen.solve_affine_multi_rhs_mod(
        matrix,
        targets,
        state.prime,
        variable_count=state.coordinate_count,
        backend="flint",
    )
    if (
        result["status"] != "SOLVED_AFFINE"
        or result["inconsistent_RHS_indices"]
        or result["single_augmented_RREF_count"] != 1
        or result["all_particular_residuals_zero"] is not True
        or result["all_shared_kernel_residuals_zero"] is not True
    ):
        raise LayeredProductionError("final accumulated multi-RHS crosscheck failed")
    if result["coefficient_rank"] != state.coordinate_count - len(state.kernel):
        raise LayeredProductionError("propagated and accumulated affine ranks differ")
    propagated_kernel_rank = rank_mod_prime(state.kernel, state.prime, backend="flint")
    canonical_kernel = result["shared_kernel_basis"]
    if (
        propagated_kernel_rank != len(state.kernel)
        or rank_mod_prime(
            [*state.kernel, *canonical_kernel], state.prime, backend="flint"
        )
        != len(canonical_kernel)
    ):
        raise LayeredProductionError("propagated and canonical kernels span different spaces")
    for propagated, canonical in zip(state.particulars, result["particulars_by_RHS"]):
        difference = [
            (left - right) % state.prime
            for left, right in zip(propagated, canonical)
        ]
        if rank_mod_prime(
            [*canonical_kernel, difference], state.prime, backend="flint"
        ) != len(canonical_kernel):
            raise LayeredProductionError(
                "propagated and canonical particulars define different cosets"
            )
    return result


def run_reconstruction_group(
    group_index: int,
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_PRODUCTION_SPEC_PATH,
    clean_replay: bool = True,
) -> dict[str, Any]:
    """Run one real reconstruction group and publish a modular candidate."""

    started = perf_counter()
    spec = load_production_stage_spec(spec_path)
    jobs = _expected_jobs(spec)
    if type(group_index) is not int or not 0 <= group_index < len(jobs):
        raise LayeredProductionError("reconstruction group index is outside 0..11")
    job = jobs[group_index]
    root = Path(artifact_root)
    cas = ReconstructionCAS(root / "runner-cas", production_stage_spec_hash(spec))
    builder = _builder_for_root(spec, root)
    state = SharedAffineState.initial(
        job["prime"], job["D_spins"], builder.basis["orbit_coordinate_count"]
    )
    accumulated: list[_AcceptedRow] = []
    layer_hashes = []
    layer_summaries = []
    for layer in LAYERS:
        layer_artifact, selected = _run_layer(
            spec=spec,
            job=job,
            layer=layer,
            builder=builder,
            cas=cas,
            state=state,
        )
        accumulated.extend(selected)
        layer_hashes.append(layer_artifact["content_hash"])
        layer_payload = layer_artifact["payload"]
        layer_summaries.append(
            {
                "layer": layer,
                "substituted_matrix_rank": layer_payload[
                    "substituted_matrix_rank"
                ],
                "parameter_pivots": layer_payload["parameter_pivots"],
                "parameter_count_after": layer_payload["parameter_count_after"],
                "cumulative_ambient_rank": layer_payload["cumulative_ambient_rank"],
                "shared_kernel_dimension": layer_payload["shared_kernel_dimension"],
                "all_three_augmented_systems_consistent": True,
            }
        )
    final = _final_crosscheck(state, accumulated)
    canonical_state = SharedAffineState(
        prime=state.prime,
        D_spins=state.D_spins,
        coordinate_count=state.coordinate_count,
        particulars=[list(vector) for vector in final["particulars_by_RHS"]],
        kernel=[list(vector) for vector in final["shared_kernel_basis"]],
        identity_kernel=False,
    )
    final_upstream = layer_hashes[-1]
    final_vector_manifest = _publish_vector_manifest(
        cas=cas,
        job=job,
        layer="FINAL_CROSSCHECK",
        state=canonical_state,
        upstream_hash=final_upstream,
    )
    candidate_payload = {
        "schema_version": 1,
        "interface_id": "layered-reconstruction-modular-affine-candidate-v1",
        "status": ALLOWED_STATUS,
        "job": job,
        "job_sha256": job["job_sha256"],
        "base_stage_spec_sha256": spec["frozen_framework"]["stage_spec_sha256"],
        "frozen_solver_source_sha256": spec["frozen_framework"][
            "solver_source_sha256"
        ],
        "layer_order": list(LAYERS),
        "layer_result_sha256s": layer_hashes,
        "layer_summaries": layer_summaries,
        "layer_summaries_sha256": canonical_json_hash(layer_summaries),
        "final_vector_manifest_sha256": final_vector_manifest,
        "final_accumulated_selected_row_count": len(accumulated),
        "final_accumulated_rank": final["coefficient_rank"],
        "final_accumulated_pivots": final["coefficient_pivots"],
        "final_shared_kernel_dimension": len(final["shared_kernel_basis"]),
        "all_three_augmented_systems_consistent": True,
        "final_FLINT_single_multi_RHS_RREF_count": 1,
        "final_all_three_Ax_equals_b": True,
        "final_AK_equals_zero": True,
        "compact_references_and_sparse_kernel_stored_in_independent_CAS": True,
        "persisted_dense_row_copy_count_per_D_spin": 0,
        "expected_rank_or_nullity_was_hardcoded": False,
        "Q_lift_authorized": False,
        "sealed_validation_opened": False,
        "S_layer_opened": False,
        "scientific_full_numerator_certificate": False,
        "known_numerator_formula_or_benchmark_consumed": False,
    }
    candidate = make_artifact(
        artifact_type=GROUP_CANDIDATE_TYPE,
        spec_hash=cas.spec_hash,
        payload=candidate_payload,
        upstream_hashes=[*layer_hashes, final_vector_manifest],
    )
    cas.store(candidate)
    replay_hash = None
    if clean_replay:
        replay = replay_reconstruction_group(
            candidate["content_hash"],
            artifact_root=root,
            spec_path=spec_path,
        )
        replay_hash = replay["clean_replay_artifact_sha256"]
    return {
        "group_index": group_index,
        "candidate_sha256": candidate["content_hash"],
        "clean_replay_artifact_sha256": replay_hash,
        "status": ALLOWED_STATUS,
        "layer_summaries": layer_summaries,
        "final_rank": final["coefficient_rank"],
        "final_nullity": len(final["shared_kernel_basis"]),
        "runtime_seconds_non_scientific": perf_counter() - started,
    }


def _trial_manifest_records(
    cas: ReconstructionCAS, content_hash: str
) -> tuple[dict[str, Any], list[Mapping[str, Any]]]:
    artifact = cas.read(TRIAL_MANIFEST_TYPE, content_hash)
    payload = dict(_mapping(artifact["payload"], "trial manifest payload"))
    _exact_keys(payload, TRIAL_PAYLOAD_KEYS, "trial manifest payload")
    records = list(_sequence(payload["records"], "trial records"))
    normalized_records = []
    expected_upstreams = []
    for raw_record in records:
        record = _mapping(raw_record, "trial record")
        _exact_keys(record, TRIAL_RECORD_KEYS, "trial record")
        normalized_records.append(record)
        expected_upstreams.append(record["compact_reference_sha256"])
        expected_upstreams.extend(record["bad_point_artifact_sha256s"])
    if (
        payload["schema_version"] != 1
        or payload["records_sha256"] != canonical_json_hash(records)
        or payload["successful_trial_count"] != len(records)
        or payload["selected_rank_increasing_count"]
        + payload["dependent_consistent_count"]
        != len(records)
        or payload["dense_orbit_rows_serialized"] is not False
        or payload["expected_rank_or_nullity_was_hardcoded"] is not False
        or payload["all_topologies_visited_before_stagnation_stop"] is not True
        or payload["final_stagnation_count"] != payload["stagnation_window"]
        or artifact["upstream_hashes"] != sorted(set(expected_upstreams))
    ):
        raise LayeredProductionError("trial record manifest hash changed")
    return artifact, normalized_records


def _strict_replay_bad_point(
    *,
    cas: ReconstructionCAS,
    content_hash: str,
    builder: frozen.ProductionGroupBuilder,
    job: Mapping[str, Any],
    layer: str,
    expected_topology_ordinal: int,
    expected_sample_ordinal: int,
    expected_bad_point_attempt: int,
) -> None:
    artifact = cas.read(BAD_POINT_TYPE, content_hash)
    payload = _mapping(artifact["payload"], "bad-point payload")
    _exact_keys(payload, BAD_POINT_PAYLOAD_KEYS, "bad-point payload")
    topology_ordinal = payload["topology_ordinal"]
    topologies = frozen.layer_topologies(builder.spec, layer)
    if (
        artifact["upstream_hashes"] != []
        or payload["schema_version"] != 1
        or payload["job_sha256"] != job["job_sha256"]
        or payload["layer"] != layer
        or payload["topology_ordinal"] != expected_topology_ordinal
        or payload["sample_ordinal"] != expected_sample_ordinal
        or payload["bad_point_attempt"] != expected_bad_point_attempt
        or type(topology_ordinal) is not int
        or not 0 <= topology_ordinal < len(topologies)
        or payload["topology"] != topologies[topology_ordinal]
        or payload["fixed_profile_skip_or_replacement"] is not False
    ):
        raise LayeredProductionError("bad-point artifact binding changed")
    expected_seed = _make_seed(
        builder,
        job,
        layer=layer,
        topology_ordinal=topology_ordinal,
        sample_ordinal=payload["sample_ordinal"],
        bad_point_attempt=payload["bad_point_attempt"],
    )
    if payload["seed_record"] != expected_seed:
        raise LayeredProductionError("bad-point deterministic seed changed")
    try:
        cache_object = frozen.build_T2_cut_cache_object(
            builder.spec,
            prime=job["prime"],
            profile_id=job["profile_id"],
            D_mom_ext=job["D_mom_ext"],
            D_pol_ext=job["D_pol_ext"],
            D_loop=job["D_loop"],
            D_spins=job["D_spins"],
            topology=payload["topology"],
            external_seed=expected_seed["external_seed"],
            cut_seed=expected_seed["cut_seed"],
        )
        _strict_seed_to_kinematics_binding(
            cache_object,
            base_spec=builder.spec,
            job=job,
            topology=payload["topology"],
            seed_record=expected_seed,
        )
        frozen.build_production_T2_equation_group(
            builder.spec,
            builder.basis,
            cache_object=cache_object,
            compiler=builder.compiler,
            equation_id_prefix=(
                f"{_job_id(job)}-{layer}-top{topology_ordinal:02d}-"
                f"sample{payload['sample_ordinal']:06d}-"
                f"attempt{payload['bad_point_attempt']:03d}"
            ),
            layer_id=layer,
            orbit_projection=builder.orbit_projection,
        )
    except (FullBasisCutBadPoint, ZeroDivisionError, ValueError) as exc:
        classified = _bad_point_kind(exc)
        if classified is None:
            raise
        kind, manifest = classified
        if (
            kind != payload["error_kind"]
            or str(exc) != payload["error_message"]
            or manifest != payload["bad_point_manifest"]
        ):
            raise LayeredProductionError("bad-point clean replay changed")
        return
    raise LayeredProductionError("recorded bad point became a successful sample")


def _validate_trial_compact_binding(
    record: Mapping[str, Any],
    *,
    ordinal: int,
    trial_payload: Mapping[str, Any],
    compact_payload: Mapping[str, Any],
) -> list[str]:
    topology_count = len(trial_payload["topology_round_robin"])
    compact_group = _mapping(
        compact_payload["compact_group"], "replayed compact group"
    )
    success_seed = _mapping(
        compact_group["deterministic_training_seed_record"],
        "successful compact seed",
    )
    bad_hashes = list(record["bad_point_artifact_sha256s"])
    if (
        record["successful_trial_ordinal"] != ordinal
        or record["topology_ordinal"] != ordinal % topology_count
        or record["sample_ordinal"] != ordinal // topology_count
        or record["topology"]
        != trial_payload["topology_round_robin"][record["topology_ordinal"]]
        or record["all_three_augmented_RHS_consistent"] is not True
        or compact_payload["topology_ordinal"] != record["topology_ordinal"]
        or compact_payload["topology"] != record["topology"]
        or compact_payload["sample_ordinal"] != record["sample_ordinal"]
        or compact_payload["compact_group_sha256"]
        != record["compact_group_sha256"]
        or success_seed["topology_ordinal"] != record["topology_ordinal"]
        or success_seed["sample_ordinal"] != record["sample_ordinal"]
        or type(success_seed["bad_point_attempt"]) is not int
        or success_seed["bad_point_attempt"] != len(bad_hashes)
        or len(set(bad_hashes)) != len(bad_hashes)
    ):
        raise LayeredProductionError("trial/compact reference binding changed")
    return bad_hashes


def _validate_layer_state_binding(
    layer_payload: Mapping[str, Any], state: SharedAffineState
) -> None:
    if (
        layer_payload["parameter_count_after"] != len(state.kernel)
        or layer_payload["shared_kernel_dimension"] != len(state.kernel)
        or layer_payload["cumulative_ambient_rank"]
        != state.coordinate_count - len(state.kernel)
    ):
        raise LayeredProductionError("clean replay layer dimension changed")


def _validate_candidate_live_summary(
    candidate_payload: Mapping[str, Any],
    live_layer_summaries: Sequence[Mapping[str, Any]],
    accumulated_selected_row_count: int,
) -> None:
    if (
        candidate_payload["layer_summaries"] != list(live_layer_summaries)
        or candidate_payload["layer_summaries_sha256"]
        != canonical_json_hash(list(live_layer_summaries))
        or candidate_payload["final_accumulated_selected_row_count"]
        != accumulated_selected_row_count
    ):
        raise LayeredProductionError("candidate layer summary changed")


def replay_reconstruction_group(
    candidate_sha256: str,
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_PRODUCTION_SPEC_PATH,
) -> dict[str, Any]:
    """Strictly replay every compact trial and the final accumulated solve."""

    spec = load_production_stage_spec(spec_path)
    root = Path(artifact_root)
    cas = ReconstructionCAS(root / "runner-cas", production_stage_spec_hash(spec))
    candidate = cas.read(GROUP_CANDIDATE_TYPE, candidate_sha256)
    payload = _mapping(candidate["payload"], "group candidate payload")
    _exact_keys(payload, CANDIDATE_PAYLOAD_KEYS, "group candidate payload")
    job = dict(_mapping(payload["job"], "candidate job"))
    jobs = _expected_jobs(spec)
    if (
        type(job.get("group_index")) is not int
        or not 0 <= job["group_index"] < len(jobs)
    ):
        raise LayeredProductionError("candidate group index changed")
    if (
        payload["status"] != ALLOWED_STATUS
        or job != jobs[job["group_index"]]
        or payload["job_sha256"] != job["job_sha256"]
        or payload["schema_version"] != 1
        or payload["interface_id"]
        != "layered-reconstruction-modular-affine-candidate-v1"
        or payload["base_stage_spec_sha256"]
        != spec["frozen_framework"]["stage_spec_sha256"]
        or payload["frozen_solver_source_sha256"]
        != spec["frozen_framework"]["solver_source_sha256"]
        or payload["layer_order"] != list(LAYERS)
        or payload["layer_summaries_sha256"]
        != canonical_json_hash(payload["layer_summaries"])
        or candidate["upstream_hashes"]
        != sorted(
            {
                *payload["layer_result_sha256s"],
                payload["final_vector_manifest_sha256"],
            }
        )
        or payload["scientific_full_numerator_certificate"] is not False
        or payload["Q_lift_authorized"] is not False
        or payload["sealed_validation_opened"] is not False
        or payload["S_layer_opened"] is not False
        or payload["known_numerator_formula_or_benchmark_consumed"] is not False
        or payload["compact_references_and_sparse_kernel_stored_in_independent_CAS"]
        is not True
        or payload["persisted_dense_row_copy_count_per_D_spin"] != 0
        or payload["expected_rank_or_nullity_was_hardcoded"] is not False
        or payload["all_three_augmented_systems_consistent"] is not True
        or payload["final_FLINT_single_multi_RHS_RREF_count"] != 1
        or payload["final_all_three_Ax_equals_b"] is not True
        or payload["final_AK_equals_zero"] is not True
    ):
        raise LayeredProductionError("candidate claim or job binding changed")
    builder = _builder_for_root(spec, root)
    state = SharedAffineState.initial(
        job["prime"], job["D_spins"], builder.basis["orbit_coordinate_count"]
    )
    accumulated: list[_AcceptedRow] = []
    layer_hashes = list(payload["layer_result_sha256s"])
    if len(layer_hashes) != 4:
        raise LayeredProductionError("candidate omitted an M/B/T/D layer")
    replay_layer_records = []
    candidate_layer_summaries = []
    for layer, layer_hash in zip(LAYERS, layer_hashes):
        layer_artifact = cas.read(LAYER_RESULT_TYPE, layer_hash)
        layer_payload = _mapping(layer_artifact["payload"], "layer result payload")
        _exact_keys(layer_payload, LAYER_PAYLOAD_KEYS, "layer result payload")
        if (
            layer_payload["schema_version"] != 1
            or layer_payload["job_sha256"] != job["job_sha256"]
            or layer_payload["layer"] != layer
            or layer_payload["prime"] != job["prime"]
            or layer_payload["D_spins"] != job["D_spins"]
            or layer_payload["parameter_count_before"] != state.parameter_count
            or layer_payload["all_three_augmented_systems_consistent"] is not True
            or layer_payload["single_multi_RHS_RREF_count"] != 1
            or layer_payload[
                "layer_transition_used_three_particulars_and_one_shared_kernel"
            ]
            is not True
            or layer_payload["scientific_full_numerator_certificate"] is not False
            or layer_artifact["upstream_hashes"]
            != sorted(
                {
                    layer_payload["trial_manifest_sha256"],
                    layer_payload["vector_manifest_sha256"],
                }
            )
        ):
            raise LayeredProductionError("layer result order changed")
        trial_hash = layer_payload["trial_manifest_sha256"]
        trial_artifact, trial_records = _trial_manifest_records(cas, trial_hash)
        trial_payload = trial_artifact["payload"]
        if (
            trial_payload["job_sha256"] != job["job_sha256"]
            or trial_payload["layer"] != layer
            or trial_payload["prime"] != job["prime"]
            or trial_payload["D_spins"] != job["D_spins"]
            or trial_payload["parameter_count_before"] != state.parameter_count
            or trial_payload["topology_round_robin"]
            != spec["layers"]["topology_round_robin"][layer]
            or trial_payload["minimum_successful_trials_per_topology"]
            != spec["adaptive_sampling"][
                "minimum_successful_trials_per_topology"
            ]
            or trial_payload["stagnation_window"]
            != spec["adaptive_sampling"][
                "rank_stagnation_window_after_all_topologies_visited"
            ]
            or trial_payload["stop_reason"]
            != "ALL_TOPOLOGIES_COVERED_AND_64_CONSECUTIVE_DEPENDENT_ROWS"
        ):
            raise LayeredProductionError("trial manifest schedule changed")
        parameter_count_before = state.parameter_count
        echelon = IncrementalMultiRHSRREF(parameter_count_before, state.prime)
        accepted: list[_AcceptedRow] = []
        topology_counts = [0] * len(trial_payload["topology_round_robin"])
        stagnation = 0
        for ordinal, record in enumerate(trial_records):
            compact = cas.read(
                COMPACT_REFERENCE_TYPE, record["compact_reference_sha256"]
            )
            compact_payload = _mapping(
                compact["payload"], "replayed compact reference payload"
            )
            bad_hashes = _validate_trial_compact_binding(
                record,
                ordinal=ordinal,
                trial_payload=trial_payload,
                compact_payload=compact_payload,
            )
            for expected_attempt, bad_hash in enumerate(bad_hashes):
                _strict_replay_bad_point(
                    cas=cas,
                    content_hash=bad_hash,
                    builder=builder,
                    job=job,
                    layer=layer,
                    expected_topology_ordinal=record["topology_ordinal"],
                    expected_sample_ordinal=record["sample_ordinal"],
                    expected_bad_point_attempt=expected_attempt,
                )
            joined = _strict_join_compact_reference(
                compact,
                cas=cas,
                builder=builder,
                job=job,
                layer=layer,
            )
            ambient_row = list(joined["row_orbit_coordinates"])
            direct_targets = [
                joined["targets_by_D_spin"][str(D_spin)]
                for D_spin in state.D_spins
            ]
            parameter_row = state.parameter_row(ambient_row)
            parameter_targets = state.substituted_targets(
                ambient_row, direct_targets
            )
            update = echelon.add(parameter_row, parameter_targets)
            topology_counts[record["topology_ordinal"]] += 1
            stagnation = 0 if update["decision"] == "INDEPENDENT" else stagnation + 1
            if (
                update["decision"] != record["decision"]
                or update["rank_before"] != record["rank_before"]
                or update["rank_after"] != record["rank_after"]
                or update["pivot"] != record["pivot"]
                or stagnation != record["stagnation_after"]
                or joined["compact_group_sha256"]
                != record["compact_group_sha256"]
                or update["inconsistent_RHS_indices"]
            ):
                raise LayeredProductionError("clean replay selection decision changed")
            if update["decision"] == "INDEPENDENT":
                accepted.append(
                    _AcceptedRow(
                        compact_reference_sha256=record[
                            "compact_reference_sha256"
                        ],
                        ambient_row=ambient_row,
                        direct_targets=direct_targets,
                        parameter_row=parameter_row,
                        parameter_targets=parameter_targets,
                    )
                )
        if (
            topology_counts != trial_payload["topology_successful_trial_counts"]
            or stagnation != trial_payload["final_stagnation_count"]
            or echelon.rank != trial_payload["incremental_rank"]
            or echelon.pivots != trial_payload["incremental_pivots"]
            or len(accepted) != trial_payload["selected_rank_increasing_count"]
            or len(trial_records) - len(accepted)
            != trial_payload["dependent_consistent_count"]
            or not all(
                count >= trial_payload["minimum_successful_trials_per_topology"]
                for count in topology_counts
            )
            or echelon.normalized_sha256()
            != trial_payload["normalized_incremental_echelon_sha256"]
        ):
            raise LayeredProductionError("clean replay trial manifest changed")
        parameter_solution = frozen.solve_affine_multi_rhs_mod(
            [record.parameter_row for record in accepted],
            [
                [record.parameter_targets[index] for record in accepted]
                for index in range(3)
            ],
            state.prime,
            variable_count=parameter_count_before,
            backend="flint",
        )
        if (
            parameter_solution["coefficient_rank"]
            != layer_payload["substituted_matrix_rank"]
            or parameter_solution["coefficient_pivots"]
            != layer_payload["parameter_pivots"]
            or parameter_solution["inconsistent_RHS_indices"]
        ):
            raise LayeredProductionError("clean replay layer solve changed")
        state.propagate(parameter_solution)
        _validate_layer_state_binding(layer_payload, state)
        stored_particulars, stored_kernel = _load_vector_manifest(
            cas,
            layer_payload["vector_manifest_sha256"],
            expected_upstream=trial_hash,
            job=job,
            layer=layer,
        )
        if state.particulars != stored_particulars or state.kernel != stored_kernel:
            raise LayeredProductionError("clean replay affine vector CAS changed")
        accumulated.extend(accepted)
        replay_layer_records.append(
            {
                "layer": layer,
                "trial_count": len(trial_records),
                "rank": echelon.rank,
                "pivots_sha256": canonical_json_hash(echelon.pivots),
                "kernel_dimension": len(state.kernel),
                "all_three_augmented_systems_consistent": True,
            }
        )
        candidate_layer_summaries.append(
            {
                "layer": layer,
                "substituted_matrix_rank": layer_payload[
                    "substituted_matrix_rank"
                ],
                "parameter_pivots": layer_payload["parameter_pivots"],
                "parameter_count_after": layer_payload["parameter_count_after"],
                "cumulative_ambient_rank": layer_payload["cumulative_ambient_rank"],
                "shared_kernel_dimension": layer_payload["shared_kernel_dimension"],
                "all_three_augmented_systems_consistent": True,
            }
        )
    _validate_candidate_live_summary(
        payload, candidate_layer_summaries, len(accumulated)
    )
    final = _final_crosscheck(state, accumulated)
    final_particulars, final_kernel = _load_vector_manifest(
        cas,
        payload["final_vector_manifest_sha256"],
        expected_upstream=layer_hashes[-1],
        job=job,
        layer="FINAL_CROSSCHECK",
    )
    if (
        final_particulars != final["particulars_by_RHS"]
        or final_kernel != final["shared_kernel_basis"]
        or final["coefficient_rank"] != payload["final_accumulated_rank"]
        or final["coefficient_pivots"] != payload["final_accumulated_pivots"]
        or len(final_kernel) != payload["final_shared_kernel_dimension"]
    ):
        raise LayeredProductionError("clean replay final crosscheck changed")
    replay_payload = {
        "schema_version": 1,
        "candidate_sha256": candidate_sha256,
        "job_sha256": job["job_sha256"],
        "replayed_layer_records": replay_layer_records,
        "replayed_layer_records_sha256": canonical_json_hash(replay_layer_records),
        "all_compact_references_strictly_replayed": True,
        "all_incremental_decisions_reproduced": True,
        "all_sparse_vectors_exactly_reconstructed": True,
        "final_FLINT_single_multi_RHS_crosscheck_reproduced": True,
        "candidate_status": ALLOWED_STATUS,
        "scientific_full_numerator_certificate": False,
    }
    replay_artifact = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=cas.spec_hash,
        payload=replay_payload,
        upstream_hashes=[candidate_sha256],
    )
    cas.store(replay_artifact)
    return {
        "candidate_sha256": candidate_sha256,
        "clean_replay_artifact_sha256": replay_artifact["content_hash"],
        "final_rank": final["coefficient_rank"],
        "final_nullity": len(final_kernel),
        "layer_summaries": candidate_layer_summaries,
        "status": ALLOWED_STATUS,
    }


def _parse_cpu_set(value: str) -> list[int]:
    result = []
    for component in value.split(","):
        if "-" in component:
            start, stop = component.split("-", 1)
            result.extend(range(int(start), int(stop) + 1))
        else:
            result.append(int(component))
    return result


def _worker_group(
    arguments: tuple[int, str, str, list[int]],
) -> dict[str, Any]:
    group_index, artifact_root, spec_path, cpus = arguments
    os.environ["FLINT_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    if cpus and hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, {cpus[group_index % len(cpus)]})
    return run_reconstruction_group(
        group_index,
        artifact_root=artifact_root,
        spec_path=spec_path,
        clean_replay=True,
    )


def _batch_signature(result: Mapping[str, Any]) -> dict[str, Any]:
    layer_summaries = list(
        _sequence(result["layer_summaries"], "batch layer summaries")
    )
    if [summary["layer"] for summary in layer_summaries] != list(LAYERS):
        raise LayeredProductionError("batch result layer order changed")
    for summary in layer_summaries:
        _exact_keys(summary, BATCH_LAYER_SUMMARY_KEYS, "batch layer summary")
        if (
            type(summary["substituted_matrix_rank"]) is not int
            or type(summary["parameter_count_after"]) is not int
            or type(summary["cumulative_ambient_rank"]) is not int
            or type(summary["shared_kernel_dimension"]) is not int
            or any(type(pivot) is not int for pivot in summary["parameter_pivots"])
            or summary["all_three_augmented_systems_consistent"] is not True
        ):
            raise LayeredProductionError("batch layer summary value changed")
    return {
        "group_index": result["group_index"],
        "layer_ranks": [
            summary["substituted_matrix_rank"] for summary in layer_summaries
        ],
        "layer_cumulative_ranks": [
            summary["cumulative_ambient_rank"] for summary in layer_summaries
        ],
        "layer_pivots_sha256": [
            canonical_json_hash(summary["parameter_pivots"])
            for summary in layer_summaries
        ],
        "final_rank": result["final_rank"],
        "final_nullity": result["final_nullity"],
        "all_three_augmented_systems_consistent": all(
            summary["all_three_augmented_systems_consistent"] is True
            for summary in layer_summaries
        ),
    }


def _strict_batch_structure(
    artifact: Mapping[str, Any],
    *,
    spec: Mapping[str, Any],
) -> tuple[list[Mapping[str, Any]], list[dict[str, Any]]]:
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, "batch manifest envelope")
    payload = _mapping(artifact["payload"], "batch manifest payload")
    _exact_keys(payload, BATCH_PAYLOAD_KEYS, "batch manifest payload")
    results = [
        _mapping(record, "batch group result")
        for record in _sequence(payload["group_results"], "batch group results")
    ]
    if len(results) != 12:
        raise LayeredProductionError("batch manifest requires 12 group results")
    candidate_hashes = []
    replay_hashes = []
    for index, result in enumerate(results):
        _exact_keys(result, BATCH_GROUP_RESULT_KEYS, "batch group result")
        _require_hash(result["candidate_sha256"], "batch candidate")
        _require_hash(result["clean_replay_artifact_sha256"], "batch clean replay")
        if (
            type(result["group_index"]) is not int
            or result["group_index"] != index
            or result["status"] != ALLOWED_STATUS
            or type(result["final_rank"]) is not int
            or type(result["final_nullity"]) is not int
        ):
            raise LayeredProductionError("batch group coverage or status changed")
        candidate_hashes.append(result["candidate_sha256"])
        replay_hashes.append(result["clean_replay_artifact_sha256"])
    signatures = [_batch_signature(result) for result in results]
    comparable = [
        {key: value for key, value in signature.items() if key != "group_index"}
        for signature in signatures
    ]
    identical = all(signature == comparable[0] for signature in comparable[1:])
    if (
        artifact["artifact_type"] != BATCH_MANIFEST_TYPE
        or artifact["spec_hash"] != production_stage_spec_hash(spec)
        or len(set(candidate_hashes)) != 12
        or len(set(replay_hashes)) != 12
        or set(candidate_hashes) & set(replay_hashes)
        or artifact["upstream_hashes"]
        != sorted({*candidate_hashes, *replay_hashes})
        or payload["schema_version"] != 1
        or payload["status"] != ALLOWED_STATUS
        or payload["group_count"] != 12
        or payload["logical_cell_count"] != 36
        or payload["group_results_sha256"] != canonical_json_hash(results)
        or payload["rank_pivot_nullity_signatures"] != signatures
        or payload["rank_pivot_nullity_signatures_sha256"]
        != canonical_json_hash(signatures)
        or payload["all_groups_have_identical_rank_pivot_nullity_signature"]
        is not identical
        or payload["outer_process_worker_limit"] != 20
        or payload["child_thread_count"] != 1
        or payload["runtime_profile_excluded_from_scientific_hash"] is not True
        or payload["Q_lift_authorized"] is not False
        or payload["sealed_validation_opened"] is not False
        or payload["S_layer_opened"] is not False
        or payload["scientific_full_numerator_certificate"] is not False
    ):
        raise LayeredProductionError("batch manifest structure or signature changed")
    return results, signatures


def replay_reconstruction_batch(
    batch_manifest_sha256: str,
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_PRODUCTION_SPEC_PATH,
) -> dict[str, Any]:
    """Dependency-close all 12 candidates before any future Q-lift consumer."""

    spec = load_production_stage_spec(spec_path)
    cas = ReconstructionCAS(
        Path(artifact_root) / "runner-cas", production_stage_spec_hash(spec)
    )
    batch = cas.read(BATCH_MANIFEST_TYPE, batch_manifest_sha256)
    results, stored_signatures = _strict_batch_structure(batch, spec=spec)
    jobs = _expected_jobs(spec)
    live_results = []
    for job, stored in zip(jobs, results):
        candidate = cas.read(GROUP_CANDIDATE_TYPE, stored["candidate_sha256"])
        if candidate["payload"]["job"] != job:
            raise LayeredProductionError("batch candidate does not cover its expected job")
        live = replay_reconstruction_group(
            stored["candidate_sha256"],
            artifact_root=artifact_root,
            spec_path=spec_path,
        )
        if (
            live["clean_replay_artifact_sha256"]
            != stored["clean_replay_artifact_sha256"]
            or live["status"] != stored["status"]
            or live["final_rank"] != stored["final_rank"]
            or live["final_nullity"] != stored["final_nullity"]
            or live["layer_summaries"] != stored["layer_summaries"]
        ):
            raise LayeredProductionError("batch live candidate replay changed")
        replay_artifact = cas.read(
            CLEAN_REPLAY_TYPE, stored["clean_replay_artifact_sha256"]
        )
        if (
            replay_artifact["upstream_hashes"] != [stored["candidate_sha256"]]
            or replay_artifact["payload"]["candidate_sha256"]
            != stored["candidate_sha256"]
        ):
            raise LayeredProductionError("stored clean replay binds another candidate")
        live_results.append(dict(stored))
    live_signatures = [_batch_signature(result) for result in live_results]
    if live_signatures != stored_signatures:
        raise LayeredProductionError("batch live rank/pivot/nullity signatures changed")
    comparable = [
        {key: value for key, value in signature.items() if key != "group_index"}
        for signature in live_signatures
    ]
    identical = all(signature == comparable[0] for signature in comparable[1:])
    replay_payload = {
        "schema_version": 1,
        "batch_manifest_sha256": batch_manifest_sha256,
        "group_count": 12,
        "logical_cell_count": 36,
        "candidate_sha256s": [result["candidate_sha256"] for result in live_results],
        "clean_replay_sha256s": [
            result["clean_replay_artifact_sha256"] for result in live_results
        ],
        "live_rank_pivot_nullity_signatures": live_signatures,
        "live_rank_pivot_nullity_signatures_sha256": canonical_json_hash(
            live_signatures
        ),
        "all_groups_have_identical_rank_pivot_nullity_signature": identical,
        "all_12_unique_jobs_dependency_closed_and_live_replayed": True,
        "Q_lift_input_authorized_by_this_runner": False,
        "status": ALLOWED_STATUS,
        "scientific_full_numerator_certificate": False,
    }
    replay_artifact = make_artifact(
        artifact_type=BATCH_CLEAN_REPLAY_TYPE,
        spec_hash=cas.spec_hash,
        payload=replay_payload,
        upstream_hashes=[
            batch_manifest_sha256,
            *[result["clean_replay_artifact_sha256"] for result in live_results],
        ],
    )
    cas.store(replay_artifact)
    return {
        "batch_manifest_sha256": batch_manifest_sha256,
        "batch_clean_replay_sha256": replay_artifact["content_hash"],
        "all_groups_have_identical_rank_pivot_nullity_signature": identical,
        "status": ALLOWED_STATUS,
        "Q_lift_authorized": False,
    }


def run_all_reconstruction_groups(
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_PRODUCTION_SPEC_PATH,
) -> dict[str, Any]:
    """Execute the twelve groups with a 20-process outer pool and one thread each."""

    spec = load_production_stage_spec(spec_path)
    execution = spec["execution"]
    profile = frozen.load_local_execution_profile(
        ROOT / execution["cpu_affinity_from"],
        profile_name=execution["cpu_affinity_profile"],
    )
    cpus = _parse_cpu_set(profile["cpu_set"])
    os.environ["FLINT_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    arguments = [
        (index, str(artifact_root), str(spec_path), cpus) for index in range(12)
    ]
    with ProcessPoolExecutor(
        max_workers=execution["outer_process_workers"],
        mp_context=multiprocessing.get_context("fork"),
    ) as executor:
        results = list(executor.map(_worker_group, arguments, chunksize=1))
    results.sort(key=lambda result: result["group_index"])
    cas = ReconstructionCAS(
        Path(artifact_root) / "runner-cas", production_stage_spec_hash(spec)
    )
    scientific_results = [
        {
            key: value
            for key, value in result.items()
            if key != "runtime_seconds_non_scientific"
        }
        for result in results
    ]
    signatures = [_batch_signature(result) for result in scientific_results]
    payload = {
        "schema_version": 1,
        "status": ALLOWED_STATUS,
        "group_count": 12,
        "logical_cell_count": 36,
        "group_results": scientific_results,
        "group_results_sha256": canonical_json_hash(scientific_results),
        "rank_pivot_nullity_signatures": signatures,
        "rank_pivot_nullity_signatures_sha256": canonical_json_hash(signatures),
        "all_groups_have_identical_rank_pivot_nullity_signature": all(
            {key: value for key, value in signature.items() if key != "group_index"}
            == {key: value for key, value in signatures[0].items() if key != "group_index"}
            for signature in signatures[1:]
        ),
        "outer_process_worker_limit": 20,
        "child_thread_count": 1,
        "runtime_profile_excluded_from_scientific_hash": True,
        "Q_lift_authorized": False,
        "sealed_validation_opened": False,
        "S_layer_opened": False,
        "scientific_full_numerator_certificate": False,
    }
    artifact = make_artifact(
        artifact_type=BATCH_MANIFEST_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[
            *[result["candidate_sha256"] for result in results],
            *[result["clean_replay_artifact_sha256"] for result in results],
        ],
    )
    cas.store(artifact)
    _strict_batch_structure(artifact, spec=spec)
    return {
        "batch_manifest_sha256": artifact["content_hash"],
        "status": ALLOWED_STATUS,
        "group_results": results,
        "all_groups_have_identical_rank_pivot_nullity_signature": payload[
            "all_groups_have_identical_rank_pivot_nullity_signature"
        ],
    }


__all__ = [
    "ALLOWED_STATUS",
    "DEFAULT_PRODUCTION_SPEC_PATH",
    "IncrementalMultiRHSRREF",
    "LayeredProductionError",
    "ReconstructionCAS",
    "SharedAffineState",
    "load_production_stage_spec",
    "production_stage_spec_hash",
    "reconstruction_jobs",
    "replay_reconstruction_batch",
    "replay_reconstruction_group",
    "run_all_reconstruction_groups",
    "run_reconstruction_group",
    "validate_production_stage_spec",
]
