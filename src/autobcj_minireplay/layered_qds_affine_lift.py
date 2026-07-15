"""Strict three-prime Q[D_s] lift of the layered reconstruction batch.

This stage is deliberately downstream of, and separate from, the frozen
reconstruction-only producer.  Its public build and verify entry points first
dependency-close all twelve producer groups by calling the public group replay
entry point in twelve independent worker processes.  Only then may the
canonical RREF affine gauge be compared across profiles and primes.

The output is still an affine family.  Sealed validation primes, the S phase,
known numerator formulae, and benchmark targets are outside this module and
remain unopened.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
from math import gcd
import json
import multiprocessing
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from .rational_reconstruction import (
    RationalReconstructionError,
    chinese_remainder,
    rational_mod,
    rational_reconstruct,
)
from . import layered_full_numerator_production as production


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/layered_qds_affine_lift_5pt.yaml"
DEFAULT_PRODUCTION_SPEC_PATH = (
    ROOT / "specs/layered_full_numerator_production_5pt.yaml"
)

STAGE_ID = "5pt-layered-full-numerator-qds-affine-lift-v1"
ALLOWED_STATUS = "Q_DS_AFFINE_CANONICAL_GAUGE_LIFT_S_PENDING"
BLOCKED_STATUS = "Q_DS_AFFINE_LIFT_BLOCKED"

RATIONAL_VECTOR_TYPE = "LayeredQDsAffineSparseRationalVector"
LIFT_MANIFEST_TYPE = "LayeredQDsAffineLiftManifest"
LIFT_REPLAY_TYPE = "LayeredQDsAffineLiftCleanReplay"
LIFT_BLOCKER_TYPE = "LayeredQDsAffineLiftBlocker"

VECTOR_KINDS = (
    "AFFINE_INTERCEPT",
    "AFFINE_SLOPE",
    "CANONICAL_KERNEL_DIRECTION",
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

VECTOR_PAYLOAD_KEYS = {
    "schema_version",
    "vector_kind",
    "vector_index",
    "free_coordinate_index",
    "coordinate_count",
    "reconstruction_prime_order",
    "CRT_numerator_bound_A",
    "CRT_denominator_bound_B",
    "CRT_modulus_M",
    "sparse_entries",
    "sparse_entries_sha256",
    "nonzero_entry_count",
    "dense_rational_vector_sha256",
    "source_modular_vector_sha256_by_prime",
    "exact_remap_sha256_by_prime",
    "all_coordinates_uniquely_reconstructed_within_bound",
    "exact_remap_to_all_reconstruction_primes_verified",
}

VECTOR_ENTRY_KEYS = {
    "coordinate_index",
    "numerator",
    "denominator",
    "residues_in_reconstruction_prime_order",
    "CRT_residue",
}

MANIFEST_PAYLOAD_KEYS = {
    "schema_version",
    "interface_id",
    "status",
    "production_batch_manifest_sha256",
    "production_stage_spec_sha256",
    "production_source_sha256",
    "parallel_live_closure",
    "schedule_audit",
    "basis_binding",
    "canonical_affine_gauge",
    "modular_affine_evidence",
    "modular_affine_evidence_sha256",
    "rational_reconstruction",
    "claim_boundary",
}

BLOCKER_PAYLOAD_KEYS = {
    "schema_version",
    "status",
    "reason_code",
    "reason_evidence",
    "production_batch_manifest_sha256",
    "production_stage_spec_sha256",
    "twelve_group_live_closure_completed_before_blocker",
    "validation_primes_opened",
    "S_layer_opened",
    "known_numerator_formula_or_benchmark_consumed",
    "scientific_full_numerator_certificate",
}


class LayeredQDsAffineLiftError(ValueError):
    """A spec, provenance, CAS, or strict-replay invariant failed."""


class _ScientificLiftBlocker(Exception):
    def __init__(self, reason_code: str, evidence: Mapping[str, Any]):
        super().__init__(reason_code)
        self.reason_code = reason_code
        self.evidence = dict(evidence)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise LayeredQDsAffineLiftError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise LayeredQDsAffineLiftError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise LayeredQDsAffineLiftError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise LayeredQDsAffineLiftError(
            f"{label} must be a lowercase SHA-256 digest"
        )
    return value


def _source_sha256(relative_path: str) -> str:
    path = ROOT / relative_path
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise LayeredQDsAffineLiftError(f"cannot hash pinned source {path}: {exc}") from exc


def _raw_sha256(path: Path) -> str:
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise LayeredQDsAffineLiftError(f"cannot hash pinned file {path}: {exc}") from exc


def validate_lift_spec(spec: Mapping[str, Any]) -> None:
    """Validate all pre-data bounds, source pins, and hard claim barriers."""

    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "upstream_production",
            "schedule",
            "canonical_affine_gauge",
            "D_spin_affine_reconstruction",
            "bounded_rational_reconstruction",
            "content_addressed_storage",
            "parallel_live_closure",
            "hard_blocks",
            "claim_boundary",
        },
        "Q[D_s] lift StageSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != STAGE_ID:
        raise LayeredQDsAffineLiftError("Q[D_s] lift StageSpec identity changed")

    upstream = _mapping(spec["upstream_production"], "upstream production")
    _exact_keys(
        upstream,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_canonical_sha256",
            "production_module_path",
            "production_module_source_sha256",
            "lift_module_path",
            "lift_module_source_sha256",
            "runner_script_path",
            "runner_script_source_sha256",
            "artifact_dag_module_path",
            "artifact_dag_module_source_sha256",
            "rational_reconstruction_module_path",
            "rational_reconstruction_module_source_sha256",
            "batch_artifact_type",
            "authorized_batch_manifest_sha256",
            "candidate_status",
            "public_group_replay_symbol",
        },
        "upstream production",
    )
    expected_paths = {
        "production_module_path": "src/autobcj_minireplay/layered_full_numerator_production.py",
        "lift_module_path": "src/autobcj_minireplay/layered_qds_affine_lift.py",
        "runner_script_path": "scripts/run_layered_qds_affine_lift.py",
        "artifact_dag_module_path": "src/autobcj_minireplay/artifact_dag.py",
        "rational_reconstruction_module_path": "src/autobcj_minireplay/rational_reconstruction.py",
    }
    expected_hash_fields = {
        "production_module_path": "production_module_source_sha256",
        "lift_module_path": "lift_module_source_sha256",
        "runner_script_path": "runner_script_source_sha256",
        "artifact_dag_module_path": "artifact_dag_module_source_sha256",
        "rational_reconstruction_module_path": "rational_reconstruction_module_source_sha256",
    }
    for path_field, relative_path in expected_paths.items():
        if upstream.get(path_field) != relative_path:
            raise LayeredQDsAffineLiftError(f"{path_field} changed")
        observed = _source_sha256(relative_path)
        if upstream.get(expected_hash_fields[path_field]) != observed:
            raise LayeredQDsAffineLiftError(
                f"live source pin changed for {relative_path}: {observed}"
            )
    if (
        upstream.get("stage_spec_path")
        != "specs/layered_full_numerator_production_5pt.yaml"
        or upstream.get("stage_spec_raw_sha256")
        != _raw_sha256(ROOT / upstream["stage_spec_path"])
        or upstream.get("stage_spec_canonical_sha256")
        != "20538ae50c060b1cf479d8f4a67cf3a3f277e111d328eb758f16b7c94520b7be"
        or upstream.get("production_module_source_sha256")
        != "b588ea9d90bf349f25c014dec29c6cd9688a473b8350b17c30616663dfae4616"
        or upstream.get("batch_artifact_type")
        != production.BATCH_MANIFEST_TYPE
        or upstream.get("authorized_batch_manifest_sha256")
        != "7dc3490963dbb92a35c8ac67572b3a11783ccb4e79e5aa814cd18da38871a98a"
        or upstream.get("candidate_status") != production.ALLOWED_STATUS
        or upstream.get("public_group_replay_symbol")
        != "replay_reconstruction_group"
    ):
        raise LayeredQDsAffineLiftError("frozen production binding changed")
    production_spec = production.load_production_stage_spec(
        ROOT / upstream["stage_spec_path"]
    )
    if (
        production.production_stage_spec_hash(production_spec)
        != upstream["stage_spec_canonical_sha256"]
    ):
        raise LayeredQDsAffineLiftError("production StageSpec canonical hash changed")

    schedule = _mapping(spec["schedule"], "schedule")
    _exact_keys(
        schedule,
        {
            "group_count",
            "logical_cell_count",
            "reconstruction_prime_order",
            "D_loop_order",
            "profile_order_by_D_loop",
            "D_spins_by_D_loop",
            "job_order",
            "prime_role",
            "all_twelve_jobs_required_exactly_once",
        },
        "schedule",
    )
    if (
        schedule["group_count"] != 12
        or schedule["logical_cell_count"] != 36
        or schedule["reconstruction_prime_order"] != [1000033, 1000121, 1100009]
        or schedule["D_loop_order"] != [6, 8]
        or schedule["profile_order_by_D_loop"]
        != {
            "6": ["Dl6-profile-A", "Dl6-profile-B"],
            "8": ["Dl8-profile-A", "Dl8-profile-B"],
        }
        or schedule["D_spins_by_D_loop"]
        != {"6": [6, 8, 10], "8": [8, 10, 12]}
        or schedule["job_order"] != "prime_then_D_loop_then_profile"
        or schedule["prime_role"] != "RECONSTRUCTION"
        or schedule["all_twelve_jobs_required_exactly_once"] is not True
    ):
        raise LayeredQDsAffineLiftError("Q[D_s] reconstruction schedule changed")

    gauge = _mapping(spec["canonical_affine_gauge"], "canonical affine gauge")
    _exact_keys(
        gauge,
        {
            "gauge_id",
            "rule",
            "orbit_coordinate_count",
            "orbit_coordinates_sha256",
            "production_final_pivots_common_across_all_12_groups",
            "particular_free_coordinates_all_zero",
            "kernel_free_coordinate_submatrix_is_ordered_identity",
            "same_prime_four_jobs_have_identical_kernel",
            "cross_prime_pivot_and_free_pattern_identical",
            "arbitrary_RREF_particular_or_kernel_CRT_forbidden",
        },
        "canonical affine gauge",
    )
    if (
        gauge["gauge_id"]
        != "frozen-orbit-order-final-rref-free-zero-unit-kernel-v1"
        or gauge["rule"]
        != "row_reduced_normalized_in_frozen_orbit_coordinate_order"
        or gauge["orbit_coordinate_count"] != 1127
        or gauge["orbit_coordinates_sha256"]
        != "789f05b67ddb8fb33bb215e9c28f9c9c34833af0d1c65c30fb122b948f8e48c3"
        or any(
            gauge[key] is not True
            for key in (
                "production_final_pivots_common_across_all_12_groups",
                "particular_free_coordinates_all_zero",
                "kernel_free_coordinate_submatrix_is_ordered_identity",
                "same_prime_four_jobs_have_identical_kernel",
                "cross_prime_pivot_and_free_pattern_identical",
                "arbitrary_RREF_particular_or_kernel_CRT_forbidden",
            )
        )
    ):
        raise LayeredQDsAffineLiftError("canonical affine gauge contract changed")

    dimension = _mapping(
        spec["D_spin_affine_reconstruction"], "D_spin affine reconstruction"
    )
    _exact_keys(
        dimension,
        {
            "coefficient_domain",
            "maximum_degree",
            "fit_D_spins",
            "required_fourth_point_D_spin",
            "overlap_D_spins",
            "same_affine_vector_required_across_D_loop_and_profiles",
            "second_finite_difference_zero_in_each_of_four_job_triples",
            "exact_resubstitution_at_all_12_cells_per_prime",
            "kernel_is_D_spin_independent",
        },
        "D_spin affine reconstruction",
    )
    if (
        dimension["coefficient_domain"] != "Q[D_spin]"
        or dimension["maximum_degree"] != 1
        or dimension["fit_D_spins"] != [6, 8, 10]
        or dimension["required_fourth_point_D_spin"] != 12
        or dimension["overlap_D_spins"] != [8, 10]
        or any(
            dimension[key] is not True
            for key in (
                "same_affine_vector_required_across_D_loop_and_profiles",
                "second_finite_difference_zero_in_each_of_four_job_triples",
                "exact_resubstitution_at_all_12_cells_per_prime",
                "kernel_is_D_spin_independent",
            )
        )
    ):
        raise LayeredQDsAffineLiftError("affine D_spin contract changed")

    bounded = _mapping(
        spec["bounded_rational_reconstruction"], "bounded rational reconstruction"
    )
    _exact_keys(
        bounded,
        {
            "algorithm",
            "CRT_numerator_bound_A",
            "CRT_denominator_bound_B",
            "CRT_modulus_M",
            "two_A_B",
            "require_M_strictly_greater_than_2AB",
            "bounds_registered_before_batch_access",
            "apply_to_affine_intercept_slope_and_every_canonical_kernel_entry",
            "exact_remap_to_every_reconstruction_prime_and_D_spin_required",
            "failure_status",
        },
        "bounded rational reconstruction",
    )
    expected_modulus = 1000033 * 1000121 * 1100009
    if (
        bounded["algorithm"] != "componentwise_bounded_extended_Euclidean_after_CRT"
        or bounded["CRT_numerator_bound_A"] != 100_000_000
        or bounded["CRT_denominator_bound_B"] != 100_000_000
        or bounded["CRT_modulus_M"] != expected_modulus
        or bounded["two_A_B"] != 20_000_000_000_000_000
        or bounded["CRT_modulus_M"] <= bounded["two_A_B"]
        or any(
            bounded[key] is not True
            for key in (
                "require_M_strictly_greater_than_2AB",
                "bounds_registered_before_batch_access",
                "apply_to_affine_intercept_slope_and_every_canonical_kernel_entry",
                "exact_remap_to_every_reconstruction_prime_and_D_spin_required",
            )
        )
        or bounded["failure_status"] != BLOCKED_STATUS
    ):
        raise LayeredQDsAffineLiftError("bounded rational reconstruction changed")

    storage = _mapping(spec["content_addressed_storage"], "CAS")
    _exact_keys(
        storage,
        {
            "subdirectory",
            "rational_vector_artifact_type",
            "manifest_artifact_type",
            "clean_replay_artifact_type",
            "blocker_artifact_type",
            "sparse_rational_vectors_only",
            "create_once_atomic_hardlink",
        },
        "CAS",
    )
    if storage != {
        "subdirectory": "qds-affine-cas",
        "rational_vector_artifact_type": RATIONAL_VECTOR_TYPE,
        "manifest_artifact_type": LIFT_MANIFEST_TYPE,
        "clean_replay_artifact_type": LIFT_REPLAY_TYPE,
        "blocker_artifact_type": LIFT_BLOCKER_TYPE,
        "sparse_rational_vectors_only": True,
        "create_once_atomic_hardlink": True,
    }:
        raise LayeredQDsAffineLiftError("independent Q[D_s] CAS contract changed")

    closure = _mapping(spec["parallel_live_closure"], "parallel live closure")
    _exact_keys(
        closure,
        {
            "worker_count",
            "child_thread_count",
            "public_group_replay_symbol",
            "strict_batch_structure_checked_before_workers",
            "stored_clean_replay_hashes_must_match_live_results",
            "default_verifier_always_rebuilds_live",
        },
        "parallel live closure",
    )
    if (
        closure["worker_count"] != 12
        or closure["child_thread_count"] != 1
        or closure["public_group_replay_symbol"] != "replay_reconstruction_group"
        or any(
            closure[key] is not True
            for key in (
                "strict_batch_structure_checked_before_workers",
                "stored_clean_replay_hashes_must_match_live_results",
                "default_verifier_always_rebuilds_live",
            )
        )
    ):
        raise LayeredQDsAffineLiftError("parallel live-closure contract changed")

    blocks = _mapping(spec["hard_blocks"], "hard blocks")
    boundary = _mapping(spec["claim_boundary"], "claim boundary")
    required_false = {
        "validation_primes_or_seed_namespaces_accessible": False,
        "sealed_validation_opened": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_accessible": False,
    }
    if blocks != required_false:
        raise LayeredQDsAffineLiftError("validation/S/answer hard blocks changed")
    if boundary != {
        "allowed_status": ALLOWED_STATUS,
        "scientific_full_numerator_certificate": False,
        "sealed_validation_opened": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "remaining_affine_kernel_dimension_may_be_nonzero": True,
    }:
        raise LayeredQDsAffineLiftError("Q[D_s] claim boundary changed")


def load_lift_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    source = Path(path)
    try:
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise LayeredQDsAffineLiftError(f"cannot read Q[D_s] StageSpec: {exc}") from exc
    spec = dict(_mapping(value, "Q[D_s] StageSpec"))
    validate_lift_spec(spec)
    return spec


def lift_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_lift_spec(spec)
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
                raise LayeredQDsAffineLiftError(f"immutable CAS conflict at {path}")
    finally:
        temporary.unlink(missing_ok=True)
    return path


@dataclass(frozen=True, slots=True)
class QDsLiftCAS:
    root: Path
    spec_hash: str

    def store(self, artifact: Mapping[str, Any]) -> Path:
        content_hash = verify_artifact(artifact)
        if artifact["spec_hash"] != self.spec_hash:
            raise LayeredQDsAffineLiftError("cannot store artifact for another StageSpec")
        return _atomic_publish(
            self.root / artifact["artifact_type"] / f"{content_hash}.json", artifact
        )

    def read(self, artifact_type: str, content_hash: str) -> dict[str, Any]:
        _require_hash(content_hash, f"{artifact_type} content hash")
        artifact = read_artifact(
            self.root / artifact_type / f"{content_hash}.json",
            expected_content_hash=content_hash,
        )
        _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
        if artifact["artifact_type"] != artifact_type or artifact["spec_hash"] != self.spec_hash:
            raise LayeredQDsAffineLiftError(f"foreign {artifact_type} artifact")
        return artifact


def _replay_group_worker(
    arguments: tuple[str, str, str],
) -> dict[str, Any]:
    candidate_sha256, artifact_root, production_spec_path = arguments
    os.environ["FLINT_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    return production.replay_reconstruction_group(
        candidate_sha256,
        artifact_root=artifact_root,
        spec_path=production_spec_path,
    )


def _strict_parallel_live_closure(
    batch_manifest_sha256: str,
    *,
    artifact_root: str | Path,
    production_spec_path: str | Path,
) -> dict[str, Any]:
    """Strictly validate the batch, then replay all twelve groups in parallel."""

    root = Path(artifact_root)
    production_spec = production.load_production_stage_spec(production_spec_path)
    production_hash = production.production_stage_spec_hash(production_spec)
    cas = production.ReconstructionCAS(root / "runner-cas", production_hash)
    batch = cas.read(production.BATCH_MANIFEST_TYPE, batch_manifest_sha256)
    stored_results, stored_signatures = production._strict_batch_structure(  # noqa: SLF001
        batch, spec=production_spec
    )
    jobs = production.reconstruction_jobs(production_spec)
    if len(jobs) != 12 or len(stored_results) != 12:
        raise LayeredQDsAffineLiftError("parallel closure requires exactly twelve jobs")
    for index, (job, stored) in enumerate(zip(jobs, stored_results)):
        candidate = cas.read(
            production.GROUP_CANDIDATE_TYPE, stored["candidate_sha256"]
        )
        if (
            job["group_index"] != index
            or candidate["payload"]["job"] != job
            or candidate["payload"]["status"] != production.ALLOWED_STATUS
            or candidate["payload"]["Q_lift_authorized"] is not False
            or candidate["payload"]["sealed_validation_opened"] is not False
            or candidate["payload"]["S_layer_opened"] is not False
            or candidate["payload"][
                "known_numerator_formula_or_benchmark_consumed"
            ]
            is not False
        ):
            raise LayeredQDsAffineLiftError("batch candidate/job hard boundary changed")

    arguments = [
        (
            stored["candidate_sha256"],
            str(root),
            str(production_spec_path),
        )
        for stored in stored_results
    ]
    os.environ["FLINT_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    with ProcessPoolExecutor(
        max_workers=12,
        mp_context=multiprocessing.get_context("fork"),
    ) as executor:
        live_results = list(executor.map(_replay_group_worker, arguments, chunksize=1))
    live_by_candidate = {result["candidate_sha256"]: result for result in live_results}
    if len(live_by_candidate) != 12:
        raise LayeredQDsAffineLiftError("parallel closure did not replay 12 unique candidates")
    ordered_live: list[dict[str, Any]] = []
    for stored in stored_results:
        live = live_by_candidate.get(stored["candidate_sha256"])
        if live is None or any(
            live[key] != stored[key]
            for key in (
                "candidate_sha256",
                "clean_replay_artifact_sha256",
                "status",
                "layer_summaries",
                "final_rank",
                "final_nullity",
            )
        ):
            raise LayeredQDsAffineLiftError(
                "parallel live replay differs from stored batch result"
            )
        ordered_live.append(dict(stored))
    live_signatures = [production._batch_signature(result) for result in ordered_live]  # noqa: SLF001
    if live_signatures != stored_signatures:
        raise LayeredQDsAffineLiftError("parallel live rank/pivot/nullity signature changed")
    return {
        "batch_artifact": batch,
        "production_spec": production_spec,
        "production_spec_sha256": production_hash,
        "production_cas": cas,
        "jobs": jobs,
        "stored_results": [dict(result) for result in stored_results],
        "live_signatures": live_signatures,
    }


def _collect_live_inputs(
    batch_manifest_sha256: str,
    *,
    artifact_root: str | Path,
    production_spec_path: str | Path,
) -> dict[str, Any]:
    closure = _strict_parallel_live_closure(
        batch_manifest_sha256,
        artifact_root=artifact_root,
        production_spec_path=production_spec_path,
    )
    cas = closure["production_cas"]
    groups = []
    for job, stored in zip(closure["jobs"], closure["stored_results"]):
        candidate = cas.read(
            production.GROUP_CANDIDATE_TYPE, stored["candidate_sha256"]
        )
        payload = candidate["payload"]
        particulars, kernel = production._load_vector_manifest(  # noqa: SLF001
            cas,
            payload["final_vector_manifest_sha256"],
            expected_upstream=payload["layer_result_sha256s"][-1],
            job=job,
            layer="FINAL_CROSSCHECK",
        )
        groups.append(
            {
                "group_index": job["group_index"],
                "job": dict(job),
                "candidate_sha256": stored["candidate_sha256"],
                "clean_replay_artifact_sha256": stored[
                    "clean_replay_artifact_sha256"
                ],
                "final_vector_manifest_sha256": payload[
                    "final_vector_manifest_sha256"
                ],
                "final_pivots": list(payload["final_accumulated_pivots"]),
                "final_rank": payload["final_accumulated_rank"],
                "final_nullity": payload["final_shared_kernel_dimension"],
                "particulars": particulars,
                "kernel": kernel,
            }
        )
    builder = production._builder_for_root(  # noqa: SLF001
        closure["production_spec"], Path(artifact_root)
    )
    return {
        "production_spec_sha256": closure["production_spec_sha256"],
        "groups": groups,
        "orbit_coordinate_count": builder.basis["orbit_coordinate_count"],
        "orbit_coordinates_sha256": builder.basis["orbit_coordinates_sha256"],
        "live_signatures": closure["live_signatures"],
    }


def _modular_dense_hash(vector: Sequence[int], prime: int) -> str:
    return canonical_json_hash([int(value) % prime for value in vector])


def _raise_blocker(reason: str, **evidence: Any) -> None:
    raise _ScientificLiftBlocker(reason, evidence)


def _analyse_modular_inputs(
    collected: Mapping[str, Any], spec: Mapping[str, Any]
) -> dict[str, Any]:
    """Authorize the canonical gauge and prove one affine D_s vector per prime."""

    schedule = spec["schedule"]
    gauge_spec = spec["canonical_affine_gauge"]
    groups = list(_sequence(collected.get("groups"), "live groups"))
    if (
        collected.get("production_spec_sha256")
        != spec["upstream_production"]["stage_spec_canonical_sha256"]
        or collected.get("orbit_coordinate_count") != gauge_spec["orbit_coordinate_count"]
        or collected.get("orbit_coordinates_sha256")
        != gauge_spec["orbit_coordinates_sha256"]
    ):
        raise LayeredQDsAffineLiftError("live production/basis binding changed")
    if len(groups) != 12 or [group["group_index"] for group in groups] != list(range(12)):
        raise LayeredQDsAffineLiftError("live input omitted or reordered a group")

    primes = schedule["reconstruction_prime_order"]
    coordinate_count = gauge_spec["orbit_coordinate_count"]
    reference_pivots = list(groups[0]["final_pivots"])
    if (
        len(reference_pivots) != groups[0]["final_rank"]
        or reference_pivots != sorted(set(reference_pivots))
        or any(type(index) is not int or not 0 <= index < coordinate_count for index in reference_pivots)
    ):
        raise LayeredQDsAffineLiftError("invalid canonical pivot list")
    pivot_set = set(reference_pivots)
    free = [index for index in range(coordinate_count) if index not in pivot_set]
    if len(free) != groups[0]["final_nullity"]:
        raise LayeredQDsAffineLiftError("pivot/free/nullity dimension mismatch")

    for group in groups:
        job = _mapping(group["job"], "live job")
        if (
            job.get("prime") not in primes
            or job.get("prime_role") != "RECONSTRUCTION"
            or group["final_pivots"] != reference_pivots
            or group["final_rank"] != len(reference_pivots)
            or group["final_nullity"] != len(free)
        ):
            _raise_blocker(
                "CROSS_JOB_CANONICAL_PIVOT_OR_NULLITY_MISMATCH",
                group_index=group["group_index"],
                observed_prime=job.get("prime"),
                observed_pivots_sha256=canonical_json_hash(group["final_pivots"]),
                expected_pivots_sha256=canonical_json_hash(reference_pivots),
                observed_rank=group["final_rank"],
                observed_nullity=group["final_nullity"],
            )
        particulars = group["particulars"]
        kernel = group["kernel"]
        if len(particulars) != 3 or len(kernel) != len(free):
            raise LayeredQDsAffineLiftError("live affine vectors have wrong dimensions")
        for vector in [*particulars, *kernel]:
            if len(vector) != coordinate_count:
                raise LayeredQDsAffineLiftError("live vector coordinate count changed")
        prime = job["prime"]
        for D_spin, particular in zip(job["D_spins"], particulars):
            bad = next((index for index in free if particular[index] % prime), None)
            if bad is not None:
                _raise_blocker(
                    "PARTICULAR_IS_NOT_FREE_ZERO_CANONICAL_GAUGE",
                    group_index=group["group_index"],
                    D_spin=D_spin,
                    free_coordinate_index=bad,
                )
        for row, vector in enumerate(kernel):
            for column, free_index in enumerate(free):
                expected = 1 if row == column else 0
                if vector[free_index] % prime != expected:
                    _raise_blocker(
                        "KERNEL_FREE_SUBMATRIX_IS_NOT_ORDERED_IDENTITY",
                        group_index=group["group_index"],
                        kernel_direction=row,
                        free_coordinate_index=free_index,
                        expected=expected,
                    )

    evidence = []
    intercepts_by_prime: list[list[int]] = []
    slopes_by_prime: list[list[int]] = []
    kernels_by_prime: list[list[list[int]]] = []
    source_hashes = {
        "intercept": [],
        "slope": [],
        "kernel": [],
    }
    for prime in primes:
        prime_groups = [group for group in groups if group["job"]["prime"] == prime]
        if len(prime_groups) != 4:
            raise LayeredQDsAffineLiftError("each prime must have exactly four jobs")
        reference_kernel = prime_groups[0]["kernel"]
        if any(group["kernel"] != reference_kernel for group in prime_groups[1:]):
            _raise_blocker(
                "SAME_PRIME_PROFILE_OR_D_LOOP_KERNEL_MISMATCH",
                prime=prime,
                kernel_matrix_sha256_by_group=[
                    {
                        "group_index": group["group_index"],
                        "sha256": canonical_json_hash(group["kernel"]),
                    }
                    for group in prime_groups
                ],
            )

        cells = []
        values_by_D_spin: dict[int, list[tuple[int, list[int]]]] = {}
        second_difference_count = 0
        for group in prime_groups:
            spins = group["job"]["D_spins"]
            particulars = group["particulars"]
            second = [
                (particulars[0][index] - 2 * particulars[1][index] + particulars[2][index])
                % prime
                for index in range(coordinate_count)
            ]
            if any(second):
                _raise_blocker(
                    "NON_AFFINE_D_SPIN_SECOND_DIFFERENCE",
                    prime=prime,
                    group_index=group["group_index"],
                    residual_sha256=canonical_json_hash(second),
                    nonzero_residual_count=sum(bool(value) for value in second),
                )
            second_difference_count += coordinate_count
            for D_spin, vector in zip(spins, particulars):
                values_by_D_spin.setdefault(D_spin, []).append(
                    (group["group_index"], vector)
                )
                cells.append(
                    {
                        "group_index": group["group_index"],
                        "D_loop": group["job"]["D_loop"],
                        "profile_id": group["job"]["profile_id"],
                        "D_spin": D_spin,
                        "particular_vector_sha256": _modular_dense_hash(vector, prime),
                    }
                )
        if len(cells) != 12 or sorted(values_by_D_spin) != [6, 8, 10, 12]:
            raise LayeredQDsAffineLiftError("per-prime 12-cell coverage changed")
        common: dict[int, list[int]] = {}
        for D_spin, records in values_by_D_spin.items():
            reference = records[0][1]
            if any(vector != reference for _, vector in records[1:]):
                _raise_blocker(
                    "CROSS_PROFILE_OR_D_LOOP_D_SPIN_VALUE_MISMATCH",
                    prime=prime,
                    D_spin=D_spin,
                    vector_sha256_by_group=[
                        {
                            "group_index": group_index,
                            "sha256": _modular_dense_hash(vector, prime),
                        }
                        for group_index, vector in records
                    ],
                )
            common[D_spin] = reference
        inverse_two = pow(2, -1, prime)
        slope = [
            (value8 - value6) * inverse_two % prime
            for value6, value8 in zip(common[6], common[8])
        ]
        intercept = [
            (value6 - 6 * value_slope) % prime
            for value6, value_slope in zip(common[6], slope)
        ]
        residual_count = 0
        for group in prime_groups:
            for D_spin, vector in zip(group["job"]["D_spins"], group["particulars"]):
                remap = [
                    (value_intercept + D_spin * value_slope) % prime
                    for value_intercept, value_slope in zip(intercept, slope)
                ]
                residual_count += coordinate_count
                if remap != vector:
                    _raise_blocker(
                        "COMMON_AFFINE_D_SPIN_REMAP_FAILED",
                        prime=prime,
                        group_index=group["group_index"],
                        D_spin=D_spin,
                        expected_sha256=_modular_dense_hash(vector, prime),
                        observed_sha256=_modular_dense_hash(remap, prime),
                    )
        intercept_hash = _modular_dense_hash(intercept, prime)
        slope_hash = _modular_dense_hash(slope, prime)
        kernel_hashes = [
            _modular_dense_hash(vector, prime) for vector in reference_kernel
        ]
        evidence.append(
            {
                "prime": prime,
                "group_indices": [group["group_index"] for group in prime_groups],
                "candidate_sha256s": [
                    group["candidate_sha256"] for group in prime_groups
                ],
                "final_vector_manifest_sha256s": [
                    group["final_vector_manifest_sha256"] for group in prime_groups
                ],
                "cell_records": cells,
                "cell_records_sha256": canonical_json_hash(cells),
                "cell_count": 12,
                "overlap_D_spin_8_10_exact_agreement": True,
                "four_job_second_difference_coordinate_check_count": second_difference_count,
                "all_second_differences_zero": True,
                "common_affine_remap_coordinate_check_count": residual_count,
                "all_12_cells_equal_one_common_affine_D_spin_vector": True,
                "canonical_kernel_matrix_sha256": canonical_json_hash(reference_kernel),
                "same_prime_four_jobs_have_identical_kernel": True,
                "affine_intercept_mod_prime_sha256": intercept_hash,
                "affine_slope_mod_prime_sha256": slope_hash,
                "canonical_kernel_vector_mod_prime_sha256s": kernel_hashes,
            }
        )
        intercepts_by_prime.append(intercept)
        slopes_by_prime.append(slope)
        kernels_by_prime.append(reference_kernel)
        source_hashes["intercept"].append(intercept_hash)
        source_hashes["slope"].append(slope_hash)
        source_hashes["kernel"].append(kernel_hashes)

    return {
        "coordinate_count": coordinate_count,
        "pivots": reference_pivots,
        "free_coordinates": free,
        "intercepts_by_prime": intercepts_by_prime,
        "slopes_by_prime": slopes_by_prime,
        "kernels_by_prime": kernels_by_prime,
        "source_modular_hashes": source_hashes,
        "modular_evidence": evidence,
    }


def _reconstruct_dense_rational_vector(
    modular_vectors: Sequence[Sequence[int]],
    *,
    primes: Sequence[int],
    A: int,
    B: int,
    vector_kind: str,
    vector_index: int,
) -> tuple[list[tuple[int, int]], list[dict[str, Any]]]:
    coordinate_count = len(modular_vectors[0])
    dense: list[tuple[int, int]] = []
    sparse: list[dict[str, Any]] = []
    for coordinate_index in range(coordinate_count):
        residues = [
            int(vector[coordinate_index]) % prime
            for vector, prime in zip(modular_vectors, primes)
        ]
        combined, modulus = chinese_remainder(residues, primes)
        try:
            numerator, denominator = rational_reconstruct(
                combined,
                modulus,
                numerator_bound=A,
                denominator_bound=B,
            )
        except RationalReconstructionError as exc:
            _raise_blocker(
                "BOUNDED_RATIONAL_RECONSTRUCTION_FAILED",
                vector_kind=vector_kind,
                vector_index=vector_index,
                coordinate_index=coordinate_index,
                residues_in_reconstruction_prime_order=residues,
                CRT_residue=combined,
                CRT_modulus=modulus,
                numerator_bound_A=A,
                denominator_bound_B=B,
                failure=str(exc),
            )
        dense.append((numerator, denominator))
        if numerator:
            sparse.append(
                {
                    "coordinate_index": coordinate_index,
                    "numerator": numerator,
                    "denominator": denominator,
                    "residues_in_reconstruction_prime_order": residues,
                    "CRT_residue": combined,
                }
            )
    return dense, sparse


def _publish_rational_vector(
    *,
    cas: QDsLiftCAS,
    spec: Mapping[str, Any],
    batch_manifest_sha256: str,
    candidate_sha256s: Sequence[str],
    vector_kind: str,
    vector_index: int,
    free_coordinate_index: int | None,
    modular_vectors: Sequence[Sequence[int]],
    source_modular_hashes: Sequence[str],
) -> tuple[str, dict[str, int]]:
    bounded = spec["bounded_rational_reconstruction"]
    primes = spec["schedule"]["reconstruction_prime_order"]
    A = bounded["CRT_numerator_bound_A"]
    B = bounded["CRT_denominator_bound_B"]
    dense, sparse = _reconstruct_dense_rational_vector(
        modular_vectors,
        primes=primes,
        A=A,
        B=B,
        vector_kind=vector_kind,
        vector_index=vector_index,
    )
    remap_hashes = {}
    for prime, expected in zip(primes, modular_vectors):
        remap = [rational_mod(a, b, prime) for a, b in dense]
        if remap != [int(value) % prime for value in expected]:
            raise LayeredQDsAffineLiftError("rational vector exact remap failed")
        remap_hashes[str(prime)] = canonical_json_hash(remap)
    payload = {
        "schema_version": 1,
        "vector_kind": vector_kind,
        "vector_index": vector_index,
        "free_coordinate_index": free_coordinate_index,
        "coordinate_count": len(dense),
        "reconstruction_prime_order": list(primes),
        "CRT_numerator_bound_A": A,
        "CRT_denominator_bound_B": B,
        "CRT_modulus_M": bounded["CRT_modulus_M"],
        "sparse_entries": sparse,
        "sparse_entries_sha256": canonical_json_hash(sparse),
        "nonzero_entry_count": len(sparse),
        "dense_rational_vector_sha256": canonical_json_hash(
            [[numerator, denominator] for numerator, denominator in dense]
        ),
        "source_modular_vector_sha256_by_prime": {
            str(prime): digest for prime, digest in zip(primes, source_modular_hashes)
        },
        "exact_remap_sha256_by_prime": remap_hashes,
        "all_coordinates_uniquely_reconstructed_within_bound": True,
        "exact_remap_to_all_reconstruction_primes_verified": True,
    }
    artifact = make_artifact(
        artifact_type=RATIONAL_VECTOR_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[batch_manifest_sha256, *candidate_sha256s],
    )
    cas.store(artifact)
    return artifact["content_hash"], {
        "maximum_absolute_numerator": max(abs(a) for a, _ in dense),
        "maximum_denominator": max(b for _, b in dense),
        "nonzero_entry_count": len(sparse),
    }


def _strict_load_rational_vector(
    *,
    cas: QDsLiftCAS,
    content_hash: str,
    spec: Mapping[str, Any],
    batch_manifest_sha256: str,
    candidate_sha256s: Sequence[str],
    vector_kind: str,
    vector_index: int,
    free_coordinate_index: int | None,
    modular_vectors: Sequence[Sequence[int]],
    source_modular_hashes: Sequence[str],
) -> tuple[list[tuple[int, int]], dict[str, int]]:
    artifact = cas.read(RATIONAL_VECTOR_TYPE, content_hash)
    payload = _mapping(artifact["payload"], "rational vector payload")
    _exact_keys(payload, VECTOR_PAYLOAD_KEYS, "rational vector payload")
    bounded = spec["bounded_rational_reconstruction"]
    primes = spec["schedule"]["reconstruction_prime_order"]
    coordinate_count = spec["canonical_affine_gauge"]["orbit_coordinate_count"]
    entries = list(_sequence(payload["sparse_entries"], "rational sparse entries"))
    if (
        artifact["upstream_hashes"]
        != sorted({batch_manifest_sha256, *candidate_sha256s})
        or payload["schema_version"] != 1
        or payload["vector_kind"] != vector_kind
        or payload["vector_index"] != vector_index
        or payload["free_coordinate_index"] != free_coordinate_index
        or payload["coordinate_count"] != coordinate_count
        or payload["reconstruction_prime_order"] != primes
        or payload["CRT_numerator_bound_A"]
        != bounded["CRT_numerator_bound_A"]
        or payload["CRT_denominator_bound_B"]
        != bounded["CRT_denominator_bound_B"]
        or payload["CRT_modulus_M"] != bounded["CRT_modulus_M"]
        or payload["sparse_entries_sha256"] != canonical_json_hash(entries)
        or payload["nonzero_entry_count"] != len(entries)
        or payload["source_modular_vector_sha256_by_prime"]
        != {str(prime): digest for prime, digest in zip(primes, source_modular_hashes)}
        or payload["all_coordinates_uniquely_reconstructed_within_bound"] is not True
        or payload["exact_remap_to_all_reconstruction_primes_verified"] is not True
    ):
        raise LayeredQDsAffineLiftError("rational vector binding changed")

    dense = [(0, 1) for _ in range(coordinate_count)]
    previous = -1
    for raw_entry in entries:
        entry = _mapping(raw_entry, "rational sparse entry")
        _exact_keys(entry, VECTOR_ENTRY_KEYS, "rational sparse entry")
        index = entry["coordinate_index"]
        numerator = entry["numerator"]
        denominator = entry["denominator"]
        residues = entry["residues_in_reconstruction_prime_order"]
        if (
            type(index) is not int
            or not previous < index < coordinate_count
            or type(numerator) is not int
            or numerator == 0
            or abs(numerator) > bounded["CRT_numerator_bound_A"]
            or type(denominator) is not int
            or not 0 < denominator <= bounded["CRT_denominator_bound_B"]
            or gcd(abs(numerator), denominator) != 1
            or not isinstance(residues, list)
            or len(residues) != 3
            or any(type(value) is not int for value in residues)
            or type(entry["CRT_residue"]) is not int
        ):
            raise LayeredQDsAffineLiftError("rational sparse entry changed")
        expected_residues = [
            int(vector[index]) % prime
            for vector, prime in zip(modular_vectors, primes)
        ]
        combined, modulus = chinese_remainder(expected_residues, primes)
        rebuilt = rational_reconstruct(
            combined,
            modulus,
            numerator_bound=bounded["CRT_numerator_bound_A"],
            denominator_bound=bounded["CRT_denominator_bound_B"],
        )
        if (
            residues != expected_residues
            or entry["CRT_residue"] != combined
            or rebuilt != (numerator, denominator)
        ):
            raise LayeredQDsAffineLiftError(
                "rational sparse entry differs from live CRT reconstruction"
            )
        dense[index] = rebuilt
        previous = index

    for index, pair in enumerate(dense):
        expected_residues = [
            int(vector[index]) % prime
            for vector, prime in zip(modular_vectors, primes)
        ]
        if pair == (0, 1) and any(expected_residues):
            raise LayeredQDsAffineLiftError("nonzero live CRT coordinate was omitted")
    dense_hash = canonical_json_hash([[a, b] for a, b in dense])
    remap_hashes = {}
    for prime, expected in zip(primes, modular_vectors):
        remap = [rational_mod(a, b, prime) for a, b in dense]
        if remap != [int(value) % prime for value in expected]:
            raise LayeredQDsAffineLiftError("stored rational vector fails live remap")
        remap_hashes[str(prime)] = canonical_json_hash(remap)
    if (
        payload["dense_rational_vector_sha256"] != dense_hash
        or payload["exact_remap_sha256_by_prime"] != remap_hashes
    ):
        raise LayeredQDsAffineLiftError("rational dense/remap commitment changed")
    return dense, {
        "maximum_absolute_numerator": max(abs(a) for a, _ in dense),
        "maximum_denominator": max(b for _, b in dense),
        "nonzero_entry_count": len(entries),
    }


def _schedule_audit(collected: Mapping[str, Any]) -> dict[str, Any]:
    groups = collected["groups"]
    records = [
        {
            "group_index": group["group_index"],
            "job": group["job"],
            "candidate_sha256": group["candidate_sha256"],
            "clean_replay_artifact_sha256": group[
                "clean_replay_artifact_sha256"
            ],
            "final_vector_manifest_sha256": group[
                "final_vector_manifest_sha256"
            ],
        }
        for group in groups
    ]
    return {
        "group_count": len(records),
        "logical_cell_count": sum(len(record["job"]["D_spins"]) for record in records),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "all_12_unique_reconstruction_jobs_dependency_closed": True,
    }


def _parallel_closure_payload(collected: Mapping[str, Any]) -> dict[str, Any]:
    groups = collected["groups"]
    signatures = collected["live_signatures"]
    return {
        "worker_count": 12,
        "child_thread_count": 1,
        "public_group_replay_symbol": "replay_reconstruction_group",
        "candidate_sha256s": [group["candidate_sha256"] for group in groups],
        "clean_replay_artifact_sha256s": [
            group["clean_replay_artifact_sha256"] for group in groups
        ],
        "live_rank_pivot_nullity_signatures": signatures,
        "live_rank_pivot_nullity_signatures_sha256": canonical_json_hash(signatures),
        "strict_batch_structure_checked_before_workers": True,
        "stored_clean_replay_hashes_equal_parallel_live_results": True,
        "all_12_public_group_replays_completed": True,
    }


def _claim_boundary() -> dict[str, Any]:
    return {
        "Q_D_spin_affine_lift_complete_in_canonical_gauge": True,
        "remaining_affine_kernel_dimension_may_be_nonzero": True,
        "sealed_validation_opened": False,
        "validation_primes_or_seed_namespaces_consumed": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }


def _build_manifest_payload(
    *,
    spec: Mapping[str, Any],
    batch_manifest_sha256: str,
    collected: Mapping[str, Any],
    analysis: Mapping[str, Any],
    intercept_hash: str,
    slope_hash: str,
    kernel_hashes: Sequence[str],
    vector_metrics: Sequence[Mapping[str, int]],
) -> dict[str, Any]:
    bounded = spec["bounded_rational_reconstruction"]
    pivots = analysis["pivots"]
    free = analysis["free_coordinates"]
    rational = {
        "algorithm": bounded["algorithm"],
        "reconstruction_prime_order": spec["schedule"]["reconstruction_prime_order"],
        "CRT_numerator_bound_A": bounded["CRT_numerator_bound_A"],
        "CRT_denominator_bound_B": bounded["CRT_denominator_bound_B"],
        "CRT_modulus_M": bounded["CRT_modulus_M"],
        "two_A_B": bounded["two_A_B"],
        "M_strictly_greater_than_2AB": True,
        "affine_intercept_vector_sha256": intercept_hash,
        "affine_slope_vector_sha256": slope_hash,
        "canonical_kernel_vector_sha256s": list(kernel_hashes),
        "rational_vector_count": 2 + len(kernel_hashes),
        "rational_coordinate_reconstruction_count": (2 + len(kernel_hashes))
        * analysis["coordinate_count"],
        "total_sparse_nonzero_entry_count": sum(
            metric["nonzero_entry_count"] for metric in vector_metrics
        ),
        "maximum_observed_absolute_numerator": max(
            metric["maximum_absolute_numerator"] for metric in vector_metrics
        ),
        "maximum_observed_denominator": max(
            metric["maximum_denominator"] for metric in vector_metrics
        ),
        "all_affine_and_kernel_entries_uniquely_reconstructed": True,
        "all_rational_vectors_exactly_remap_to_three_reconstruction_primes": True,
        "all_rational_affine_vectors_exactly_remap_to_all_36_D_spin_cells": True,
    }
    return {
        "schema_version": 1,
        "interface_id": "layered-qds-affine-canonical-gauge-lift-v1",
        "status": ALLOWED_STATUS,
        "production_batch_manifest_sha256": batch_manifest_sha256,
        "production_stage_spec_sha256": collected["production_spec_sha256"],
        "production_source_sha256": spec["upstream_production"][
            "production_module_source_sha256"
        ],
        "parallel_live_closure": _parallel_closure_payload(collected),
        "schedule_audit": _schedule_audit(collected),
        "basis_binding": {
            "orbit_coordinate_count": analysis["coordinate_count"],
            "orbit_coordinates_sha256": collected["orbit_coordinates_sha256"],
        },
        "canonical_affine_gauge": {
            "gauge_id": spec["canonical_affine_gauge"]["gauge_id"],
            "rule": spec["canonical_affine_gauge"]["rule"],
            "rank": len(pivots),
            "nullity": len(free),
            "pivots": pivots,
            "pivots_sha256": canonical_json_hash(pivots),
            "free_coordinates": free,
            "free_coordinates_sha256": canonical_json_hash(free),
            "all_12_particulars_have_zero_free_coordinates": True,
            "all_12_kernel_free_submatrices_are_ordered_identity": True,
            "same_prime_four_jobs_have_identical_kernel": True,
            "kernel_is_D_spin_independent": True,
        },
        "modular_affine_evidence": analysis["modular_evidence"],
        "modular_affine_evidence_sha256": canonical_json_hash(
            analysis["modular_evidence"]
        ),
        "rational_reconstruction": rational,
        "claim_boundary": _claim_boundary(),
    }


def _publish_blocker(
    *,
    cas: QDsLiftCAS,
    spec: Mapping[str, Any],
    batch_manifest_sha256: str,
    collected: Mapping[str, Any],
    blocker: _ScientificLiftBlocker,
) -> dict[str, Any]:
    candidate_hashes = [group["candidate_sha256"] for group in collected["groups"]]
    replay_hashes = [
        group["clean_replay_artifact_sha256"] for group in collected["groups"]
    ]
    payload = {
        "schema_version": 1,
        "status": BLOCKED_STATUS,
        "reason_code": blocker.reason_code,
        "reason_evidence": blocker.evidence,
        "production_batch_manifest_sha256": batch_manifest_sha256,
        "production_stage_spec_sha256": collected["production_spec_sha256"],
        "twelve_group_live_closure_completed_before_blocker": True,
        "validation_primes_opened": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    artifact = make_artifact(
        artifact_type=LIFT_BLOCKER_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[
            batch_manifest_sha256,
            *candidate_hashes,
            *replay_hashes,
        ],
    )
    cas.store(artifact)
    return {
        "status": BLOCKED_STATUS,
        "blocker_sha256": artifact["content_hash"],
        "reason_code": blocker.reason_code,
    }


def build_qds_affine_lift(
    batch_manifest_sha256: str,
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    production_spec_path: str | Path = DEFAULT_PRODUCTION_SPEC_PATH,
) -> dict[str, Any]:
    """Build the bounded canonical-gauge Q[D_s] lift from one final batch."""

    _require_hash(batch_manifest_sha256, "production batch manifest")
    spec = load_lift_spec(spec_path)
    if (
        batch_manifest_sha256
        != spec["upstream_production"]["authorized_batch_manifest_sha256"]
    ):
        raise LayeredQDsAffineLiftError(
            "only the pre-registered final production batch may enter Q[D_s] lift"
        )
    cas = QDsLiftCAS(
        Path(artifact_root) / spec["content_addressed_storage"]["subdirectory"],
        lift_spec_hash(spec),
    )
    collected = _collect_live_inputs(
        batch_manifest_sha256,
        artifact_root=artifact_root,
        production_spec_path=production_spec_path,
    )
    try:
        analysis = _analyse_modular_inputs(collected, spec)
        groups = collected["groups"]
        candidates = [group["candidate_sha256"] for group in groups]
        hashes: list[str] = []
        metrics: list[dict[str, int]] = []
        intercept_hash, intercept_metrics = _publish_rational_vector(
            cas=cas,
            spec=spec,
            batch_manifest_sha256=batch_manifest_sha256,
            candidate_sha256s=candidates,
            vector_kind="AFFINE_INTERCEPT",
            vector_index=0,
            free_coordinate_index=None,
            modular_vectors=analysis["intercepts_by_prime"],
            source_modular_hashes=analysis["source_modular_hashes"]["intercept"],
        )
        hashes.append(intercept_hash)
        metrics.append(intercept_metrics)
        slope_hash, slope_metrics = _publish_rational_vector(
            cas=cas,
            spec=spec,
            batch_manifest_sha256=batch_manifest_sha256,
            candidate_sha256s=candidates,
            vector_kind="AFFINE_SLOPE",
            vector_index=0,
            free_coordinate_index=None,
            modular_vectors=analysis["slopes_by_prime"],
            source_modular_hashes=analysis["source_modular_hashes"]["slope"],
        )
        hashes.append(slope_hash)
        metrics.append(slope_metrics)
        kernel_hashes = []
        for index, free_coordinate in enumerate(analysis["free_coordinates"]):
            modular_vectors = [
                kernel[index] for kernel in analysis["kernels_by_prime"]
            ]
            vector_hash, vector_metrics = _publish_rational_vector(
                cas=cas,
                spec=spec,
                batch_manifest_sha256=batch_manifest_sha256,
                candidate_sha256s=candidates,
                vector_kind="CANONICAL_KERNEL_DIRECTION",
                vector_index=index,
                free_coordinate_index=free_coordinate,
                modular_vectors=modular_vectors,
                source_modular_hashes=[
                    hashes_for_prime[index]
                    for hashes_for_prime in analysis["source_modular_hashes"]["kernel"]
                ],
            )
            kernel_hashes.append(vector_hash)
            hashes.append(vector_hash)
            metrics.append(vector_metrics)
    except _ScientificLiftBlocker as blocker:
        return _publish_blocker(
            cas=cas,
            spec=spec,
            batch_manifest_sha256=batch_manifest_sha256,
            collected=collected,
            blocker=blocker,
        )

    payload = _build_manifest_payload(
        spec=spec,
        batch_manifest_sha256=batch_manifest_sha256,
        collected=collected,
        analysis=analysis,
        intercept_hash=intercept_hash,
        slope_hash=slope_hash,
        kernel_hashes=kernel_hashes,
        vector_metrics=metrics,
    )
    replay_hashes = [
        group["clean_replay_artifact_sha256"] for group in collected["groups"]
    ]
    artifact = make_artifact(
        artifact_type=LIFT_MANIFEST_TYPE,
        spec_hash=cas.spec_hash,
        payload=payload,
        upstream_hashes=[
            batch_manifest_sha256,
            *candidates,
            *replay_hashes,
            *hashes,
        ],
    )
    cas.store(artifact)
    return {
        "status": ALLOWED_STATUS,
        "lift_manifest_sha256": artifact["content_hash"],
        "production_batch_manifest_sha256": batch_manifest_sha256,
        "rank": len(analysis["pivots"]),
        "nullity": len(analysis["free_coordinates"]),
        "scientific_full_numerator_certificate": False,
    }


def _strict_manifest_payload(payload: Mapping[str, Any], spec: Mapping[str, Any]) -> None:
    _exact_keys(payload, MANIFEST_PAYLOAD_KEYS, "Q[D_s] lift manifest payload")
    boundary = _mapping(payload["claim_boundary"], "claim boundary")
    rational = _mapping(payload["rational_reconstruction"], "rational reconstruction")
    closure = _mapping(payload["parallel_live_closure"], "parallel live closure")
    schedule = _mapping(payload["schedule_audit"], "schedule audit")
    basis = _mapping(payload["basis_binding"], "basis binding")
    gauge = _mapping(payload["canonical_affine_gauge"], "canonical gauge")
    if (
        payload["schema_version"] != 1
        or payload["interface_id"]
        != "layered-qds-affine-canonical-gauge-lift-v1"
        or payload["status"] != ALLOWED_STATUS
        or payload["production_stage_spec_sha256"]
        != spec["upstream_production"]["stage_spec_canonical_sha256"]
        or payload["production_source_sha256"]
        != spec["upstream_production"]["production_module_source_sha256"]
        or payload["modular_affine_evidence_sha256"]
        != canonical_json_hash(payload["modular_affine_evidence"])
        or boundary != _claim_boundary()
        or closure.get("worker_count") != 12
        or closure.get("child_thread_count") != 1
        or closure.get("public_group_replay_symbol")
        != "replay_reconstruction_group"
        or closure.get("all_12_public_group_replays_completed") is not True
        or closure.get("strict_batch_structure_checked_before_workers") is not True
        or closure.get("stored_clean_replay_hashes_equal_parallel_live_results")
        is not True
        or schedule.get("group_count") != 12
        or schedule.get("logical_cell_count") != 36
        or schedule.get("all_12_unique_reconstruction_jobs_dependency_closed")
        is not True
        or schedule.get("records_sha256")
        != canonical_json_hash(schedule.get("records"))
        or basis
        != {
            "orbit_coordinate_count": spec["canonical_affine_gauge"][
                "orbit_coordinate_count"
            ],
            "orbit_coordinates_sha256": spec["canonical_affine_gauge"][
                "orbit_coordinates_sha256"
            ],
        }
        or gauge.get("gauge_id") != spec["canonical_affine_gauge"]["gauge_id"]
        or gauge.get("rule") != spec["canonical_affine_gauge"]["rule"]
        or gauge.get("pivots_sha256") != canonical_json_hash(gauge.get("pivots"))
        or gauge.get("free_coordinates_sha256")
        != canonical_json_hash(gauge.get("free_coordinates"))
        or any(
            gauge.get(key) is not True
            for key in (
                "all_12_particulars_have_zero_free_coordinates",
                "all_12_kernel_free_submatrices_are_ordered_identity",
                "same_prime_four_jobs_have_identical_kernel",
                "kernel_is_D_spin_independent",
            )
        )
        or rational.get("algorithm")
        != spec["bounded_rational_reconstruction"]["algorithm"]
        or rational.get("CRT_numerator_bound_A") != 100_000_000
        or rational.get("CRT_denominator_bound_B") != 100_000_000
        or rational.get("CRT_modulus_M") != 1_100_178_405_778_335_937
        or rational.get("two_A_B") != 20_000_000_000_000_000
        or rational.get("M_strictly_greater_than_2AB") is not True
        or rational.get("all_affine_and_kernel_entries_uniquely_reconstructed")
        is not True
        or rational.get(
            "all_rational_vectors_exactly_remap_to_three_reconstruction_primes"
        )
        is not True
        or rational.get(
            "all_rational_affine_vectors_exactly_remap_to_all_36_D_spin_cells"
        )
        is not True
    ):
        raise LayeredQDsAffineLiftError("Q[D_s] manifest claim or structure changed")


def verify_qds_affine_lift(
    lift_manifest_sha256: str,
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    production_spec_path: str | Path = DEFAULT_PRODUCTION_SPEC_PATH,
) -> dict[str, Any]:
    """Default strict verifier: always rebuild all twelve producer groups live."""

    _require_hash(lift_manifest_sha256, "Q[D_s] lift manifest")
    spec = load_lift_spec(spec_path)
    cas = QDsLiftCAS(
        Path(artifact_root) / spec["content_addressed_storage"]["subdirectory"],
        lift_spec_hash(spec),
    )
    manifest = cas.read(LIFT_MANIFEST_TYPE, lift_manifest_sha256)
    payload = _mapping(manifest["payload"], "Q[D_s] manifest payload")
    _strict_manifest_payload(payload, spec)
    batch_hash = payload["production_batch_manifest_sha256"]
    _require_hash(batch_hash, "production batch manifest")
    if batch_hash != spec["upstream_production"]["authorized_batch_manifest_sha256"]:
        raise LayeredQDsAffineLiftError("manifest binds a non-authorized production batch")

    # This call is intentionally unconditional and precedes trust in every
    # derived modular/rational claim in the stored manifest.
    collected = _collect_live_inputs(
        batch_hash,
        artifact_root=artifact_root,
        production_spec_path=production_spec_path,
    )
    try:
        analysis = _analyse_modular_inputs(collected, spec)
    except _ScientificLiftBlocker as blocker:
        raise LayeredQDsAffineLiftError(
            f"stored successful lift is now scientifically blocked: {blocker.reason_code}"
        ) from blocker

    rational = payload["rational_reconstruction"]
    candidates = [group["candidate_sha256"] for group in collected["groups"]]
    vector_hashes = [
        rational["affine_intercept_vector_sha256"],
        rational["affine_slope_vector_sha256"],
        *rational["canonical_kernel_vector_sha256s"],
    ]
    if (
        len(rational["canonical_kernel_vector_sha256s"])
        != len(analysis["free_coordinates"])
        or len(set(vector_hashes)) != len(vector_hashes)
    ):
        raise LayeredQDsAffineLiftError("rational vector manifest coverage changed")

    metrics = []
    _, metric = _strict_load_rational_vector(
        cas=cas,
        content_hash=vector_hashes[0],
        spec=spec,
        batch_manifest_sha256=batch_hash,
        candidate_sha256s=candidates,
        vector_kind="AFFINE_INTERCEPT",
        vector_index=0,
        free_coordinate_index=None,
        modular_vectors=analysis["intercepts_by_prime"],
        source_modular_hashes=analysis["source_modular_hashes"]["intercept"],
    )
    metrics.append(metric)
    _, metric = _strict_load_rational_vector(
        cas=cas,
        content_hash=vector_hashes[1],
        spec=spec,
        batch_manifest_sha256=batch_hash,
        candidate_sha256s=candidates,
        vector_kind="AFFINE_SLOPE",
        vector_index=0,
        free_coordinate_index=None,
        modular_vectors=analysis["slopes_by_prime"],
        source_modular_hashes=analysis["source_modular_hashes"]["slope"],
    )
    metrics.append(metric)
    for index, (content_hash, free_coordinate) in enumerate(
        zip(vector_hashes[2:], analysis["free_coordinates"])
    ):
        _, metric = _strict_load_rational_vector(
            cas=cas,
            content_hash=content_hash,
            spec=spec,
            batch_manifest_sha256=batch_hash,
            candidate_sha256s=candidates,
            vector_kind="CANONICAL_KERNEL_DIRECTION",
            vector_index=index,
            free_coordinate_index=free_coordinate,
            modular_vectors=[
                kernel[index] for kernel in analysis["kernels_by_prime"]
            ],
            source_modular_hashes=[
                values[index]
                for values in analysis["source_modular_hashes"]["kernel"]
            ],
        )
        metrics.append(metric)

    expected_payload = _build_manifest_payload(
        spec=spec,
        batch_manifest_sha256=batch_hash,
        collected=collected,
        analysis=analysis,
        intercept_hash=vector_hashes[0],
        slope_hash=vector_hashes[1],
        kernel_hashes=vector_hashes[2:],
        vector_metrics=metrics,
    )
    if payload != expected_payload:
        raise LayeredQDsAffineLiftError(
            "stored manifest differs from default live scientific rebuild"
        )
    replay_hashes = [
        group["clean_replay_artifact_sha256"] for group in collected["groups"]
    ]
    expected_upstreams = sorted(
        {batch_hash, *candidates, *replay_hashes, *vector_hashes}
    )
    if manifest["upstream_hashes"] != expected_upstreams:
        raise LayeredQDsAffineLiftError("manifest dependency lineage changed")

    replay_payload = {
        "schema_version": 1,
        "lift_manifest_sha256": lift_manifest_sha256,
        "production_batch_manifest_sha256": batch_hash,
        "parallel_public_group_live_replay_count": 12,
        "rational_vector_live_rebuild_count": len(vector_hashes),
        "rational_coordinate_live_rebuild_count": len(vector_hashes)
        * analysis["coordinate_count"],
        "all_12_production_groups_default_live_rebuilt": True,
        "all_modular_affine_evidence_default_live_rebuilt": True,
        "all_sparse_rational_vectors_default_live_rebuilt": True,
        "stored_manifest_exactly_equal_to_live_scientific_rebuild": True,
        "status": ALLOWED_STATUS,
        "sealed_validation_opened": False,
        "S_layer_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    replay = make_artifact(
        artifact_type=LIFT_REPLAY_TYPE,
        spec_hash=cas.spec_hash,
        payload=replay_payload,
        upstream_hashes=[lift_manifest_sha256, batch_hash, *replay_hashes],
    )
    cas.store(replay)
    return {
        "status": ALLOWED_STATUS,
        "lift_manifest_sha256": lift_manifest_sha256,
        "clean_replay_sha256": replay["content_hash"],
        "production_batch_manifest_sha256": batch_hash,
        "rank": len(analysis["pivots"]),
        "nullity": len(analysis["free_coordinates"]),
        "scientific_full_numerator_certificate": False,
    }


def verify_qds_affine_blocker(
    blocker_sha256: str,
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    production_spec_path: str | Path = DEFAULT_PRODUCTION_SPEC_PATH,
) -> dict[str, Any]:
    """Rebuild a scientific blocker; a successful lift cannot masquerade as one."""

    spec = load_lift_spec(spec_path)
    cas = QDsLiftCAS(
        Path(artifact_root) / spec["content_addressed_storage"]["subdirectory"],
        lift_spec_hash(spec),
    )
    artifact = cas.read(LIFT_BLOCKER_TYPE, blocker_sha256)
    payload = _mapping(artifact["payload"], "Q[D_s] blocker payload")
    _exact_keys(payload, BLOCKER_PAYLOAD_KEYS, "Q[D_s] blocker payload")
    batch_hash = payload["production_batch_manifest_sha256"]
    if batch_hash != spec["upstream_production"]["authorized_batch_manifest_sha256"]:
        raise LayeredQDsAffineLiftError("blocker binds a non-authorized production batch")
    collected = _collect_live_inputs(
        batch_hash,
        artifact_root=artifact_root,
        production_spec_path=production_spec_path,
    )
    try:
        analysis = _analyse_modular_inputs(collected, spec)
        bounded = spec["bounded_rational_reconstruction"]
        primes = spec["schedule"]["reconstruction_prime_order"]
        _reconstruct_dense_rational_vector(
            analysis["intercepts_by_prime"],
            primes=primes,
            A=bounded["CRT_numerator_bound_A"],
            B=bounded["CRT_denominator_bound_B"],
            vector_kind="AFFINE_INTERCEPT",
            vector_index=0,
        )
        _reconstruct_dense_rational_vector(
            analysis["slopes_by_prime"],
            primes=primes,
            A=bounded["CRT_numerator_bound_A"],
            B=bounded["CRT_denominator_bound_B"],
            vector_kind="AFFINE_SLOPE",
            vector_index=0,
        )
        for index in range(len(analysis["free_coordinates"])):
            _reconstruct_dense_rational_vector(
                [kernel[index] for kernel in analysis["kernels_by_prime"]],
                primes=primes,
                A=bounded["CRT_numerator_bound_A"],
                B=bounded["CRT_denominator_bound_B"],
                vector_kind="CANONICAL_KERNEL_DIRECTION",
                vector_index=index,
            )
    except _ScientificLiftBlocker as live:
        candidate_hashes = [
            group["candidate_sha256"] for group in collected["groups"]
        ]
        replay_hashes = [
            group["clean_replay_artifact_sha256"] for group in collected["groups"]
        ]
        if (
            payload["schema_version"] != 1
            or payload["status"] != BLOCKED_STATUS
            or payload["reason_code"] != live.reason_code
            or payload["reason_evidence"] != live.evidence
            or payload["production_stage_spec_sha256"]
            != collected["production_spec_sha256"]
            or payload["twelve_group_live_closure_completed_before_blocker"] is not True
            or payload["validation_primes_opened"] is not False
            or payload["S_layer_opened"] is not False
            or payload["known_numerator_formula_or_benchmark_consumed"] is not False
            or payload["scientific_full_numerator_certificate"] is not False
            or artifact["upstream_hashes"]
            != sorted({batch_hash, *candidate_hashes, *replay_hashes})
        ):
            raise LayeredQDsAffineLiftError("stored blocker differs from live blocker")
        return {
            "status": BLOCKED_STATUS,
            "blocker_sha256": blocker_sha256,
            "reason_code": live.reason_code,
            "default_live_rebuild_passed": True,
        }
    raise LayeredQDsAffineLiftError("stored blocker is stale: live analysis now succeeds")


__all__ = [
    "ALLOWED_STATUS",
    "BLOCKED_STATUS",
    "DEFAULT_PRODUCTION_SPEC_PATH",
    "DEFAULT_SPEC_PATH",
    "LIFT_BLOCKER_TYPE",
    "LIFT_MANIFEST_TYPE",
    "LIFT_REPLAY_TYPE",
    "LayeredQDsAffineLiftError",
    "QDsLiftCAS",
    "RATIONAL_VECTOR_TYPE",
    "build_qds_affine_lift",
    "lift_spec_hash",
    "load_lift_spec",
    "validate_lift_spec",
    "verify_qds_affine_blocker",
    "verify_qds_affine_lift",
]
