"""Persistent Gate-0 audit for raw five-point cut targets.

This module deliberately certifies only the target infrastructure.  It freezes
two exact finite-field dimension grids, checks their T1/T2 agreement, audits
affine ``D_spin`` dependence at fixed ``D_loop``, and records four- and
five-point Ward identities for both tree implementations.  The resulting root
artifact always retains the blocker that the full raw coefficient solve is not
yet connected; this module cannot emit a complete mathematical ``VERIFIED``
claim.

The strict verifier first validates the content-addressed dependency DAG and
then regenerates every target and certificate from the embedded StageSpec.
Consequently a self-consistently re-hashed but scientifically altered bundle is
rejected as well as an ordinary byte-level edit.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from .artifact_dag import (
    BundleValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .spec import load_spec
from .stage04i.cuts import tree_amplitude
from .stage04i.dimension_cut import (
    T1_BACKEND_ID,
    T2_BACKEND_ID,
    build_frozen_dimension_kinematics,
    evaluate_dimension_cut,
)
from .stage04i.dimensions import DimensionProfile, audit_linear_D_spin
from .stage04i.explicit_tree import explicit_tree_amplitude
from .stage04i.finite_field import FFOps, KinematicsFactory


TARGET_INFRASTRUCTURE_STATUS = "TARGET_INFRASTRUCTURE_VERIFIED"
INCOMPLETE_BLOCKER = "full_raw_coefficient_solve_not_yet_connected"

CUT_TYPES: tuple[tuple[int, ...], ...] = (
    (1, 1, 1, 1, 1),
    (2, 1, 1, 1),
    (1, 2, 1, 1),
    (1, 1, 2, 1),
    (1, 1, 1, 2),
    (1, 2, 2),
    (2, 1, 2),
    (2, 2, 1),
    (1, 1, 3),
    (1, 3, 1),
    (3, 1, 1),
    (2, 3),
    (3, 2),
)

_GRID_KEYS = ("full_backend_grid", "degree_audit_grid")
_ARTIFACT_PATHS = {
    "StageSpec": "artifacts/stage_spec.json",
    "FrozenRawTargetManifest": "artifacts/frozen_raw_target_manifest.json",
    "DimensionSeparationCertificate": "certificates/dimension_separation.json",
    "TargetBackendAgreementCertificate": "certificates/target_backend_agreement.json",
    "Gate0TargetAuditSummary": "summary.json",
}
_BUNDLE_NAME = "bundle.json"


class Gate0AuditError(ValueError):
    """Raised when the StageSpec or the scientific bundle semantics are invalid."""


def _json_clone(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _require_mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise Gate0AuditError(f"{name} must be a mapping")
    return value


def _require_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise Gate0AuditError(f"{name} must be an integer")
    return value


def _load_stage_spec(spec: Mapping[str, Any] | str | Path) -> dict[str, Any]:
    if isinstance(spec, Mapping):
        loaded = _json_clone(dict(spec))
    else:
        loaded = load_spec(Path(spec))
        loaded = _json_clone(loaded)
    _validate_stage_spec(loaded)
    return loaded


def _validate_grid(
    grid: Mapping[str, Any],
    *,
    expected_id: str,
    expected_dimensions: tuple[int, int, tuple[int, ...], int, int],
) -> None:
    D_pol_ext, D_loop, D_spins, fit_D_spin, sealed_D_spin = expected_dimensions
    required = {
        "grid_id",
        "purpose",
        "D_mom_ext",
        "D_pol_ext",
        "D_loop",
        "D_spins",
        "fit_D_spin",
        "sealed_holdout_D_spin",
        "profiles",
    }
    missing = sorted(required - set(grid))
    if missing:
        raise Gate0AuditError(f"{expected_id} is missing fields: {missing}")
    observed = (
        grid["grid_id"],
        grid["D_mom_ext"],
        grid["D_pol_ext"],
        grid["D_loop"],
        tuple(grid["D_spins"]) if isinstance(grid["D_spins"], list) else None,
        grid["fit_D_spin"],
        grid["sealed_holdout_D_spin"],
    )
    required_contract = (
        expected_id,
        4,
        D_pol_ext,
        D_loop,
        D_spins,
        fit_D_spin,
        sealed_D_spin,
    )
    if observed != required_contract:
        raise Gate0AuditError(
            f"{expected_id} does not implement the pinned Gate-0 dimension contract: "
            f"observed {observed}, required {required_contract}"
        )
    profiles = grid["profiles"]
    if not isinstance(profiles, list) or len(profiles) != 2:
        raise Gate0AuditError(f"{expected_id} must contain exactly two prime/seed profiles")
    required_profile_fields = {
        "prime",
        "external_seed",
        "cut_seed_base",
        "cut_seed_external_multiplier",
        "cut_seed_topology_stride",
    }
    primes: set[int] = set()
    seeds: set[int] = set()
    for index, raw_profile in enumerate(profiles):
        profile = _require_mapping(raw_profile, f"{expected_id}.profiles[{index}]")
        if set(profile) != required_profile_fields:
            raise Gate0AuditError(
                f"{expected_id}.profiles[{index}] must have fields "
                f"{sorted(required_profile_fields)}"
            )
        for field in required_profile_fields:
            _require_int(profile[field], f"{expected_id}.profiles[{index}].{field}")
        primes.add(profile["prime"])
        seeds.add(profile["external_seed"])
    if len(primes) != 2 or len(seeds) != 2:
        raise Gate0AuditError(f"{expected_id} profiles must use two distinct primes and seeds")


def _validate_stage_spec(spec: Mapping[str, Any]) -> None:
    if spec.get("schema_version") != 1:
        raise Gate0AuditError("Gate-0 StageSpec schema_version must be 1")
    if spec.get("stage_id") != "5pt-full-rational-numerator-gate0-target-audit":
        raise Gate0AuditError("unexpected Gate-0 stage_id")
    theory = _require_mapping(spec.get("theory"), "theory")
    if (theory.get("name"), theory.get("loops"), theory.get("points")) != (
        "pure_yang_mills",
        1,
        5,
    ):
        raise Gate0AuditError("Gate-0 is pinned to one-loop five-point pure Yang--Mills")
    gate0 = _require_mapping(spec.get("gate0"), "gate0")
    if gate0.get("status_on_success") != TARGET_INFRASTRUCTURE_STATUS:
        raise Gate0AuditError("StageSpec may only claim TARGET_INFRASTRUCTURE_VERIFIED")
    if gate0.get("gate0_complete_on_success") is not False:
        raise Gate0AuditError("StageSpec must retain gate0_complete=false")
    if gate0.get("blocker_on_success") != INCOMPLETE_BLOCKER:
        raise Gate0AuditError("StageSpec must retain the full raw solve blocker")
    if gate0.get("backends") != [T1_BACKEND_ID, T2_BACKEND_ID]:
        raise Gate0AuditError("Gate-0 requires the ordered independent backends [T1, T2]")
    raw_cut_types = gate0.get("cut_types")
    if not isinstance(raw_cut_types, list):
        raise Gate0AuditError("gate0.cut_types must be a list")
    try:
        cut_types = tuple(tuple(_require_int(x, "cut size") for x in row) for row in raw_cut_types)
    except TypeError as exc:
        raise Gate0AuditError("gate0.cut_types must be a list of integer lists") from exc
    if cut_types != CUT_TYPES:
        raise Gate0AuditError("Gate-0 requires the canonical ordered set of all 13 CUT_TYPES")

    _validate_grid(
        _require_mapping(gate0.get("full_backend_grid"), "full_backend_grid"),
        expected_id="full_backend_grid",
        expected_dimensions=(6, 6, (6, 8, 10), 8, 10),
    )
    _validate_grid(
        _require_mapping(gate0.get("degree_audit_grid"), "degree_audit_grid"),
        expected_id="degree_audit_grid",
        expected_dimensions=(8, 8, (8, 10, 12), 10, 12),
    )

    ward = _require_mapping(gate0.get("ward_profiles"), "ward_profiles")
    if ward.get("multiplicities") != [4, 5]:
        raise Gate0AuditError("Ward audit must cover both four- and five-point trees")
    profiles = ward.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise Gate0AuditError("Ward audit requires at least one frozen profile")
    for index, profile in enumerate(profiles):
        mapping = _require_mapping(profile, f"ward_profiles.profiles[{index}]")
        if set(mapping) != {"prime", "D_spin", "seed"}:
            raise Gate0AuditError("each Ward profile must contain prime, D_spin, and seed")
        for field in mapping:
            _require_int(mapping[field], f"ward profile {field}")

    acceptance = _require_mapping(spec.get("acceptance"), "acceptance")
    pinned_counts = {
        "cut_type_count": 13,
        "profile_count_per_grid": 2,
        "D_spin_count_per_grid": 3,
        "backend_count": 2,
        "raw_target_count_per_grid": 156,
        "raw_target_count_total": 312,
        "dimension_audit_count": 104,
        "backend_agreement_count": 156,
        "ward_leg_check_count": 36,
    }
    for field, expected in pinned_counts.items():
        if acceptance.get(field) != expected:
            raise Gate0AuditError(f"acceptance.{field} must equal {expected}")
    if acceptance.get("floating_proofs") != "forbidden":
        raise Gate0AuditError("floating proofs must remain forbidden")
    if acceptance.get("full_raw_coefficient_solve_required_for_gate0_completion") is not True:
        raise Gate0AuditError("the full raw coefficient solve completion requirement was removed")


def _cut_seed(profile: Mapping[str, Any], topology_index: int) -> int:
    return (
        int(profile["cut_seed_base"])
        + int(profile["cut_seed_external_multiplier"]) * int(profile["external_seed"])
        + int(profile["cut_seed_topology_stride"]) * topology_index
    )


def _grid_contract(grid: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "grid_id": grid["grid_id"],
        "purpose": grid["purpose"],
        "D_mom_ext": grid["D_mom_ext"],
        "D_pol_ext": grid["D_pol_ext"],
        "D_loop": grid["D_loop"],
        "D_spins": list(grid["D_spins"]),
        "fit_D_spin": grid["fit_D_spin"],
        "sealed_holdout_D_spin": grid["sealed_holdout_D_spin"],
        "profile_count": len(grid["profiles"]),
        "topology_count": len(CUT_TYPES),
        "backend_ids": [T1_BACKEND_ID, T2_BACKEND_ID],
    }


def _raw_record(
    *,
    grid: Mapping[str, Any],
    profile_spec: Mapping[str, Any],
    topology_index: int,
    D_spin: int,
    backend_id: str,
    sample: Any,
) -> dict[str, Any]:
    return {
        "grid_id": grid["grid_id"],
        "profile_index": list(grid["profiles"]).index(profile_spec),
        "topology_index": topology_index,
        "topology": list(CUT_TYPES[topology_index]),
        "prime": sample.kinematics.prime,
        "D_mom_ext": sample.profile.D_mom_ext,
        "D_pol_ext": sample.profile.D_pol_ext,
        "D_loop": sample.profile.D_loop,
        "D_spin": sample.profile.D_spin,
        "external_seed": int(profile_spec["external_seed"]),
        "cut_seed": sample.kinematics.seeds.cut,
        "backend_id": backend_id,
        "target": sample.target,
        "profile_hash": sample.profile_hash,
        "seed_hash": sample.seed_hash,
        "backend_hash": sample.backend_hash,
        "kinematics_hash": sample.kinematics_hash,
        "sample_hash": sample.sample_hash,
    }


def _build_raw_target_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    gate0 = spec["gate0"]
    grids_payload: list[dict[str, Any]] = []
    total = 0
    for grid_key in _GRID_KEYS:
        grid = gate0[grid_key]
        records: list[dict[str, Any]] = []
        for profile_index, profile_spec in enumerate(grid["profiles"]):
            prime = int(profile_spec["prime"])
            external_seed = int(profile_spec["external_seed"])
            native_profile = DimensionProfile(
                int(grid["D_mom_ext"]),
                int(grid["D_pol_ext"]),
                int(grid["D_loop"]),
                int(grid["D_loop"]),
            )
            for topology_index, topology in enumerate(CUT_TYPES):
                kinematics = build_frozen_dimension_kinematics(
                    prime=prime,
                    profile=native_profile,
                    topology=topology,
                    external_seed=external_seed,
                    cut_seed=_cut_seed(profile_spec, topology_index),
                )
                for D_spin in grid["D_spins"]:
                    dimension_profile = native_profile.with_D_spin(int(D_spin))
                    for backend_id in gate0["backends"]:
                        sample = evaluate_dimension_cut(
                            kinematics,
                            profile=dimension_profile,
                            backend_id=backend_id,
                        )
                        record = _raw_record(
                            grid=grid,
                            profile_spec=profile_spec,
                            topology_index=topology_index,
                            D_spin=int(D_spin),
                            backend_id=backend_id,
                            sample=sample,
                        )
                        # Avoid a linear lookup becoming an implicit source of
                        # identity when equal profile mappings are supplied.
                        record["profile_index"] = profile_index
                        records.append(record)
        grid_payload = {
            "contract": _grid_contract(grid),
            "record_count": len(records),
            "records": records,
        }
        grids_payload.append(grid_payload)
        total += len(records)
    return {
        "schema_version": 1,
        "manifest_kind": "frozen_direct_physical_state_targets",
        "answer_data_imported": False,
        "coefficient_solve_connected": False,
        "grid_count": len(grids_payload),
        "total_record_count": total,
        "grids": grids_payload,
    }


def _records_by_grid(raw_payload: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for grid_payload in raw_payload["grids"]:
        grid_id = grid_payload["contract"]["grid_id"]
        result[grid_id] = list(grid_payload["records"])
    return result


def _build_dimension_certificate_payload(
    spec: Mapping[str, Any], raw_payload: Mapping[str, Any]
) -> dict[str, Any]:
    records_by_grid = _records_by_grid(raw_payload)
    grid_results: list[dict[str, Any]] = []
    audit_count = 0
    all_passed = True
    for grid_key in _GRID_KEYS:
        grid = spec["gate0"][grid_key]
        records = records_by_grid[grid["grid_id"]]
        grouped: dict[tuple[int, int, int, str], list[dict[str, Any]]] = defaultdict(list)
        for record in records:
            grouped[
                (
                    record["profile_index"],
                    record["topology_index"],
                    record["prime"],
                    record["backend_id"],
                )
            ].append(record)
        audits: list[dict[str, Any]] = []
        for key in sorted(grouped):
            profile_index, topology_index, prime, backend_id = key
            samples = sorted(grouped[key], key=lambda record: record["D_spin"])
            targets = {record["D_spin"]: record["target"] for record in samples}
            audit = audit_linear_D_spin(
                targets,
                D_loop=int(grid["D_loop"]),
                fit_D_spin=int(grid["fit_D_spin"]),
                modulus=prime,
            )
            sealed_dimension = int(grid["sealed_holdout_D_spin"])
            sealed_target = targets[sealed_dimension]
            predicted = (
                int(audit.base_at_D_loop)
                + int(audit.scalar_slope) * (sealed_dimension - int(grid["D_loop"]))
            ) % prime
            residuals = [
                {"D_spin": dimension, "residual": int(audit.residuals[dimension])}
                for dimension in audit.sample_dimensions
            ]
            passed = (
                audit.passed
                and audit.holdout_dimensions == (sealed_dimension,)
                and int(audit.residuals[sealed_dimension]) == 0
            )
            audit_record = {
                "grid_id": grid["grid_id"],
                "profile_index": profile_index,
                "topology_index": topology_index,
                "topology": list(CUT_TYPES[topology_index]),
                "prime": prime,
                "backend_id": backend_id,
                "D_loop": int(grid["D_loop"]),
                "fit_dimensions": [int(grid["D_loop"]), int(grid["fit_D_spin"])],
                "sample_hashes": [record["sample_hash"] for record in samples],
                "samples": [
                    {"D_spin": record["D_spin"], "target": record["target"]}
                    for record in samples
                ],
                "base_at_D_loop": int(audit.base_at_D_loop),
                "scalar_slope": int(audit.scalar_slope),
                "residuals": residuals,
                "sealed_holdout": {
                    "D_spin": sealed_dimension,
                    "opened_only_after_fit": True,
                    "target": sealed_target,
                    "predicted": predicted,
                    "residual": int(audit.residuals[sealed_dimension]),
                },
                "result": "PASS" if passed else "FAIL",
            }
            audits.append(audit_record)
            audit_count += 1
            all_passed = all_passed and passed
        grid_results.append(
            {
                "grid_id": grid["grid_id"],
                "D_loop": int(grid["D_loop"]),
                "D_spins": list(grid["D_spins"]),
                "fit_D_spin": int(grid["fit_D_spin"]),
                "sealed_holdout_D_spin": int(grid["sealed_holdout_D_spin"]),
                "audit_count": len(audits),
                "all_passed": all(record["result"] == "PASS" for record in audits),
                "audits": audits,
            }
        )
    return {
        "schema_version": 1,
        "claim": "fixed_D_loop_affine_D_spin_with_sealed_third_point",
        "fit_uses_sealed_holdout": False,
        "audit_count": audit_count,
        "all_passed": all_passed,
        "result": "PASS" if all_passed else "FAIL",
        "grids": grid_results,
    }


def _build_ward_records(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    ward_spec = spec["gate0"]["ward_profiles"]
    records: list[dict[str, Any]] = []
    for profile_index, profile in enumerate(ward_spec["profiles"]):
        prime = int(profile["prime"])
        dimension = int(profile["D_spin"])
        seed = int(profile["seed"])
        ops = FFOps(prime, dimension)
        for multiplicity in ward_spec["multiplicities"]:
            factory = KinematicsFactory(ops, seed + 10_000 * int(multiplicity))
            momenta = factory.massless(int(multiplicity))
            polarizations = tuple(factory.transverse(momentum) for momentum in momenta)
            frozen_hash = canonical_json_hash(
                {
                    "kind": "ward-tree-kinematics",
                    "prime": prime,
                    "D_spin": dimension,
                    "seed": seed,
                    "multiplicity": int(multiplicity),
                    "momenta": [list(vector) for vector in momenta],
                    "polarizations": [list(vector) for vector in polarizations],
                }
            )
            t1_amplitude = tree_amplitude(ops, momenta, polarizations)
            t2_amplitude = explicit_tree_amplitude(ops, momenta, polarizations)
            leg_checks: list[dict[str, Any]] = []
            for leg in range(int(multiplicity)):
                ward_polarizations = (
                    polarizations[:leg]
                    + (momenta[leg],)
                    + polarizations[leg + 1 :]
                )
                t1_ward = tree_amplitude(ops, momenta, ward_polarizations)
                t2_ward = explicit_tree_amplitude(ops, momenta, ward_polarizations)
                passed = t1_ward == 0 and t2_ward == 0
                leg_checks.append(
                    {
                        "leg": leg,
                        "T1": t1_ward,
                        "T2": t2_ward,
                        "result": "PASS" if passed else "FAIL",
                    }
                )
            passed = t1_amplitude == t2_amplitude and all(
                check["result"] == "PASS" for check in leg_checks
            )
            records.append(
                {
                    "profile_index": profile_index,
                    "prime": prime,
                    "D_spin": dimension,
                    "seed": seed,
                    "multiplicity": int(multiplicity),
                    "kinematics_hash": frozen_hash,
                    "uncorrupted_amplitudes": {"T1": t1_amplitude, "T2": t2_amplitude},
                    "per_leg_checks": leg_checks,
                    "result": "PASS" if passed else "FAIL",
                }
            )
    return records


def _build_backend_certificate_payload(
    spec: Mapping[str, Any], raw_payload: Mapping[str, Any]
) -> dict[str, Any]:
    agreements: list[dict[str, Any]] = []
    for grid_payload in raw_payload["grids"]:
        pairs: dict[tuple[int, int, int], dict[str, dict[str, Any]]] = defaultdict(dict)
        for record in grid_payload["records"]:
            key = (
                record["profile_index"],
                record["topology_index"],
                record["D_spin"],
            )
            pairs[key][record["backend_id"]] = record
        for key in sorted(pairs):
            profile_index, topology_index, D_spin = key
            pair = pairs[key]
            t1 = pair[T1_BACKEND_ID]
            t2 = pair[T2_BACKEND_ID]
            passed = (
                t1["target"] == t2["target"]
                and t1["kinematics_hash"] == t2["kinematics_hash"]
                and t1["seed_hash"] == t2["seed_hash"]
                and t1["profile_hash"] == t2["profile_hash"]
                and t1["backend_hash"] != t2["backend_hash"]
            )
            agreements.append(
                {
                    "grid_id": grid_payload["contract"]["grid_id"],
                    "profile_index": profile_index,
                    "topology_index": topology_index,
                    "topology": list(CUT_TYPES[topology_index]),
                    "prime": t1["prime"],
                    "D_spin": D_spin,
                    "kinematics_hash": t1["kinematics_hash"],
                    "T1": {
                        "target": t1["target"],
                        "backend_hash": t1["backend_hash"],
                        "sample_hash": t1["sample_hash"],
                    },
                    "T2": {
                        "target": t2["target"],
                        "backend_hash": t2["backend_hash"],
                        "sample_hash": t2["sample_hash"],
                    },
                    "result": "PASS" if passed else "FAIL",
                }
            )
    ward_records = _build_ward_records(spec)
    target_passed = all(record["result"] == "PASS" for record in agreements)
    ward_passed = all(record["result"] == "PASS" for record in ward_records)
    ward_leg_count = sum(len(record["per_leg_checks"]) * 2 for record in ward_records)
    all_passed = target_passed and ward_passed
    return {
        "schema_version": 1,
        "claim": "independent_T1_T2_raw_targets_and_tree_Ward_identities",
        "backend_ids": [T1_BACKEND_ID, T2_BACKEND_ID],
        "target_agreement_count": len(agreements),
        "target_agreements_all_passed": target_passed,
        "target_agreements": agreements,
        "ward_tree_count": len(ward_records),
        "ward_leg_backend_check_count": ward_leg_count,
        "ward_all_passed": ward_passed,
        "ward_records": ward_records,
        "all_passed": all_passed,
        "result": "PASS" if all_passed else "FAIL",
    }


def _build_summary_payload(
    spec: Mapping[str, Any],
    raw_artifact: Mapping[str, Any],
    dimension_artifact: Mapping[str, Any],
    backend_artifact: Mapping[str, Any],
) -> dict[str, Any]:
    raw = raw_artifact["payload"]
    dimension = dimension_artifact["payload"]
    backend = backend_artifact["payload"]
    checks = {
        "raw_target_manifest_complete": (
            raw["total_record_count"] == spec["acceptance"]["raw_target_count_total"]
        ),
        "dimension_separation_passed": dimension["all_passed"] is True,
        "target_backend_agreement_passed": backend["target_agreements_all_passed"] is True,
        "ward_identities_passed": backend["ward_all_passed"] is True,
        "full_raw_coefficient_solve_connected": False,
    }
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": TARGET_INFRASTRUCTURE_STATUS,
        "gate0_complete": False,
        "blocker": INCOMPLETE_BLOCKER,
        "scope": "target_infrastructure_only",
        "checks": checks,
        "counts": {
            "raw_targets": raw["total_record_count"],
            "dimension_audits": dimension["audit_count"],
            "backend_agreements": backend["target_agreement_count"],
            "ward_leg_backend_checks": backend["ward_leg_backend_check_count"],
        },
        "certificate_hashes": {
            "FrozenRawTargetManifest": raw_artifact["content_hash"],
            "DimensionSeparationCertificate": dimension_artifact["content_hash"],
            "TargetBackendAgreementCertificate": backend_artifact["content_hash"],
        },
        "mathematical_completion_claimed": False,
    }


def _write_bundle(
    spec: Mapping[str, Any], output_dir: Path
) -> tuple[Path, dict[str, dict[str, Any]], dict[str, Any]]:
    stage_spec_hash = canonical_json_hash(spec)
    stage_artifact = make_artifact(
        artifact_type="StageSpec",
        spec_hash=stage_spec_hash,
        payload=spec,
    )
    raw_artifact = make_artifact(
        artifact_type="FrozenRawTargetManifest",
        spec_hash=stage_spec_hash,
        payload=_build_raw_target_payload(spec),
        upstream_hashes=[stage_artifact["content_hash"]],
    )
    dimension_artifact = make_artifact(
        artifact_type="DimensionSeparationCertificate",
        spec_hash=stage_spec_hash,
        payload=_build_dimension_certificate_payload(spec, raw_artifact["payload"]),
        upstream_hashes=[raw_artifact["content_hash"]],
    )
    backend_artifact = make_artifact(
        artifact_type="TargetBackendAgreementCertificate",
        spec_hash=stage_spec_hash,
        payload=_build_backend_certificate_payload(spec, raw_artifact["payload"]),
        upstream_hashes=[raw_artifact["content_hash"]],
    )
    summary_artifact = make_artifact(
        artifact_type="Gate0TargetAuditSummary",
        spec_hash=stage_spec_hash,
        payload=_build_summary_payload(
            spec,
            raw_artifact,
            dimension_artifact,
            backend_artifact,
        ),
        upstream_hashes=[
            dimension_artifact["content_hash"],
            backend_artifact["content_hash"],
        ],
    )
    artifacts = {
        _ARTIFACT_PATHS["StageSpec"]: stage_artifact,
        _ARTIFACT_PATHS["FrozenRawTargetManifest"]: raw_artifact,
        _ARTIFACT_PATHS["DimensionSeparationCertificate"]: dimension_artifact,
        _ARTIFACT_PATHS["TargetBackendAgreementCertificate"]: backend_artifact,
        _ARTIFACT_PATHS["Gate0TargetAuditSummary"]: summary_artifact,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=stage_spec_hash,
        root_hashes=[summary_artifact["content_hash"]],
    )
    for logical_path, artifact in artifacts.items():
        write_artifact(output_dir / logical_path, artifact)
    manifest_path = write_artifact(output_dir / _BUNDLE_NAME, manifest)
    return manifest_path, artifacts, manifest


def _load_strict_artifacts(manifest_path: Path) -> dict[str, dict[str, Any]]:
    manifest = read_artifact(manifest_path)
    members = manifest["payload"]["members"]
    observed_paths = {member["path"] for member in members}
    required_paths = set(_ARTIFACT_PATHS.values())
    if observed_paths != required_paths:
        raise Gate0AuditError(
            f"Gate-0 bundle paths differ from the strict contract: "
            f"observed {sorted(observed_paths)}, required {sorted(required_paths)}"
        )
    artifacts: dict[str, dict[str, Any]] = {}
    for artifact_type, logical_path in _ARTIFACT_PATHS.items():
        artifact = read_artifact(manifest_path.parent / logical_path)
        if artifact["artifact_type"] != artifact_type:
            raise Gate0AuditError(
                f"{logical_path} has type {artifact['artifact_type']!r}, expected {artifact_type!r}"
            )
        artifacts[artifact_type] = artifact
    return artifacts


def _require_exact_dependencies(artifacts: Mapping[str, Mapping[str, Any]]) -> None:
    stage = artifacts["StageSpec"]
    raw = artifacts["FrozenRawTargetManifest"]
    dimension = artifacts["DimensionSeparationCertificate"]
    backend = artifacts["TargetBackendAgreementCertificate"]
    summary = artifacts["Gate0TargetAuditSummary"]
    expected = {
        "StageSpec": [],
        "FrozenRawTargetManifest": [stage["content_hash"]],
        "DimensionSeparationCertificate": [raw["content_hash"]],
        "TargetBackendAgreementCertificate": [raw["content_hash"]],
        "Gate0TargetAuditSummary": sorted(
            [dimension["content_hash"], backend["content_hash"]]
        ),
    }
    for artifact_type, upstreams in expected.items():
        if artifacts[artifact_type]["upstream_hashes"] != upstreams:
            raise Gate0AuditError(
                f"{artifact_type} dependencies differ from the strict Gate-0 DAG"
            )


def _assert_payload_equal(name: str, observed: Any, expected: Any) -> None:
    if canonical_json_bytes(observed) != canonical_json_bytes(expected):
        raise Gate0AuditError(
            f"{name} does not match an independent regeneration from the StageSpec"
        )


def verify_gate0_target_bundle(
    bundle: str | Path,
    *,
    expected_manifest_hash: str | None = None,
) -> dict[str, Any]:
    """Strictly verify the DAG and regenerate every scientific Gate-0 claim.

    ``bundle`` may be either the bundle directory or its ``bundle.json`` path.
    Supplying ``expected_manifest_hash`` additionally pins the whole artifact
    set to a previously published root manifest.
    """

    candidate = Path(bundle)
    manifest_path = candidate / _BUNDLE_NAME if candidate.is_dir() else candidate
    graph = verify_bundle_manifest(
        manifest_path,
        expected_manifest_hash=expected_manifest_hash,
    )
    artifacts = _load_strict_artifacts(manifest_path)
    _require_exact_dependencies(artifacts)

    stage_artifact = artifacts["StageSpec"]
    spec = _load_stage_spec(stage_artifact["payload"])
    stage_spec_hash = canonical_json_hash(spec)
    if stage_artifact["spec_hash"] != stage_spec_hash:
        raise Gate0AuditError("StageSpec artifact spec_hash does not hash its payload")
    if any(artifact["spec_hash"] != stage_spec_hash for artifact in artifacts.values()):
        raise Gate0AuditError("not every Gate-0 artifact is bound to the StageSpec hash")

    raw_artifact = artifacts["FrozenRawTargetManifest"]
    expected_raw = _build_raw_target_payload(spec)
    _assert_payload_equal("FrozenRawTargetManifest", raw_artifact["payload"], expected_raw)

    dimension_artifact = artifacts["DimensionSeparationCertificate"]
    expected_dimension = _build_dimension_certificate_payload(spec, expected_raw)
    _assert_payload_equal(
        "DimensionSeparationCertificate",
        dimension_artifact["payload"],
        expected_dimension,
    )

    backend_artifact = artifacts["TargetBackendAgreementCertificate"]
    expected_backend = _build_backend_certificate_payload(spec, expected_raw)
    _assert_payload_equal(
        "TargetBackendAgreementCertificate",
        backend_artifact["payload"],
        expected_backend,
    )

    summary_artifact = artifacts["Gate0TargetAuditSummary"]
    expected_summary = _build_summary_payload(
        spec,
        raw_artifact,
        dimension_artifact,
        backend_artifact,
    )
    _assert_payload_equal("Gate0TargetAuditSummary", summary_artifact["payload"], expected_summary)

    summary = summary_artifact["payload"]
    if summary["status"] != TARGET_INFRASTRUCTURE_STATUS:
        raise Gate0AuditError("Gate-0 target audit emitted an unauthorized status")
    if summary["gate0_complete"] is not False or summary["blocker"] != INCOMPLETE_BLOCKER:
        raise Gate0AuditError("Gate-0 target audit incorrectly removed its completion blocker")
    if summary["mathematical_completion_claimed"] is not False:
        raise Gate0AuditError("target infrastructure cannot claim mathematical completion")

    return {
        "manifest_path": str(manifest_path),
        "manifest_hash": graph.manifest_hash,
        "artifact_count": graph.artifact_count,
        "root_hashes": list(graph.root_hashes),
        "status": summary["status"],
        "gate0_complete": summary["gate0_complete"],
        "blocker": summary["blocker"],
        "counts": dict(summary["counts"]),
    }


def run_gate0_target_audit(
    spec: Mapping[str, Any] | str | Path,
    out: str | Path,
) -> dict[str, Any]:
    """Build and strictly self-verify a persistent Gate-0 target bundle."""

    loaded_spec = _load_stage_spec(spec)
    output_dir = Path(out)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path, _, manifest = _write_bundle(loaded_spec, output_dir)
    return verify_gate0_target_bundle(
        manifest_path,
        expected_manifest_hash=manifest["content_hash"],
    )


# Explicit spelling for callers that want the strictness visible at call sites.
strict_verify_gate0_target_bundle = verify_gate0_target_bundle


__all__ = [
    "CUT_TYPES",
    "Gate0AuditError",
    "INCOMPLETE_BLOCKER",
    "TARGET_INFRASTRUCTURE_STATUS",
    "run_gate0_target_audit",
    "strict_verify_gate0_target_bundle",
    "verify_gate0_target_bundle",
]
