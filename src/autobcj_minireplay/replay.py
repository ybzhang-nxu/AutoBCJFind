from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .artifact_dag import (
    BundleValidationError,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .cert import certificate, stable_json_hash, utc_now
from .linear_algebra import (
    flint_available,
    rank_mod_prime,
    solve_affine_mod,
)
from .spec import spec_hash
from .stage04i import (
    CUT_TYPES,
    PHYSICAL_Q_SUPPORT,
    REFLECTION_BASIS_NAMES,
    full_q_cut_rank_profile,
    master_feature_rank_audit,
    minimality_audit,
    physical_quotient_symbolic_audit,
    reconstruct_full_q_from_triple,
    reconstruct_reflection_q_from_triple,
    reconstruct_q_in_odd_basis,
    reduce_physical_polynomial,
    reflection_symbolic_audit,
    validate_physical_q_coefficients_on_cut_suite,
)
from .stage04i.analytic_triple import (
    ODD_BASIS_EXPANSIONS,
    ODD_BASIS_NAMES,
    expand_odd_coordinates,
)


DEFAULT_SEEDS = {
    "master": 3_200_000,
    "rank_external": 3_300_000,
    "rank_cut": 3_400_000,
    "full_external": 3_500_000,
    "full_cut": 3_600_000,
    "reflection_external": 3_700_000,
    "reflection_cut": 3_800_000,
    "holdout_external": 3_900_000,
    "holdout_cut": 4_000_000,
}


def _polynomial_records(coefficients: dict[tuple[int, int, int], int]) -> list[list[int]]:
    """Canonical, JSON-safe encoding of a routed polynomial."""
    return [
        [a, b, c, int(coefficients[(a, b, c)])]
        for a, b, c in sorted(coefficients)
        if coefficients[(a, b, c)]
    ]


def _records_polynomial(records: list[list[int]]) -> dict[tuple[int, int, int], int]:
    """Decode a canonical routed-polynomial record list, rejecting duplicates."""
    result: dict[tuple[int, int, int], int] = {}
    for record in records:
        if len(record) != 4:
            raise ValueError("coefficient records must have four integers")
        a, b, c, coefficient = (int(value) for value in record)
        monomial = (a, b, c)
        if monomial in result:
            raise ValueError(f"duplicate coefficient record: {monomial}")
        if coefficient:
            result[monomial] = coefficient
    if _polynomial_records(result) != records:
        raise ValueError("coefficient records are not in canonical order")
    return result


def _json_tree(value: Any) -> Any:
    """Normalize tuple-heavy exact-algebra records to a plain JSON tree."""
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


def _certificate_science(cert: dict[str, Any]) -> dict[str, Any]:
    """Move volatile creation time outside a certificate's scientific hash."""
    return _json_tree(
        {
            key: value
            for key, value in cert.items()
            if key not in {"created_at", "payload_hash"}
        }
    )


def _odd_basis_manifest() -> list[dict[str, Any]]:
    return [
        {
            "name": name,
            "expansion": _polynomial_records(dict(expansion)),
        }
        for name, expansion in zip(ODD_BASIS_NAMES, ODD_BASIS_EXPANSIONS)
    ]


def _solve_q_material(spec: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return raw equation and coefficient payloads for the live legacy-Q solve.

    This function deliberately records that the current equations are legacy
    common-sector residuals.  It is a trustworthy lineage artifact for the
    existing Q replay, not a claim that the full raw-target gate is complete.
    """
    cfg = ReplayConfig.from_spec(spec)
    solved = reconstruct_q_in_odd_basis(
        sample_count=10,
        external_seed=2_400_000,
        cut_seed=2_500_000,
        prime=cfg.profile_prime,
        dimension=cfg.profile_dimension,
    )
    row_target_manifest = solved["rows_and_targets"]
    matrix = [record["row"] for record in row_target_manifest]
    targets = [record["target"] for record in row_target_manifest]
    python_solution = solve_affine_mod(
        matrix,
        targets,
        cfg.profile_prime,
        len(ODD_BASIS_NAMES),
        backend="python",
    )
    local_flint_available = flint_available()
    if local_flint_available:
        primary_backend = "flint"
        primary_solution = solve_affine_mod(
            matrix,
            targets,
            cfg.profile_prime,
            len(ODD_BASIS_NAMES),
            backend="flint",
        )
        backends_agree = primary_solution == python_solution
    else:
        primary_backend = "python"
        primary_solution = python_solution
        backends_agree = True
    if not backends_agree:
        raise RuntimeError("independent finite-field backends disagree")
    particular_mod, kernel_mod, pivots = primary_solution
    centered_solution = [
        value if value <= cfg.profile_prime // 2 else value - cfg.profile_prime
        for value in particular_mod
    ]
    if centered_solution != solved["solution_centered"]:
        raise RuntimeError("backend solve disagrees with the legacy row collector")
    coefficients = reduce_physical_polynomial(
        expand_odd_coordinates(centered_solution)
    )
    coefficient_records = _polynomial_records(coefficients)
    basis_manifest = _odd_basis_manifest()
    raw_payload: dict[str, Any] = {
        "schema_version": 1,
        "artifact_type": "LegacyQEquationSystem",
        "stage_id": str(spec["stage_id"]),
        "spec_hash": spec_hash(spec),
        "scope": "legacy_routed_Q_sector",
        "target_kind": "legacy_common_sector_residual",
        "profile": {
            "prime": cfg.profile_prime,
            "D_l": cfg.profile_dimension,
            "D_s": cfg.profile_dimension,
            "external_seed": 2_400_000,
            "cut_seed": 2_500_000,
        },
        "basis_hash": stable_json_hash(basis_manifest),
        "rows_and_targets": row_target_manifest,
    }
    scientific_payload: dict[str, Any] = {
        "schema_version": 1,
        "artifact_type": "CoefficientSolveArtifact",
        "stage_id": str(spec["stage_id"]),
        "spec_hash": spec_hash(spec),
        "scope": "legacy_routed_Q_sector",
        "target_kind": "legacy_common_sector_residual",
        "gate0_full_raw_target": False,
        "basis": {
            "name": "route_odd_10",
            "dimension": len(ODD_BASIS_NAMES),
            "basis_hash": stable_json_hash(basis_manifest),
        },
        "row_target_manifest_hash": stable_json_hash(row_target_manifest),
        "profile": {
            "prime": cfg.profile_prime,
            "D_l": cfg.profile_dimension,
            "D_s": cfg.profile_dimension,
            "dimension_model": "legacy_equal_dimensions",
            "external_seed": 2_400_000,
            "cut_seed": 2_500_000,
        },
        "linear_system": {
            "row_count": len(row_target_manifest),
            "column_count": len(ODD_BASIS_NAMES),
            "rank": rank_mod_prime(matrix, cfg.profile_prime, backend=primary_backend),
            "augmented_rank": rank_mod_prime(
                [list(row) + [target] for row, target in zip(matrix, targets)],
                cfg.profile_prime,
                backend=primary_backend,
            ),
            "pivot_columns": pivots,
            "particular_solution": centered_solution,
            "kernel_basis": kernel_mod,
            "nullity": len(kernel_mod),
            "backend_cross_check": {
                "primary": primary_backend,
                "reference": "python",
                "flint_available": local_flint_available,
                "canonical_results_equal": backends_agree,
            },
        },
        "coefficients": coefficient_records,
        "coefficient_hash": stable_json_hash(coefficient_records),
    }
    solve_payload = {
        **scientific_payload,
        "artifact_hash": stable_json_hash(scientific_payload),
    }
    return raw_payload, solve_payload


def solve_q_payload(spec: dict[str, Any]) -> dict[str, Any]:
    """Return the coefficient payload produced by the live legacy-Q solve."""
    return _solve_q_material(spec)[1]


@dataclass(frozen=True)
class ReplayConfig:
    stage_id: str
    sample_count: int = 64
    profile_prime: int = 1_000_003
    profile_dimension: int = 6
    mode: str = "standard"

    @classmethod
    def from_spec(cls, spec: dict[str, Any]) -> "ReplayConfig":
        replay = spec.get("replay", {}) or {}
        profiles = ((spec.get("kinematics", {}) or {}).get("cut_dimension_profiles") or [])
        first = profiles[0] if profiles else {}
        return cls(
            stage_id=str(spec["stage_id"]),
            sample_count=int(replay.get("sample_count", 64)),
            profile_prime=int(first.get("prime", 1_000_003)),
            profile_dimension=int(first.get("D", first.get("dimension", 6))),
            mode=str(replay.get("mode", "standard")),
        )


def build_run_manifest(spec: dict[str, Any]) -> dict[str, Any]:
    cfg = ReplayConfig.from_spec(spec)
    payload = {
        "stage_id": cfg.stage_id,
        "project": "AutoBCJ-MinReplay",
        "prescription": spec.get("prescription", {}),
        "theory": spec.get("theory", {}),
        "sample_count": cfg.sample_count,
        "profile": {"prime": cfg.profile_prime, "D": cfg.profile_dimension},
        "seeds": DEFAULT_SEEDS,
        "engine": "vendored_stage04i_full_q_space",
        "spec_hash": spec_hash(spec),
    }
    return {**payload, "manifest_hash": stable_json_hash(payload)}


def build_space_certificate(spec: dict[str, Any]) -> dict[str, Any]:
    audit = physical_quotient_symbolic_audit()
    claims = {
        "space_id": "YM5_Q_presentation_to_physical",
        "presentation_dimension": audit["full_routed_monomials"],
        "physical_dimension": audit["physical_support"]["dimension"],
        "presentation_kernel_dimension": audit["presentation_kernel"]["dimension"],
        "kernel_interpretation": "presentation_redundancy",
        "kernel_block_counts": audit["presentation_kernel"]["block_counts"],
        "semantic_checks": {
            "unique_pivots": audit["presentation_kernel"]["unique_pivots"],
            "all_relations_reduce_to_zero": audit["presentation_kernel"]["all_reduce_to_zero"],
            "dimension_balance": audit["full_routed_monomials"]
            == audit["presentation_kernel"]["dimension"] + audit["physical_support"]["dimension"],
        },
        "physical_routes": audit["physical_support"],
        "basis_hash": stable_json_hash(audit["physical_support"]),
    }
    return certificate(
        certificate_type="SpaceQuotientCertificate",
        stage_id=str(spec["stage_id"]),
        claims=claims,
        spec_hash=spec_hash(spec),
        notes="Exact coefficient-space replay of 125 = 61 + 64.",
    )


def build_symmetry_certificate(spec: dict[str, Any]) -> dict[str, Any]:
    quotient = physical_quotient_symbolic_audit()
    reflection = reflection_symbolic_audit()
    involution = quotient["canonical_box_involution"]
    claims = {
        "space_id": "YM5_Q_physical_64",
        "canonical_box_involution": {
            "group_order": 2,
            "T_even_dimension": involution["even_dimension"],
            "T_odd_dimension": involution["odd_dimension"],
            "combined_basis_rank_over_Q": involution["combined_basis_rank_over_Q"],
            "all_even_basis_vectors_T_even": involution["all_even_basis_vectors_T_even"],
            "all_odd_basis_vectors_T_odd": involution["all_odd_basis_vectors_T_odd"],
        },
        "rooted_reflection": {
            "odd_quotient_dimension": reflection["odd_quotient_dimension"],
            "orbit_dimension": reflection["coefficient_orbits"]["count"],
            "orbit_basis_rank_over_Q": reflection["coefficient_orbits"]["basis_rank_over_Q"],
            "permutation_is_involution": reflection["signed_permutation"]["permutation_is_involution"],
            "strict_nonzero_odd28": reflection["strict_coordinates"]["nonzero_odd28"],
            "strict_nonzero_reflection_orbits": reflection["strict_coordinates"]["nonzero_reflection_orbits"],
        },
        "dimension_balance": {
            "physical": 64,
            "T_even_plus_T_odd": involution["even_dimension"] + involution["odd_dimension"],
        },
    }
    return certificate(
        certificate_type="SymmetryCertificate",
        stage_id=str(spec["stage_id"]),
        claims=claims,
        spec_hash=spec_hash(spec),
        notes="Exact canonical-box and rooted-reflection decomposition replay.",
    )


def build_rank_filtration_certificate(spec: dict[str, Any]) -> dict[str, Any]:
    cfg = ReplayConfig.from_spec(spec)
    master = master_feature_rank_audit(sample_count=cfg.sample_count, seed=DEFAULT_SEEDS["master"])
    profile = full_q_cut_rank_profile(
        sample_count=cfg.sample_count,
        external_seed=DEFAULT_SEEDS["rank_external"],
        cut_seed=DEFAULT_SEEDS["rank_cut"],
        prime=cfg.profile_prime,
        dimension=cfg.profile_dimension,
    )
    signature = profile["signatures"]["physical64"]
    claims = {
        "space_id": "YM5_Q_physical_64",
        "profile": {"prime": cfg.profile_prime, "D": cfg.profile_dimension},
        "sample_count": cfg.sample_count,
        "cut_families": CUT_TYPES,
        "master_feature_ranks": master["ranks"],
        "full125_nullity": master["full125_nullity"],
        "no_additional_master_kernel_beyond_transversality": master[
            "no_additional_master_kernel_beyond_transversality"
        ],
        "rank_signature": signature,
        "sector_rank_signatures": {
            "Q_even_36": profile["signatures"]["even36"],
            "Q_odd_28": profile["signatures"]["odd28"],
            "Q_reflection_16": profile["signatures"]["reflection16"],
        },
        "first_visible_family": "three_leg_corner_triple_113",
        "final_physical_nullity": 64 - signature[-1],
        "records_hash": stable_json_hash(profile["records"]),
        "semantic_checks": {
            "signature_length_matches_cut_types": len(signature) == len(CUT_TYPES),
            "rank_signature_expected": signature == [0] + [36] * 7 + [64] * 5,
            "odd_first_visible_at_three_leg_corner": profile["signatures"]["odd28"] == [0] * 8 + [28] * 5,
            "final_rank_full": signature[-1] == 64,
        },
    }
    return certificate(
        certificate_type="RankFiltrationCertificate",
        stage_id=str(spec["stage_id"]),
        claims=claims,
        spec_hash=spec_hash(spec),
        notes="Finite-field replay of the cut-visibility barcode 0 -> 36 -> 64.",
    )


def build_reconstruction_certificate(
    spec: dict[str, Any],
    solve_payload: dict[str, Any] | None = None,
    *,
    solve_artifact_hash: str | None = None,
) -> dict[str, Any]:
    cfg = ReplayConfig.from_spec(spec)
    solve_payload = solve_payload or solve_q_payload(spec)
    minimal_system = solve_payload["linear_system"]
    minimal_coefficients = minimal_system["particular_solution"]
    reflection = reconstruct_reflection_q_from_triple(
        sample_count=16,
        external_seed=DEFAULT_SEEDS["reflection_external"],
        cut_seed=DEFAULT_SEEDS["reflection_cut"],
        prime=cfg.profile_prime,
        dimension=cfg.profile_dimension,
    )
    full64: dict[str, Any] | None = None
    if cfg.mode == "full":
        full64 = reconstruct_full_q_from_triple(
            sample_count=64,
            external_seed=DEFAULT_SEEDS["full_external"],
            cut_seed=DEFAULT_SEEDS["full_cut"],
            prime=cfg.profile_prime,
            dimension=cfg.profile_dimension,
        )
    claims = {
        "profile": {"prime": cfg.profile_prime, "D": cfg.profile_dimension},
        "solve_artifact_hash": solve_artifact_hash or solve_payload["artifact_hash"],
        "coefficient_hash": solve_payload["coefficient_hash"],
        "target_kind": solve_payload["target_kind"],
        "minimal_odd_reconstruction": {
            "basis_dimension": 10,
            "rank": minimal_system["rank"],
            "augmented_rank": minimal_system["augmented_rank"],
            "nullity": minimal_system["nullity"],
            "pivot_columns": minimal_system["pivot_columns"],
            "coefficients": minimal_coefficients,
            "matches_recorded_strict_post_audit": minimal_coefficients
            == [1, 1, -1, 1, -1, -1, -1, 1, 1, 1],
            "strict_coefficients_used_in_solve": False,
        },
        "reflection16_reconstruction": {
            "columns": reflection["columns"],
            "rank": reflection["rank"],
            "nullity": reflection["nullity"],
            "rank_growth": reflection["rank_growth"],
            "nonzero_solution_coordinates": reflection["nonzero_solution_coordinates"],
            "matches_recorded_strict_post_audit": reflection["matches_recorded_strict_post_audit"],
        },
        "full64_reconstruction": None if full64 is None else {
            "columns": full64["columns"],
            "rank": full64["rank"],
            "augmented_rank": full64["augmented_rank"],
            "nullity": full64["nullity"],
            "nonzero_solution_coordinates": full64["nonzero_solution_coordinates"],
            "matches_recorded_strict_post_audit": full64["matches_recorded_strict_post_audit"],
            "strict_coefficients_used_in_solve": full64["strict_coefficients_used_in_solve"],
        },
        "solved_Q_support_count": len(solve_payload["coefficients"]),
        "reflection_basis_dimension": len(REFLECTION_BASIS_NAMES),
        "physical_column_dimension": len(PHYSICAL_Q_SUPPORT),
        "semantic_checks": {
            "minimal_rank10": minimal_system["rank"] == 10,
            "minimal_coefficients_expected": minimal_coefficients
            == [1, 1, -1, 1, -1, -1, -1, 1, 1, 1],
            "reflection_unique": reflection["rank"] == len(REFLECTION_BASIS_NAMES) and reflection["nullity"] == 0,
            "full64_unique_if_requested": True if full64 is None else (full64["rank"] == 64 and full64["nullity"] == 0),
        },
    }
    return certificate(
        certificate_type="ReconstructionCertificate",
        stage_id=str(spec["stage_id"]),
        claims=claims,
        spec_hash=spec_hash(spec),
        notes="Triple-cut reconstruction replay; known strict coefficients are post-audit only.",
    )


def build_holdout_certificate(
    spec: dict[str, Any],
    solve_payload: dict[str, Any] | None = None,
    *,
    solve_artifact_hash: str | None = None,
) -> dict[str, Any]:
    cfg = ReplayConfig.from_spec(spec)
    solve_payload = solve_payload or solve_q_payload(spec)
    solved_coefficients = _records_polynomial(solve_payload["coefficients"])
    holdout = validate_physical_q_coefficients_on_cut_suite(
        solved_coefficients,
        samples_per_topology=1,
        external_seed=DEFAULT_SEEDS["holdout_external"],
        cut_seed=DEFAULT_SEEDS["holdout_cut"],
        prime=cfg.profile_prime,
        dimension=cfg.profile_dimension,
    )
    claims = {
        "profile": {"prime": cfg.profile_prime, "D": cfg.profile_dimension},
        "solve_artifact_hash": solve_artifact_hash or solve_payload["artifact_hash"],
        "coefficient_hash": solve_payload["coefficient_hash"],
        "checked": holdout["checked"],
        "all_passed": holdout["all_passed"],
        "failures": holdout.get("failures", []),
        "records_hash": stable_json_hash(holdout.get("records", [])),
        "semantic_checks": {
            "one_row_per_topology": holdout["checked"] == len(CUT_TYPES),
            "all_selected_holdouts_pass": holdout["all_passed"],
        },
    }
    return certificate(
        certificate_type="HoldoutCertificate",
        stage_id=str(spec["stage_id"]),
        claims=claims,
        spec_hash=spec_hash(spec),
        notes="Independent all-topology holdout replay consuming the solve artifact coefficients.",
    )


def build_minimality_certificate(
    spec: dict[str, Any],
    solve_payload: dict[str, Any] | None = None,
    *,
    solve_artifact_hash: str | None = None,
) -> dict[str, Any]:
    solve_payload = solve_payload or solve_q_payload(spec)
    audit = minimality_audit()
    solved_coordinates = solve_payload["linear_system"]["particular_solution"]
    support_counts = {
        **audit["support_counts"],
        "physical_routed_monomials": len(solve_payload["coefficients"]),
        "odd28_primitive_terms": sum(value != 0 for value in solved_coordinates),
    }
    claims = {
        "solve_artifact_hash": solve_artifact_hash or solve_payload["artifact_hash"],
        "coefficient_hash": solve_payload["coefficient_hash"],
        "support_counts": support_counts,
        "loop_degree": audit["loop_degree"],
        "semantic_checks": {
            "strict_has_22_routed_monomials": support_counts["physical_routed_monomials"] == 22,
            "strict_has_10_odd_terms": support_counts["odd28_primitive_terms"] == 10,
            "strict_has_6_reflection_orbits": support_counts["reflection16_primitive_orbits"] == 6,
            "degree_exactly_two": audit["loop_degree"]["strict_degree_is_exactly"] == 2,
        },
    }
    return certificate(
        certificate_type="ExpressionCertificate",
        stage_id=str(spec["stage_id"]),
        claims=claims,
        spec_hash=spec_hash(spec),
        notes="Compact-support and loop-degree replay for Q_strict.",
    )


def run_replay(spec: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    digest = spec_hash(spec)
    logical: dict[str, dict[str, Any]] = {}

    spec_artifact = make_artifact(
        artifact_type="stage_spec",
        spec_hash=digest,
        payload=_json_tree(spec),
    )
    logical["manifests/stage_spec.json"] = spec_artifact

    run_manifest = build_run_manifest(spec)
    run_artifact = make_artifact(
        artifact_type="run_manifest",
        spec_hash=digest,
        payload=_json_tree(run_manifest),
        upstream_hashes=[spec_artifact["content_hash"]],
        metadata={"created_at": utc_now()},
    )
    logical["manifests/run_manifest.json"] = run_artifact

    raw_payload, solve_payload = _solve_q_material(spec)
    raw_artifact = make_artifact(
        artifact_type="legacy_q_equation_system",
        spec_hash=digest,
        payload=_json_tree(raw_payload),
        upstream_hashes=[run_artifact["content_hash"]],
    )
    logical["raw/LegacyQEquationSystem.json"] = raw_artifact
    solve_artifact = make_artifact(
        artifact_type="coefficient_solution",
        spec_hash=digest,
        payload=_json_tree(solve_payload),
        upstream_hashes=[raw_artifact["content_hash"]],
    )
    logical["solve/QCoefficientSolveArtifact.json"] = solve_artifact

    certs = [
        build_space_certificate(spec),
        build_symmetry_certificate(spec),
        build_rank_filtration_certificate(spec),
        build_reconstruction_certificate(
            spec,
            solve_payload,
            solve_artifact_hash=solve_artifact["content_hash"],
        ),
        build_holdout_certificate(
            spec,
            solve_payload,
            solve_artifact_hash=solve_artifact["content_hash"],
        ),
        build_minimality_certificate(
            spec,
            solve_payload,
            solve_artifact_hash=solve_artifact["content_hash"],
        ),
    ]
    solve_consumers = {
        "ReconstructionCertificate",
        "HoldoutCertificate",
        "ExpressionCertificate",
    }
    certificate_paths: list[str] = []
    certificate_artifacts: list[dict[str, Any]] = []
    for cert in certs:
        ctype = cert["certificate_type"]
        upstream = (
            solve_artifact["content_hash"]
            if ctype in solve_consumers
            else run_artifact["content_hash"]
        )
        cert_artifact = make_artifact(
            artifact_type=f"certificate:{ctype}",
            spec_hash=digest,
            payload=_certificate_science(cert),
            upstream_hashes=[upstream],
            metadata={"created_at": cert["created_at"]},
        )
        relative_path = f"certificates/{ctype}.json"
        logical[relative_path] = cert_artifact
        certificate_paths.append(relative_path)
        certificate_artifacts.append(cert_artifact)

    summary = summarize_certificates(certs)
    summary.update(
        {
            "schema_version": 2,
            "stage_id": spec["stage_id"],
            "status": "VERIFIED" if summary["all_semantic_checks_passed"] else "FAILED",
            "target_kind": solve_payload["target_kind"],
            "gate0_full_raw_target": solve_payload["gate0_full_raw_target"],
            "run_manifest_path": "manifests/run_manifest.json",
            "solve_artifact_path": "solve/QCoefficientSolveArtifact.json",
            "solve_artifact_hash": solve_artifact["content_hash"],
            "coefficient_hash": solve_payload["coefficient_hash"],
            "certificate_paths": certificate_paths,
        }
    )
    summary_artifact = make_artifact(
        artifact_type="replay_summary",
        spec_hash=digest,
        payload=_json_tree(summary),
        upstream_hashes=[artifact["content_hash"] for artifact in certificate_artifacts],
    )
    report_relative = "reports/replay_summary.json"
    logical[report_relative] = summary_artifact

    bundle = make_bundle_manifest(
        logical,
        spec_hash=digest,
        root_hashes=[summary_artifact["content_hash"]],
        metadata={"created_at": utc_now()},
    )
    for relative_path, artifact in logical.items():
        write_artifact(out_dir / relative_path, artifact)
    bundle_path = write_artifact(out_dir / "bundle_manifest.json", bundle)

    runtime_summary = dict(summary)
    runtime_summary.update(
        {
            "manifest_path": str(out_dir / "manifests/run_manifest.json"),
            "certificate_paths": [str(out_dir / path) for path in certificate_paths],
            "solve_artifact_path": str(out_dir / "solve/QCoefficientSolveArtifact.json"),
            "report_path": str(out_dir / report_relative),
            "bundle_manifest_path": str(bundle_path),
            "bundle_manifest_hash": bundle["content_hash"],
        }
    )
    return runtime_summary


def _verification_failure(message: str) -> None:
    raise BundleValidationError(f"replay semantic verification failed: {message}")


def verify_replay_bundle(summary_path: Path) -> dict[str, Any]:
    """Strictly verify a replay bundle and recompute its key conclusions.

    Unlike the legacy verifier, this never trusts booleans in the summary.  It
    verifies every content hash and dependency edge, re-solves the recorded
    finite-field system, reconstructs the coefficient polynomial, and reruns
    the sealed all-topology holdout from those coefficients.
    """
    summary_path = summary_path.resolve()
    bundle_root = summary_path.parent.parent
    expected_summary_path = (bundle_root / "reports/replay_summary.json").resolve()
    if summary_path != expected_summary_path:
        _verification_failure("summary must be the bundle's reports/replay_summary.json")
    bundle_path = bundle_root / "bundle_manifest.json"
    verification = verify_bundle_manifest(bundle_path, bundle_root=bundle_root)

    summary_artifact = read_artifact(summary_path)
    if summary_artifact["artifact_type"] != "replay_summary":
        _verification_failure("report artifact has the wrong type")
    if tuple(verification.root_hashes) != (summary_artifact["content_hash"],):
        _verification_failure("the replay summary is not the unique bundle root")
    digest = summary_artifact["spec_hash"]
    summary = summary_artifact["payload"]

    spec_artifact = read_artifact(bundle_root / "manifests/stage_spec.json")
    if spec_artifact["artifact_type"] != "stage_spec":
        _verification_failure("StageSpec artifact has the wrong type")
    spec = spec_artifact["payload"]
    if spec_hash(spec) != digest or spec_artifact["spec_hash"] != digest:
        _verification_failure("StageSpec hash does not match its parsed content")

    run_artifact = read_artifact(bundle_root / "manifests/run_manifest.json")
    if run_artifact["upstream_hashes"] != [spec_artifact["content_hash"]]:
        _verification_failure("run manifest does not depend only on the StageSpec")
    run_manifest = run_artifact["payload"]
    run_science = {key: value for key, value in run_manifest.items() if key != "manifest_hash"}
    if run_manifest.get("manifest_hash") != stable_json_hash(run_science):
        _verification_failure("run manifest's embedded hash is invalid")
    if run_manifest.get("spec_hash") != digest:
        _verification_failure("run manifest refers to another StageSpec")

    raw_artifact = read_artifact(bundle_root / "raw/LegacyQEquationSystem.json")
    solve_artifact = read_artifact(bundle_root / "solve/QCoefficientSolveArtifact.json")
    if raw_artifact["upstream_hashes"] != [run_artifact["content_hash"]]:
        _verification_failure("raw equation system has the wrong dependency")
    if solve_artifact["upstream_hashes"] != [raw_artifact["content_hash"]]:
        _verification_failure("coefficient solve does not depend only on the raw equations")
    raw = raw_artifact["payload"]
    solved = solve_artifact["payload"]
    if raw.get("spec_hash") != digest or solved.get("spec_hash") != digest:
        _verification_failure("raw/solve payload StageSpec lineage is inconsistent")
    if raw.get("target_kind") != solved.get("target_kind"):
        _verification_failure("raw and solve target kinds disagree")

    rows_and_targets = raw.get("rows_and_targets")
    if not isinstance(rows_and_targets, list) or not rows_and_targets:
        _verification_failure("raw equation manifest is empty or malformed")
    if solved.get("row_target_manifest_hash") != stable_json_hash(rows_and_targets):
        _verification_failure("row/target manifest hash is invalid")
    live_basis_hash = stable_json_hash(_odd_basis_manifest())
    if raw.get("basis_hash") != live_basis_hash:
        _verification_failure("raw equations use a different live odd basis")
    if (solved.get("basis") or {}).get("basis_hash") != live_basis_hash:
        _verification_failure("solve artifact uses a different live odd basis")

    inner_hash = solved.get("artifact_hash")
    if inner_hash != stable_json_hash(
        {key: value for key, value in solved.items() if key != "artifact_hash"}
    ):
        _verification_failure("solve payload's embedded scientific hash is invalid")
    coefficient_records = solved.get("coefficients")
    if not isinstance(coefficient_records, list):
        _verification_failure("coefficient records are malformed")
    coefficients = _records_polynomial(coefficient_records)
    if solved.get("coefficient_hash") != stable_json_hash(coefficient_records):
        _verification_failure("coefficient hash is invalid")

    system = solved.get("linear_system") or {}
    profile = solved.get("profile") or {}
    prime = int(profile.get("prime", 0))
    if prime <= 2:
        _verification_failure("invalid solve prime")
    rows = [record.get("row") for record in rows_and_targets]
    targets = [record.get("target") for record in rows_and_targets]
    if any(not isinstance(row, list) for row in rows) or any(
        not isinstance(target, int) for target in targets
    ):
        _verification_failure("raw matrix rows or targets are malformed")
    column_count = int(system.get("column_count", -1))
    if column_count != len(ODD_BASIS_NAMES) or any(
        len(row) != column_count for row in rows
    ):
        _verification_failure("raw matrix shape does not match the declared basis")
    if int(system.get("row_count", -1)) != len(rows):
        _verification_failure("declared row count is wrong")
    augmented_rows = [
        list(row) + [target] for row, target in zip(rows, targets)
    ]
    rank = rank_mod_prime(rows, prime, backend="python")
    augmented_rank = rank_mod_prime(augmented_rows, prime, backend="python")
    if rank != system.get("rank") or augmented_rank != system.get("augmented_rank"):
        _verification_failure("recorded rank or augmented rank is wrong")
    python_affine = solve_affine_mod(
        rows, targets, prime, column_count, backend="python"
    )
    backend_audit = system.get("backend_cross_check") or {}
    if flint_available():
        flint_rank = rank_mod_prime(rows, prime, backend="flint")
        flint_augmented_rank = rank_mod_prime(
            augmented_rows, prime, backend="flint"
        )
        flint_affine = solve_affine_mod(
            rows, targets, prime, column_count, backend="flint"
        )
        if (flint_rank, flint_augmented_rank, flint_affine) != (
            rank,
            augmented_rank,
            python_affine,
        ):
            _verification_failure("Python and FLINT finite-field backends disagree")
    producer_flint_available = backend_audit.get("flint_available")
    if not isinstance(producer_flint_available, bool):
        _verification_failure("solve backend availability metadata is malformed")
    expected_primary = "flint" if producer_flint_available else "python"
    if (
        backend_audit.get("primary") != expected_primary
        or backend_audit.get("reference") != "python"
        or backend_audit.get("canonical_results_equal") is not True
    ):
        _verification_failure("solve backend cross-check metadata is invalid")
    particular_mod, kernel_mod, pivots = python_affine
    recorded_particular = system.get("particular_solution")
    if not isinstance(recorded_particular, list) or [
        int(value) % prime for value in recorded_particular
    ] != particular_mod:
        _verification_failure("recorded particular solution does not solve the raw system")
    if system.get("pivot_columns") != pivots:
        _verification_failure("recorded pivot pattern is wrong")
    recorded_kernel = system.get("kernel_basis")
    if recorded_kernel != kernel_mod or system.get("nullity") != len(kernel_mod):
        _verification_failure("recorded kernel basis or nullity is wrong")

    reconstructed = reduce_physical_polynomial(
        expand_odd_coordinates([int(value) for value in recorded_particular])
    )
    if _polynomial_records(reconstructed) != coefficient_records:
        _verification_failure("coefficient file is not the expansion of the solved vector")

    certificate_paths = summary.get("certificate_paths")
    if not isinstance(certificate_paths, list) or len(certificate_paths) != 6:
        _verification_failure("summary certificate path list is malformed")
    cert_artifacts: list[dict[str, Any]] = []
    certs: list[dict[str, Any]] = []
    for relative_path in certificate_paths:
        if not isinstance(relative_path, str) or not relative_path.startswith("certificates/"):
            _verification_failure("summary contains a non-canonical certificate path")
        artifact = read_artifact(bundle_root / relative_path)
        cert = artifact["payload"]
        expected_type = f"certificate:{cert.get('certificate_type')}"
        if artifact["artifact_type"] != expected_type:
            _verification_failure(f"certificate type mismatch at {relative_path}")
        if cert.get("spec_hash") != digest or cert.get("stage_id") != spec.get("stage_id"):
            _verification_failure(f"certificate lineage mismatch at {relative_path}")
        cert_artifacts.append(artifact)
        certs.append(cert)

    if summary_artifact["upstream_hashes"] != sorted(
        artifact["content_hash"] for artifact in cert_artifacts
    ):
        _verification_failure("summary dependencies are not exactly the certificate set")
    by_type = {cert["certificate_type"]: (artifact, cert) for artifact, cert in zip(cert_artifacts, certs)}
    if len(by_type) != len(certs):
        _verification_failure("duplicate certificate types")
    solve_consumers = {
        "ReconstructionCertificate",
        "HoldoutCertificate",
        "ExpressionCertificate",
    }
    for ctype, (artifact, cert) in by_type.items():
        expected_upstream = (
            solve_artifact["content_hash"]
            if ctype in solve_consumers
            else run_artifact["content_hash"]
        )
        if artifact["upstream_hashes"] != [expected_upstream]:
            _verification_failure(f"{ctype} has the wrong dependency edge")
        if ctype in solve_consumers:
            claims = cert.get("claims") or {}
            if claims.get("solve_artifact_hash") != solve_artifact["content_hash"]:
                _verification_failure(f"{ctype} does not pin the solve artifact")
            if claims.get("coefficient_hash") != solved["coefficient_hash"]:
                _verification_failure(f"{ctype} does not pin the coefficient hash")

    reconstruction_claims = by_type["ReconstructionCertificate"][1]["claims"]
    minimal = reconstruction_claims["minimal_odd_reconstruction"]
    if (
        minimal.get("rank") != rank
        or minimal.get("augmented_rank") != augmented_rank
        or minimal.get("nullity") != len(kernel_mod)
        or minimal.get("pivot_columns") != pivots
        or minimal.get("coefficients") != recorded_particular
    ):
        _verification_failure("reconstruction certificate disagrees with the live re-solve")

    holdout = validate_physical_q_coefficients_on_cut_suite(
        coefficients,
        samples_per_topology=1,
        external_seed=DEFAULT_SEEDS["holdout_external"],
        cut_seed=DEFAULT_SEEDS["holdout_cut"],
        prime=prime,
        dimension=int(profile.get("D_l", 0)),
    )
    holdout_claims = by_type["HoldoutCertificate"][1]["claims"]
    if (
        holdout_claims.get("checked") != holdout["checked"]
        or holdout_claims.get("all_passed") != holdout["all_passed"]
        or holdout_claims.get("records_hash")
        != stable_json_hash(holdout.get("records", []))
    ):
        _verification_failure("holdout certificate disagrees with an independent rerun")

    expression_claims = by_type["ExpressionCertificate"][1]["claims"]
    support = expression_claims.get("support_counts") or {}
    if support.get("physical_routed_monomials") != len(coefficient_records):
        _verification_failure("expression support count disagrees with coefficients")
    if support.get("odd28_primitive_terms") != sum(
        int(value) != 0 for value in recorded_particular
    ):
        _verification_failure("expression primitive count disagrees with solve coordinates")

    recomputed_summary = summarize_certificates(certs)
    for field in (
        "all_semantic_checks_passed",
        "semantic_checks",
        "highlights",
        "certificate_count",
    ):
        if summary.get(field) != recomputed_summary[field]:
            _verification_failure(f"summary field {field!r} is not derived from certificates")
    expected_status = (
        "VERIFIED" if recomputed_summary["all_semantic_checks_passed"] else "FAILED"
    )
    if summary.get("status") != expected_status:
        _verification_failure("summary status is not derived from semantic checks")
    if summary.get("solve_artifact_hash") != solve_artifact["content_hash"]:
        _verification_failure("summary does not pin the solve artifact")
    if summary.get("coefficient_hash") != solved["coefficient_hash"]:
        _verification_failure("summary does not pin the coefficient hash")

    return {
        "status": "PASS" if expected_status == "VERIFIED" else "FAIL",
        "summary": str(summary_path),
        "bundle_manifest": str(bundle_path),
        "bundle_manifest_hash": verification.manifest_hash,
        "artifact_count": verification.artifact_count,
        "coefficient_hash": solved["coefficient_hash"],
        "key_checks_recomputed": [
            "StageSpec hash",
            "artifact dependency DAG",
            "finite-field rank and solve",
            "coefficient expansion",
            "all-topology sealed holdout",
            "summary derivation",
        ],
    }


def summarize_certificates(certs: list[dict[str, Any]]) -> dict[str, Any]:
    checks: dict[str, bool] = {}
    highlights: dict[str, Any] = {}
    for cert in certs:
        ctype = cert["certificate_type"]
        claims = cert["claims"]
        for name, value in (claims.get("semantic_checks") or {}).items():
            checks[f"{ctype}.{name}"] = bool(value)
        if ctype == "SpaceQuotientCertificate":
            highlights["space"] = {
                "presentation_dimension": claims["presentation_dimension"],
                "presentation_kernel_dimension": claims["presentation_kernel_dimension"],
                "physical_dimension": claims["physical_dimension"],
            }
        elif ctype == "SymmetryCertificate":
            highlights["symmetry"] = {
                "T_even_dimension": claims["canonical_box_involution"]["T_even_dimension"],
                "T_odd_dimension": claims["canonical_box_involution"]["T_odd_dimension"],
                "reflection_orbit_dimension": claims["rooted_reflection"]["orbit_dimension"],
            }
        elif ctype == "RankFiltrationCertificate":
            highlights["rank_signature"] = claims["rank_signature"]
            highlights["first_visible_family"] = claims["first_visible_family"]
        elif ctype == "ReconstructionCertificate":
            highlights["minimal_odd_coefficients"] = claims["minimal_odd_reconstruction"]["coefficients"]
        elif ctype == "HoldoutCertificate":
            highlights["holdout"] = {"checked": claims["checked"], "all_passed": claims["all_passed"]}
    return {
        "all_semantic_checks_passed": all(checks.values()) if checks else False,
        "semantic_checks": checks,
        "highlights": highlights,
        "certificate_count": len(certs),
    }
