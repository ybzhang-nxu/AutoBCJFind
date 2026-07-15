"""Sealed M/B/T/D validation of the frozen canonical Q[D_s] affine family.

Validation is a strict downstream phase.  Both public entry points first run
the default-live Q[D_s] verifier for the single pre-registered lift manifest.
Only after that replay returns the pre-registered clean hash may this module
derive sealed seeds or read/build validation-prime cut objects.

This module never solves a linear system, performs CRT, selects a gauge or a
pivot, or changes a reconstruction bound.  It only maps already-frozen exact
rationals into a validation field and checks A*x(D_s)=b and A*K=0.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
import json
from math import gcd
import multiprocessing
import os
from pathlib import Path
import tempfile
from time import perf_counter
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from .full_basis_cut_lhs import FullBasisCutBadPoint
from .rational_reconstruction import rational_mod
from .stage04i.dimension_cut import build_frozen_dimension_kinematics
from .stage04i.dimensions import DimensionProfile
from . import layered_full_numerator_solver as frozen
from . import layered_qds_affine_lift as qlift


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/layered_sealed_validation_5pt.yaml"
DEFAULT_BASE_SPEC_PATH = ROOT / "specs/layered_full_numerator_solver_5pt.yaml"
DEFAULT_QLIFT_SPEC_PATH = ROOT / "specs/layered_qds_affine_lift_5pt.yaml"

STAGE_ID = "5pt-layered-full-numerator-sealed-validation-v1"
ALLOWED_STATUS = "SEALED_VALIDATION_MBTD_PASSED_S_PENDING"
BLOCKED_STATUS = "SEALED_VALIDATION_MBTD_BLOCKED_S_PENDING"

BAD_POINT_TYPE = "LayeredSealedValidationBadPoint"
AUTHORIZATION_TYPE = "LayeredSealedValidationAuthorization"
T2_BINDING_TYPE = "LayeredSealedValidationT2Binding"
ROW_BINDING_TYPE = "LayeredSealedValidationRowBinding"
GROUP_RESULT_TYPE = "LayeredSealedValidationGroupResult"
JOB_RESULT_TYPE = "LayeredSealedValidationJobResult"
BATCH_MANIFEST_TYPE = "LayeredSealedValidationBatchManifest"
CLEAN_REPLAY_TYPE = "LayeredSealedValidationCleanReplay"
BLOCKER_TYPE = "LayeredSealedValidationBlocker"
BATCH_BLOCKER_TYPE = "LayeredSealedValidationBatchBlocker"

LAYERS = ("M", "B", "T", "D")
VALIDATION_PRIMES = (2_000_081, 3_000_017)
QLIFT_MANIFEST_SHA256 = (
    "cd7734387060b8423ed6092970ab90e0f8289b05ddfe4e71290af70951f12f3e"
)
QLIFT_CLEAN_REPLAY_SHA256 = (
    "a5c627449f5a8c9367eff41302b746fed3ba2d7c845354c8885116e2410f38ab"
)
PRODUCTION_BATCH_SHA256 = (
    "7dc3490963dbb92a35c8ac67572b3a11783ccb4e79e5aa814cd18da38871a98a"
)
CANONICAL_DENSE_FAMILY_SHA256 = (
    "e03628c08385c63a3d7269e79ae90f4907864a7ebe5104a19af52645b1590795"
)
CANONICAL_RATIONAL_CANDIDATE_SHA256 = (
    "511b71a13d268f504de8d9c5ac923cb47d30071e2ca44178af183fc27730a81a"
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

BAD_POINT_PAYLOAD_KEYS = {
    "schema_version",
    "authorization_sha256",
    "canonical_rational_candidate_sha256",
    "candidate_upstream_sha256s_sha256",
    "rational_vector_sha256s_sha256",
    "job_sha256",
    "layer",
    "topology_ordinal",
    "topology",
    "sample_ordinal",
    "bad_point_attempt",
    "sealed_seed_record",
    "error_kind",
    "error_message",
    "bad_point_manifest",
    "T2_cache_object_sha256",
    "T2_binding_sha256",
    "fixed_profile_skip_or_replacement",
    "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection",
}

BLOCKER_PAYLOAD_KEYS = {
    "schema_version",
    "status",
    "reason",
    "authorization_sha256",
    "Q_lift_manifest_sha256",
    "Q_lift_clean_replay_sha256",
    "production_batch_manifest_sha256",
    "canonical_rational_candidate_sha256",
    "candidate_upstream_sha256s_sha256",
    "rational_vector_sha256s_sha256",
    "validation_job_index",
    "job",
    "job_sha256",
    "layer",
    "topology_ordinal",
    "topology",
    "sample_ordinal",
    "attempt_count",
    "successful_bad_point_attempt",
    "bad_point_artifact_sha256s",
    "sealed_seed_record",
    "sealed_seed_record_sha256",
    "T2_cache_object_sha256",
    "T2_binding_sha256",
    "shared_row_object_sha256",
    "row_binding_sha256",
    "equation_references",
    "equation_references_sha256",
    "compact_group_sha256",
    "D_spins",
    "row_sha256",
    "target_sha256_by_D_spin",
    "particular_residual_sha256_by_D_spin",
    "kernel_residuals_sha256",
    "particular_check_count",
    "kernel_check_count",
    "all_three_Ax_equals_b",
    "all_207_AK_equals_zero",
    "fixed_sample_failure_is_terminal",
    "retry_or_sample_replacement_after_terminal_failure",
    "fixed_profile_skip_or_replacement",
    "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection",
    "S_layer_opened",
    "known_numerator_formula_or_benchmark_consumed",
    "scientific_full_numerator_certificate",
}

BATCH_BLOCKER_PAYLOAD_KEYS = {
    "schema_version",
    "interface_id",
    "status",
    "reason",
    "authorization_sha256",
    "Q_lift_manifest_sha256",
    "Q_lift_clean_replay_sha256",
    "production_batch_manifest_sha256",
    "canonical_rational_candidate_sha256",
    "candidate_upstream_sha256s",
    "candidate_upstream_sha256s_sha256",
    "rational_vector_sha256s_sha256",
    "sealed_validation_tasks_sha256",
    "worker_outcomes",
    "worker_outcomes_sha256",
    "worker_result_count",
    "passing_job_result_sha256s",
    "passing_job_count",
    "worker_blocker_sha256s",
    "blocked_job_count",
    "all_worker_results_collected_before_batch_blocker",
    "no_passing_batch_manifest_emitted",
    "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection",
    "S_layer_opened",
    "known_numerator_formula_or_benchmark_consumed",
    "scientific_full_numerator_certificate",
}

GROUP_PAYLOAD_KEYS = {
    "schema_version",
    "job_sha256",
    "authorization_sha256",
    "canonical_rational_candidate_sha256",
    "candidate_upstream_sha256s_sha256",
    "rational_vector_sha256s_sha256",
    "layer",
    "topology_ordinal",
    "topology",
    "sample_ordinal",
    "successful_bad_point_attempt",
    "bad_point_artifact_sha256s",
    "sealed_seed_record",
    "sealed_seed_record_sha256",
    "T2_cache_object_sha256",
    "T2_binding_sha256",
    "shared_row_object_sha256",
    "row_binding_sha256",
    "equation_references",
    "equation_references_sha256",
    "compact_group_sha256",
    "D_spins",
    "row_sha256",
    "target_sha256_by_D_spin",
    "particular_residual_sha256_by_D_spin",
    "kernel_residuals_sha256",
    "particular_check_count",
    "kernel_check_count",
    "all_three_Ax_equals_b",
    "all_207_AK_equals_zero",
    "one_shared_row_three_RHS",
    "row_materialization_count",
    "persisted_dense_row_copy_count",
    "seed_to_kinematics_live_provenance_verified",
    "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection",
    "S_layer_opened",
    "known_numerator_formula_or_benchmark_consumed",
    "scientific_full_numerator_certificate",
}

JOB_PAYLOAD_KEYS = {
    "schema_version",
    "job",
    "job_sha256",
    "authorization_sha256",
    "canonical_rational_candidate_sha256",
    "candidate_upstream_sha256s_sha256",
    "rational_vector_sha256s_sha256",
    "status",
    "group_result_sha256s",
    "group_result_sha256s_sha256",
    "layer_group_counts",
    "topology_sample_coverage",
    "topology_sample_coverage_sha256",
    "sample_group_count",
    "logical_RHS_evaluation_count",
    "particular_check_count",
    "kernel_check_count",
    "bad_point_count",
    "all_MBTD_topologies_have_two_fresh_sealed_samples",
    "all_particular_and_kernel_residuals_zero",
    "D_spin_12_fresh_holdout_group_count",
    "Q_lift_manifest_sha256",
    "Q_lift_clean_replay_sha256",
    "production_batch_manifest_sha256",
    "candidate_upstream_sha256s",
    "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection",
    "S_layer_opened",
    "known_numerator_formula_or_benchmark_consumed",
    "scientific_full_numerator_certificate",
}

BATCH_PAYLOAD_KEYS = {
    "schema_version",
    "interface_id",
    "status",
    "authorization_sha256",
    "Q_lift_manifest_sha256",
    "Q_lift_clean_replay_sha256",
    "production_batch_manifest_sha256",
    "candidate_upstream_sha256s",
    "candidate_upstream_sha256s_sha256",
    "canonical_rational_candidate_sha256",
    "rational_vector_sha256s_sha256",
    "sealed_validation_tasks_sha256",
    "job_result_sha256s",
    "job_result_sha256s_sha256",
    "job_count",
    "scheduled_profile_cell_count",
    "fresh_sample_group_count",
    "logical_RHS_evaluation_count",
    "particular_check_count",
    "kernel_check_count",
    "bad_point_count",
    "D_spin_12_fresh_holdout_group_count",
    "all_8_jobs_passed",
    "all_13_MBTD_topologies_per_job_have_two_fresh_sealed_samples",
    "all_particular_and_kernel_residuals_zero",
    "default_Q_lift_live_replay_completed_before_validation_opened",
    "execution",
    "claim_boundary",
}


class LayeredSealedValidationError(ValueError):
    """A sealed gate, provenance, CAS, residual, or replay invariant failed."""


class _SealedAttemptBadPoint(Exception):
    """Process-local carrier for a row failure after its T2 wrapper exists."""

    def __init__(
        self,
        *,
        error_kind: str,
        error_message: str,
        bad_point_manifest: Mapping[str, Any] | None,
        T2_cache_object_sha256: str,
        T2_binding_sha256: str,
    ) -> None:
        super().__init__(error_message)
        self.error_kind = error_kind
        self.error_message = error_message
        self.bad_point_manifest = (
            None if bad_point_manifest is None else dict(bad_point_manifest)
        )
        self.T2_cache_object_sha256 = T2_cache_object_sha256
        self.T2_binding_sha256 = T2_binding_sha256


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise LayeredSealedValidationError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise LayeredSealedValidationError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise LayeredSealedValidationError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise LayeredSealedValidationError(
            f"{label} must be a lowercase SHA-256 digest"
        )
    return value


def _file_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise LayeredSealedValidationError(
            f"cannot hash pinned file {relative_path}: {exc}"
        ) from exc


def validate_sealed_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "source_pins",
            "frozen_upstream",
            "sealed_schedule",
            "residual_contract",
            "content_addressed_storage",
            "execution",
            "hard_blocks",
            "claim_boundary",
        },
        "sealed validation StageSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != STAGE_ID:
        raise LayeredSealedValidationError("sealed validation StageSpec identity changed")
    pins = _mapping(spec["source_pins"], "source pins")
    expected_paths = {
        "base_solver": "src/autobcj_minireplay/layered_full_numerator_solver.py",
        "production_runner": "src/autobcj_minireplay/layered_full_numerator_production.py",
        "Q_lift": "src/autobcj_minireplay/layered_qds_affine_lift.py",
        "sealed_validation": "src/autobcj_minireplay/layered_sealed_validation.py",
        "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
        "rational_reconstruction": "src/autobcj_minireplay/rational_reconstruction.py",
        "runner_script": "scripts/run_layered_sealed_validation.py",
    }
    if set(pins) != set(expected_paths):
        raise LayeredSealedValidationError("sealed source pin registry changed")
    for label, path in expected_paths.items():
        record = _mapping(pins[label], f"source pin {label}")
        if (
            set(record) != {"path", "raw_sha256"}
            or record["path"] != path
            or record["raw_sha256"] != _file_sha256(path)
        ):
            raise LayeredSealedValidationError(f"live sealed source pin changed: {label}")
    if (
        pins["base_solver"]["raw_sha256"]
        != "4fb27c1bcf6586596ea7047123b843c62a8efc330834109a25b631d2499ca1ae"
        or pins["production_runner"]["raw_sha256"]
        != "b588ea9d90bf349f25c014dec29c6cd9688a473b8350b17c30616663dfae4616"
        or pins["Q_lift"]["raw_sha256"]
        != "decdaf870f60400c2d0b2541965a38369ab8770831be2d6596d61130771b9369"
    ):
        raise LayeredSealedValidationError("frozen upstream source changed")

    upstream = _mapping(spec["frozen_upstream"], "frozen upstream")
    required_upstream = {
        "base_stage_spec_path": "specs/layered_full_numerator_solver_5pt.yaml",
        "base_stage_spec_raw_sha256": "8afb58e12fc095a542eab03218f4933b324980b08c3136a22de99921d99865df",
        "base_stage_spec_sha256": "a545d3e0a9624c060dfae645fb25eee0bf2c4640b59034680931649ab4ac620e",
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "Q_lift_stage_spec_path": "specs/layered_qds_affine_lift_5pt.yaml",
        "Q_lift_stage_spec_raw_sha256": "7ee57e7608661f46d183c48796fc818ba21307def6884a56549e531070b232af",
        "Q_lift_stage_spec_sha256": "3645380f23d5469661575a4e3af9b7c87fbcaa039329b45ab1536c46d9f394c0",
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "Q_lift_rational_vector_sha256s_sha256": "13d1ef9f70ec9b5e6a165f39fe29309b86efbe4af9ed2f39f35caa10e089f403",
        "Q_lift_dense_rational_vector_sha256s_sha256": CANONICAL_DENSE_FAMILY_SHA256,
        "candidate_upstream_sha256s_sha256": "7ebfcd1e4e089eaa535d52706d8ee416b488f3410bf8a53970e470b24b6503b3",
        "canonical_rational_candidate_sha256": CANONICAL_RATIONAL_CANDIDATE_SHA256,
    }
    for key, expected in required_upstream.items():
        if upstream.get(key) != expected:
            raise LayeredSealedValidationError(f"frozen upstream binding changed: {key}")
    candidate_hashes = list(
        _sequence(upstream.get("candidate_upstream_sha256s"), "candidate upstreams")
    )
    if (
        len(candidate_hashes) != 12
        or len(set(candidate_hashes)) != 12
        or canonical_json_hash(candidate_hashes)
        != upstream["candidate_upstream_sha256s_sha256"]
        or _file_sha256(upstream["base_stage_spec_path"])
        != upstream["base_stage_spec_raw_sha256"]
        or _file_sha256(upstream["Q_lift_stage_spec_path"])
        != upstream["Q_lift_stage_spec_raw_sha256"]
    ):
        raise LayeredSealedValidationError("candidate/spec upstream commitment changed")

    schedule = _mapping(spec["sealed_schedule"], "sealed schedule")
    if (
        schedule
        != {
            "validation_prime_order": [2_000_081, 3_000_017],
            "base_plan_validation_task_count": 8,
            "base_plan_validation_profile_cell_count": 24,
            "base_plan_sealed_validation_tasks_sha256": "1852b372cc307c2d13335141804ddf84047d60ef5a8acd097c883a929e061225",
            "layers": ["M", "B", "T", "D"],
            "physical_topology_count_per_job": 13,
            "fresh_samples_per_physical_topology": 2,
            "fresh_sample_group_count_per_job": 26,
            "fresh_sample_group_count_total": 208,
            "RHS_per_shared_row": 3,
            "logical_RHS_evaluation_count_total": 624,
            "sealed_seed_namespace": "layered-full-numerator-sealed-holdout-v1",
            "maximum_bad_point_attempts_per_fixed_sample": 128,
            "fixed_prime_skip_or_replacement": False,
            "D_spin_12_is_fresh_holdout": True,
        }
    ):
        raise LayeredSealedValidationError("sealed validation schedule changed")

    residual = _mapping(spec["residual_contract"], "residual contract")
    if residual != {
        "particular_equation": "A*x(D_spin)=b_for_all_three_RHS",
        "kernel_equation": "A*K_i=0_for_all_207_canonical_directions",
        "particular_check_count_total": 624,
        "kernel_check_count_total": 43_056,
        "Q_lift_rationals_mapped_to_validation_prime_without_reconstruction": True,
        "same_shared_row_used_for_three_RHS": True,
    }:
        raise LayeredSealedValidationError("sealed residual contract changed")

    storage = _mapping(spec["content_addressed_storage"], "sealed CAS")
    if storage != {
        "CAS_subdirectory": "sealed-validation-cas",
        "base_cache_subdirectory": "sealed-validation-base-cache/T2-cut-objects",
        "shared_row_subdirectory": "sealed-validation-base-cache/shared-orbit-rows",
        "bad_point_artifact_type": BAD_POINT_TYPE,
        "authorization_artifact_type": AUTHORIZATION_TYPE,
        "T2_binding_artifact_type": T2_BINDING_TYPE,
        "row_binding_artifact_type": ROW_BINDING_TYPE,
        "group_result_artifact_type": GROUP_RESULT_TYPE,
        "job_result_artifact_type": JOB_RESULT_TYPE,
        "batch_manifest_artifact_type": BATCH_MANIFEST_TYPE,
        "clean_replay_artifact_type": CLEAN_REPLAY_TYPE,
        "blocker_artifact_type": BLOCKER_TYPE,
        "batch_blocker_artifact_type": BATCH_BLOCKER_TYPE,
        "create_once_atomic_hardlink": True,
        "persist_dense_row_per_D_spin": False,
    }:
        raise LayeredSealedValidationError("sealed CAS contract changed")

    execution = _mapping(spec["execution"], "execution")
    if execution != {
        "outer_process_workers": 8,
        "child_thread_count": 1,
        "FLINT_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "runtime_profile_excluded_from_scientific_hash": True,
        "default_verifier_always_live_replays_Q_lift_and_all_208_groups": True,
    }:
        raise LayeredSealedValidationError("sealed execution contract changed")
    if spec["hard_blocks"] != {
        "validation_may_open_before_default_live_Q_lift_replay": False,
        "validation_rows_participate_in_solve_CRT_gauge_pivot_or_bounds": False,
        "validation_sample_generation_consumed_training_seed_namespace": False,
        "upstream_Q_lift_gate_replayed_reconstruction_training_namespace": True,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_accessible": False,
    }:
        raise LayeredSealedValidationError("sealed hard blocks changed")
    if spec["claim_boundary"] != {
        "allowed_status": ALLOWED_STATUS,
        "Q_lift_remains_affine_with_kernel_dimension": 207,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }:
        raise LayeredSealedValidationError("sealed claim boundary changed")


def load_sealed_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        value = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise LayeredSealedValidationError(f"cannot read sealed StageSpec: {exc}") from exc
    spec = dict(_mapping(value, "sealed StageSpec"))
    validate_sealed_spec(spec)
    return spec


def sealed_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_sealed_spec(spec)
    return canonical_json_hash(dict(spec))


def _atomic_publish(path: Path, artifact: Mapping[str, Any]) -> Path:
    verify_artifact(artifact)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (
        json.dumps(artifact, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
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
                raise LayeredSealedValidationError(f"immutable CAS conflict at {path}")
    finally:
        temporary.unlink(missing_ok=True)
    return path


@dataclass(frozen=True, slots=True)
class SealedValidationCAS:
    root: Path
    spec_hash: str

    def store(self, artifact: Mapping[str, Any]) -> Path:
        content_hash = verify_artifact(artifact)
        if artifact["spec_hash"] != self.spec_hash:
            raise LayeredSealedValidationError("cannot store artifact for another StageSpec")
        return _atomic_publish(
            self.root / artifact["artifact_type"] / f"{content_hash}.json", artifact
        )

    def read(self, artifact_type: str, content_hash: str) -> dict[str, Any]:
        _require_hash(content_hash, f"{artifact_type} hash")
        artifact = read_artifact(
            self.root / artifact_type / f"{content_hash}.json",
            expected_content_hash=content_hash,
        )
        _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
        if artifact["artifact_type"] != artifact_type or artifact["spec_hash"] != self.spec_hash:
            raise LayeredSealedValidationError(f"foreign {artifact_type} artifact")
        return artifact


@dataclass(frozen=True, slots=True)
class RationalAffineCandidate:
    intercept: tuple[tuple[int, int], ...]
    slope: tuple[tuple[int, int], ...]
    kernel: tuple[tuple[tuple[int, int], ...], ...]
    pivots: tuple[int, ...]
    free_coordinates: tuple[int, ...]
    rational_vector_sha256s: tuple[str, ...]
    dense_rational_vector_sha256s: tuple[str, ...]
    candidate_upstream_sha256s: tuple[str, ...]
    dense_family_sha256: str
    candidate_sha256: str

    def map_to_prime(self, prime: int, D_spins: Sequence[int]) -> dict[str, Any]:
        if prime not in VALIDATION_PRIMES:
            raise LayeredSealedValidationError("candidate maps only to validation primes")
        intercept = [rational_mod(a, b, prime) for a, b in self.intercept]
        slope = [rational_mod(a, b, prime) for a, b in self.slope]
        particulars = {
            D_spin: [
                (value_intercept + D_spin * value_slope) % prime
                for value_intercept, value_slope in zip(intercept, slope)
            ]
            for D_spin in D_spins
        }
        kernel = [
            [rational_mod(a, b, prime) for a, b in vector]
            for vector in self.kernel
        ]
        return {
            "prime": prime,
            "D_spins": list(D_spins),
            "particulars": particulars,
            "kernel": kernel,
            "particular_matrix_sha256": canonical_json_hash(
                [particulars[D_spin] for D_spin in D_spins]
            ),
            "kernel_matrix_sha256": canonical_json_hash(kernel),
            "Q_lift_rationals_mapped_without_reconstruction": True,
        }


@dataclass(frozen=True, slots=True)
class _SealedGateCapability:
    candidate: RationalAffineCandidate
    authorization_sha256: str
    authorization_payload_sha256: str
    jobs: tuple[dict[str, Any], ...]
    jobs_sha256: str
    artifact_root: str
    sealed_spec_path: str
    base_spec_path: str
    Q_lift_spec_path: str
    issuer_pid: int

    def assert_valid(
        self,
        *,
        artifact_root: str | Path | None = None,
        sealed_spec_path: str | Path | None = None,
        base_spec_path: str | Path | None = None,
        Q_lift_spec_path: str | Path | None = None,
    ) -> None:
        _validate_issued_capability(self)
        if (
            len(self.jobs) != 8
            or [job["validation_job_index"] for job in self.jobs] != list(range(8))
            or any(job["prime_role"] != "SEALED_VALIDATION" for job in self.jobs)
            or canonical_json_hash([dict(job) for job in self.jobs])
            != self.jobs_sha256
            or (
                artifact_root is not None
                and str(Path(artifact_root).resolve()) != self.artifact_root
            )
            or (
                sealed_spec_path is not None
                and str(Path(sealed_spec_path).resolve()) != self.sealed_spec_path
            )
            or (
                base_spec_path is not None
                and str(Path(base_spec_path).resolve()) != self.base_spec_path
            )
            or (
                Q_lift_spec_path is not None
                and str(Path(Q_lift_spec_path).resolve()) != self.Q_lift_spec_path
            )
        ):
            raise LayeredSealedValidationError(
                "sealed builder lacks an issued path-bound default-live gate capability"
            )


def _load_sparse_Q_vector(
    qcas: qlift.QDsLiftCAS,
    content_hash: str,
    *,
    expected_kind: str,
    expected_index: int,
    expected_free_coordinate: int | None,
    expected_upstreams: Sequence[str],
) -> tuple[tuple[int, int], ...]:
    artifact = qcas.read(qlift.RATIONAL_VECTOR_TYPE, content_hash)
    payload = _mapping(artifact["payload"], "Q lift rational vector")
    _exact_keys(payload, qlift.VECTOR_PAYLOAD_KEYS, "Q lift rational vector")
    entries = list(_sequence(payload["sparse_entries"], "Q lift sparse entries"))
    if (
        artifact["upstream_hashes"] != sorted(set(expected_upstreams))
        or payload["schema_version"] != 1
        or payload["vector_kind"] != expected_kind
        or payload["vector_index"] != expected_index
        or payload["free_coordinate_index"] != expected_free_coordinate
        or payload["coordinate_count"] != 1127
        or payload["reconstruction_prime_order"] != [1000033, 1000121, 1100009]
        or payload["CRT_numerator_bound_A"] != 100_000_000
        or payload["CRT_denominator_bound_B"] != 100_000_000
        or payload["CRT_modulus_M"] != 1_100_178_405_778_335_937
        or payload["sparse_entries_sha256"] != canonical_json_hash(entries)
        or payload["nonzero_entry_count"] != len(entries)
        or payload["all_coordinates_uniquely_reconstructed_within_bound"] is not True
        or payload["exact_remap_to_all_reconstruction_primes_verified"] is not True
    ):
        raise LayeredSealedValidationError("Q lift rational vector binding changed")
    dense = [(0, 1) for _ in range(1127)]
    previous = -1
    for raw_entry in entries:
        entry = _mapping(raw_entry, "Q lift rational sparse entry")
        _exact_keys(entry, qlift.VECTOR_ENTRY_KEYS, "Q lift rational sparse entry")
        index = entry["coordinate_index"]
        numerator = entry["numerator"]
        denominator = entry["denominator"]
        if (
            type(index) is not int
            or not previous < index < 1127
            or type(numerator) is not int
            or numerator == 0
            or abs(numerator) > 100_000_000
            or type(denominator) is not int
            or not 0 < denominator <= 100_000_000
            or gcd(abs(numerator), denominator) != 1
        ):
            raise LayeredSealedValidationError("Q lift rational sparse entry changed")
        dense[index] = (numerator, denominator)
        previous = index
    if payload["dense_rational_vector_sha256"] != canonical_json_hash(
        [[a, b] for a, b in dense]
    ):
        raise LayeredSealedValidationError("Q lift dense rational commitment changed")
    return tuple(dense)


def _gate_and_load_candidate(
    *,
    artifact_root: str | Path,
    spec: Mapping[str, Any] | None = None,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    Q_lift_spec_path: str | Path,
) -> RationalAffineCandidate:
    """Default-live replay Q lift before touching any validation schedule/data."""

    replay = qlift.verify_qds_affine_lift(
        QLIFT_MANIFEST_SHA256,
        artifact_root=artifact_root,
        spec_path=Q_lift_spec_path,
    )
    if (
        replay["status"] != qlift.ALLOWED_STATUS
        or replay["lift_manifest_sha256"] != QLIFT_MANIFEST_SHA256
        or replay["clean_replay_sha256"] != QLIFT_CLEAN_REPLAY_SHA256
        or replay["production_batch_manifest_sha256"] != PRODUCTION_BATCH_SHA256
        or replay["rank"] != 920
        or replay["nullity"] != 207
        or replay["scientific_full_numerator_certificate"] is not False
    ):
        raise LayeredSealedValidationError(
            "default-live Q lift replay did not authorize sealed validation"
        )
    # The sealed StageSpec (and therefore its task schedule) is first read only
    # after the default-live upstream replay has succeeded.
    if spec is None:
        spec = load_sealed_spec(spec_path)
    else:
        validate_sealed_spec(spec)
    qspec = qlift.load_lift_spec(Q_lift_spec_path)
    if qlift.lift_spec_hash(qspec) != spec["frozen_upstream"]["Q_lift_stage_spec_sha256"]:
        raise LayeredSealedValidationError("Q lift StageSpec changed after gate")
    qcas = qlift.QDsLiftCAS(
        Path(artifact_root) / qspec["content_addressed_storage"]["subdirectory"],
        qlift.lift_spec_hash(qspec),
    )
    manifest = qcas.read(qlift.LIFT_MANIFEST_TYPE, QLIFT_MANIFEST_SHA256)
    payload = _mapping(manifest["payload"], "Q lift manifest")
    if (
        payload["status"] != qlift.ALLOWED_STATUS
        or payload["production_batch_manifest_sha256"] != PRODUCTION_BATCH_SHA256
        or payload["claim_boundary"]["sealed_validation_opened"] is not False
        or payload["claim_boundary"]["S_layer_opened"] is not False
        or payload["claim_boundary"][
            "known_numerator_formula_or_benchmark_consumed"
        ]
        is not False
        or payload["claim_boundary"]["scientific_full_numerator_certificate"] is not False
    ):
        raise LayeredSealedValidationError("Q lift claim boundary changed")
    candidates = list(payload["parallel_live_closure"]["candidate_sha256s"])
    expected_candidates = list(spec["frozen_upstream"]["candidate_upstream_sha256s"])
    if candidates != expected_candidates:
        raise LayeredSealedValidationError("Q lift candidate upstream list changed")
    replay_artifact = qcas.read(qlift.LIFT_REPLAY_TYPE, QLIFT_CLEAN_REPLAY_SHA256)
    if (
        replay_artifact["payload"]["lift_manifest_sha256"] != QLIFT_MANIFEST_SHA256
        or replay_artifact["payload"]["all_12_production_groups_default_live_rebuilt"]
        is not True
        or replay_artifact["payload"]["stored_manifest_exactly_equal_to_live_scientific_rebuild"]
        is not True
    ):
        raise LayeredSealedValidationError("Q lift clean replay payload changed")
    rational = payload["rational_reconstruction"]
    vector_hashes = [
        rational["affine_intercept_vector_sha256"],
        rational["affine_slope_vector_sha256"],
        *rational["canonical_kernel_vector_sha256s"],
    ]
    if (
        len(vector_hashes) != 209
        or canonical_json_hash(vector_hashes)
        != spec["frozen_upstream"]["Q_lift_rational_vector_sha256s_sha256"]
    ):
        raise LayeredSealedValidationError("Q lift rational vector order changed")
    expected_vector_upstreams = [PRODUCTION_BATCH_SHA256, *candidates]
    intercept = _load_sparse_Q_vector(
        qcas,
        vector_hashes[0],
        expected_kind="AFFINE_INTERCEPT",
        expected_index=0,
        expected_free_coordinate=None,
        expected_upstreams=expected_vector_upstreams,
    )
    slope = _load_sparse_Q_vector(
        qcas,
        vector_hashes[1],
        expected_kind="AFFINE_SLOPE",
        expected_index=0,
        expected_free_coordinate=None,
        expected_upstreams=expected_vector_upstreams,
    )
    gauge = payload["canonical_affine_gauge"]
    pivots = tuple(gauge["pivots"])
    free = tuple(gauge["free_coordinates"])
    if len(pivots) != 920 or len(free) != 207:
        raise LayeredSealedValidationError("Q lift canonical gauge dimensions changed")
    kernel = tuple(
        _load_sparse_Q_vector(
            qcas,
            content_hash,
            expected_kind="CANONICAL_KERNEL_DIRECTION",
            expected_index=index,
            expected_free_coordinate=free[index],
            expected_upstreams=expected_vector_upstreams,
        )
        for index, content_hash in enumerate(vector_hashes[2:])
    )
    if any(intercept[index] != (0, 1) or slope[index] != (0, 1) for index in free):
        raise LayeredSealedValidationError("Q lift particular is not canonical free-zero")
    for row, vector in enumerate(kernel):
        if any(
            vector[free[column]] != ((1, 1) if row == column else (0, 1))
            for column in range(207)
        ):
            raise LayeredSealedValidationError("Q lift kernel free submatrix changed")
    dense_vector_hashes = tuple(
        canonical_json_hash([[a, b] for a, b in vector])
        for vector in (intercept, slope, *kernel)
    )
    dense_family_sha256 = canonical_json_hash(list(dense_vector_hashes))
    science = {
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "rational_vector_sha256s": vector_hashes,
        "dense_rational_vector_sha256s": list(dense_vector_hashes),
        "dense_family_sha256": dense_family_sha256,
        "pivots_sha256": canonical_json_hash(list(pivots)),
        "free_coordinates_sha256": canonical_json_hash(list(free)),
    }
    candidate_sha256 = canonical_json_hash(science)
    if (
        dense_family_sha256
        != spec["frozen_upstream"][
            "Q_lift_dense_rational_vector_sha256s_sha256"
        ]
        or dense_family_sha256 != CANONICAL_DENSE_FAMILY_SHA256
        or candidate_sha256
        != spec["frozen_upstream"]["canonical_rational_candidate_sha256"]
        or candidate_sha256 != CANONICAL_RATIONAL_CANDIDATE_SHA256
    ):
        raise LayeredSealedValidationError(
            "dense canonical rational Q-lift family commitment changed"
        )
    return RationalAffineCandidate(
        intercept=intercept,
        slope=slope,
        kernel=kernel,
        pivots=pivots,
        free_coordinates=free,
        rational_vector_sha256s=tuple(vector_hashes),
        dense_rational_vector_sha256s=dense_vector_hashes,
        candidate_upstream_sha256s=tuple(candidates),
        dense_family_sha256=dense_family_sha256,
        candidate_sha256=candidate_sha256,
    )


def _sealed_validation_jobs(
    *, spec: Mapping[str, Any], base_spec_path: str | Path
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Open the pre-registered eight-task schedule; caller must have passed gate."""

    base_spec = frozen.load_stage_spec(base_spec_path)
    if frozen.stage_spec_hash(base_spec) != spec["frozen_upstream"]["base_stage_spec_sha256"]:
        raise LayeredSealedValidationError("base StageSpec changed")
    plan = frozen.build_60_profile_execution_plan(base_spec)
    if (
        plan["sealed_validation_tasks_sha256"]
        != spec["sealed_schedule"]["base_plan_sealed_validation_tasks_sha256"]
        or len(plan["sealed_validation_tasks"]) != 8
    ):
        raise LayeredSealedValidationError("sealed validation task plan changed")
    jobs = []
    for validation_index, task in enumerate(plan["sealed_validation_tasks"]):
        key = task["shared_kinematics_key"]
        job = {
            "validation_job_index": validation_index,
            "base_plan_group_index": task["group_index"],
            "prime_role": key["prime_role"],
            "prime": key["prime"],
            "D_loop": key["D_loop"],
            "D_mom_ext": key["D_mom_ext"],
            "D_pol_ext": key["D_pol_ext"],
            "profile_id": key["profile_id"],
            "kinematic_profile_ordinal": key["kinematic_profile_ordinal"],
            "D_spins": list(task["D_spins"]),
        }
        job["job_sha256"] = canonical_json_hash(job)
        jobs.append(job)
    if (
        [job["validation_job_index"] for job in jobs] != list(range(8))
        or {job["prime"] for job in jobs} != set(VALIDATION_PRIMES)
        or any(job["prime_role"] != "SEALED_VALIDATION" for job in jobs)
    ):
        raise LayeredSealedValidationError("sealed validation job coverage changed")
    return base_spec, jobs


def _make_issued_gate_registry() -> tuple[Any, Any, Any]:
    """Keep issuance state inside closures; no readable module token exists."""

    issued: dict[
        int,
        tuple[
            _SealedGateCapability,
            str,
            tuple[Any, ...],
            bytes,
        ],
    ] = {}

    def fingerprint(capability: _SealedGateCapability) -> str:
        candidate = capability.candidate
        return canonical_json_hash(
            {
                "authorization_sha256": capability.authorization_sha256,
                "authorization_payload_sha256": (
                    capability.authorization_payload_sha256
                ),
                "jobs": [dict(job) for job in capability.jobs],
                "jobs_sha256": capability.jobs_sha256,
                # The issuer performs complete scientific hash audits on both
                # sides of its narrowed resolver callback.  All candidate
                # fields are recursively immutable tuples, so closure-held root
                # identities plus their audited commitments detect any
                # object.__setattr__ replacement without reserializing 235k
                # rationals at every seed/row entry.
                "candidate_object_identity": id(candidate),
                "intercept_object_identity": id(candidate.intercept),
                "slope_object_identity": id(candidate.slope),
                "kernel_object_identity": id(candidate.kernel),
                "pivots_object_identity": id(candidate.pivots),
                "free_coordinates_object_identity": id(
                    candidate.free_coordinates
                ),
                "rational_hashes_object_identity": id(
                    candidate.rational_vector_sha256s
                ),
                "dense_hashes_object_identity": id(
                    candidate.dense_rational_vector_sha256s
                ),
                "candidate_upstreams_object_identity": id(
                    candidate.candidate_upstream_sha256s
                ),
                "candidate_sha256": candidate.candidate_sha256,
                "dense_family_sha256": candidate.dense_family_sha256,
                "rational_vector_sha256s_sha256": canonical_json_hash(
                    list(candidate.rational_vector_sha256s)
                ),
                "dense_rational_vector_sha256s_sha256": canonical_json_hash(
                    list(candidate.dense_rational_vector_sha256s)
                ),
                "candidate_upstream_sha256s_sha256": canonical_json_hash(
                    list(candidate.candidate_upstream_sha256s)
                ),
                "pivots_sha256": canonical_json_hash(list(candidate.pivots)),
                "free_coordinates_sha256": canonical_json_hash(
                    list(candidate.free_coordinates)
                ),
                "artifact_root": capability.artifact_root,
                "sealed_spec_path": capability.sealed_spec_path,
                "base_spec_path": capability.base_spec_path,
                "Q_lift_spec_path": capability.Q_lift_spec_path,
                "issuer_pid": capability.issuer_pid,
            }
        )

    def gate_and_issue(
        *,
        artifact_root: str | Path,
        spec_path: str | Path,
        base_spec_path: str | Path,
        Q_lift_spec_path: str | Path,
        authorization_resolver: Any,
    ) -> tuple[
        dict[str, Any],
        SealedValidationCAS,
        _SealedGateCapability,
        Any,
    ]:
        # This is the only issuer.  Its first scientific action is the live
        # upstream replay; it has no bypass/register-only branch.
        frozen_cwd = Path.cwd().resolve(strict=False)
        artifact_root_path = Path(artifact_root).resolve(strict=False)
        sealed_spec_path = Path(spec_path).resolve(strict=False)
        base_stage_spec_path = Path(base_spec_path).resolve(strict=False)
        Q_lift_stage_spec_path = Path(Q_lift_spec_path).resolve(strict=False)
        candidate = _gate_and_load_candidate(
            artifact_root=artifact_root_path,
            spec_path=sealed_spec_path,
            Q_lift_spec_path=Q_lift_stage_spec_path,
        )
        spec = load_sealed_spec(sealed_spec_path)
        _, jobs = _sealed_validation_jobs(
            spec=spec, base_spec_path=base_stage_spec_path
        )
        storage = spec["content_addressed_storage"]
        cas_root = (
            artifact_root_path / storage["CAS_subdirectory"]
        ).resolve(strict=False)
        frozen_spec_hash = sealed_spec_hash(spec)
        cas = SealedValidationCAS(cas_root, frozen_spec_hash)
        # Freeze the entire pre-callback scientific state.  The resolver gets
        # only immutable bytes; nevertheless, the post-callback audit also
        # defends against mutation through a captured external reference.
        scientific_audit = _candidate_scientific_commitments
        candidate_type = RationalAffineCandidate
        if type(candidate) is not candidate_type:
            raise LayeredSealedValidationError(
                "Q-lift loader returned another rational candidate type"
            )
        commitments_before = scientific_audit(candidate)
        candidate_roots = (
            candidate,
            candidate.intercept,
            candidate.slope,
            candidate.kernel,
            candidate.pivots,
            candidate.free_coordinates,
            candidate.rational_vector_sha256s,
            candidate.dense_rational_vector_sha256s,
            candidate.candidate_upstream_sha256s,
        )
        candidate_field_names = {
            "intercept",
            "slope",
            "kernel",
            "pivots",
            "free_coordinates",
            "rational_vector_sha256s",
            "dense_rational_vector_sha256s",
            "candidate_upstream_sha256s",
            "dense_family_sha256",
            "candidate_sha256",
        }
        if set(candidate.__dataclass_fields__) != candidate_field_names:
            raise LayeredSealedValidationError(
                "rational candidate dataclass field coverage changed"
            )
        frozen_dense_family_sha256 = candidate.dense_family_sha256
        frozen_candidate_sha256 = candidate.candidate_sha256
        audited_payload = _authorization_payload(
            spec=spec,
            candidate=candidate,
            jobs=jobs,
            audited_commitments=commitments_before,
        )
        frozen_spec_bytes = canonical_json_bytes(dict(spec))
        frozen_jobs_root = jobs
        frozen_job_roots = tuple(jobs)
        frozen_jobs_bytes = canonical_json_bytes(jobs)
        frozen_payload_bytes = canonical_json_bytes(audited_payload)
        expected_authorization = make_artifact(
            artifact_type=AUTHORIZATION_TYPE,
            spec_hash=frozen_spec_hash,
            payload=json.loads(frozen_payload_bytes),
            upstream_hashes=[
                PRODUCTION_BATCH_SHA256,
                QLIFT_MANIFEST_SHA256,
                QLIFT_CLEAN_REPLAY_SHA256,
                *audited_payload["candidate_upstream_sha256s"],
                *audited_payload["rational_vector_sha256s"],
            ],
        )
        frozen_authorization_bytes = canonical_json_bytes(expected_authorization)
        authorization_sha256, context = authorization_resolver(
            cas, frozen_authorization_bytes
        )
        if type(authorization_sha256) is not str:
            raise LayeredSealedValidationError(
                "authorization resolver returned a non-plain hash string"
            )
        authorization_sha256 = _require_hash(
            authorization_sha256, "sealed resolver authorization"
        )
        commitments_after = scientific_audit(candidate)
        post_spec = load_sealed_spec(sealed_spec_path)
        _, post_jobs = _sealed_validation_jobs(
            spec=post_spec, base_spec_path=base_stage_spec_path
        )
        if (
            candidate is not candidate_roots[0]
            or type(candidate) is not candidate_type
            or candidate.intercept is not candidate_roots[1]
            or candidate.slope is not candidate_roots[2]
            or candidate.kernel is not candidate_roots[3]
            or candidate.pivots is not candidate_roots[4]
            or candidate.free_coordinates is not candidate_roots[5]
            or candidate.rational_vector_sha256s is not candidate_roots[6]
            or candidate.dense_rational_vector_sha256s is not candidate_roots[7]
            or candidate.candidate_upstream_sha256s is not candidate_roots[8]
            or set(candidate.__dataclass_fields__) != candidate_field_names
            or candidate.dense_family_sha256 != frozen_dense_family_sha256
            or candidate.candidate_sha256 != frozen_candidate_sha256
            or commitments_after != commitments_before
            or jobs is not frozen_jobs_root
            or len(jobs) != len(frozen_job_roots)
            or any(
                live is not frozen
                for live, frozen in zip(jobs, frozen_job_roots)
            )
            or canonical_json_bytes(jobs) != frozen_jobs_bytes
            or canonical_json_bytes(dict(spec)) != frozen_spec_bytes
            or canonical_json_bytes(post_jobs) != frozen_jobs_bytes
            or canonical_json_bytes(dict(post_spec)) != frozen_spec_bytes
            or canonical_json_bytes(audited_payload) != frozen_payload_bytes
            or canonical_json_bytes(expected_authorization)
            != frozen_authorization_bytes
            or Path.cwd().resolve(strict=False) != frozen_cwd
        ):
            raise LayeredSealedValidationError(
                "authorization resolver mutated its pre-audited sealed gate state"
            )
        expected_authorization_sha256 = expected_authorization["content_hash"]
        if authorization_sha256 != expected_authorization_sha256:
            raise LayeredSealedValidationError(
                "authorization resolver selected a non-audited authorization"
            )
        # Never trust a resolver-mutated CAS object: reconstruct the path/spec
        # binding, then require byte-for-byte equality with the frozen object.
        cas = SealedValidationCAS(cas_root, frozen_spec_hash)
        authorization = cas.read(
            AUTHORIZATION_TYPE, expected_authorization_sha256
        )
        if canonical_json_bytes(authorization) != frozen_authorization_bytes:
            raise LayeredSealedValidationError(
                "stored authorization differs from its pre-callback audit"
            )
        # The issued object itself is private: the resolver may still retain
        # the loader's candidate reference, but all recursively immutable
        # roots can be safely shared with a fresh, otherwise-unreachable
        # dataclass instance.
        issued_candidate = candidate_type(
            intercept=candidate_roots[1],
            slope=candidate_roots[2],
            kernel=candidate_roots[3],
            pivots=candidate_roots[4],
            free_coordinates=candidate_roots[5],
            rational_vector_sha256s=candidate_roots[6],
            dense_rational_vector_sha256s=candidate_roots[7],
            candidate_upstream_sha256s=candidate_roots[8],
            dense_family_sha256=frozen_dense_family_sha256,
            candidate_sha256=frozen_candidate_sha256,
        )
        frozen_jobs = tuple(dict(job) for job in jobs)
        capability = _SealedGateCapability(
            candidate=issued_candidate,
            authorization_sha256=_require_hash(
                expected_authorization_sha256, "sealed issued authorization"
            ),
            authorization_payload_sha256=canonical_json_hash(
                authorization["payload"]
            ),
            jobs=frozen_jobs,
            jobs_sha256=canonical_json_hash([dict(job) for job in frozen_jobs]),
            artifact_root=str(artifact_root_path),
            sealed_spec_path=str(sealed_spec_path),
            base_spec_path=str(base_stage_spec_path),
            Q_lift_spec_path=str(Q_lift_stage_spec_path),
            issuer_pid=os.getpid(),
        )
        # Strong references make field replacement unforgeable even if the
        # discarded object's numeric id could otherwise be recycled.
        roots = (
            capability.candidate,
            capability.candidate.intercept,
            capability.candidate.slope,
            capability.candidate.kernel,
            capability.candidate.pivots,
            capability.candidate.free_coordinates,
            capability.candidate.rational_vector_sha256s,
            capability.candidate.dense_rational_vector_sha256s,
            capability.candidate.candidate_upstream_sha256s,
            capability.jobs,
        )
        issued[id(capability)] = (
            capability,
            fingerprint(capability),
            roots,
            canonical_json_bytes(authorization["payload"]),
        )
        capability.assert_valid(
            artifact_root=artifact_root_path,
            sealed_spec_path=sealed_spec_path,
            base_spec_path=base_stage_spec_path,
            Q_lift_spec_path=Q_lift_stage_spec_path,
        )
        return spec, cas, capability, context

    def validate(capability: _SealedGateCapability) -> None:
        record = issued.get(id(capability))
        roots = None if record is None else record[2]
        if (
            not isinstance(capability, _SealedGateCapability)
            or record is None
            or record[0] is not capability
            or record[1] != fingerprint(capability)
            or roots is None
            or capability.candidate is not roots[0]
            or capability.candidate.intercept is not roots[1]
            or capability.candidate.slope is not roots[2]
            or capability.candidate.kernel is not roots[3]
            or capability.candidate.pivots is not roots[4]
            or capability.candidate.free_coordinates is not roots[5]
            or capability.candidate.rational_vector_sha256s is not roots[6]
            or capability.candidate.dense_rational_vector_sha256s is not roots[7]
            or capability.candidate.candidate_upstream_sha256s is not roots[8]
            or capability.jobs is not roots[9]
        ):
            raise LayeredSealedValidationError(
                "capability was not identity-issued by the default-live gate"
            )

    def validate_authorization_payload(
        capability: _SealedGateCapability, payload: Mapping[str, Any]
    ) -> None:
        validate(capability)
        record = issued[id(capability)]
        if canonical_json_bytes(dict(payload)) != record[3]:
            raise LayeredSealedValidationError(
                "authorization payload differs from the closure-held gate audit"
            )

    return gate_and_issue, validate, validate_authorization_payload


(
    _gate_and_issue_capability,
    _validate_issued_capability,
    _validate_issued_authorization_payload,
) = (
    _make_issued_gate_registry()
)


def _typed_kinematics_payload(kinematics: Any) -> dict[str, Any]:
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


def _strict_sealed_seed_kinematics_binding(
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
        raise LayeredSealedValidationError("sealed T2 cache/base spec binding changed")
    request = cache_object["payload"]["request"]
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
        or seed_record["sealed_holdout"] is not True
        or seed_record["namespace"]
        != base_spec["adaptive_sampling"]["sealed_holdout_seed_namespace"]
    ):
        raise LayeredSealedValidationError("sealed T2 request escaped its seed namespace")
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
    if canonical_json_bytes(cache_object["payload"]["frozen_kinematics"]) != canonical_json_bytes(
        _typed_kinematics_payload(regenerated)
    ):
        raise LayeredSealedValidationError("sealed seed did not regenerate kinematics")


@dataclass(slots=True)
class AtomicSealedSharedOrbitCutRowStore:
    """Atomic create-once row store for eight-process sealed execution."""

    root: Path
    spec_hash: str

    def store(
        self,
        artifact: Mapping[str, Any],
        spec: Mapping[str, Any],
        basis: Mapping[str, Any],
        *,
        orbit_projection: Any,
        compiler: Any,
        cache_object: Mapping[str, Any],
    ) -> Path:
        content_hash = frozen.strict_recompute_shared_orbit_cut_row_object(
            artifact,
            spec,
            basis,
            cache_object=cache_object,
            compiler=compiler,
            orbit_projection=orbit_projection,
        )
        if artifact["spec_hash"] != self.spec_hash:
            raise LayeredSealedValidationError("atomic sealed row spec changed")
        return _atomic_publish(self.root / f"{content_hash}.json", artifact)

    def read(
        self,
        content_hash: str,
        spec: Mapping[str, Any],
        basis: Mapping[str, Any],
        *,
        orbit_projection: Any,
        compiler: Any,
        cache_object: Mapping[str, Any],
    ) -> dict[str, Any]:
        _require_hash(content_hash, "atomic sealed shared row")
        artifact = read_artifact(
            self.root / f"{content_hash}.json", expected_content_hash=content_hash
        )
        if frozen.strict_recompute_shared_orbit_cut_row_object(
            artifact,
            spec,
            basis,
            cache_object=cache_object,
            compiler=compiler,
            orbit_projection=orbit_projection,
        ) != content_hash:
            raise LayeredSealedValidationError("atomic sealed row live replay changed")
        return artifact


@dataclass(slots=True, init=False)
class _SealedValidationBuilder:
    """Independent sealed builder; ProductionGroupBuilder training API is unused."""

    spec: Mapping[str, Any]
    basis: Mapping[str, Any]
    compiler: Any
    orbit_projection: Any
    T2_cache: frozen.ImmutableT2CutSampleCache
    row_store: AtomicSealedSharedOrbitCutRowStore
    authorization_sha256: str
    allowed_jobs: tuple[dict[str, Any], ...]
    sealed_spec: Mapping[str, Any]
    sealed_cas: SealedValidationCAS
    candidate: RationalAffineCandidate
    capability: _SealedGateCapability

    @classmethod
    def _from_gate_capability(
        cls,
        *,
        base_spec_path: str | Path,
        T2_cache_root: str | Path,
        row_store_root: str | Path,
        capability: _SealedGateCapability,
        sealed_spec: Mapping[str, Any],
        sealed_cas: SealedValidationCAS,
    ) -> "_SealedValidationBuilder":
        from .full_basis_cut_lhs import (
            compile_full_basis_cut_lhs,
            load_frozen_full_basis_columns,
        )

        capability.assert_valid(
            artifact_root=capability.artifact_root,
            sealed_spec_path=capability.sealed_spec_path,
            base_spec_path=base_spec_path,
            Q_lift_spec_path=capability.Q_lift_spec_path,
        )
        validate_sealed_spec(sealed_spec)
        live_sealed_spec = load_sealed_spec(capability.sealed_spec_path)
        if (
            canonical_json_bytes(dict(sealed_spec))
            != canonical_json_bytes(live_sealed_spec)
            or sealed_cas.spec_hash != sealed_spec_hash(live_sealed_spec)
        ):
            raise LayeredSealedValidationError(
                "sealed builder StageSpec/CAS differs from its issued gate"
            )
        storage = sealed_spec["content_addressed_storage"]
        expected_root = Path(capability.artifact_root)
        expected_cas_root = expected_root / storage["CAS_subdirectory"]
        expected_T2_root = (
            expected_root
            / storage["base_cache_subdirectory"]
            / capability.authorization_sha256
        )
        expected_row_root = (
            expected_root
            / storage["shared_row_subdirectory"]
            / capability.authorization_sha256
        )
        if (
            sealed_cas.root.resolve() != expected_cas_root.resolve()
            or Path(T2_cache_root).resolve() != expected_T2_root.resolve()
            or Path(row_store_root).resolve() != expected_row_root.resolve()
        ):
            raise LayeredSealedValidationError(
                "sealed CAS/cache roots escaped their issued authorization partition"
            )
        _validate_issued_authorization(
            capability,
            cas=sealed_cas,
            spec=sealed_spec,
            jobs=capability.jobs,
        )
        base_spec = frozen.load_stage_spec(base_spec_path)
        binding = base_spec["upstream"]["full_basis_quotient"]
        certificate = read_artifact(ROOT / binding["expected_path"])
        basis = frozen.sanitize_full_basis_quotient_artifact(certificate, base_spec)
        columns = load_frozen_full_basis_columns(ROOT / binding["expected_interface_path"])
        compiler = compile_full_basis_cut_lhs(
            columns,
            graph_registry_sha256=base_spec["upstream"]["graph_registry"][
                "registry_sha256"
            ],
        )
        projection = frozen.compile_orbit_projection(basis)
        spec_hash = frozen.stage_spec_hash(base_spec)
        instance = object.__new__(cls)
        instance.spec = base_spec
        instance.basis = basis
        instance.compiler = compiler
        instance.orbit_projection = projection
        instance.T2_cache = frozen.ImmutableT2CutSampleCache(
            Path(T2_cache_root), spec_hash
        )
        instance.row_store = AtomicSealedSharedOrbitCutRowStore(
            Path(row_store_root), spec_hash
        )
        instance.authorization_sha256 = _require_hash(
            capability.authorization_sha256, "sealed authorization"
        )
        instance.allowed_jobs = tuple(dict(job) for job in capability.jobs)
        instance.sealed_spec = sealed_spec
        instance.sealed_cas = sealed_cas
        instance.candidate = capability.candidate
        instance.capability = capability
        return instance

    def _assert_live_gate_capability(self) -> None:
        try:
            capability = self.capability
            sealed_cas = self.sealed_cas
        except AttributeError as exc:
            raise LayeredSealedValidationError(
                "sealed builder was not constructed by the issued gate factory"
            ) from exc
        capability.assert_valid(
            artifact_root=capability.artifact_root,
            sealed_spec_path=capability.sealed_spec_path,
            base_spec_path=capability.base_spec_path,
            Q_lift_spec_path=capability.Q_lift_spec_path,
        )
        validate_sealed_spec(self.sealed_spec)
        live_sealed_spec = load_sealed_spec(capability.sealed_spec_path)
        live_base_spec, live_jobs = _sealed_validation_jobs(
            spec=live_sealed_spec,
            base_spec_path=capability.base_spec_path,
        )
        storage = self.sealed_spec["content_addressed_storage"]
        expected_root = Path(capability.artifact_root)
        if (
            canonical_json_bytes(dict(self.sealed_spec))
            != canonical_json_bytes(live_sealed_spec)
            or sealed_cas.spec_hash != sealed_spec_hash(live_sealed_spec)
            or canonical_json_bytes(dict(self.spec))
            != canonical_json_bytes(live_base_spec)
            or self.authorization_sha256 != capability.authorization_sha256
            or self.candidate is not capability.candidate
            or tuple(live_jobs) != tuple(capability.jobs)
            or tuple(self.allowed_jobs) != tuple(capability.jobs)
            or sealed_cas.root.resolve()
            != (expected_root / storage["CAS_subdirectory"]).resolve()
            or self.T2_cache.root.resolve()
            != (
                expected_root
                / storage["base_cache_subdirectory"]
                / capability.authorization_sha256
            ).resolve()
            or self.row_store.root.resolve()
            != (
                expected_root
                / storage["shared_row_subdirectory"]
                / capability.authorization_sha256
            ).resolve()
        ):
            raise LayeredSealedValidationError(
                "sealed builder roots escaped the issued authorization partition"
            )
        _validate_issued_authorization(
            capability,
            cas=sealed_cas,
            spec=live_sealed_spec,
            jobs=live_jobs,
        )

    def _assert_bound_job(self, job: Mapping[str, Any]) -> None:
        self._assert_live_gate_capability()
        data = dict(job)
        job_index = data.get("validation_job_index")
        if (
            type(job_index) is not int
            or job_index not in range(8)
            or data != self.capability.jobs[job_index]
            or self.allowed_jobs[job_index] != self.capability.jobs[job_index]
            or data.get("prime") not in VALIDATION_PRIMES
            or data.get("prime_role") != "SEALED_VALIDATION"
            or data.get("job_sha256")
            != canonical_json_hash(
                {key: value for key, value in data.items() if key != "job_sha256"}
            )
        ):
            raise LayeredSealedValidationError(
                "sealed builder job escaped the hash-bound eight-task authorization"
            )

    def make_seed(
        self,
        job: Mapping[str, Any],
        *,
        layer: str,
        topology_ordinal: int,
        sample_ordinal: int,
        bad_point_attempt: int,
    ) -> dict[str, Any]:
        self._assert_bound_job(job)
        if layer not in LAYERS:
            raise LayeredSealedValidationError("sealed builder excludes the S layer")
        topologies = frozen.layer_topologies(self.spec, layer)
        if (
            type(topology_ordinal) is not int
            or not 0 <= topology_ordinal < len(topologies)
            or type(sample_ordinal) is not int
            or sample_ordinal not in (0, 1)
            or type(bad_point_attempt) is not int
            or not 0 <= bad_point_attempt < 128
        ):
            raise LayeredSealedValidationError(
                "sealed topology/sample/retry ordinal escaped its fixed range"
            )
        cell = {
            "prime": job["prime"],
            "prime_role": "SEALED_VALIDATION",
            "profile_id": job["profile_id"],
            "D_mom_ext": job["D_mom_ext"],
            "D_pol_ext": job["D_pol_ext"],
            "D_loop": job["D_loop"],
            "D_spin": job["D_spins"][0],
            "kinematic_profile_ordinal": job["kinematic_profile_ordinal"],
        }
        return frozen.deterministic_sample_seed_record(
            self.spec,
            cell,
            layer=layer,
            topology_ordinal=topology_ordinal,
            sample_ordinal=sample_ordinal,
            bad_point_attempt=bad_point_attempt,
            sealed_holdout=True,
        )

    def build_sealed_sample_group(
        self,
        *,
        job: Mapping[str, Any],
        layer: str,
        topology_ordinal: int,
        topology: Sequence[int],
        sample_ordinal: int,
        seed_record: Mapping[str, Any],
        equation_id_prefix: str,
    ) -> dict[str, Any]:
        self._assert_bound_job(job)
        if job["prime"] not in VALIDATION_PRIMES or job["prime_role"] != "SEALED_VALIDATION":
            raise LayeredSealedValidationError("sealed builder accepts validation jobs only")
        expected_seed = self.make_seed(
            job,
            layer=layer,
            topology_ordinal=topology_ordinal,
            sample_ordinal=sample_ordinal,
            bad_point_attempt=seed_record.get("bad_point_attempt"),
        )
        if (
            dict(seed_record) != expected_seed
            or list(topology) != frozen.layer_topologies(self.spec, layer)[topology_ordinal]
            or sample_ordinal not in (0, 1)
        ):
            raise LayeredSealedValidationError("sealed seed/topology/sample changed")
        cache_object = self.T2_cache.get_or_build(
            self.spec,
            prime=job["prime"],
            profile_id=job["profile_id"],
            D_mom_ext=job["D_mom_ext"],
            D_pol_ext=job["D_pol_ext"],
            D_loop=job["D_loop"],
            D_spins=job["D_spins"],
            topology=topology,
            external_seed=seed_record["external_seed"],
            cut_seed=seed_record["cut_seed"],
        )
        _strict_sealed_seed_kinematics_binding(
            cache_object,
            base_spec=self.spec,
            job=job,
            topology=topology,
            seed_record=seed_record,
        )
        common_binding = {
            "schema_version": 1,
            "authorization_sha256": self.authorization_sha256,
            "canonical_rational_candidate_sha256": self.candidate.candidate_sha256,
            "candidate_upstream_sha256s_sha256": self.sealed_spec[
                "frozen_upstream"
            ]["candidate_upstream_sha256s_sha256"],
            "rational_vector_sha256s_sha256": self.sealed_spec[
                "frozen_upstream"
            ]["Q_lift_rational_vector_sha256s_sha256"],
            "job_sha256": job["job_sha256"],
            "layer": layer,
            "topology_ordinal": topology_ordinal,
            "topology": list(topology),
            "sample_ordinal": sample_ordinal,
            "bad_point_attempt": seed_record["bad_point_attempt"],
            "sealed_seed_record_sha256": seed_record["seed_record_sha256"],
            "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
            "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
            "validation_opened_after_default_live_Q_lift_gate": True,
            "validation_sample_generation_consumed_training_seed_namespace": False,
            "upstream_Q_lift_gate_replayed_reconstruction_training_namespace": True,
            "S_layer_opened": False,
            "known_numerator_formula_or_benchmark_consumed": False,
        }
        T2_binding_payload = {
            **common_binding,
            "binding_kind": "SEALED_VALIDATION_T2_BASE_OBJECT_BINDING",
            "base_T2_cache_object_sha256": cache_object["content_hash"],
            "base_T2_request_sha256": cache_object["payload"]["request_sha256"],
            "base_frozen_kinematics_sha256": cache_object["payload"][
                "frozen_kinematics"
            ]["kinematics_sha256"],
        }
        T2_binding = make_artifact(
            artifact_type=T2_BINDING_TYPE,
            spec_hash=self.sealed_cas.spec_hash,
            payload=T2_binding_payload,
            upstream_hashes=[
                *_all_upstreams(
                    self.sealed_spec, self.authorization_sha256, self.candidate
                ),
                cache_object["content_hash"],
            ],
        )
        self.sealed_cas.store(T2_binding)
        try:
            primitive = frozen.build_production_T2_equation_group(
                self.spec,
                self.basis,
                cache_object=cache_object,
                compiler=self.compiler,
                equation_id_prefix=equation_id_prefix,
                layer_id=layer,
                orbit_projection=self.orbit_projection,
            )
        except (FullBasisCutBadPoint, ZeroDivisionError, ValueError) as exc:
            classified = _bad_point_kind(exc)
            if classified is None:
                raise
            kind, manifest = classified
            raise _SealedAttemptBadPoint(
                error_kind=kind,
                error_message=str(exc),
                bad_point_manifest=manifest,
                T2_cache_object_sha256=cache_object["content_hash"],
                T2_binding_sha256=T2_binding["content_hash"],
            ) from exc
        if primitive["sealed_holdout_opened"] is not False:
            raise LayeredSealedValidationError("base primitive self-authorized validation")
        self.row_store.store(
            primitive["shared_row_object"],
            self.spec,
            self.basis,
            orbit_projection=self.orbit_projection,
            compiler=self.compiler,
            cache_object=cache_object,
        )
        row_object = primitive["shared_row_object"]
        row_binding_payload = {
            **common_binding,
            "binding_kind": "SEALED_VALIDATION_SHARED_ROW_BASE_OBJECT_BINDING",
            "T2_binding_sha256": T2_binding["content_hash"],
            "base_T2_cache_object_sha256": cache_object["content_hash"],
            "base_shared_row_object_sha256": row_object["content_hash"],
            "base_orbit_row_sha256": row_object["payload"]["orbit_row_sha256"],
            "basis_orbit_manifest_sha256": row_object["payload"][
                "basis_orbit_manifest_sha256"
            ],
        }
        row_binding = make_artifact(
            artifact_type=ROW_BINDING_TYPE,
            spec_hash=self.sealed_cas.spec_hash,
            payload=row_binding_payload,
            upstream_hashes=[
                *_all_upstreams(
                    self.sealed_spec, self.authorization_sha256, self.candidate
                ),
                T2_binding["content_hash"],
                cache_object["content_hash"],
                row_object["content_hash"],
            ],
        )
        self.sealed_cas.store(row_binding)
        compact = {
            "schema_version": 1,
            "group_id": primitive["group_id"],
            "layer_id": layer,
            "shared_row_object_sha256": primitive["shared_row_object_sha256"],
            "equation_references": primitive["equation_references"],
            "equation_references_sha256": primitive["equation_references_sha256"],
            "logical_D_spin_cell_count": 3,
            "row_evaluation_count": 1,
            "T2_RHS_evaluation_count": 3,
            "T2_cache_object_sha256": cache_object["content_hash"],
            "T2_binding_sha256": T2_binding["content_hash"],
            "row_binding_sha256": row_binding["content_hash"],
            "builder_kind": "INDEPENDENT_SOURCE_PINNED_SEALED_VALIDATION_BUILDER",
            "sealed_seed_record": dict(seed_record),
            "sealed_seed_record_sha256": seed_record["seed_record_sha256"],
            "production_training_method_called": False,
            "arbitrary_callback_consumed": False,
            "answer_source_consumed": False,
            "sealed_validation_opened_after_default_live_Q_lift_gate": True,
        }
        compact["compact_group_sha256"] = canonical_json_hash(compact)
        return compact

    def stream_join_sealed_group(
        self, compact: Mapping[str, Any], *, job: Mapping[str, Any]
    ) -> dict[str, Any]:
        self._assert_bound_job(job)
        data = dict(_mapping(compact, "sealed compact group"))
        if data.get("compact_group_sha256") != canonical_json_hash(
            {key: value for key, value in data.items() if key != "compact_group_sha256"}
        ):
            raise LayeredSealedValidationError("sealed compact group hash changed")
        cache_hash = _require_hash(data["T2_cache_object_sha256"], "sealed T2 cache")
        row_hash = _require_hash(data["shared_row_object_sha256"], "sealed shared row")
        cache_object = read_artifact(self.T2_cache.root / f"{cache_hash}.json")
        seed = data["sealed_seed_record"]
        layer = data["layer_id"]
        expected = self.make_seed(
            job,
            layer=layer,
            topology_ordinal=seed["topology_ordinal"],
            sample_ordinal=seed["sample_ordinal"],
            bad_point_attempt=seed["bad_point_attempt"],
        )
        if (
            seed != expected
            or data["sealed_seed_record_sha256"] != seed["seed_record_sha256"]
            or data["production_training_method_called"] is not False
            or data["arbitrary_callback_consumed"] is not False
            or data["answer_source_consumed"] is not False
        ):
            raise LayeredSealedValidationError("sealed compact seed/boundary changed")
        _strict_sealed_seed_kinematics_binding(
            cache_object,
            base_spec=self.spec,
            job=job,
            topology=cache_object["payload"]["request"]["topology"],
            seed_record=seed,
        )
        row_object = self.row_store.read(
            row_hash,
            self.spec,
            self.basis,
            orbit_projection=self.orbit_projection,
            compiler=self.compiler,
            cache_object=cache_object,
        )
        common_binding = {
            "schema_version": 1,
            "authorization_sha256": self.authorization_sha256,
            "canonical_rational_candidate_sha256": self.candidate.candidate_sha256,
            "candidate_upstream_sha256s_sha256": self.sealed_spec[
                "frozen_upstream"
            ]["candidate_upstream_sha256s_sha256"],
            "rational_vector_sha256s_sha256": self.sealed_spec[
                "frozen_upstream"
            ]["Q_lift_rational_vector_sha256s_sha256"],
            "job_sha256": job["job_sha256"],
            "layer": layer,
            "topology_ordinal": seed["topology_ordinal"],
            "topology": cache_object["payload"]["request"]["topology"],
            "sample_ordinal": seed["sample_ordinal"],
            "bad_point_attempt": seed["bad_point_attempt"],
            "sealed_seed_record_sha256": seed["seed_record_sha256"],
            "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
            "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
            "validation_opened_after_default_live_Q_lift_gate": True,
            "validation_sample_generation_consumed_training_seed_namespace": False,
            "upstream_Q_lift_gate_replayed_reconstruction_training_namespace": True,
            "S_layer_opened": False,
            "known_numerator_formula_or_benchmark_consumed": False,
        }
        expected_T2_payload = {
            **common_binding,
            "binding_kind": "SEALED_VALIDATION_T2_BASE_OBJECT_BINDING",
            "base_T2_cache_object_sha256": cache_object["content_hash"],
            "base_T2_request_sha256": cache_object["payload"]["request_sha256"],
            "base_frozen_kinematics_sha256": cache_object["payload"][
                "frozen_kinematics"
            ]["kinematics_sha256"],
        }
        T2_binding = self.sealed_cas.read(
            T2_BINDING_TYPE, data["T2_binding_sha256"]
        )
        if (
            T2_binding["payload"] != expected_T2_payload
            or T2_binding["upstream_hashes"]
            != sorted(
                {
                    *_all_upstreams(
                        self.sealed_spec,
                        self.authorization_sha256,
                        self.candidate,
                    ),
                    cache_object["content_hash"],
                }
            )
        ):
            raise LayeredSealedValidationError("sealed T2 wrapper binding changed")
        expected_row_payload = {
            **common_binding,
            "binding_kind": "SEALED_VALIDATION_SHARED_ROW_BASE_OBJECT_BINDING",
            "T2_binding_sha256": T2_binding["content_hash"],
            "base_T2_cache_object_sha256": cache_object["content_hash"],
            "base_shared_row_object_sha256": row_object["content_hash"],
            "base_orbit_row_sha256": row_object["payload"]["orbit_row_sha256"],
            "basis_orbit_manifest_sha256": row_object["payload"][
                "basis_orbit_manifest_sha256"
            ],
        }
        row_binding = self.sealed_cas.read(
            ROW_BINDING_TYPE, data["row_binding_sha256"]
        )
        if (
            row_binding["payload"] != expected_row_payload
            or row_binding["upstream_hashes"]
            != sorted(
                {
                    *_all_upstreams(
                        self.sealed_spec,
                        self.authorization_sha256,
                        self.candidate,
                    ),
                    T2_binding["content_hash"],
                    cache_object["content_hash"],
                    row_object["content_hash"],
                }
            )
        ):
            raise LayeredSealedValidationError("sealed row wrapper binding changed")
        joined = frozen.stream_join_shared_row_reference_group(
            self.spec,
            self.basis,
            row_object=row_object,
            references=data["equation_references"],
            cache_object=cache_object,
            compiler=self.compiler,
            orbit_projection=self.orbit_projection,
        )
        joined["compact_group_sha256"] = data["compact_group_sha256"]
        return joined


def _dot(left: Sequence[int], right: Sequence[int], prime: int) -> int:
    return sum(a * b for a, b in zip(left, right)) % prime


def _residual_evidence(
    *,
    joined: Mapping[str, Any],
    mapped_candidate: Mapping[str, Any],
    D_spins: Sequence[int],
) -> dict[str, Any]:
    prime = mapped_candidate["prime"]
    row = joined["row_orbit_coordinates"]
    targets = joined["targets_by_D_spin"]
    coordinate_count = len(row)
    particulars = mapped_candidate["particulars"]
    kernel = mapped_candidate["kernel"]
    if (
        coordinate_count <= 0
        or set(targets) != {str(D_spin) for D_spin in D_spins}
        or set(particulars) != set(D_spins)
        or any(len(particulars[D_spin]) != coordinate_count for D_spin in D_spins)
        or len(kernel) != 207
        or any(len(direction) != coordinate_count for direction in kernel)
    ):
        raise LayeredSealedValidationError(
            "sealed row/candidate/three-RHS dimensions changed"
        )
    particular_residuals = {}
    target_hashes = {}
    for D_spin in D_spins:
        target = targets[str(D_spin)]
        residual = (
            _dot(row, particulars[D_spin], prime) - target
        ) % prime
        particular_residuals[str(D_spin)] = residual
        target_hashes[str(D_spin)] = canonical_json_hash(
            {"D_spin": D_spin, "prime": prime, "target_mod_prime": target}
        )
    kernel_residuals = [
        _dot(row, direction, prime) for direction in kernel
    ]
    return {
        "target_sha256_by_D_spin": target_hashes,
        "particular_residual_sha256_by_D_spin": {
            key: canonical_json_hash({"prime": prime, "residual": value})
            for key, value in particular_residuals.items()
        },
        "kernel_residuals_sha256": canonical_json_hash(kernel_residuals),
        "particular_check_count": len(particular_residuals),
        "kernel_check_count": len(kernel_residuals),
        "all_three_Ax_equals_b": all(value == 0 for value in particular_residuals.values()),
        "all_207_AK_equals_zero": len(kernel_residuals) == 207
        and all(value == 0 for value in kernel_residuals),
    }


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


def _bad_point_evidence(
    exc: BaseException,
) -> tuple[str, str, dict[str, Any] | None, str | None, str | None] | None:
    if isinstance(exc, _SealedAttemptBadPoint):
        return (
            exc.error_kind,
            exc.error_message,
            exc.bad_point_manifest,
            exc.T2_cache_object_sha256,
            exc.T2_binding_sha256,
        )
    classified = _bad_point_kind(exc)
    if classified is None:
        return None
    kind, manifest = classified
    return kind, str(exc), manifest, None, None


def _candidate_scientific_commitments(
    candidate: RationalAffineCandidate,
) -> tuple[tuple[str, ...], str, str]:
    rational_vectors = (candidate.intercept, candidate.slope, *candidate.kernel)
    if (
        type(candidate.intercept) is not tuple
        or type(candidate.slope) is not tuple
        or type(candidate.kernel) is not tuple
        or type(candidate.pivots) is not tuple
        or type(candidate.free_coordinates) is not tuple
        or type(candidate.rational_vector_sha256s) is not tuple
        or type(candidate.dense_rational_vector_sha256s) is not tuple
        or type(candidate.candidate_upstream_sha256s) is not tuple
        or any(type(vector) is not tuple for vector in rational_vectors)
        or any(
            type(value) is not tuple
            or len(value) != 2
            or type(value[0]) is not int
            or type(value[1]) is not int
            for vector in rational_vectors
            for value in vector
        )
        or any(type(value) is not int for value in candidate.pivots)
        or any(type(value) is not int for value in candidate.free_coordinates)
        or any(
            type(value) is not str
            for values in (
                candidate.rational_vector_sha256s,
                candidate.dense_rational_vector_sha256s,
                candidate.candidate_upstream_sha256s,
            )
            for value in values
        )
    ):
        raise LayeredSealedValidationError(
            "canonical rational candidate is not recursively immutable"
        )
    vectors = rational_vectors
    try:
        dense_hashes = tuple(
            canonical_json_hash([[a, b] for a, b in vector]) for vector in vectors
        )
        dense_family_sha256 = canonical_json_hash(list(dense_hashes))
        candidate_sha256 = canonical_json_hash(
            {
                "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
                "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
                "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
                "rational_vector_sha256s": list(
                    candidate.rational_vector_sha256s
                ),
                "dense_rational_vector_sha256s": list(dense_hashes),
                "dense_family_sha256": dense_family_sha256,
                "pivots_sha256": canonical_json_hash(list(candidate.pivots)),
                "free_coordinates_sha256": canonical_json_hash(
                    list(candidate.free_coordinates)
                ),
            }
        )
    except (TypeError, ValueError) as exc:
        raise LayeredSealedValidationError(
            "canonical rational candidate has malformed dense coordinates"
        ) from exc
    return dense_hashes, dense_family_sha256, candidate_sha256


def _authorization_payload(
    *,
    spec: Mapping[str, Any],
    candidate: RationalAffineCandidate,
    jobs: Sequence[Mapping[str, Any]],
    audited_commitments: tuple[tuple[str, ...], str, str] | None = None,
) -> dict[str, Any]:
    dense_hashes, dense_family_sha256, candidate_sha256 = (
        _candidate_scientific_commitments(candidate)
        if audited_commitments is None
        else audited_commitments
    )
    if (
        candidate.candidate_upstream_sha256s
        != tuple(spec["frozen_upstream"]["candidate_upstream_sha256s"])
        or canonical_json_hash(list(candidate.rational_vector_sha256s))
        != spec["frozen_upstream"]["Q_lift_rational_vector_sha256s_sha256"]
        or dense_hashes != candidate.dense_rational_vector_sha256s
        or dense_family_sha256 != candidate.dense_family_sha256
        or dense_family_sha256 != CANONICAL_DENSE_FAMILY_SHA256
        or dense_family_sha256
        != spec["frozen_upstream"][
            "Q_lift_dense_rational_vector_sha256s_sha256"
        ]
        or candidate_sha256 != candidate.candidate_sha256
        or candidate_sha256 != CANONICAL_RATIONAL_CANDIDATE_SHA256
        or candidate_sha256
        != spec["frozen_upstream"]["canonical_rational_candidate_sha256"]
        or len(candidate.rational_vector_sha256s) != 209
        or len(candidate.intercept) != 1127
        or len(candidate.slope) != 1127
        or len(candidate.kernel) != 207
        or any(len(vector) != 1127 for vector in candidate.kernel)
        or len(candidate.pivots) != 920
        or len(candidate.free_coordinates) != 207
    ):
        raise LayeredSealedValidationError(
            "sealed authorization candidate is not the fixed live Q-lift family"
        )
    job_records = [
        {
            "validation_job_index": job["validation_job_index"],
            "base_plan_group_index": job["base_plan_group_index"],
            "job_sha256": job["job_sha256"],
        }
        for job in jobs
    ]
    return {
        "schema_version": 1,
        "authorization_id": "default-live-Qlift-gated-sealed-validation-v1",
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "candidate_upstream_sha256s": list(candidate.candidate_upstream_sha256s),
        "candidate_upstream_sha256s_sha256": canonical_json_hash(
            list(candidate.candidate_upstream_sha256s)
        ),
        "rational_vector_sha256s": list(candidate.rational_vector_sha256s),
        "rational_vector_sha256s_sha256": canonical_json_hash(
            list(candidate.rational_vector_sha256s)
        ),
        "dense_rational_vector_sha256s": list(dense_hashes),
        "dense_rational_vector_sha256s_sha256": dense_family_sha256,
        "canonical_rational_candidate_sha256": candidate.candidate_sha256,
        "sealed_validation_tasks_sha256": spec["sealed_schedule"][
            "base_plan_sealed_validation_tasks_sha256"
        ],
        "job_records": job_records,
        "job_records_sha256": canonical_json_hash(job_records),
        "sealed_seed_namespace": spec["sealed_schedule"]["sealed_seed_namespace"],
        "training_seed_namespace_authorized": False,
        "upstream_Q_lift_gate_replayed_reconstruction_training_namespace": True,
        "allowed_layers": list(LAYERS),
        "S_layer_authorized": False,
        "validation_rows_may_participate_in_solve_CRT_gauge_pivot_or_bounds": False,
        "default_live_Q_lift_replay_completed_before_authorization": True,
        "scientific_full_numerator_certificate": False,
    }


def _publish_authorization(
    *,
    cas: SealedValidationCAS,
    spec: Mapping[str, Any],
    candidate: RationalAffineCandidate,
    jobs: Sequence[Mapping[str, Any]],
    audited_payload: Mapping[str, Any] | None = None,
) -> str:
    payload = (
        _authorization_payload(spec=spec, candidate=candidate, jobs=jobs)
        if audited_payload is None
        else dict(audited_payload)
    )
    artifact = make_artifact(
        artifact_type=AUTHORIZATION_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[
            PRODUCTION_BATCH_SHA256,
            QLIFT_MANIFEST_SHA256,
            QLIFT_CLEAN_REPLAY_SHA256,
            *candidate.candidate_upstream_sha256s,
            *candidate.rational_vector_sha256s,
        ],
    )
    cas.store(artifact)
    return artifact["content_hash"]


def _validate_authorization(
    authorization_sha256: str,
    *,
    cas: SealedValidationCAS,
    spec: Mapping[str, Any],
    candidate: RationalAffineCandidate,
    jobs: Sequence[Mapping[str, Any]],
    audited_payload: Mapping[str, Any] | None = None,
) -> None:
    artifact = cas.read(AUTHORIZATION_TYPE, authorization_sha256)
    expected_payload = (
        _authorization_payload(spec=spec, candidate=candidate, jobs=jobs)
        if audited_payload is None
        else dict(audited_payload)
    )
    expected_upstreams = sorted(
        {
            PRODUCTION_BATCH_SHA256,
            QLIFT_MANIFEST_SHA256,
            QLIFT_CLEAN_REPLAY_SHA256,
            *candidate.candidate_upstream_sha256s,
            *candidate.rational_vector_sha256s,
        }
    )
    if artifact["payload"] != expected_payload or artifact["upstream_hashes"] != expected_upstreams:
        raise LayeredSealedValidationError(
            "sealed authorization differs from default-live upstream rebuild"
        )


def _validate_issued_authorization(
    capability: _SealedGateCapability,
    *,
    cas: SealedValidationCAS,
    spec: Mapping[str, Any],
    jobs: Sequence[Mapping[str, Any]],
) -> None:
    """Fast per-entry check after the issuer completed the full Q-family audit."""

    capability.assert_valid()
    if (
        tuple(dict(job) for job in jobs) != capability.jobs
        or canonical_json_hash([dict(job) for job in jobs])
        != capability.jobs_sha256
        or cas.spec_hash != canonical_json_hash(dict(spec))
    ):
        raise LayeredSealedValidationError(
            "issued authorization job closure changed"
    )
    artifact = cas.read(AUTHORIZATION_TYPE, capability.authorization_sha256)
    _validate_issued_authorization_payload(capability, artifact["payload"])
    expected_upstreams = sorted(
        {
            PRODUCTION_BATCH_SHA256,
            QLIFT_MANIFEST_SHA256,
            QLIFT_CLEAN_REPLAY_SHA256,
            *capability.candidate.candidate_upstream_sha256s,
            *capability.candidate.rational_vector_sha256s,
        }
    )
    if (
        canonical_json_hash(artifact["payload"])
        != capability.authorization_payload_sha256
        or artifact["upstream_hashes"] != expected_upstreams
    ):
        raise LayeredSealedValidationError(
            "issued authorization artifact changed after its full gate audit"
        )


def _all_upstreams(
    spec: Mapping[str, Any],
    authorization_sha256: str,
    candidate: RationalAffineCandidate,
) -> list[str]:
    if (
        candidate.candidate_upstream_sha256s
        != tuple(spec["frozen_upstream"]["candidate_upstream_sha256s"])
        or len(candidate.rational_vector_sha256s) != 209
        or canonical_json_hash(list(candidate.rational_vector_sha256s))
        != spec["frozen_upstream"][
            "Q_lift_rational_vector_sha256s_sha256"
        ]
        or candidate.candidate_sha256
        != spec["frozen_upstream"]["canonical_rational_candidate_sha256"]
    ):
        raise LayeredSealedValidationError(
            "sealed direct dependency closure changed"
        )
    return [
        _require_hash(authorization_sha256, "sealed authorization upstream"),
        PRODUCTION_BATCH_SHA256,
        QLIFT_MANIFEST_SHA256,
        QLIFT_CLEAN_REPLAY_SHA256,
        *candidate.candidate_upstream_sha256s,
        *candidate.rational_vector_sha256s,
    ]


def _make_residual_blocker_artifact(
    *,
    cas: SealedValidationCAS,
    spec: Mapping[str, Any],
    capability: _SealedGateCapability,
    job: Mapping[str, Any],
    layer: str,
    topology_ordinal: int,
    topology: Sequence[int],
    sample_ordinal: int,
    successful_attempt: int,
    bad_hashes: Sequence[str],
    compact: Mapping[str, Any],
    joined: Mapping[str, Any],
    residual: Mapping[str, Any],
) -> dict[str, Any]:
    if (
        residual["all_three_Ax_equals_b"] is True
        and residual["all_207_AK_equals_zero"] is True
    ):
        raise LayeredSealedValidationError(
            "cannot publish a blocker for an all-zero sealed residual"
        )
    seed = compact["sealed_seed_record"]
    payload = {
        "schema_version": 1,
        "status": BLOCKED_STATUS,
        "reason": "SEALED_VALIDATION_RESIDUAL_NONZERO",
        "authorization_sha256": capability.authorization_sha256,
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "canonical_rational_candidate_sha256": capability.candidate.candidate_sha256,
        "candidate_upstream_sha256s_sha256": spec["frozen_upstream"][
            "candidate_upstream_sha256s_sha256"
        ],
        "rational_vector_sha256s_sha256": spec["frozen_upstream"][
            "Q_lift_rational_vector_sha256s_sha256"
        ],
        "validation_job_index": job["validation_job_index"],
        "job": dict(job),
        "job_sha256": job["job_sha256"],
        "layer": layer,
        "topology_ordinal": topology_ordinal,
        "topology": list(topology),
        "sample_ordinal": sample_ordinal,
        "attempt_count": successful_attempt + 1,
        "successful_bad_point_attempt": successful_attempt,
        "bad_point_artifact_sha256s": list(bad_hashes),
        "sealed_seed_record": seed,
        "sealed_seed_record_sha256": seed["seed_record_sha256"],
        "T2_cache_object_sha256": compact["T2_cache_object_sha256"],
        "T2_binding_sha256": compact["T2_binding_sha256"],
        "shared_row_object_sha256": compact["shared_row_object_sha256"],
        "row_binding_sha256": compact["row_binding_sha256"],
        "equation_references": compact["equation_references"],
        "equation_references_sha256": compact["equation_references_sha256"],
        "compact_group_sha256": compact["compact_group_sha256"],
        "D_spins": list(job["D_spins"]),
        "row_sha256": joined["row_sha256"],
        **dict(residual),
        "fixed_sample_failure_is_terminal": True,
        "retry_or_sample_replacement_after_terminal_failure": False,
        "fixed_profile_skip_or_replacement": False,
        "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    _exact_keys(payload, BLOCKER_PAYLOAD_KEYS, "sealed blocker")
    artifact = make_artifact(
        artifact_type=BLOCKER_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[
            *_all_upstreams(
                spec, capability.authorization_sha256, capability.candidate
            ),
            *bad_hashes,
            compact["T2_cache_object_sha256"],
            compact["T2_binding_sha256"],
            compact["shared_row_object_sha256"],
            compact["row_binding_sha256"],
        ],
    )
    return artifact


def _make_exhaustion_blocker_artifact(
    *,
    cas: SealedValidationCAS,
    spec: Mapping[str, Any],
    capability: _SealedGateCapability,
    job: Mapping[str, Any],
    layer: str,
    topology_ordinal: int,
    topology: Sequence[int],
    sample_ordinal: int,
    bad_hashes: Sequence[str],
) -> dict[str, Any]:
    maximum = spec["sealed_schedule"][
        "maximum_bad_point_attempts_per_fixed_sample"
    ]
    if maximum != 128 or len(bad_hashes) != maximum:
        raise LayeredSealedValidationError(
            "exhaustion blocker requires all 128 deterministic bad attempts"
        )
    payload = {
        "schema_version": 1,
        "status": BLOCKED_STATUS,
        "reason": "SEALED_VALIDATION_FIXED_SAMPLE_BAD_POINT_ATTEMPTS_EXHAUSTED",
        "authorization_sha256": capability.authorization_sha256,
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "canonical_rational_candidate_sha256": capability.candidate.candidate_sha256,
        "candidate_upstream_sha256s_sha256": spec["frozen_upstream"][
            "candidate_upstream_sha256s_sha256"
        ],
        "rational_vector_sha256s_sha256": spec["frozen_upstream"][
            "Q_lift_rational_vector_sha256s_sha256"
        ],
        "validation_job_index": job["validation_job_index"],
        "job": dict(job),
        "job_sha256": job["job_sha256"],
        "layer": layer,
        "topology_ordinal": topology_ordinal,
        "topology": list(topology),
        "sample_ordinal": sample_ordinal,
        "attempt_count": maximum,
        "successful_bad_point_attempt": None,
        "bad_point_artifact_sha256s": list(bad_hashes),
        "sealed_seed_record": None,
        "sealed_seed_record_sha256": None,
        "T2_cache_object_sha256": None,
        "T2_binding_sha256": None,
        "shared_row_object_sha256": None,
        "row_binding_sha256": None,
        "equation_references": None,
        "equation_references_sha256": None,
        "compact_group_sha256": None,
        "D_spins": list(job["D_spins"]),
        "row_sha256": None,
        "target_sha256_by_D_spin": None,
        "particular_residual_sha256_by_D_spin": None,
        "kernel_residuals_sha256": None,
        "particular_check_count": 0,
        "kernel_check_count": 0,
        "all_three_Ax_equals_b": None,
        "all_207_AK_equals_zero": None,
        "fixed_sample_failure_is_terminal": True,
        "retry_or_sample_replacement_after_terminal_failure": False,
        "fixed_profile_skip_or_replacement": False,
        "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    _exact_keys(payload, BLOCKER_PAYLOAD_KEYS, "sealed exhaustion blocker")
    return make_artifact(
        artifact_type=BLOCKER_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[
            *_all_upstreams(
                spec, capability.authorization_sha256, capability.candidate
            ),
            *bad_hashes,
        ],
    )


def _store_blocker_worker_result(
    artifact: Mapping[str, Any], *, cas: SealedValidationCAS
) -> dict[str, Any]:
    if not isinstance(cas, SealedValidationCAS):
        raise LayeredSealedValidationError("sealed blocker CAS changed")
    cas.store(artifact)
    payload = artifact["payload"]
    return {
        "ok": False,
        "validation_job_index": payload["validation_job_index"],
        "job_sha256": payload["job_sha256"],
        "blocker_sha256": artifact["content_hash"],
        "reason": payload["reason"],
        "layer": payload["layer"],
        "topology_ordinal": payload["topology_ordinal"],
        "sample_ordinal": payload["sample_ordinal"],
        "status": BLOCKED_STATUS,
    }


def _make_batch_blocker_artifact(
    *,
    cas: SealedValidationCAS,
    spec: Mapping[str, Any],
    capability: _SealedGateCapability,
    results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Commit every tagged worker outcome before reporting a blocked batch."""

    if len(results) != 8:
        raise LayeredSealedValidationError(
            "batch blocker requires all eight tagged worker outcomes"
        )
    if any(
        type(item.get("validation_job_index")) is not int for item in results
    ):
        raise LayeredSealedValidationError(
            "batch blocker worker indices must be integers"
        )
    ordered = sorted(results, key=lambda item: item["validation_job_index"])
    if [item.get("validation_job_index") for item in ordered] != list(range(8)):
        raise LayeredSealedValidationError(
            "batch blocker worker coverage changed"
        )
    direct_upstreams = set(
        _all_upstreams(
            spec, capability.authorization_sha256, capability.candidate
        )
    )
    outcomes: list[dict[str, Any]] = []
    passing_hashes: list[str] = []
    blocker_hashes: list[str] = []
    for index, result in enumerate(ordered):
        job = capability.jobs[index]
        ok = result.get("ok")
        if result.get("job_sha256") != job["job_sha256"] or type(ok) is not bool:
            raise LayeredSealedValidationError(
                "batch blocker worker/job binding changed"
            )
        if ok:
            if result.get("status") != ALLOWED_STATUS:
                raise LayeredSealedValidationError(
                    "passing sealed worker has a non-passing status"
                )
            outcome_hash = _require_hash(
                result.get("job_result_sha256"), "passing worker job result"
            )
            outcome_artifact = cas.read(JOB_RESULT_TYPE, outcome_hash)
            outcome_payload = _mapping(
                outcome_artifact["payload"], "passing worker job result"
            )
            _exact_keys(
                outcome_payload, JOB_PAYLOAD_KEYS, "passing worker job result"
            )
            if (
                outcome_payload["job"] != job
                or outcome_payload["job_sha256"] != job["job_sha256"]
                or outcome_payload["authorization_sha256"]
                != capability.authorization_sha256
                or outcome_payload["canonical_rational_candidate_sha256"]
                != capability.candidate.candidate_sha256
                or outcome_payload["status"] != ALLOWED_STATUS
                or not direct_upstreams.issubset(
                    set(outcome_artifact["upstream_hashes"])
                )
            ):
                raise LayeredSealedValidationError(
                    "passing worker result escaped the issued authorization"
                )
            passing_hashes.append(outcome_hash)
            record = {
                "validation_job_index": index,
                "job_sha256": job["job_sha256"],
                "ok": True,
                "status": ALLOWED_STATUS,
                "outcome_type": JOB_RESULT_TYPE,
                "outcome_sha256": outcome_hash,
                "reason": None,
                "layer": None,
                "topology_ordinal": None,
                "sample_ordinal": None,
            }
        else:
            if (
                result.get("status") != BLOCKED_STATUS
                or result.get("reason")
                not in {
                    "SEALED_VALIDATION_RESIDUAL_NONZERO",
                    "SEALED_VALIDATION_FIXED_SAMPLE_BAD_POINT_ATTEMPTS_EXHAUSTED",
                }
                or result.get("layer") not in LAYERS
                or type(result.get("topology_ordinal")) is not int
                or type(result.get("sample_ordinal")) is not int
            ):
                raise LayeredSealedValidationError(
                    "blocked sealed worker returned an untagged scientific failure"
                )
            outcome_hash = _require_hash(
                result.get("blocker_sha256"), "worker scientific blocker"
            )
            outcome_artifact = cas.read(BLOCKER_TYPE, outcome_hash)
            outcome_payload = _mapping(
                outcome_artifact["payload"], "worker scientific blocker"
            )
            _exact_keys(
                outcome_payload,
                BLOCKER_PAYLOAD_KEYS,
                "worker scientific blocker",
            )
            if (
                outcome_payload["validation_job_index"] != index
                or outcome_payload["job"] != job
                or outcome_payload["job_sha256"] != job["job_sha256"]
                or outcome_payload["authorization_sha256"]
                != capability.authorization_sha256
                or outcome_payload["canonical_rational_candidate_sha256"]
                != capability.candidate.candidate_sha256
                or outcome_payload["reason"] != result["reason"]
                or outcome_payload["layer"] != result["layer"]
                or outcome_payload["topology_ordinal"]
                != result["topology_ordinal"]
                or outcome_payload["sample_ordinal"]
                != result["sample_ordinal"]
                or not direct_upstreams.issubset(
                    set(outcome_artifact["upstream_hashes"])
                )
            ):
                raise LayeredSealedValidationError(
                    "worker blocker escaped the issued authorization"
                )
            blocker_hashes.append(outcome_hash)
            record = {
                "validation_job_index": index,
                "job_sha256": job["job_sha256"],
                "ok": False,
                "status": BLOCKED_STATUS,
                "outcome_type": BLOCKER_TYPE,
                "outcome_sha256": outcome_hash,
                "reason": result["reason"],
                "layer": result["layer"],
                "topology_ordinal": result["topology_ordinal"],
                "sample_ordinal": result["sample_ordinal"],
            }
        outcomes.append(record)
    if not blocker_hashes:
        raise LayeredSealedValidationError(
            "cannot publish a batch blocker without a worker blocker"
        )
    payload = {
        "schema_version": 1,
        "interface_id": "layered-sealed-validation-MBTD-batch-blocker-v1",
        "status": BLOCKED_STATUS,
        "reason": "ONE_OR_MORE_SEALED_VALIDATION_WORKERS_BLOCKED",
        "authorization_sha256": capability.authorization_sha256,
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "canonical_rational_candidate_sha256": (
            capability.candidate.candidate_sha256
        ),
        "candidate_upstream_sha256s": list(
            capability.candidate.candidate_upstream_sha256s
        ),
        "candidate_upstream_sha256s_sha256": canonical_json_hash(
            list(capability.candidate.candidate_upstream_sha256s)
        ),
        "rational_vector_sha256s_sha256": canonical_json_hash(
            list(capability.candidate.rational_vector_sha256s)
        ),
        "sealed_validation_tasks_sha256": spec["sealed_schedule"][
            "base_plan_sealed_validation_tasks_sha256"
        ],
        "worker_outcomes": outcomes,
        "worker_outcomes_sha256": canonical_json_hash(outcomes),
        "worker_result_count": 8,
        "passing_job_result_sha256s": passing_hashes,
        "passing_job_count": len(passing_hashes),
        "worker_blocker_sha256s": blocker_hashes,
        "blocked_job_count": len(blocker_hashes),
        "all_worker_results_collected_before_batch_blocker": True,
        "no_passing_batch_manifest_emitted": True,
        "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    _exact_keys(payload, BATCH_BLOCKER_PAYLOAD_KEYS, "sealed batch blocker")
    return make_artifact(
        artifact_type=BATCH_BLOCKER_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[
            *_all_upstreams(
                spec, capability.authorization_sha256, capability.candidate
            ),
            *passing_hashes,
            *blocker_hashes,
        ],
    )


def _publish_residual_blocker(**arguments: Any) -> dict[str, Any]:
    artifact = _make_residual_blocker_artifact(**arguments)
    return _store_blocker_worker_result(artifact, cas=arguments["cas"])


def _publish_exhaustion_blocker(**arguments: Any) -> dict[str, Any]:
    artifact = _make_exhaustion_blocker_artifact(**arguments)
    return _store_blocker_worker_result(artifact, cas=arguments["cas"])


def _run_validation_job(
    validation_job_index: int,
    *,
    artifact_root: str | Path,
    sealed_spec_path: str | Path,
    base_spec_path: str | Path,
    capability: _SealedGateCapability,
    replay_only_job_sha256: str | None = None,
) -> dict[str, Any]:
    capability.assert_valid(
        artifact_root=artifact_root,
        sealed_spec_path=sealed_spec_path,
        base_spec_path=base_spec_path,
        Q_lift_spec_path=capability.Q_lift_spec_path,
    )
    if type(validation_job_index) is not int or not 0 <= validation_job_index < 8:
        raise LayeredSealedValidationError("sealed validation job index changed")
    candidate = capability.candidate
    authorization_sha256 = capability.authorization_sha256
    spec = load_sealed_spec(sealed_spec_path)
    base_spec, jobs = _sealed_validation_jobs(spec=spec, base_spec_path=base_spec_path)
    job = jobs[validation_job_index]
    if replay_only_job_sha256 is not None and job["job_sha256"] != replay_only_job_sha256:
        raise LayeredSealedValidationError("replay job hash changed")
    root = Path(artifact_root)
    storage = spec["content_addressed_storage"]
    cas = SealedValidationCAS(root / storage["CAS_subdirectory"], sealed_spec_hash(spec))
    _validate_issued_authorization(
        capability,
        cas=cas,
        spec=spec,
        jobs=jobs,
    )
    builder = _SealedValidationBuilder._from_gate_capability(
        base_spec_path=base_spec_path,
        T2_cache_root=(
            root / storage["base_cache_subdirectory"] / authorization_sha256
        ),
        row_store_root=(
            root / storage["shared_row_subdirectory"] / authorization_sha256
        ),
        capability=capability,
        sealed_spec=spec,
        sealed_cas=cas,
    )
    if frozen.stage_spec_hash(builder.spec) != frozen.stage_spec_hash(base_spec):
        raise LayeredSealedValidationError("sealed builder loaded another base spec")
    mapped = candidate.map_to_prime(job["prime"], job["D_spins"])
    group_hashes = []
    topology_coverage = []
    layer_counts = {layer: 0 for layer in LAYERS}
    total_bad = 0
    total_particular = 0
    total_kernel = 0
    holdout_groups = 0
    upstream_base = _all_upstreams(spec, authorization_sha256, candidate)
    max_attempts = spec["sealed_schedule"]["maximum_bad_point_attempts_per_fixed_sample"]
    for layer in LAYERS:
        topologies = frozen.layer_topologies(builder.spec, layer)
        for topology_ordinal, topology in enumerate(topologies):
            coverage_hashes = []
            for sample_ordinal in range(2):
                bad_hashes = []
                compact = None
                successful_attempt = None
                for bad_attempt in range(max_attempts):
                    seed = builder.make_seed(
                        job,
                        layer=layer,
                        topology_ordinal=topology_ordinal,
                        sample_ordinal=sample_ordinal,
                        bad_point_attempt=bad_attempt,
                    )
                    try:
                        compact = builder.build_sealed_sample_group(
                            job=job,
                            layer=layer,
                            topology_ordinal=topology_ordinal,
                            topology=topology,
                            sample_ordinal=sample_ordinal,
                            seed_record=seed,
                            equation_id_prefix=(
                                f"sealed-job{validation_job_index:02d}-{layer}-"
                                f"top{topology_ordinal:02d}-sample{sample_ordinal:02d}-"
                                f"attempt{bad_attempt:03d}"
                            ),
                        )
                        successful_attempt = bad_attempt
                        break
                    except (
                        _SealedAttemptBadPoint,
                        FullBasisCutBadPoint,
                        ZeroDivisionError,
                        ValueError,
                    ) as exc:
                        evidence = _bad_point_evidence(exc)
                        if evidence is None:
                            raise
                        kind, message, manifest, T2_cache_hash, T2_binding_hash = (
                            evidence
                        )
                        bad_payload = {
                            "schema_version": 1,
                            "authorization_sha256": authorization_sha256,
                            "canonical_rational_candidate_sha256": (
                                candidate.candidate_sha256
                            ),
                            "candidate_upstream_sha256s_sha256": spec[
                                "frozen_upstream"
                            ]["candidate_upstream_sha256s_sha256"],
                            "rational_vector_sha256s_sha256": spec[
                                "frozen_upstream"
                            ]["Q_lift_rational_vector_sha256s_sha256"],
                            "job_sha256": job["job_sha256"],
                            "layer": layer,
                            "topology_ordinal": topology_ordinal,
                            "topology": list(topology),
                            "sample_ordinal": sample_ordinal,
                            "bad_point_attempt": bad_attempt,
                            "sealed_seed_record": seed,
                            "error_kind": kind,
                            "error_message": message,
                            "bad_point_manifest": manifest,
                            "T2_cache_object_sha256": T2_cache_hash,
                            "T2_binding_sha256": T2_binding_hash,
                            "fixed_profile_skip_or_replacement": False,
                            "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection": False,
                        }
                        bad_artifact = make_artifact(
                            artifact_type=BAD_POINT_TYPE,
                            spec_hash=cas.spec_hash,
                            payload=bad_payload,
                            upstream_hashes=[
                                *upstream_base,
                                *(
                                    []
                                    if T2_cache_hash is None
                                    else [T2_cache_hash, T2_binding_hash]
                                ),
                            ],
                        )
                        cas.store(bad_artifact)
                        bad_hashes.append(bad_artifact["content_hash"])
                if compact is None or successful_attempt is None:
                    if len(bad_hashes) != max_attempts:
                        raise LayeredSealedValidationError(
                            "sealed bad-point loop terminated without fixed evidence"
                        )
                    return _publish_exhaustion_blocker(
                        cas=cas,
                        spec=spec,
                        capability=capability,
                        job=job,
                        layer=layer,
                        topology_ordinal=topology_ordinal,
                        topology=topology,
                        sample_ordinal=sample_ordinal,
                        bad_hashes=bad_hashes,
                    )
                joined = builder.stream_join_sealed_group(compact, job=job)
                residual = _residual_evidence(
                    joined=joined,
                    mapped_candidate=mapped,
                    D_spins=job["D_spins"],
                )
                if (
                    residual["all_three_Ax_equals_b"] is not True
                    or residual["all_207_AK_equals_zero"] is not True
                ):
                    return _publish_residual_blocker(
                        cas=cas,
                        spec=spec,
                        capability=capability,
                        job=job,
                        layer=layer,
                        topology_ordinal=topology_ordinal,
                        topology=topology,
                        sample_ordinal=sample_ordinal,
                        successful_attempt=successful_attempt,
                        bad_hashes=bad_hashes,
                        compact=compact,
                        joined=joined,
                        residual=residual,
                    )
                seed = compact["sealed_seed_record"]
                group_payload = {
                    "schema_version": 1,
                    "job_sha256": job["job_sha256"],
                    "authorization_sha256": authorization_sha256,
                    "canonical_rational_candidate_sha256": (
                        candidate.candidate_sha256
                    ),
                    "candidate_upstream_sha256s_sha256": spec[
                        "frozen_upstream"
                    ]["candidate_upstream_sha256s_sha256"],
                    "rational_vector_sha256s_sha256": spec[
                        "frozen_upstream"
                    ]["Q_lift_rational_vector_sha256s_sha256"],
                    "layer": layer,
                    "topology_ordinal": topology_ordinal,
                    "topology": list(topology),
                    "sample_ordinal": sample_ordinal,
                    "successful_bad_point_attempt": successful_attempt,
                    "bad_point_artifact_sha256s": bad_hashes,
                    "sealed_seed_record": seed,
                    "sealed_seed_record_sha256": seed["seed_record_sha256"],
                    "T2_cache_object_sha256": compact["T2_cache_object_sha256"],
                    "T2_binding_sha256": compact["T2_binding_sha256"],
                    "shared_row_object_sha256": compact["shared_row_object_sha256"],
                    "row_binding_sha256": compact["row_binding_sha256"],
                    "equation_references": compact["equation_references"],
                    "equation_references_sha256": compact["equation_references_sha256"],
                    "compact_group_sha256": compact["compact_group_sha256"],
                    "D_spins": list(job["D_spins"]),
                    "row_sha256": joined["row_sha256"],
                    **residual,
                    "one_shared_row_three_RHS": True,
                    "row_materialization_count": joined["row_materialization_count"],
                    "persisted_dense_row_copy_count": joined[
                        "persisted_dense_row_copy_count"
                    ],
                    "seed_to_kinematics_live_provenance_verified": True,
                    "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection": False,
                    "S_layer_opened": False,
                    "known_numerator_formula_or_benchmark_consumed": False,
                    "scientific_full_numerator_certificate": False,
                }
                group_artifact = make_artifact(
                    artifact_type=GROUP_RESULT_TYPE,
                    spec_hash=cas.spec_hash,
                    payload=group_payload,
                    upstream_hashes=[
                        *upstream_base,
                        *bad_hashes,
                        compact["T2_cache_object_sha256"],
                        compact["shared_row_object_sha256"],
                        compact["T2_binding_sha256"],
                        compact["row_binding_sha256"],
                    ],
                )
                cas.store(group_artifact)
                group_hashes.append(group_artifact["content_hash"])
                coverage_hashes.append(group_artifact["content_hash"])
                layer_counts[layer] += 1
                total_bad += len(bad_hashes)
                total_particular += residual["particular_check_count"]
                total_kernel += residual["kernel_check_count"]
                if 12 in job["D_spins"]:
                    holdout_groups += 1
            topology_coverage.append(
                {
                    "layer": layer,
                    "topology_ordinal": topology_ordinal,
                    "topology": list(topology),
                    "fresh_sample_ordinals": [0, 1],
                    "group_result_sha256s": coverage_hashes,
                    "exactly_two_fresh_sealed_samples": True,
                }
            )
    if (
        len(group_hashes) != 26
        or layer_counts != {"M": 2, "B": 8, "T": 12, "D": 4}
        or total_particular != 78
        or total_kernel != 5_382
        or len(topology_coverage) != 13
    ):
        raise LayeredSealedValidationError("sealed job coverage/count changed")
    job_payload = {
        "schema_version": 1,
        "job": job,
        "job_sha256": job["job_sha256"],
        "authorization_sha256": authorization_sha256,
        "canonical_rational_candidate_sha256": candidate.candidate_sha256,
        "candidate_upstream_sha256s_sha256": spec["frozen_upstream"][
            "candidate_upstream_sha256s_sha256"
        ],
        "rational_vector_sha256s_sha256": spec["frozen_upstream"][
            "Q_lift_rational_vector_sha256s_sha256"
        ],
        "status": ALLOWED_STATUS,
        "group_result_sha256s": group_hashes,
        "group_result_sha256s_sha256": canonical_json_hash(group_hashes),
        "layer_group_counts": layer_counts,
        "topology_sample_coverage": topology_coverage,
        "topology_sample_coverage_sha256": canonical_json_hash(topology_coverage),
        "sample_group_count": 26,
        "logical_RHS_evaluation_count": 78,
        "particular_check_count": total_particular,
        "kernel_check_count": total_kernel,
        "bad_point_count": total_bad,
        "all_MBTD_topologies_have_two_fresh_sealed_samples": True,
        "all_particular_and_kernel_residuals_zero": True,
        "D_spin_12_fresh_holdout_group_count": holdout_groups,
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "candidate_upstream_sha256s": list(candidate.candidate_upstream_sha256s),
        "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    job_artifact = make_artifact(
        artifact_type=JOB_RESULT_TYPE,
        spec_hash=cas.spec_hash,
        payload=job_payload,
        upstream_hashes=[*upstream_base, *group_hashes],
    )
    cas.store(job_artifact)
    return {
        "ok": True,
        "validation_job_index": validation_job_index,
        "job_sha256": job["job_sha256"],
        "job_result_sha256": job_artifact["content_hash"],
        "sample_group_count": 26,
        "logical_RHS_evaluation_count": 78,
        "particular_check_count": total_particular,
        "kernel_check_count": total_kernel,
        "bad_point_count": total_bad,
        "D_spin_12_fresh_holdout_group_count": holdout_groups,
        "status": ALLOWED_STATUS,
    }


_FORK_GATE_CAPABILITY: _SealedGateCapability | None = None


def _assert_fork_worker_context(capability: _SealedGateCapability) -> None:
    capability.assert_valid()
    if (
        os.getpid() == capability.issuer_pid
        or os.getppid() != capability.issuer_pid
    ):
        raise LayeredSealedValidationError(
            "sealed worker entry is outside its issued fork-child context"
        )


def _worker_build_job(arguments: tuple[int, str, str, str]) -> dict[str, Any]:
    index, artifact_root, sealed_spec_path, base_spec_path = arguments
    os.environ["FLINT_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    if _FORK_GATE_CAPABILITY is None:
        raise LayeredSealedValidationError("forked sealed gate capability is absent")
    _assert_fork_worker_context(_FORK_GATE_CAPABILITY)
    _FORK_GATE_CAPABILITY.assert_valid(
        artifact_root=artifact_root,
        sealed_spec_path=sealed_spec_path,
        base_spec_path=base_spec_path,
        Q_lift_spec_path=_FORK_GATE_CAPABILITY.Q_lift_spec_path,
    )
    return _run_validation_job(
        index,
        artifact_root=artifact_root,
        sealed_spec_path=sealed_spec_path,
        base_spec_path=base_spec_path,
        capability=_FORK_GATE_CAPABILITY,
    )


def _claim_boundary() -> dict[str, Any]:
    return {
        "sealed_validation_MBTD_passed": True,
        "Q_lift_remains_affine_with_kernel_dimension": 207,
        "validation_rows_participated_in_solve_CRT_gauge_pivot_or_bound_selection": False,
        "validation_sample_generation_consumed_training_seed_namespace": False,
        "upstream_Q_lift_gate_replayed_reconstruction_training_namespace": True,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }


def build_sealed_validation(
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    base_spec_path: str | Path = DEFAULT_BASE_SPEC_PATH,
    Q_lift_spec_path: str | Path = DEFAULT_QLIFT_SPEC_PATH,
) -> dict[str, Any]:
    """Gate on default-live Q lift, then open and execute eight sealed jobs."""

    def publish_after_gate(
        cas: SealedValidationCAS,
        frozen_authorization_bytes: bytes,
    ) -> tuple[str, None]:
        artifact = json.loads(frozen_authorization_bytes)
        cas.store(artifact)
        return artifact["content_hash"], None

    spec, cas, capability, _ = _gate_and_issue_capability(
        artifact_root=artifact_root,
        spec_path=spec_path,
        base_spec_path=base_spec_path,
        Q_lift_spec_path=Q_lift_spec_path,
        authorization_resolver=publish_after_gate,
    )
    artifact_root = capability.artifact_root
    spec_path = capability.sealed_spec_path
    base_spec_path = capability.base_spec_path
    Q_lift_spec_path = capability.Q_lift_spec_path
    candidate = capability.candidate
    jobs = list(capability.jobs)
    authorization_sha256 = capability.authorization_sha256
    global _FORK_GATE_CAPABILITY
    _FORK_GATE_CAPABILITY = capability
    arguments = [
        (index, str(artifact_root), str(spec_path), str(base_spec_path))
        for index in range(8)
    ]
    try:
        with ProcessPoolExecutor(
            max_workers=8, mp_context=multiprocessing.get_context("fork")
        ) as executor:
            results = list(executor.map(_worker_build_job, arguments, chunksize=1))
    finally:
        _FORK_GATE_CAPABILITY = None
    results.sort(key=lambda result: result["validation_job_index"])
    blockers = [result for result in results if result.get("ok") is False]
    if blockers:
        first = min(
            blockers,
            key=lambda result: (
                result["validation_job_index"],
                LAYERS.index(result["layer"]),
                result["topology_ordinal"],
                result["sample_ordinal"],
            ),
        )
        batch_blocker = _make_batch_blocker_artifact(
            cas=cas,
            spec=spec,
            capability=capability,
            results=results,
        )
        cas.store(batch_blocker)
        return {
            "ok": False,
            "status": BLOCKED_STATUS,
            "reason": batch_blocker["payload"]["reason"],
            "blocker_sha256": batch_blocker["content_hash"],
            "batch_blocker_sha256": batch_blocker["content_hash"],
            "worker_blocker_sha256s": batch_blocker["payload"][
                "worker_blocker_sha256s"
            ],
            "first_worker_blocker_sha256": first["blocker_sha256"],
            "first_worker_blocker_reason": first["reason"],
            "validation_job_index": first["validation_job_index"],
            "layer": first["layer"],
            "topology_ordinal": first["topology_ordinal"],
            "sample_ordinal": first["sample_ordinal"],
            "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
            "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
            "S_layer_opened": False,
            "scientific_full_numerator_certificate": False,
        }
    if (
        [result["validation_job_index"] for result in results] != list(range(8))
        or any(
            result.get("ok") is not True
            or result.get("status") != ALLOWED_STATUS
            for result in results
        )
    ):
        raise LayeredSealedValidationError("sealed validation worker coverage changed")
    job_hashes = [result["job_result_sha256"] for result in results]
    payload = {
        "schema_version": 1,
        "interface_id": "layered-sealed-validation-MBTD-v1",
        "status": ALLOWED_STATUS,
        "authorization_sha256": authorization_sha256,
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "candidate_upstream_sha256s": list(candidate.candidate_upstream_sha256s),
        "candidate_upstream_sha256s_sha256": canonical_json_hash(
            list(candidate.candidate_upstream_sha256s)
        ),
        "canonical_rational_candidate_sha256": candidate.candidate_sha256,
        "rational_vector_sha256s_sha256": canonical_json_hash(
            list(candidate.rational_vector_sha256s)
        ),
        "sealed_validation_tasks_sha256": spec["sealed_schedule"][
            "base_plan_sealed_validation_tasks_sha256"
        ],
        "job_result_sha256s": job_hashes,
        "job_result_sha256s_sha256": canonical_json_hash(job_hashes),
        "job_count": 8,
        "scheduled_profile_cell_count": 24,
        "fresh_sample_group_count": sum(r["sample_group_count"] for r in results),
        "logical_RHS_evaluation_count": sum(
            r["logical_RHS_evaluation_count"] for r in results
        ),
        "particular_check_count": sum(r["particular_check_count"] for r in results),
        "kernel_check_count": sum(r["kernel_check_count"] for r in results),
        "bad_point_count": sum(r["bad_point_count"] for r in results),
        "D_spin_12_fresh_holdout_group_count": sum(
            r["D_spin_12_fresh_holdout_group_count"] for r in results
        ),
        "all_8_jobs_passed": True,
        "all_13_MBTD_topologies_per_job_have_two_fresh_sealed_samples": True,
        "all_particular_and_kernel_residuals_zero": True,
        "default_Q_lift_live_replay_completed_before_validation_opened": True,
        "execution": {
            "outer_process_workers": 8,
            "child_thread_count": 1,
            "runtime_profile_excluded_from_scientific_hash": True,
        },
        "claim_boundary": _claim_boundary(),
    }
    if (
        payload["fresh_sample_group_count"] != 208
        or payload["logical_RHS_evaluation_count"] != 624
        or payload["particular_check_count"] != 624
        or payload["kernel_check_count"] != 43_056
        or payload["D_spin_12_fresh_holdout_group_count"] != 104
    ):
        raise LayeredSealedValidationError("sealed batch exact totals changed")
    artifact = make_artifact(
        artifact_type=BATCH_MANIFEST_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[
            *_all_upstreams(spec, authorization_sha256, candidate),
            *job_hashes,
        ],
    )
    cas.store(artifact)
    return {
        "ok": True,
        "status": ALLOWED_STATUS,
        "batch_manifest_sha256": artifact["content_hash"],
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "job_count": 8,
        "fresh_sample_group_count": 208,
        "logical_RHS_evaluation_count": 624,
        "particular_check_count": 624,
        "kernel_check_count": 43_056,
        "D_spin_12_fresh_holdout_group_count": 104,
        "bad_point_count": payload["bad_point_count"],
        "scientific_full_numerator_certificate": False,
    }


def _strict_group_payload(
    artifact: Mapping[str, Any],
    *,
    job: Mapping[str, Any],
    spec: Mapping[str, Any],
    builder: _SealedValidationBuilder,
    mapped: Mapping[str, Any],
    cas: SealedValidationCAS,
    authorization_sha256: str,
) -> dict[str, Any]:
    payload = _mapping(artifact["payload"], "sealed group result")
    _exact_keys(payload, GROUP_PAYLOAD_KEYS, "sealed group result")
    if (
        payload["job_sha256"] != job["job_sha256"]
        or payload["authorization_sha256"] != authorization_sha256
        or payload["canonical_rational_candidate_sha256"]
        != builder.candidate.candidate_sha256
        or payload["candidate_upstream_sha256s_sha256"]
        != spec["frozen_upstream"]["candidate_upstream_sha256s_sha256"]
        or payload["rational_vector_sha256s_sha256"]
        != spec["frozen_upstream"]["Q_lift_rational_vector_sha256s_sha256"]
    ):
        raise LayeredSealedValidationError("sealed group binds another job")
    layer = payload["layer"]
    topology_ordinal = payload["topology_ordinal"]
    if layer not in LAYERS or type(topology_ordinal) is not int:
        raise LayeredSealedValidationError("sealed group layer/topology type changed")
    allowed_topologies = frozen.layer_topologies(builder.spec, layer)
    if not 0 <= topology_ordinal < len(allowed_topologies):
        raise LayeredSealedValidationError("sealed group topology ordinal changed")
    topology = allowed_topologies[topology_ordinal]
    if (
        payload["topology"] != topology
        or type(payload["topology_ordinal"]) is not int
        or type(payload["sample_ordinal"]) is not int
        or payload["sample_ordinal"] not in (0, 1)
        or type(payload["successful_bad_point_attempt"]) is not int
        or payload["D_spins"] != job["D_spins"]
        or payload["equation_references_sha256"]
        != canonical_json_hash(payload["equation_references"])
        or payload["all_three_Ax_equals_b"] is not True
        or payload["all_207_AK_equals_zero"] is not True
        or payload["one_shared_row_three_RHS"] is not True
        or payload["row_materialization_count"] != 1
        or payload["persisted_dense_row_copy_count"] != 0
        or payload["seed_to_kinematics_live_provenance_verified"] is not True
        or payload[
            "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection"
        ]
        is not False
        or payload["S_layer_opened"] is not False
        or payload["known_numerator_formula_or_benchmark_consumed"] is not False
        or payload["scientific_full_numerator_certificate"] is not False
    ):
        raise LayeredSealedValidationError("sealed group stored claim changed")
    bad_hashes = list(payload["bad_point_artifact_sha256s"])
    expected_group_upstreams = sorted(
        {
            *_all_upstreams(spec, authorization_sha256, builder.candidate),
            *bad_hashes,
            payload["T2_cache_object_sha256"],
            payload["shared_row_object_sha256"],
            payload["T2_binding_sha256"],
            payload["row_binding_sha256"],
        }
    )
    if artifact["upstream_hashes"] != expected_group_upstreams:
        raise LayeredSealedValidationError("sealed group upstream lineage changed")
    for bad_attempt, bad_hash in enumerate(bad_hashes):
        bad = cas.read(BAD_POINT_TYPE, bad_hash)
        bad_payload = _mapping(bad["payload"], "sealed bad point")
        _exact_keys(bad_payload, BAD_POINT_PAYLOAD_KEYS, "sealed bad point")
        T2_cache_hash = bad_payload["T2_cache_object_sha256"]
        T2_binding_hash = bad_payload["T2_binding_sha256"]
        if (T2_cache_hash is None) != (T2_binding_hash is None):
            raise LayeredSealedValidationError(
                "sealed bad point has a partial T2 wrapper binding"
            )
        expected_bad_upstreams = sorted(
            {
                *_all_upstreams(spec, authorization_sha256, builder.candidate),
                *(
                    []
                    if T2_cache_hash is None
                    else [
                        _require_hash(T2_cache_hash, "bad point T2 cache"),
                        _require_hash(T2_binding_hash, "bad point T2 binding"),
                    ]
                ),
            }
        )
        if bad["upstream_hashes"] != expected_bad_upstreams:
            raise LayeredSealedValidationError("sealed bad point upstream changed")
        seed = builder.make_seed(
            job,
            layer=layer,
            topology_ordinal=topology_ordinal,
            sample_ordinal=payload["sample_ordinal"],
            bad_point_attempt=bad_attempt,
        )
        if bad_payload["sealed_seed_record"] != seed:
            raise LayeredSealedValidationError("sealed bad point seed changed")
        if (
            bad_payload["schema_version"] != 1
            or bad_payload["authorization_sha256"] != authorization_sha256
            or bad_payload["canonical_rational_candidate_sha256"]
            != builder.candidate.candidate_sha256
            or bad_payload["candidate_upstream_sha256s_sha256"]
            != spec["frozen_upstream"]["candidate_upstream_sha256s_sha256"]
            or bad_payload["rational_vector_sha256s_sha256"]
            != spec["frozen_upstream"][
                "Q_lift_rational_vector_sha256s_sha256"
            ]
            or bad_payload["job_sha256"] != job["job_sha256"]
            or bad_payload["layer"] != layer
            or bad_payload["topology_ordinal"] != topology_ordinal
            or bad_payload["topology"] != topology
            or bad_payload["sample_ordinal"] != payload["sample_ordinal"]
            or bad_payload["bad_point_attempt"] != bad_attempt
            or type(bad_payload["bad_point_attempt"]) is not int
            or bad_payload["fixed_profile_skip_or_replacement"] is not False
            or bad_payload[
                "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection"
            ]
            is not False
        ):
            raise LayeredSealedValidationError("sealed bad point provenance changed")
        try:
            builder.build_sealed_sample_group(
                job=job,
                layer=layer,
                topology_ordinal=topology_ordinal,
                topology=topology,
                sample_ordinal=payload["sample_ordinal"],
                seed_record=seed,
                equation_id_prefix=(
                    f"sealed-job{job['validation_job_index']:02d}-{layer}-"
                    f"top{topology_ordinal:02d}-sample{payload['sample_ordinal']:02d}-"
                    f"attempt{bad_attempt:03d}"
                ),
            )
        except (
            _SealedAttemptBadPoint,
            FullBasisCutBadPoint,
            ZeroDivisionError,
            ValueError,
        ) as exc:
            evidence = _bad_point_evidence(exc)
            if evidence is None:
                raise
            kind, message, manifest, live_T2_cache, live_T2_binding = evidence
            if (
                bad_payload["error_kind"] != kind
                or bad_payload["error_message"] != message
                or bad_payload["bad_point_manifest"] != manifest
                or T2_cache_hash != live_T2_cache
                or T2_binding_hash != live_T2_binding
            ):
                raise LayeredSealedValidationError("sealed bad point live replay changed")
        else:
            raise LayeredSealedValidationError("stored bad point now succeeds")
    successful_attempt = payload["successful_bad_point_attempt"]
    if successful_attempt != len(bad_hashes):
        raise LayeredSealedValidationError("sealed retry order changed")
    seed = builder.make_seed(
        job,
        layer=layer,
        topology_ordinal=topology_ordinal,
        sample_ordinal=payload["sample_ordinal"],
        bad_point_attempt=successful_attempt,
    )
    compact = builder.build_sealed_sample_group(
        job=job,
        layer=layer,
        topology_ordinal=topology_ordinal,
        topology=topology,
        sample_ordinal=payload["sample_ordinal"],
        seed_record=seed,
        equation_id_prefix=(
            f"sealed-job{job['validation_job_index']:02d}-{layer}-"
            f"top{topology_ordinal:02d}-sample{payload['sample_ordinal']:02d}-"
            f"attempt{successful_attempt:03d}"
        ),
    )
    joined = builder.stream_join_sealed_group(compact, job=job)
    residual = _residual_evidence(
        joined=joined, mapped_candidate=mapped, D_spins=job["D_spins"]
    )
    expected_payload = {
        **payload,
        "sealed_seed_record": seed,
        "sealed_seed_record_sha256": seed["seed_record_sha256"],
        "T2_cache_object_sha256": compact["T2_cache_object_sha256"],
        "T2_binding_sha256": compact["T2_binding_sha256"],
        "shared_row_object_sha256": compact["shared_row_object_sha256"],
        "row_binding_sha256": compact["row_binding_sha256"],
        "equation_references": compact["equation_references"],
        "equation_references_sha256": compact["equation_references_sha256"],
        "compact_group_sha256": compact["compact_group_sha256"],
        "row_sha256": joined["row_sha256"],
        **residual,
    }
    if payload != expected_payload:
        raise LayeredSealedValidationError("sealed group differs from live rebuild")
    return dict(payload)


def _replay_validation_job(
    validation_job_index: int,
    *,
    artifact_root: str | Path,
    sealed_spec_path: str | Path,
    base_spec_path: str | Path,
    job_result_sha256: str,
    capability: _SealedGateCapability,
) -> dict[str, Any]:
    capability.assert_valid(
        artifact_root=artifact_root,
        sealed_spec_path=sealed_spec_path,
        base_spec_path=base_spec_path,
        Q_lift_spec_path=capability.Q_lift_spec_path,
    )
    if type(validation_job_index) is not int or not 0 <= validation_job_index < 8:
        raise LayeredSealedValidationError("sealed replay job index changed")
    candidate = capability.candidate
    authorization_sha256 = capability.authorization_sha256
    spec = load_sealed_spec(sealed_spec_path)
    _, jobs = _sealed_validation_jobs(spec=spec, base_spec_path=base_spec_path)
    job = jobs[validation_job_index]
    root = Path(artifact_root)
    storage = spec["content_addressed_storage"]
    cas = SealedValidationCAS(root / storage["CAS_subdirectory"], sealed_spec_hash(spec))
    _validate_issued_authorization(
        capability,
        cas=cas,
        spec=spec,
        jobs=jobs,
    )
    job_artifact = cas.read(JOB_RESULT_TYPE, job_result_sha256)
    job_payload = _mapping(job_artifact["payload"], "sealed job result")
    _exact_keys(job_payload, JOB_PAYLOAD_KEYS, "sealed job result")
    if (
        job_payload["job"] != job
        or job_payload["job_sha256"] != job["job_sha256"]
        or job_payload["authorization_sha256"] != authorization_sha256
        or job_payload["status"] != ALLOWED_STATUS
        or job_payload["group_result_sha256s_sha256"]
        != canonical_json_hash(job_payload["group_result_sha256s"])
        or len(job_payload["group_result_sha256s"]) != 26
    ):
        raise LayeredSealedValidationError("sealed job stored coverage changed")
    builder = _SealedValidationBuilder._from_gate_capability(
        base_spec_path=base_spec_path,
        T2_cache_root=(
            root / storage["base_cache_subdirectory"] / authorization_sha256
        ),
        row_store_root=(
            root / storage["shared_row_subdirectory"] / authorization_sha256
        ),
        capability=capability,
        sealed_spec=spec,
        sealed_cas=cas,
    )
    mapped = candidate.map_to_prime(job["prime"], job["D_spins"])
    groups = [
        _strict_group_payload(
            cas.read(GROUP_RESULT_TYPE, group_hash),
            job=job,
            spec=spec,
            builder=builder,
            mapped=mapped,
            cas=cas,
            authorization_sha256=authorization_sha256,
        )
        for group_hash in job_payload["group_result_sha256s"]
    ]
    coverage = []
    cursor = 0
    layer_counts = {}
    for layer in LAYERS:
        topologies = frozen.layer_topologies(builder.spec, layer)
        layer_counts[layer] = 2 * len(topologies)
        for topology_ordinal, topology in enumerate(topologies):
            pair = groups[cursor : cursor + 2]
            hashes = job_payload["group_result_sha256s"][cursor : cursor + 2]
            cursor += 2
            if (
                [item["layer"] for item in pair] != [layer, layer]
                or [item["topology_ordinal"] for item in pair]
                != [topology_ordinal, topology_ordinal]
                or [item["sample_ordinal"] for item in pair] != [0, 1]
            ):
                raise LayeredSealedValidationError("sealed group order/coverage changed")
            coverage.append(
                {
                    "layer": layer,
                    "topology_ordinal": topology_ordinal,
                    "topology": topology,
                    "fresh_sample_ordinals": [0, 1],
                    "group_result_sha256s": hashes,
                    "exactly_two_fresh_sealed_samples": True,
                }
            )
    expected_job = {
        "schema_version": 1,
        "job": job,
        "job_sha256": job["job_sha256"],
        "authorization_sha256": authorization_sha256,
        "canonical_rational_candidate_sha256": candidate.candidate_sha256,
        "candidate_upstream_sha256s_sha256": spec["frozen_upstream"][
            "candidate_upstream_sha256s_sha256"
        ],
        "rational_vector_sha256s_sha256": spec["frozen_upstream"][
            "Q_lift_rational_vector_sha256s_sha256"
        ],
        "status": ALLOWED_STATUS,
        "group_result_sha256s": job_payload["group_result_sha256s"],
        "group_result_sha256s_sha256": canonical_json_hash(
            job_payload["group_result_sha256s"]
        ),
        "layer_group_counts": layer_counts,
        "topology_sample_coverage": coverage,
        "topology_sample_coverage_sha256": canonical_json_hash(coverage),
        "sample_group_count": 26,
        "logical_RHS_evaluation_count": 78,
        "particular_check_count": sum(item["particular_check_count"] for item in groups),
        "kernel_check_count": sum(item["kernel_check_count"] for item in groups),
        "bad_point_count": sum(len(item["bad_point_artifact_sha256s"]) for item in groups),
        "all_MBTD_topologies_have_two_fresh_sealed_samples": True,
        "all_particular_and_kernel_residuals_zero": True,
        "D_spin_12_fresh_holdout_group_count": 26 if 12 in job["D_spins"] else 0,
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "candidate_upstream_sha256s": list(candidate.candidate_upstream_sha256s),
        "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    if job_payload != expected_job:
        raise LayeredSealedValidationError("sealed job differs from live rebuild")
    if job_artifact["upstream_hashes"] != sorted(
        {
            *_all_upstreams(spec, authorization_sha256, candidate),
            *job_payload["group_result_sha256s"],
        }
    ):
        raise LayeredSealedValidationError("sealed job upstream lineage changed")
    return {
        "ok": True,
        "validation_job_index": validation_job_index,
        "job_sha256": job["job_sha256"],
        "job_result_sha256": job_result_sha256,
        "sample_group_count": 26,
        "logical_RHS_evaluation_count": 78,
        "particular_check_count": expected_job["particular_check_count"],
        "kernel_check_count": expected_job["kernel_check_count"],
        "bad_point_count": expected_job["bad_point_count"],
        "D_spin_12_fresh_holdout_group_count": expected_job[
            "D_spin_12_fresh_holdout_group_count"
        ],
        "status": ALLOWED_STATUS,
    }


_FORK_REPLAY_JOB_HASHES: list[str] | None = None


def _worker_replay_job(arguments: tuple[int, str, str, str]) -> dict[str, Any]:
    index, artifact_root, sealed_spec_path, base_spec_path = arguments
    os.environ["FLINT_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    if (
        _FORK_GATE_CAPABILITY is None
        or _FORK_REPLAY_JOB_HASHES is None
    ):
        raise LayeredSealedValidationError("forked replay inputs were not frozen")
    _assert_fork_worker_context(_FORK_GATE_CAPABILITY)
    _FORK_GATE_CAPABILITY.assert_valid(
        artifact_root=artifact_root,
        sealed_spec_path=sealed_spec_path,
        base_spec_path=base_spec_path,
        Q_lift_spec_path=_FORK_GATE_CAPABILITY.Q_lift_spec_path,
    )
    return _replay_validation_job(
        index,
        artifact_root=artifact_root,
        sealed_spec_path=sealed_spec_path,
        base_spec_path=base_spec_path,
        job_result_sha256=_FORK_REPLAY_JOB_HASHES[index],
        capability=_FORK_GATE_CAPABILITY,
    )


def _verify_batch_blocker_after_gate(
    batch_blocker_sha256: str,
    *,
    batch_blocker: Mapping[str, Any],
    artifact_root: str | Path,
    spec_path: str | Path,
    base_spec_path: str | Path,
    Q_lift_spec_path: str | Path,
    spec: Mapping[str, Any],
    cas: SealedValidationCAS,
    capability: _SealedGateCapability,
) -> dict[str, Any]:
    """Rebuild every outcome referenced by a gate-opened batch blocker."""

    payload = _mapping(batch_blocker["payload"], "sealed batch blocker")
    _exact_keys(payload, BATCH_BLOCKER_PAYLOAD_KEYS, "sealed batch blocker")
    outcomes = list(_sequence(payload["worker_outcomes"], "worker outcomes"))
    if (
        payload["schema_version"] != 1
        or payload["interface_id"]
        != "layered-sealed-validation-MBTD-batch-blocker-v1"
        or payload["status"] != BLOCKED_STATUS
        or payload["reason"]
        != "ONE_OR_MORE_SEALED_VALIDATION_WORKERS_BLOCKED"
        or payload["authorization_sha256"] != capability.authorization_sha256
        or payload["Q_lift_manifest_sha256"] != QLIFT_MANIFEST_SHA256
        or payload["Q_lift_clean_replay_sha256"] != QLIFT_CLEAN_REPLAY_SHA256
        or payload["production_batch_manifest_sha256"] != PRODUCTION_BATCH_SHA256
        or payload["canonical_rational_candidate_sha256"]
        != capability.candidate.candidate_sha256
        or payload["candidate_upstream_sha256s"]
        != list(capability.candidate.candidate_upstream_sha256s)
        or payload["candidate_upstream_sha256s_sha256"]
        != canonical_json_hash(list(capability.candidate.candidate_upstream_sha256s))
        or payload["rational_vector_sha256s_sha256"]
        != canonical_json_hash(list(capability.candidate.rational_vector_sha256s))
        or payload["sealed_validation_tasks_sha256"]
        != spec["sealed_schedule"]["base_plan_sealed_validation_tasks_sha256"]
        or len(outcomes) != 8
        or payload["worker_outcomes_sha256"] != canonical_json_hash(outcomes)
        or payload["worker_result_count"] != 8
        or payload["passing_job_count"]
        != len(payload["passing_job_result_sha256s"])
        or payload["blocked_job_count"]
        != len(payload["worker_blocker_sha256s"])
        or payload["blocked_job_count"] <= 0
        or payload["passing_job_count"] + payload["blocked_job_count"] != 8
        or payload["all_worker_results_collected_before_batch_blocker"] is not True
        or payload["no_passing_batch_manifest_emitted"] is not True
        or payload[
            "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection"
        ]
        is not False
        or payload["S_layer_opened"] is not False
        or payload["known_numerator_formula_or_benchmark_consumed"] is not False
        or payload["scientific_full_numerator_certificate"] is not False
    ):
        raise LayeredSealedValidationError("sealed batch blocker claim changed")
    rebuilt_results: list[dict[str, Any]] = []
    passing_hashes: list[str] = []
    blocker_hashes: list[str] = []
    outcome_keys = {
        "validation_job_index",
        "job_sha256",
        "ok",
        "status",
        "outcome_type",
        "outcome_sha256",
        "reason",
        "layer",
        "topology_ordinal",
        "sample_ordinal",
    }
    for index, raw_record in enumerate(outcomes):
        record = _mapping(raw_record, "sealed worker outcome")
        _exact_keys(record, outcome_keys, "sealed worker outcome")
        job = capability.jobs[index]
        if (
            record["validation_job_index"] != index
            or record["job_sha256"] != job["job_sha256"]
            or type(record["ok"]) is not bool
        ):
            raise LayeredSealedValidationError(
                "sealed batch blocker outcome/job order changed"
            )
        if record["ok"]:
            if (
                record["status"] != ALLOWED_STATUS
                or record["outcome_type"] != JOB_RESULT_TYPE
                or any(
                    record[key] is not None
                    for key in (
                        "reason",
                        "layer",
                        "topology_ordinal",
                        "sample_ordinal",
                    )
                )
            ):
                raise LayeredSealedValidationError(
                    "sealed batch blocker passing outcome changed"
                )
            outcome_hash = _require_hash(
                record["outcome_sha256"], "batch blocker passing job"
            )
            replayed = _replay_validation_job(
                index,
                artifact_root=artifact_root,
                sealed_spec_path=spec_path,
                base_spec_path=base_spec_path,
                job_result_sha256=outcome_hash,
                capability=capability,
            )
            passing_hashes.append(outcome_hash)
            rebuilt_results.append(replayed)
            continue
        if (
            record["status"] != BLOCKED_STATUS
            or record["outcome_type"] != BLOCKER_TYPE
            or record["reason"]
            not in {
                "SEALED_VALIDATION_RESIDUAL_NONZERO",
                "SEALED_VALIDATION_FIXED_SAMPLE_BAD_POINT_ATTEMPTS_EXHAUSTED",
            }
            or record["layer"] not in LAYERS
            or type(record["topology_ordinal"]) is not int
            or type(record["sample_ordinal"]) is not int
        ):
            raise LayeredSealedValidationError(
                "sealed batch blocker scientific outcome changed"
            )
        outcome_hash = _require_hash(
            record["outcome_sha256"], "batch blocker worker blocker"
        )
        live = verify_sealed_validation_blocker(
            outcome_hash,
            artifact_root=artifact_root,
            spec_path=spec_path,
            base_spec_path=base_spec_path,
            Q_lift_spec_path=Q_lift_spec_path,
        )
        if (
            live.get("blocker_sha256") != outcome_hash
            or live.get("validation_job_index") != index
            or live.get("reason") != record["reason"]
            or live.get("layer") != record["layer"]
            or live.get("topology_ordinal") != record["topology_ordinal"]
            or live.get("sample_ordinal") != record["sample_ordinal"]
        ):
            raise LayeredSealedValidationError(
                "sealed batch worker blocker live replay changed"
            )
        blocker_hashes.append(outcome_hash)
        rebuilt_results.append(
            {
                "ok": False,
                "validation_job_index": index,
                "job_sha256": job["job_sha256"],
                "blocker_sha256": outcome_hash,
                "reason": record["reason"],
                "layer": record["layer"],
                "topology_ordinal": record["topology_ordinal"],
                "sample_ordinal": record["sample_ordinal"],
                "status": BLOCKED_STATUS,
            }
        )
    if (
        passing_hashes != payload["passing_job_result_sha256s"]
        or blocker_hashes != payload["worker_blocker_sha256s"]
    ):
        raise LayeredSealedValidationError(
            "sealed batch blocker outcome lists changed"
        )
    expected = _make_batch_blocker_artifact(
        cas=cas,
        spec=spec,
        capability=capability,
        results=rebuilt_results,
    )
    if canonical_json_bytes(batch_blocker) != canonical_json_bytes(expected):
        raise LayeredSealedValidationError(
            "sealed batch blocker differs from all live worker outcomes"
        )
    return {
        "ok": False,
        "status": BLOCKED_STATUS,
        "reason": payload["reason"],
        "blocker_sha256": batch_blocker_sha256,
        "batch_blocker_sha256": batch_blocker_sha256,
        "worker_blocker_sha256s": blocker_hashes,
        "passing_job_result_sha256s": passing_hashes,
        "default_live_batch_blocker_reproduced": True,
        "S_layer_opened": False,
        "scientific_full_numerator_certificate": False,
    }


def verify_sealed_validation_blocker(
    blocker_sha256: str,
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    base_spec_path: str | Path = DEFAULT_BASE_SPEC_PATH,
    Q_lift_spec_path: str | Path = DEFAULT_QLIFT_SPEC_PATH,
) -> dict[str, Any]:
    """Gate first, then live-reproduce one terminal sealed-validation blocker."""

    _require_hash(blocker_sha256, "sealed validation blocker")

    def read_blocker_after_gate(
        cas: SealedValidationCAS,
        frozen_authorization_bytes: bytes,
    ) -> tuple[str, tuple[str, dict[str, Any]]]:
        locations = {
            BLOCKER_TYPE: (
                cas.root / BLOCKER_TYPE / f"{blocker_sha256}.json"
            ),
            BATCH_BLOCKER_TYPE: (
                cas.root / BATCH_BLOCKER_TYPE / f"{blocker_sha256}.json"
            ),
        }
        present = [kind for kind, path in locations.items() if path.is_file()]
        if len(present) != 1:
            raise LayeredSealedValidationError(
                "sealed blocker hash must resolve to exactly one blocker type"
            )
        blocker_type = present[0]
        blocker = cas.read(blocker_type, blocker_sha256)
        payload = _mapping(blocker["payload"], "sealed blocker authorization")
        return (
            _require_hash(
                payload.get("authorization_sha256"),
                "sealed blocker authorization",
            ),
            (blocker_type, blocker),
        )

    spec, cas, capability, blocker_record = _gate_and_issue_capability(
        artifact_root=artifact_root,
        spec_path=spec_path,
        base_spec_path=base_spec_path,
        Q_lift_spec_path=Q_lift_spec_path,
        authorization_resolver=read_blocker_after_gate,
    )
    artifact_root = capability.artifact_root
    spec_path = capability.sealed_spec_path
    base_spec_path = capability.base_spec_path
    Q_lift_spec_path = capability.Q_lift_spec_path
    blocker_type, blocker = blocker_record
    if blocker_type == BATCH_BLOCKER_TYPE:
        return _verify_batch_blocker_after_gate(
            blocker_sha256,
            batch_blocker=blocker,
            artifact_root=artifact_root,
            spec_path=spec_path,
            base_spec_path=base_spec_path,
            Q_lift_spec_path=Q_lift_spec_path,
            spec=spec,
            cas=cas,
            capability=capability,
        )
    if blocker_type != BLOCKER_TYPE:
        raise LayeredSealedValidationError("unknown sealed blocker type")
    payload = _mapping(blocker["payload"], "sealed blocker")
    _exact_keys(payload, BLOCKER_PAYLOAD_KEYS, "sealed blocker")
    index = payload["validation_job_index"]
    if type(index) is not int or not 0 <= index < 8:
        raise LayeredSealedValidationError("sealed blocker job index changed")
    job = capability.jobs[index]
    layer = payload["layer"]
    topology_ordinal = payload["topology_ordinal"]
    sample_ordinal = payload["sample_ordinal"]
    if layer not in LAYERS or type(topology_ordinal) is not int:
        raise LayeredSealedValidationError("sealed blocker layer/topology changed")
    base_spec = frozen.load_stage_spec(base_spec_path)
    topologies = frozen.layer_topologies(base_spec, layer)
    if not 0 <= topology_ordinal < len(topologies):
        raise LayeredSealedValidationError("sealed blocker topology ordinal changed")
    topology = topologies[topology_ordinal]
    if (
        payload["schema_version"] != 1
        or payload["status"] != BLOCKED_STATUS
        or payload["reason"]
        not in {
            "SEALED_VALIDATION_RESIDUAL_NONZERO",
            "SEALED_VALIDATION_FIXED_SAMPLE_BAD_POINT_ATTEMPTS_EXHAUSTED",
        }
        or payload["authorization_sha256"] != capability.authorization_sha256
        or payload["Q_lift_manifest_sha256"] != QLIFT_MANIFEST_SHA256
        or payload["Q_lift_clean_replay_sha256"] != QLIFT_CLEAN_REPLAY_SHA256
        or payload["production_batch_manifest_sha256"] != PRODUCTION_BATCH_SHA256
        or payload["canonical_rational_candidate_sha256"]
        != capability.candidate.candidate_sha256
        or payload["candidate_upstream_sha256s_sha256"]
        != spec["frozen_upstream"]["candidate_upstream_sha256s_sha256"]
        or payload["rational_vector_sha256s_sha256"]
        != spec["frozen_upstream"]["Q_lift_rational_vector_sha256s_sha256"]
        or payload["job"] != job
        or payload["job_sha256"] != job["job_sha256"]
        or payload["topology"] != topology
        or type(sample_ordinal) is not int
        or sample_ordinal not in (0, 1)
        or payload["D_spins"] != job["D_spins"]
        or type(payload["attempt_count"]) is not int
        or not 1 <= payload["attempt_count"] <= 128
        or payload["fixed_sample_failure_is_terminal"] is not True
        or payload["retry_or_sample_replacement_after_terminal_failure"] is not False
        or payload["fixed_profile_skip_or_replacement"] is not False
        or payload[
            "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection"
        ]
        is not False
        or payload["S_layer_opened"] is not False
        or payload["known_numerator_formula_or_benchmark_consumed"] is not False
        or payload["scientific_full_numerator_certificate"] is not False
        or (
            payload["reason"] == "SEALED_VALIDATION_RESIDUAL_NONZERO"
            and
            payload["all_three_Ax_equals_b"] is True
            and payload["all_207_AK_equals_zero"] is True
        )
    ):
        raise LayeredSealedValidationError("sealed blocker stored claim changed")
    storage = spec["content_addressed_storage"]
    builder = _SealedValidationBuilder._from_gate_capability(
        base_spec_path=base_spec_path,
        T2_cache_root=(
            Path(artifact_root)
            / storage["base_cache_subdirectory"]
            / capability.authorization_sha256
        ),
        row_store_root=(
            Path(artifact_root)
            / storage["shared_row_subdirectory"]
            / capability.authorization_sha256
        ),
        capability=capability,
        sealed_spec=spec,
        sealed_cas=cas,
    )
    bad_hashes = list(
        _sequence(
            payload["bad_point_artifact_sha256s"],
            "sealed blocker bad points",
        )
    )
    for bad_attempt, bad_hash in enumerate(bad_hashes):
        bad = cas.read(BAD_POINT_TYPE, bad_hash)
        bad_payload = _mapping(bad["payload"], "sealed blocker bad point")
        _exact_keys(bad_payload, BAD_POINT_PAYLOAD_KEYS, "sealed blocker bad point")
        expected_seed = builder.make_seed(
            job,
            layer=layer,
            topology_ordinal=topology_ordinal,
            sample_ordinal=sample_ordinal,
            bad_point_attempt=bad_attempt,
        )
        T2_cache_hash = bad_payload["T2_cache_object_sha256"]
        T2_binding_hash = bad_payload["T2_binding_sha256"]
        if (T2_cache_hash is None) != (T2_binding_hash is None):
            raise LayeredSealedValidationError("blocker bad point partial T2 binding")
        expected_bad_upstreams = sorted(
            {
                *_all_upstreams(
                    spec,
                    capability.authorization_sha256,
                    capability.candidate,
                ),
                *(
                    []
                    if T2_cache_hash is None
                    else [
                        _require_hash(T2_cache_hash, "blocker bad T2 cache"),
                        _require_hash(T2_binding_hash, "blocker bad T2 binding"),
                    ]
                ),
            }
        )
        if (
            bad["upstream_hashes"] != expected_bad_upstreams
            or bad_payload["schema_version"] != 1
            or bad_payload["authorization_sha256"]
            != capability.authorization_sha256
            or bad_payload["canonical_rational_candidate_sha256"]
            != capability.candidate.candidate_sha256
            or bad_payload["candidate_upstream_sha256s_sha256"]
            != spec["frozen_upstream"]["candidate_upstream_sha256s_sha256"]
            or bad_payload["rational_vector_sha256s_sha256"]
            != spec["frozen_upstream"][
                "Q_lift_rational_vector_sha256s_sha256"
            ]
            or bad_payload["job_sha256"] != job["job_sha256"]
            or bad_payload["layer"] != layer
            or bad_payload["topology_ordinal"] != topology_ordinal
            or bad_payload["topology"] != topology
            or bad_payload["sample_ordinal"] != sample_ordinal
            or bad_payload["bad_point_attempt"] != bad_attempt
            or bad_payload["sealed_seed_record"] != expected_seed
            or bad_payload["fixed_profile_skip_or_replacement"] is not False
            or bad_payload[
                "validation_participated_in_solve_CRT_gauge_pivot_or_bound_selection"
            ]
            is not False
        ):
            raise LayeredSealedValidationError("blocker bad point provenance changed")
        try:
            builder.build_sealed_sample_group(
                job=job,
                layer=layer,
                topology_ordinal=topology_ordinal,
                topology=topology,
                sample_ordinal=sample_ordinal,
                seed_record=expected_seed,
                equation_id_prefix=(
                    f"sealed-job{index:02d}-{layer}-top{topology_ordinal:02d}-"
                    f"sample{sample_ordinal:02d}-attempt{bad_attempt:03d}"
                ),
            )
        except (
            _SealedAttemptBadPoint,
            FullBasisCutBadPoint,
            ZeroDivisionError,
            ValueError,
        ) as exc:
            evidence = _bad_point_evidence(exc)
            if evidence is None:
                raise
            kind, message, manifest, live_cache, live_binding = evidence
            if (
                bad_payload["error_kind"] != kind
                or bad_payload["error_message"] != message
                or bad_payload["bad_point_manifest"] != manifest
                or T2_cache_hash != live_cache
                or T2_binding_hash != live_binding
            ):
                raise LayeredSealedValidationError(
                    "blocker bad point differs from live replay"
                )
        else:
            raise LayeredSealedValidationError("stored blocker bad point now succeeds")
    if payload["reason"] == (
        "SEALED_VALIDATION_FIXED_SAMPLE_BAD_POINT_ATTEMPTS_EXHAUSTED"
    ):
        exhausted_null_fields = (
            "successful_bad_point_attempt",
            "sealed_seed_record",
            "sealed_seed_record_sha256",
            "T2_cache_object_sha256",
            "T2_binding_sha256",
            "shared_row_object_sha256",
            "row_binding_sha256",
            "equation_references",
            "equation_references_sha256",
            "compact_group_sha256",
            "row_sha256",
            "target_sha256_by_D_spin",
            "particular_residual_sha256_by_D_spin",
            "kernel_residuals_sha256",
            "all_three_Ax_equals_b",
            "all_207_AK_equals_zero",
        )
        if (
            len(bad_hashes) != 128
            or payload["attempt_count"] != 128
            or any(payload[field] is not None for field in exhausted_null_fields)
            or payload["particular_check_count"] != 0
            or payload["kernel_check_count"] != 0
        ):
            raise LayeredSealedValidationError(
                "sealed exhaustion blocker stored claim changed"
            )
        expected = _make_exhaustion_blocker_artifact(
            cas=cas,
            spec=spec,
            capability=capability,
            job=job,
            layer=layer,
            topology_ordinal=topology_ordinal,
            topology=topology,
            sample_ordinal=sample_ordinal,
            bad_hashes=bad_hashes,
        )
        if canonical_json_bytes(blocker) != canonical_json_bytes(expected):
            raise LayeredSealedValidationError(
                "sealed exhaustion blocker differs from default-live rebuild"
            )
        return {
            "ok": False,
            "status": BLOCKED_STATUS,
            "reason": payload["reason"],
            "blocker_sha256": blocker_sha256,
            "validation_job_index": index,
            "job_sha256": job["job_sha256"],
            "layer": layer,
            "topology_ordinal": topology_ordinal,
            "sample_ordinal": sample_ordinal,
            "default_live_blocker_reproduced": True,
            "S_layer_opened": False,
            "scientific_full_numerator_certificate": False,
        }
    successful_attempt = payload["successful_bad_point_attempt"]
    if (
        type(successful_attempt) is not int
        or successful_attempt != len(bad_hashes)
        or payload["attempt_count"] != successful_attempt + 1
    ):
        raise LayeredSealedValidationError("sealed blocker retry order changed")
    seed = builder.make_seed(
        job,
        layer=layer,
        topology_ordinal=topology_ordinal,
        sample_ordinal=sample_ordinal,
        bad_point_attempt=successful_attempt,
    )
    compact = builder.build_sealed_sample_group(
        job=job,
        layer=layer,
        topology_ordinal=topology_ordinal,
        topology=topology,
        sample_ordinal=sample_ordinal,
        seed_record=seed,
        equation_id_prefix=(
            f"sealed-job{index:02d}-{layer}-top{topology_ordinal:02d}-"
            f"sample{sample_ordinal:02d}-attempt{successful_attempt:03d}"
        ),
    )
    joined = builder.stream_join_sealed_group(compact, job=job)
    residual = _residual_evidence(
        joined=joined,
        mapped_candidate=capability.candidate.map_to_prime(
            job["prime"], job["D_spins"]
        ),
        D_spins=job["D_spins"],
    )
    expected = _make_residual_blocker_artifact(
        cas=cas,
        spec=spec,
        capability=capability,
        job=job,
        layer=layer,
        topology_ordinal=topology_ordinal,
        topology=topology,
        sample_ordinal=sample_ordinal,
        successful_attempt=successful_attempt,
        bad_hashes=bad_hashes,
        compact=compact,
        joined=joined,
        residual=residual,
    )
    if canonical_json_bytes(blocker) != canonical_json_bytes(expected):
        raise LayeredSealedValidationError(
            "sealed blocker differs from its default-live scientific rebuild"
        )
    return {
        "ok": False,
        "status": BLOCKED_STATUS,
        "reason": payload["reason"],
        "blocker_sha256": blocker_sha256,
        "validation_job_index": index,
        "job_sha256": job["job_sha256"],
        "layer": layer,
        "topology_ordinal": topology_ordinal,
        "sample_ordinal": sample_ordinal,
        "default_live_blocker_reproduced": True,
        "S_layer_opened": False,
        "scientific_full_numerator_certificate": False,
    }


def verify_sealed_validation(
    batch_manifest_sha256: str,
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    base_spec_path: str | Path = DEFAULT_BASE_SPEC_PATH,
    Q_lift_spec_path: str | Path = DEFAULT_QLIFT_SPEC_PATH,
) -> dict[str, Any]:
    """Default strict verifier: Q lift gate first, then live replay all 208 rows."""

    _require_hash(batch_manifest_sha256, "sealed batch manifest")

    def read_manifest_after_gate(
        cas: SealedValidationCAS,
        frozen_authorization_bytes: bytes,
    ) -> tuple[str, dict[str, Any]]:
        manifest = cas.read(BATCH_MANIFEST_TYPE, batch_manifest_sha256)
        payload = _mapping(manifest["payload"], "sealed batch authorization")
        return (
            _require_hash(
                payload.get("authorization_sha256"),
                "sealed batch authorization",
            ),
            manifest,
        )

    spec, cas, capability, manifest = _gate_and_issue_capability(
        artifact_root=artifact_root,
        spec_path=spec_path,
        base_spec_path=base_spec_path,
        Q_lift_spec_path=Q_lift_spec_path,
        authorization_resolver=read_manifest_after_gate,
    )
    artifact_root = capability.artifact_root
    spec_path = capability.sealed_spec_path
    base_spec_path = capability.base_spec_path
    Q_lift_spec_path = capability.Q_lift_spec_path
    candidate = capability.candidate
    payload = _mapping(manifest["payload"], "sealed batch payload")
    _exact_keys(payload, BATCH_PAYLOAD_KEYS, "sealed batch payload")
    if (
        payload["schema_version"] != 1
        or payload["interface_id"] != "layered-sealed-validation-MBTD-v1"
        or payload["status"] != ALLOWED_STATUS
        or not isinstance(payload["authorization_sha256"], str)
        or payload["Q_lift_manifest_sha256"] != QLIFT_MANIFEST_SHA256
        or payload["Q_lift_clean_replay_sha256"] != QLIFT_CLEAN_REPLAY_SHA256
        or payload["production_batch_manifest_sha256"] != PRODUCTION_BATCH_SHA256
        or payload["candidate_upstream_sha256s"]
        != list(candidate.candidate_upstream_sha256s)
        or payload["candidate_upstream_sha256s_sha256"]
        != canonical_json_hash(list(candidate.candidate_upstream_sha256s))
        or payload["canonical_rational_candidate_sha256"]
        != candidate.candidate_sha256
        or payload["rational_vector_sha256s_sha256"]
        != canonical_json_hash(list(candidate.rational_vector_sha256s))
        or payload["sealed_validation_tasks_sha256"]
        != spec["sealed_schedule"]["base_plan_sealed_validation_tasks_sha256"]
        or payload["job_result_sha256s_sha256"]
        != canonical_json_hash(payload["job_result_sha256s"])
        or len(payload["job_result_sha256s"]) != 8
        or len(set(payload["job_result_sha256s"])) != 8
        or payload["job_count"] != 8
        or payload["scheduled_profile_cell_count"] != 24
        or payload["fresh_sample_group_count"] != 208
        or payload["logical_RHS_evaluation_count"] != 624
        or payload["particular_check_count"] != 624
        or payload["kernel_check_count"] != 43_056
        or payload["D_spin_12_fresh_holdout_group_count"] != 104
        or payload["all_8_jobs_passed"] is not True
        or payload[
            "all_13_MBTD_topologies_per_job_have_two_fresh_sealed_samples"
        ]
        is not True
        or payload["all_particular_and_kernel_residuals_zero"] is not True
        or payload[
            "default_Q_lift_live_replay_completed_before_validation_opened"
        ]
        is not True
        or payload["execution"]
        != {
            "outer_process_workers": 8,
            "child_thread_count": 1,
            "runtime_profile_excluded_from_scientific_hash": True,
        }
        or payload["claim_boundary"] != _claim_boundary()
    ):
        raise LayeredSealedValidationError("sealed batch stored claim changed")
    jobs = list(capability.jobs)
    authorization_sha256 = capability.authorization_sha256
    if payload["authorization_sha256"] != authorization_sha256:
        raise LayeredSealedValidationError("sealed batch authorization changed")
    global _FORK_GATE_CAPABILITY, _FORK_REPLAY_JOB_HASHES
    _FORK_GATE_CAPABILITY = capability
    _FORK_REPLAY_JOB_HASHES = list(payload["job_result_sha256s"])
    arguments = [
        (index, str(artifact_root), str(spec_path), str(base_spec_path))
        for index in range(8)
    ]
    try:
        with ProcessPoolExecutor(
            max_workers=8, mp_context=multiprocessing.get_context("fork")
        ) as executor:
            results = list(executor.map(_worker_replay_job, arguments, chunksize=1))
    finally:
        _FORK_GATE_CAPABILITY = None
        _FORK_REPLAY_JOB_HASHES = None
    results.sort(key=lambda result: result["validation_job_index"])
    expected_payload = {
        **payload,
        "fresh_sample_group_count": sum(r["sample_group_count"] for r in results),
        "logical_RHS_evaluation_count": sum(
            r["logical_RHS_evaluation_count"] for r in results
        ),
        "particular_check_count": sum(r["particular_check_count"] for r in results),
        "kernel_check_count": sum(r["kernel_check_count"] for r in results),
        "bad_point_count": sum(r["bad_point_count"] for r in results),
        "D_spin_12_fresh_holdout_group_count": sum(
            r["D_spin_12_fresh_holdout_group_count"] for r in results
        ),
    }
    if payload != expected_payload:
        raise LayeredSealedValidationError("sealed batch differs from live rebuild")
    if manifest["upstream_hashes"] != sorted(
        {
            *_all_upstreams(spec, authorization_sha256, candidate),
            *payload["job_result_sha256s"],
        }
    ):
        raise LayeredSealedValidationError("sealed batch upstream lineage changed")
    replay_payload = {
        "schema_version": 1,
        "sealed_batch_manifest_sha256": batch_manifest_sha256,
        "authorization_sha256": authorization_sha256,
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_REPLAY_SHA256,
        "canonical_rational_candidate_sha256": candidate.candidate_sha256,
        "candidate_upstream_sha256s_sha256": spec["frozen_upstream"][
            "candidate_upstream_sha256s_sha256"
        ],
        "rational_vector_sha256s_sha256": spec["frozen_upstream"][
            "Q_lift_rational_vector_sha256s_sha256"
        ],
        "default_live_Q_lift_replay_completed_before_sealed_artifact_access": True,
        "live_replayed_job_count": 8,
        "live_replayed_sample_group_count": 208,
        "live_replayed_RHS_evaluation_count": 624,
        "live_replayed_particular_check_count": 624,
        "live_replayed_kernel_check_count": 43_056,
        "all_seed_kinematics_cache_row_target_and_residual_provenance_rebuilt": True,
        "stored_batch_exactly_equal_to_live_scientific_rebuild": True,
        "status": ALLOWED_STATUS,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    replay_artifact = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=cas.spec_hash,
        payload=replay_payload,
        upstream_hashes=[
            batch_manifest_sha256,
            *_all_upstreams(spec, authorization_sha256, candidate),
            *payload["job_result_sha256s"],
        ],
    )
    cas.store(replay_artifact)
    return {
        "ok": True,
        "status": ALLOWED_STATUS,
        "batch_manifest_sha256": batch_manifest_sha256,
        "clean_replay_sha256": replay_artifact["content_hash"],
        "job_count": 8,
        "fresh_sample_group_count": 208,
        "logical_RHS_evaluation_count": 624,
        "particular_check_count": 624,
        "kernel_check_count": 43_056,
        "D_spin_12_fresh_holdout_group_count": 104,
        "bad_point_count": payload["bad_point_count"],
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "ALLOWED_STATUS",
    "BATCH_MANIFEST_TYPE",
    "BLOCKED_STATUS",
    "BLOCKER_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_BASE_SPEC_PATH",
    "DEFAULT_QLIFT_SPEC_PATH",
    "DEFAULT_SPEC_PATH",
    "GROUP_RESULT_TYPE",
    "JOB_RESULT_TYPE",
    "LayeredSealedValidationError",
    "RationalAffineCandidate",
    "SealedValidationCAS",
    "build_sealed_validation",
    "load_sealed_spec",
    "sealed_spec_hash",
    "validate_sealed_spec",
    "verify_sealed_validation",
    "verify_sealed_validation_blocker",
]
