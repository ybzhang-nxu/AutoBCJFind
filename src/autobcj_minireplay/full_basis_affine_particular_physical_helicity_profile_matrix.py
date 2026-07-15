"""Pilot physical-helicity maps for the frozen affine-particular support.

This development stage consumes only the promoted intercept/slope support,
the coefficient-free descriptor dictionaries, and the already frozen Stage-S
profile artifacts.  It never opens a canonical-kernel vector or a reduction
backend.  The two-profile pilot writes no artifacts and exists solely to
freeze the result contract before a sixteen-profile scratch build is allowed.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from fractions import Fraction
import gc
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import resource
import tempfile
import time
from typing import Any, Iterable, Iterator, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from . import full_basis_affine_particular_support_promotion as promotion
from . import stage_s_4d_scalarization_inventory as stage_s
from . import stage_s_all207_direct_scalar_map_batch as stage_a
from .stage04i.finite_field import FFOps


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/full_basis_affine_particular_physical_helicity_profile_matrix_5pt.yaml"
)
DEFAULT_PROMOTION_ARTIFACT_ROOT = Path(
    "artifacts/full-basis-affine-particular-support-promotion-cas"
)
DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT = (
    ROOT / "artifacts/full-basis-residual-support-classification"
)
DEFAULT_EXTENSION_ARTIFACT_ROOT = (
    ROOT / "artifacts/full-basis-all-orbit-physical-descriptor-dictionary-extension"
)
DEFAULT_PROFILE_ARTIFACT_ROOT = (
    ROOT / "artifacts/stage-s-all207-physical-helicity-profile-matrix"
)
DEFAULT_ARTIFACT_ROOT = Path(
    "artifacts/full-basis-affine-particular-physical-helicity-profile-matrix-cas"
)
DEFAULT_PARTICULAR_PLSZ_ARTIFACT_ROOT = (
    ROOT / "artifacts/full-basis-affine-particular-p-lsz-projection"
)

STAGE_ID = "5pt-full-basis-affine-particular-physical-helicity-profile-matrix-v1"
PILOT_DISCOVERY_STATUS = "AFFINE_PARTICULAR_PHYSICAL_HELICITY_PROFILE_MATRIX_PILOT_COMPLETE_UNREGISTERED"
PILOT_STATUS = "AFFINE_PARTICULAR_PHYSICAL_HELICITY_PROFILE_MATRIX_PILOT_REGISTERED_REPLAY_COMPLETE"
FULL16_STATUS = "AFFINE_PARTICULAR_PHYSICAL_HELICITY_FULL16_SCRATCH_COMPLETE"
PROFILE_MAP_TYPE = "FullBasisAffineParticularPhysicalHelicityProfileAffineMap"
MATRIX_TYPE = "FullBasisAffineParticularPhysicalHelicityProfileMatrix"
CLEAN_REPLAY_TYPE = (
    "FullBasisAffineParticularPhysicalHelicityProfileMatrixCleanReplay"
)
SPEC_STATUS = "AFFINE_PARTICULAR_PHYSICAL_HELICITY_PROFILE_MATRIX_PILOT_REGISTERED_FULL16_SCRATCH_AUTHORIZED"
PENDING_STATUS = "P_LSZ_PARTICULAR_PROOF_PENDING"
VECTOR_KINDS = ("AFFINE_INTERCEPT", "AFFINE_SLOPE")
STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
Exponent = tuple[int, int, int, int, int]


class FullBasisAffineParticularPhysicalHelicityProfileMatrixError(ValueError):
    """A frozen support, descriptor, profile, map, or boundary changed."""


class _ScientificBlocker(Exception):
    def __init__(self, reason_code: str, evidence: Mapping[str, Any]):
        super().__init__(reason_code)
        self.reason_code = reason_code
        self.evidence = dict(evidence)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"{label} must be an array"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"cannot hash {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _source_sha256(relative_path: str) -> str:
    return _sha256_file(ROOT / relative_path)


def _imported_modules(source: str) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module)
            else:
                modules.update(alias.name for alias in node.names)
    return modules


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(dict(spec))


def _frozen_profile_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("execution", None)
    return canonical_json_hash(scientific)


def _load_yaml(path: Path, label: str) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"cannot load {label}: {exc}"
        ) from exc
    return dict(_mapping(parsed, label))


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_promotion",
            "upstream_particular_p_lsz",
            "upstream_dictionaries",
            "frozen_profile_matrix",
            "pre_registered_472",
            "support_contract",
            "descriptor_contract",
            "pilot_gate",
            "reserved_artifact_plan",
            "forbidden_visibility",
            "claim_boundary",
        },
        "affine-particular profile-matrix StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "exact_affine_particular_two_vector_physical_helicity_profile_matrix_with_offshell_lsz_pending_branch"
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "StageSpec identity changed"
        )

    pins = _mapping(spec["source_pins"], "source pins")
    for prefix in (
        "module",
        "script",
        "artifact_dag",
        "promotion",
        "stage_s",
        "stage_a",
        "frozen_profile_matrix",
        "particular_p_lsz",
    ):
        if _source_sha256(pins[f"{prefix}_path"]) != pins[f"{prefix}_sha256"]:
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"source pin {prefix} changed"
            )
    source = (ROOT / pins["module_path"]).read_text(encoding="utf-8")
    imports = _imported_modules(source)
    forbidden = set(
        _sequence(pins["forbidden_production_imports"], "forbidden imports")
    )
    forbidden_suffixes = {name.rsplit(".", 1)[-1] for name in forbidden}
    opened = {
        name
        for name in imports
        if name in forbidden or name.rsplit(".", 1)[-1] in forbidden_suffixes
    }
    if opened:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"forbidden production import opened: {sorted(opened)}"
        )

    upstream = _mapping(spec["upstream_promotion"], "promotion upstream")
    promotion_spec_path = ROOT / upstream["stage_spec_path"]
    promotion_spec = promotion.load_stage_spec(promotion_spec_path)
    if (
        _sha256_file(promotion_spec_path) != upstream["stage_spec_raw_sha256"]
        or promotion.stage_spec_hash(promotion_spec)
        != upstream["stage_spec_sha256"]
        or upstream["certificate_sha256"]
        != "17c1014d0a17b959217d4e259a7485b10c8f51c8c2017e9454d9cb2d9fe969fa"
        or upstream["clean_replay_sha256"]
        != "3b8321ab3fe4f0983eac879547b8755f15b571672143ee8134d7fdf4e711830f"
        or upstream["ordered_support_chunk_count"] != 168
        or upstream["support_union_count"] != 909_517
        or upstream["canonical_kernel_vector_artifact_open_count"] != 0
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "promotion closure changed"
        )

    particular_p_lsz = _mapping(
        spec["upstream_particular_p_lsz"], "particular P_LSZ upstream"
    )
    particular_p_lsz_spec_path = ROOT / particular_p_lsz["stage_spec_path"]
    particular_p_lsz_spec = _load_yaml(
        particular_p_lsz_spec_path, "particular P_LSZ StageSpec"
    )
    if (
        _sha256_file(particular_p_lsz_spec_path)
        != particular_p_lsz["stage_spec_raw_sha256"]
        or canonical_json_hash(particular_p_lsz_spec)
        != particular_p_lsz["stage_spec_sha256"]
        or particular_p_lsz["vector_projection_sha256s"]
        != [
            "3de9fa277c9717ac3f287aabfb94f02a2f481b08dc1e09c62a2a5b7843b1e560",
            "192f25b3f0db5368b9ab8d899f5437d010fea147fabd55f2df741f1e54c75c5a",
        ]
        or particular_p_lsz["certificate_sha256"]
        != "c0195924f3f06dda935cb3421047e038d6ab96eff03df41d888f3acbe9712b84"
        or particular_p_lsz["clean_replay_sha256"]
        != "e7fbbf12d6ded9292094baaf826b84e34feed2bb591de2e711fcb524ef61acd7"
        or particular_p_lsz["intercept_projected_category1_count"] != 504_940
        or particular_p_lsz["slope_projected_category1_count"] != 254_840
        or particular_p_lsz["category1_records_excluded_from_472_scalar_maps"]
        is not True
        or particular_p_lsz["direct_reduction_still_pending"] is not True
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "particular P_LSZ lineage changed"
        )

    dictionaries = _mapping(spec["upstream_dictionaries"], "dictionaries")
    base = _mapping(dictionaries["base"], "base dictionary")
    extension = _mapping(dictionaries["extension"], "extension dictionary")
    if (
        base["dictionary_sha256"]
        != promotion_spec["upstream_base_dictionary"]["dictionary_sha256"]
        or base["descriptor_count"] != 1_591_610
        or base["ordered_chunk_count"] != 389
        or extension["extension_sha256"]
        != promotion_spec["upstream_dictionary_extension"]["extension_sha256"]
        or extension["clean_replay_sha256"]
        != promotion_spec["upstream_dictionary_extension"]["clean_replay_sha256"]
        or extension["descriptor_count"] != 1_386_268
        or extension["ordered_chunk_count"] != 339
        or dictionaries["combined_descriptor_count"] != 2_977_878
        or dictionaries["particular_base_covered_count"] != 585_880
        or dictionaries["particular_extension_covered_count"] != 323_637
        or any(
            dictionaries[key] is not True
            for key in (
                "every_one_of_728_chunks_must_be_replayed_and_every_digest_rehashed",
                "only_particular_union_components_retained_after_full_audit",
                "dictionary_is_frozen_coefficient_free_and_result_independent",
            )
        )
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "dictionary boundary changed"
        )

    frozen = _mapping(spec["frozen_profile_matrix"], "frozen profile matrix")
    frozen_spec_path = ROOT / frozen["stage_spec_path"]
    frozen_spec = _load_yaml(frozen_spec_path, "frozen profile StageSpec")
    selection_path = ROOT / frozen["selection_path"]
    selection = _load_yaml(selection_path, "frozen profile selection")
    if (
        _sha256_file(frozen_spec_path) != frozen["stage_spec_raw_sha256"]
        or _frozen_profile_stage_spec_hash(frozen_spec)
        != frozen["stage_spec_sha256"]
        or _sha256_file(selection_path) != frozen["selection_raw_sha256"]
        or canonical_json_hash(selection) != frozen["selection_canonical_sha256"]
        or frozen["matrix_sha256"]
        != "810530f0445df9da586402237bdd402d3238a9b557cfd4e1b3e03cd5dc98ced6"
        or frozen["clean_replay_sha256"]
        != "f25f44147667af9756202086a4511cb28dab24da9a76f2399145bd6c85bc883a"
        or frozen["profile_count"] != 16
        or len(frozen["profile_sha256s"]) != 16
        or frozen["no_profile_generation_retry_replacement_or_new_point_selection"]
        is not True
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "frozen 16-profile selection/closure changed"
        )

    inventory = _mapping(spec["pre_registered_472"], "472 inventory")
    stage_a_spec_path = ROOT / inventory["stage_a_spec_path"]
    stage_a_spec = stage_a.load_stage_spec(stage_a_spec_path)
    if (
        _sha256_file(stage_a_spec_path) != inventory["stage_a_spec_raw_sha256"]
        or stage_a.stage_spec_hash(stage_a_spec) != inventory["stage_a_spec_sha256"]
        or inventory["ordered_exponent_count"] != 472
        or inventory["ordered_exponents_sha256"]
        != stage_a_spec["pre_registered_472_structural_inventory"][
            "ordered_exponents_sha256"
        ]
        or inventory["route_scaleless_exponent_count"] != 296
        or inventory["compared_only_after_actual_maps_are_complete"] is not True
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "pre-registered 472 boundary changed"
        )

    support = _mapping(spec["support_contract"], "support contract")
    if (
        support["vector_order"] != list(VECTOR_KINDS)
        or support["AFFINE_INTERCEPT"]["aggregate_record_count"] != 909_517
        or support["AFFINE_SLOPE"]["aggregate_record_count"] != 449_631
        or support["AFFINE_INTERCEPT"]["formal_external_graph_count"]
        != 504_940
        or support["AFFINE_SLOPE"]["formal_external_graph_count"]
        != 254_840
        or any(
            support[key] is not True
            for key in (
                "intercept_and_slope_maps_never_added_without_explicit_Dspin_affine_pair",
                "category_roots_used_only_for_count_and_zero_tree_provenance_audit",
                "aggregate_roots_are_the_only_coefficient_source_for_scalar_maps",
            )
        )
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "support contract changed"
        )
    descriptor = _mapping(spec["descriptor_contract"], "descriptor contract")
    if (
        descriptor["schema_id"] != stage_s.DESCRIPTOR_SCHEMA_ID
        or descriptor["component_count"] != 6
        or descriptor["unresolved_zero_tree_status"] != PENDING_STATUS
        or descriptor["unresolved_zero_tree_must_never_be_called_scaleless"]
        is not True
        or descriptor[
            "categories_0_2_3_4_use_exact_tensor_route_prefactor_scalarization"
        ]
        is not True
        or descriptor["profile_prime_rational_remap_required"] is not True
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "descriptor scalarization boundary changed"
        )
    pilot = _mapping(spec["pilot_gate"], "pilot gate")
    _exact_keys(
        pilot,
        {
            "selected_profile_indices",
            "selected_profile_rule",
            "selected_profile_ids",
            "selected_primes",
            "vector_indices",
            "profile_count",
            "vector_count",
            "pilot_artifact_write_count",
            "pilot_result_registered",
            "registered_pilot_result_sha256",
            "registered_pilot_result_hash_scope",
            "registered_pilot_result",
            "full_16_profile_scratch_authorized",
            "full_16_profile_execution_must_fail_closed_until_pilot_registration",
            "full_16_execution_plan",
        },
        "pilot gate",
    )
    if (
        pilot["selected_profile_indices"] != [0, 8]
        or pilot["selected_primes"] != [2_147_483_497, 2_147_483_489]
        or pilot["vector_indices"] != [0, 1]
        or pilot["profile_count"] != 2
        or pilot["vector_count"] != 2
        or pilot["pilot_artifact_write_count"] != 0
        or pilot["pilot_result_registered"] is not True
        or pilot["registered_pilot_result_sha256"]
        != "b510ec11d29a3e55a210301b79616b908d8cb38c5add9309b70265d33fe273d2"
        or pilot["registered_pilot_result_hash_scope"]
        != "canonical_discovery_payload_without_stage_spec_hash_or_registration_mutation"
        or pilot["full_16_profile_scratch_authorized"] is not True
        or pilot[
            "full_16_profile_execution_must_fail_closed_until_pilot_registration"
        ]
        is not True
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "pilot discovery gate changed"
        )
    registered = _mapping(
        pilot["registered_pilot_result"], "registered pilot result"
    )
    _exact_keys(
        registered,
        {
            "schema_version",
            "discovery_payload_sha256",
            "hash_scope",
            "scientific_outcome",
            "support_union_count",
            "dictionary_rehashed_descriptor_count",
            "P_LSZ_pending_descriptor_count_by_vector",
            "promotion_support_audit",
            "dictionary_audit",
            "particular_structure_audit",
            "frozen_profile_audit",
            "pre_registered_472_audit",
            "profile_results",
            "profile_results_sha256",
            "first_non_scaleless_actual_witness",
            "first_out_of_pre_registered_472_witness",
            "two_profile_two_vector_pilot_complete",
            "pilot_artifact_write_count",
            "canonical_kernel_vector_artifact_open_count",
            "Kira_backend_or_artifact_opened",
            "IBP_or_reduction_table_consumed",
            "known_formula_target_or_validation_protocol_consumed",
            "P_LSZ_particular_proof_complete",
            "unresolved_zero_tree_support_called_scaleless",
            "scientific_full_numerator_certificate",
        },
        "registered pilot result",
    )
    if (
        registered["schema_version"] != 1
        or registered["discovery_payload_sha256"]
        != pilot["registered_pilot_result_sha256"]
        or registered["hash_scope"]
        != pilot["registered_pilot_result_hash_scope"]
        or registered["scientific_outcome"]
        != "PILOT_NON_SCALELESS_OR_OUT_OF_472_WITNESS_FOUND"
        or registered["support_union_count"] != 909_517
        or registered["dictionary_rehashed_descriptor_count"] != 2_977_878
        or registered["P_LSZ_pending_descriptor_count_by_vector"]
        != [504_940, 254_840]
        or registered["profile_results_sha256"]
        != canonical_json_hash(registered["profile_results"])
        or registered["two_profile_two_vector_pilot_complete"] is not True
        or registered["pilot_artifact_write_count"] != 0
        or registered["canonical_kernel_vector_artifact_open_count"] != 0
        or any(
            registered[key] is not False
            for key in (
                "Kira_backend_or_artifact_opened",
                "IBP_or_reduction_table_consumed",
                "known_formula_target_or_validation_protocol_consumed",
                "P_LSZ_particular_proof_complete",
                "unresolved_zero_tree_support_called_scaleless",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "registered pilot result changed"
        )
    execution_plan = _mapping(
        pilot["full_16_execution_plan"], "full 16 execution plan"
    )
    if dict(execution_plan) != {
        "profile_evaluation_order": list(range(16)),
        "worker_count": 1,
        "shared_909517_structure_build_count": 1,
        "maximum_concurrent_profile_polynomial_caches": 1,
        "pilot_retain_affine_records": False,
        "full16_retain_exact_472_affine_records": True,
        "explicit_gc_after_each_profile": True,
        "per_profile_elapsed_and_rss_required": True,
        "required_process_swap_delta_kib": 0,
        "expected_actual_union_count_per_vector": 472,
        "expected_actual_union_sha256": (
            "dcb8c1107b66b06cf4c22d822d4c86fa231d3cbce9ee62366696f3975cbf7111"
        ),
        "expected_outside_pre_registered_472_count": 0,
        "expected_outside_pre_registered_472_sha256": (
            "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945"
        ),
        "expected_P_LSZ_pending_count_by_vector": [504_940, 254_840],
        "pilot_observed_peak_rss_kib": 3_245_812,
        "projected_full16_peak_rss_kib": 4_194_304,
        "hard_max_rss_kib": 5_242_880,
        "projected_peak_below_20GiB": True,
    }:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "full 16 bounded execution plan changed"
        )
    plan = _mapping(spec["reserved_artifact_plan"], "artifact plan")
    if (
        plan["profile_affine_map_type"] != PROFILE_MAP_TYPE
        or plan["profile_affine_map_count"] != 16
        or plan["profile_affine_record_count"] != 472
        or plan["source_basis_id"] != "pentagon_adjacent_5pt"
        or plan["record_format"]
        != [
            "source_exponent_a1_to_a5",
            "affine_intercept_coefficient_mod_prime",
            "affine_slope_coefficient_mod_prime",
        ]
        or plan["ordered_exponents_sha256"]
        != "dcb8c1107b66b06cf4c22d822d4c86fa231d3cbce9ee62366696f3975cbf7111"
        or plan["matrix_type"] != MATRIX_TYPE
        or plan["clean_replay_type"] != CLEAN_REPLAY_TYPE
        or plan["profile_map_commitments_strictly_increasing_by_profile_index"]
        is not True
        or plan[
            "clean_replay_live_rebuilds_all_16_times_472_records_byte_identical"
        ]
        is not True
        or plan["pilot_writes_no_artifacts"] is not True
        or plan["default_output_is_tmp_only"] is not True
        or plan["formal_CAS_promotion_authorized"] is not False
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "reserved artifact boundary changed"
        )
    visibility = _mapping(spec["forbidden_visibility"], "forbidden visibility")
    if not visibility or any(value is not False for value in visibility.values()):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "forbidden visibility changed"
        )
    expected_claim = {
        "status": SPEC_STATUS,
        "frozen_promotion_support_consumed": True,
        "all_728_dictionary_chunks_rehashed": True,
        "frozen_16_profile_selection_reused_without_new_points": True,
        "two_profile_two_vector_pilot_complete": True,
        "pilot_result_pre_registered": True,
        "full_16_profile_scratch_authorized": True,
        "full_16_profile_matrix_complete": False,
        "P_LSZ_particular_proof_complete": False,
        "unresolved_zero_tree_support_called_scaleless": False,
        "current_207_dimensional_kernel_eliminated": False,
        "integration_reduction_backend_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "known_formula_target_or_validation_protocol_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    if dict(spec["claim_boundary"]) != expected_claim:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "claim boundary changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = _load_yaml(Path(path), "StageSpec")
    validate_stage_spec(spec)
    return spec


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


def _require_tmp_scratch_root(path: str | Path) -> Path:
    resolved = Path(path).resolve(strict=False)
    if not resolved.is_relative_to(Path("/tmp").resolve()):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "profile-matrix CAS writes are scratch-only under /tmp"
        )
    return resolved


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    verify_artifact(artifact)
    path = _cas_path(root, artifact["artifact_type"], artifact["content_hash"])
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = canonical_json_bytes(dict(artifact)) + b"\n"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{artifact['content_hash']}.", suffix=".tmp", dir=path.parent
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
            stored = read_artifact(path, expected_content_hash=artifact["content_hash"])
            if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
                raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                    "create-once profile-matrix CAS path differs"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _store_or_verify(
    root: Path,
    artifact: Mapping[str, Any],
    *,
    store: bool,
    verify_existing: bool,
) -> None:
    if store:
        _atomic_store(root, artifact)
    if verify_existing:
        stored = read_artifact(
            _cas_path(root, artifact["artifact_type"], artifact["content_hash"]),
            expected_content_hash=artifact["content_hash"],
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"stored {artifact['artifact_type']} differs from live rebuild"
            )


def _strict_artifact(
    root: Path, artifact_type: str, content_hash: str, spec_hash: str
) -> dict[str, Any]:
    artifact = read_artifact(
        _cas_path(root, artifact_type, content_hash),
        expected_content_hash=content_hash,
    )
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
    if artifact["artifact_type"] != artifact_type or artifact["spec_hash"] != spec_hash:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"foreign {artifact_type} artifact"
        )
    return artifact


def _load_particular_p_lsz_lineage(
    spec: Mapping[str, Any], root: Path
) -> dict[str, Any]:
    upstream = spec["upstream_particular_p_lsz"]
    vector_hashes = list(upstream["vector_projection_sha256s"])
    vector_artifacts = [
        _strict_artifact(
            root,
            upstream["vector_projection_type"],
            content_hash,
            upstream["stage_spec_sha256"],
        )
        for content_hash in vector_hashes
    ]
    expected_pending = [504_940, 254_840]
    for index, artifact in enumerate(vector_artifacts):
        payload = _mapping(artifact["payload"], "particular P_LSZ vector")
        projection = _mapping(payload["P_LSZ_projection"], "P_LSZ projection")
        if (
            payload.get("status") != upstream["status"]
            or payload.get("vector_index") != index
            or payload.get("vector_kind") != VECTOR_KINDS[index]
            or projection.get("projected_input_record_count")
            != expected_pending[index]
            or projection.get("projected_output_record_count") != 0
            or projection.get("projected_output_records_sha256")
            != "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945"
            or projection.get(
                "category1_killed_by_coefficientwise_graph_space_diagonal_zero"
            )
            is not True
            or projection.get("retained_coefficients_byte_identical_to_input_records")
            is not True
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"particular P_LSZ vector {index} changed"
            )
    certificate = _strict_artifact(
        root,
        upstream["certificate_type"],
        upstream["certificate_sha256"],
        upstream["stage_spec_sha256"],
    )
    clean = _strict_artifact(
        root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        upstream["stage_spec_sha256"],
    )
    cert_payload = _mapping(certificate["payload"], "particular P_LSZ certificate")
    clean_payload = _mapping(clean["payload"], "particular P_LSZ clean")
    if (
        certificate["upstream_hashes"] != sorted(vector_hashes)
        or cert_payload.get("vector_projection_sha256s") != vector_hashes
        or cert_payload.get("projection_summary", {}).get(
            "category1_graph_space_projected_record_count"
        )
        != 759_780
        or cert_payload.get("projection_summary", {}).get(
            "projected_category1_output_record_count"
        )
        != 0
        or clean_payload.get("certificate_sha256")
        != upstream["certificate_sha256"]
        or clean_payload.get(
            "both_vector_projection_roots_and_certificate_rebuilt_byte_identical"
        )
        is not True
        or clean_payload.get("category1_called_scaleless_IBP_offshell_or_integration_zero")
        is not False
        or clean_payload.get("scientific_full_numerator_certificate") is not False
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "particular P_LSZ certificate/clean changed"
        )
    return {
        "vector_projection_sha256s": vector_hashes,
        "certificate_sha256": upstream["certificate_sha256"],
        "clean_replay_sha256": upstream["clean_replay_sha256"],
        "projected_category1_count_by_vector": expected_pending,
        "projected_category1_output_record_count": 0,
        "categories_0_2_3_4_retained_coefficientwise_unchanged": True,
        "category1_called_scaleless_or_IBP_zero": False,
        "direct_reduction_still_pending": True,
    }


def _ordered_digest_hash(values: Iterable[bytes]) -> str:
    hasher = sha256()
    hasher.update(b"[")
    first = True
    for digest in sorted(values):
        if not first:
            hasher.update(b",")
        hasher.update(b'"' + digest.hex().encode("ascii") + b'"')
        first = False
    hasher.update(b"]")
    return hasher.hexdigest()


def _canonical_array_hasher_update(
    hasher: Any, value: Any, *, first: bool
) -> bool:
    if not first:
        hasher.update(b",")
    hasher.update(canonical_json_bytes(value))
    return False


@dataclass(slots=True)
class _SupportInputs:
    coefficients: tuple[dict[bytes, Fraction], dict[bytes, Fraction]]
    categories: tuple[dict[bytes, int], dict[bytes, int]]
    support_union: set[bytes]
    chunk_hashes: tuple[str, ...]
    audit: dict[str, Any]


def _scan_support_family(
    spec: Mapping[str, Any],
    root: Path,
    *,
    vector_kind: str,
    support_kind: str,
    root_hash: str,
) -> tuple[dict[bytes, Any], tuple[str, ...], dict[str, Any]]:
    upstream = spec["upstream_promotion"]
    artifact_type = (
        upstream["category_support_type"]
        if support_kind == "CATEGORY_EXPANDED"
        else upstream["aggregate_support_type"]
    )
    chunk_type = (
        upstream["category_chunk_type"]
        if support_kind == "CATEGORY_EXPANDED"
        else upstream["aggregate_chunk_type"]
    )
    family_root = _strict_artifact(
        root, artifact_type, root_hash, upstream["stage_spec_sha256"]
    )
    payload = _mapping(family_root["payload"], "support root")
    commitments = list(
        _sequence(payload["ordered_chunk_commitments"], "support commitments")
    )
    expected = spec["support_contract"][vector_kind]
    expected_count = expected[
        "category_record_count"
        if support_kind == "CATEGORY_EXPANDED"
        else "aggregate_record_count"
    ]
    expected_hash = expected[
        "category_records_sha256"
        if support_kind == "CATEGORY_EXPANDED"
        else "aggregate_records_sha256"
    ]
    if (
        payload.get("status") != promotion.STATUS
        or payload.get("vector_kind") != vector_kind
        or payload.get("support_kind") != support_kind
        or payload.get("support_record_count") != expected_count
        or payload.get("ordered_support_records_sha256") != expected_hash
        or payload.get("ordered_chunk_count") != len(commitments)
        or payload.get("ordered_chunk_commitments_sha256")
        != canonical_json_hash(commitments)
        or payload.get("descriptor_components_stored") is not False
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"{vector_kind} {support_kind} root changed"
        )
    output: dict[bytes, Any] = {}
    chunk_hashes: list[str] = []
    counts = [0] * 5
    record_hasher = sha256()
    record_hasher.update(b"[")
    record_first = True
    offset = 0
    previous: tuple[int, str] | str | None = None
    for chunk_index, raw_commitment in enumerate(commitments):
        commitment = _mapping(raw_commitment, "support chunk commitment")
        chunk_hash = _require_hash(commitment["chunk_sha256"], "support chunk")
        chunk = _strict_artifact(
            root, chunk_type, chunk_hash, upstream["stage_spec_sha256"]
        )
        chunk_payload = _mapping(chunk["payload"], "support chunk")
        records = list(_sequence(chunk_payload["records"], "support records"))
        if (
            commitment.get("chunk_index") != chunk_index
            or commitment.get("record_offset") != offset
            or commitment.get("record_count") != len(records)
            or commitment.get("records_sha256") != canonical_json_hash(records)
            or chunk_payload.get("chunk_index") != chunk_index
            or chunk_payload.get("record_offset") != offset
            or chunk_payload.get("record_count") != len(records)
            or chunk_payload.get("records_sha256") != canonical_json_hash(records)
            or chunk_payload.get("vector_kind") != vector_kind
            or chunk_payload.get("support_kind") != support_kind
            or chunk_payload.get("descriptor_components_stored") is not False
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                "support chunk partition changed"
            )
        for record in records:
            if support_kind == "CATEGORY_EXPANDED":
                if not isinstance(record, list) or len(record) != 4:
                    raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                        "category support record changed"
                    )
                category, digest_hex, numerator, denominator = record
                order_key: tuple[int, str] | str = (category, digest_hex)
                if type(category) is not int or not 0 <= category < 5:
                    raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                        "support category changed"
                    )
            else:
                if not isinstance(record, list) or len(record) != 3:
                    raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                        "aggregate support record changed"
                    )
                digest_hex, numerator, denominator = record
                category = None
                order_key = digest_hex
            _require_hash(digest_hex, "support descriptor")
            if (
                previous is not None
                and order_key <= previous
                or type(numerator) is not int
                or numerator == 0
                or type(denominator) is not int
                or denominator <= 0
                or math.gcd(abs(numerator), denominator) != 1
            ):
                raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                    "support record order or reduced rational changed"
                )
            digest = bytes.fromhex(digest_hex)
            if digest in output:
                raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                    "support descriptor duplicate or mixed provenance appeared"
                )
            output[digest] = (
                category if support_kind == "CATEGORY_EXPANDED" else Fraction(numerator, denominator)
            )
            if category is not None:
                counts[category] += 1
            record_first = _canonical_array_hasher_update(
                record_hasher, record, first=record_first
            )
            previous = order_key
        offset += len(records)
        chunk_hashes.append(chunk_hash)
    record_hasher.update(b"]")
    dictionary_commitments = [
        spec["upstream_dictionaries"]["base"]["dictionary_sha256"],
        spec["upstream_dictionaries"]["extension"]["extension_sha256"],
    ]
    if (
        offset != expected_count
        or len(output) != expected_count
        or record_hasher.hexdigest() != expected_hash
        or family_root["upstream_hashes"]
        != sorted({*dictionary_commitments, *chunk_hashes})
        or support_kind == "CATEGORY_EXPANDED"
        and counts != expected["category_counts"]
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"{vector_kind} {support_kind} full replay changed"
        )
    audit = {
        "record_count": offset,
        "records_sha256": record_hasher.hexdigest(),
        "chunk_count": len(chunk_hashes),
        "chunk_sha256s_sha256": canonical_json_hash(chunk_hashes),
        "category_counts": counts if support_kind == "CATEGORY_EXPANDED" else None,
        "formal_external_graph_count": counts[1]
        if support_kind == "CATEGORY_EXPANDED"
        else None,
    }
    return output, tuple(chunk_hashes), audit


def _load_promoted_support(
    spec: Mapping[str, Any], root: Path
) -> _SupportInputs:
    upstream = spec["upstream_promotion"]
    certificate = _strict_artifact(
        root,
        upstream["certificate_type"],
        upstream["certificate_sha256"],
        upstream["stage_spec_sha256"],
    )
    clean = _strict_artifact(
        root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        upstream["stage_spec_sha256"],
    )
    cert_payload = _mapping(certificate["payload"], "promotion certificate")
    if (
        cert_payload.get("status") != promotion.STATUS
        or cert_payload.get("canonical_kernel_vector_artifact_open_count") != 0
        or cert_payload.get("scientific_full_numerator_certificate") is not False
        or clean["payload"].get("certificate_sha256")
        != upstream["certificate_sha256"]
        or clean["payload"].get("all_168_support_chunks_rebuilt_byte_identical")
        is not True
        or clean["payload"].get("canonical_kernel_vector_artifact_open_count") != 0
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "promotion certificate/clean boundary changed"
        )

    coefficient_maps: list[dict[bytes, Fraction]] = []
    category_maps: list[dict[bytes, int]] = []
    all_chunk_hashes: list[str] = []
    family_audits: dict[str, Any] = {}
    support_root_hashes: list[str] = []
    vector_root_hashes: list[str] = []
    for vector_kind in VECTOR_KINDS:
        hashes = upstream["support_roots"][vector_kind]
        category_map, category_chunks, category_audit = _scan_support_family(
            spec,
            root,
            vector_kind=vector_kind,
            support_kind="CATEGORY_EXPANDED",
            root_hash=hashes["category"],
        )
        aggregate_map, aggregate_chunks, aggregate_audit = _scan_support_family(
            spec,
            root,
            vector_kind=vector_kind,
            support_kind="AGGREGATE",
            root_hash=hashes["aggregate"],
        )
        vector_root = _strict_artifact(
            root,
            upstream["vector_support_type"],
            hashes["vector"],
            upstream["stage_spec_sha256"],
        )
        vector_payload = _mapping(vector_root["payload"], "vector root")
        if (
            vector_payload.get("vector_kind") != vector_kind
            or vector_payload.get("category_support_root_sha256")
            != hashes["category"]
            or vector_payload.get("aggregate_support_root_sha256")
            != hashes["aggregate"]
            or vector_payload.get("canonical_kernel_vector_artifact_open_count") != 0
            or set(category_map) != set(aggregate_map)
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"{vector_kind} category/aggregate/vector closure changed"
            )
        category_maps.append(category_map)
        coefficient_maps.append(aggregate_map)
        all_chunk_hashes.extend(category_chunks)
        all_chunk_hashes.extend(aggregate_chunks)
        support_root_hashes.extend([hashes["category"], hashes["aggregate"]])
        vector_root_hashes.append(hashes["vector"])
        family_audits[vector_kind] = {
            "category": category_audit,
            "aggregate": aggregate_audit,
            "vector_root_sha256": hashes["vector"],
        }
    support_union = set(coefficient_maps[0]) | set(coefficient_maps[1])
    if (
        not set(coefficient_maps[1]) <= set(coefficient_maps[0])
        or len(support_union) != upstream["support_union_count"]
        or _ordered_digest_hash(support_union) != upstream["support_union_sha256"]
        or len(all_chunk_hashes) != upstream["ordered_support_chunk_count"]
        or canonical_json_hash(all_chunk_hashes)
        != upstream["ordered_support_chunk_sha256s_sha256"]
        or cert_payload["artifact_topology"].get("support_root_sha256s")
        != support_root_hashes
        or cert_payload["artifact_topology"].get("vector_root_sha256s")
        != vector_root_hashes
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "promoted support union/topology changed"
        )
    promotion_spec = promotion.load_stage_spec(
        ROOT / upstream["stage_spec_path"]
    )
    expected_clean_upstreams = sorted(
        {
            upstream["certificate_sha256"],
            *all_chunk_hashes,
            *support_root_hashes,
            *vector_root_hashes,
            promotion_spec["upstream_base_dictionary"]["dictionary_sha256"],
            promotion_spec["upstream_dictionary_extension"]["extension_sha256"],
            promotion_spec["upstream_dictionary_extension"]["clean_replay_sha256"],
            promotion_spec["upstream_blocker_evidence"]["blocker_sha256"],
        }
    )
    if clean["upstream_hashes"] != expected_clean_upstreams:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "promotion clean lineage changed"
        )
    audit = {
        "certificate_sha256": upstream["certificate_sha256"],
        "clean_replay_sha256": upstream["clean_replay_sha256"],
        "family_audits": family_audits,
        "ordered_support_chunk_count": len(all_chunk_hashes),
        "ordered_support_chunk_sha256s_sha256": canonical_json_hash(
            all_chunk_hashes
        ),
        "support_union_count": len(support_union),
        "support_union_sha256": _ordered_digest_hash(support_union),
        "intercept_and_slope_kept_separate": True,
        "category_coefficients_used_for_scalar_maps": False,
        "aggregate_coefficients_are_only_scalar_map_source": True,
        "canonical_kernel_vector_artifact_open_count": 0,
    }
    return _SupportInputs(
        coefficients=(coefficient_maps[0], coefficient_maps[1]),
        categories=(category_maps[0], category_maps[1]),
        support_union=support_union,
        chunk_hashes=tuple(all_chunk_hashes),
        audit=audit,
    )


@dataclass(slots=True)
class _DescriptorInputs:
    components: dict[bytes, list[Any]]
    audit: dict[str, Any]


def _validate_descriptor_record(raw: Any, label: str) -> tuple[bytes, str, list[Any]]:
    if not isinstance(raw, list) or len(raw) != 2:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"{label} descriptor record changed"
        )
    digest_hex = _require_hash(raw[0], f"{label} descriptor")
    components = stage_s._validate_descriptor_components(raw[1])
    if sha256(
        canonical_json_bytes([stage_s.DESCRIPTOR_SCHEMA_ID, components])
    ).hexdigest() != digest_hex:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"{label} descriptor preimage hash changed"
        )
    return bytes.fromhex(digest_hex), digest_hex, components


def _scan_dictionaries(
    spec: Mapping[str, Any],
    support: _SupportInputs,
    *,
    base_root: Path,
    extension_root: Path,
) -> _DescriptorInputs:
    dictionaries = spec["upstream_dictionaries"]
    base = dictionaries["base"]
    base_artifact = _strict_artifact(
        base_root,
        base["dictionary_type"],
        base["dictionary_sha256"],
        base["stage_spec_sha256"],
    )
    base_payload = _mapping(base_artifact["payload"], "base dictionary")
    base_commitments = list(base_payload["ordered_chunk_commitments"])
    if (
        len(base_commitments) != base["ordered_chunk_count"]
        or canonical_json_hash(base_commitments)
        != base["ordered_chunk_commitments_sha256"]
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "base dictionary commitments changed"
        )
    wanted = support.support_union
    components: dict[bytes, list[Any]] = {}
    base_hashes: set[bytes] = set()
    base_covered: set[bytes] = set()
    base_chunk_hashes: list[str] = []
    base_hasher = sha256()
    base_hasher.update(b"[")
    base_first = True
    base_offset = 0
    base_previous: str | None = None
    for chunk_index, raw_commitment in enumerate(base_commitments):
        commitment = _mapping(raw_commitment, "base commitment")
        chunk_hash = _require_hash(commitment["chunk_sha256"], "base chunk")
        chunk = _strict_artifact(
            base_root, base["chunk_type"], chunk_hash, base["stage_spec_sha256"]
        )
        payload = _mapping(chunk["payload"], "base chunk")
        records = list(payload["records"])
        for raw in records:
            digest, digest_hex, descriptor_components = _validate_descriptor_record(
                raw, "base"
            )
            if base_previous is not None and digest_hex <= base_previous:
                raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                    "base descriptor order/uniqueness changed"
                )
            base_previous = digest_hex
            base_hashes.add(digest)
            if digest in wanted:
                components[digest] = descriptor_components
                base_covered.add(digest)
            if not base_first:
                base_hasher.update(b",")
            base_hasher.update(b'"' + digest_hex.encode("ascii") + b'"')
            base_first = False
        if (
            commitment.get("chunk_index") != chunk_index
            or commitment.get("record_offset") != base_offset
            or commitment.get("record_count") != len(records)
            or commitment.get("records_sha256") != canonical_json_hash(records)
            or payload.get("record_offset") != base_offset
            or payload.get("records_sha256") != canonical_json_hash(records)
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                "base chunk partition changed"
            )
        base_offset += len(records)
        base_chunk_hashes.append(chunk_hash)
    base_hasher.update(b"]")
    if (
        base_offset != base["descriptor_count"]
        or len(base_hashes) != base_offset
        or base_hasher.hexdigest() != base["ordered_descriptor_hashes_sha256"]
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "complete base dictionary audit changed"
        )

    extension = dictionaries["extension"]
    extension_artifact = _strict_artifact(
        extension_root,
        extension["extension_type"],
        extension["extension_sha256"],
        extension["stage_spec_sha256"],
    )
    extension_clean = _strict_artifact(
        extension_root,
        extension["clean_replay_type"],
        extension["clean_replay_sha256"],
        extension["stage_spec_sha256"],
    )
    extension_payload = _mapping(extension_artifact["payload"], "extension")
    extension_commitments = list(
        extension_payload["new_ordered_chunk_commitments"]
    )
    if (
        len(extension_commitments) != extension["ordered_chunk_count"]
        or canonical_json_hash(extension_commitments)
        != extension["ordered_chunk_commitments_sha256"]
        or extension_clean["payload"].get("extension_sha256")
        != extension["extension_sha256"]
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "extension root/clean commitments changed"
        )
    extension_covered: set[bytes] = set()
    extension_chunk_hashes: list[str] = []
    extension_hasher = sha256()
    extension_hasher.update(b"[")
    extension_first = True
    records_hasher = sha256()
    records_hasher.update(b"[")
    records_first = True
    extension_offset = 0
    extension_previous: str | None = None
    for chunk_index, raw_commitment in enumerate(extension_commitments):
        commitment = _mapping(raw_commitment, "extension commitment")
        chunk_hash = _require_hash(commitment["chunk_sha256"], "extension chunk")
        chunk = _strict_artifact(
            extension_root,
            extension["chunk_type"],
            chunk_hash,
            extension["stage_spec_sha256"],
        )
        payload = _mapping(chunk["payload"], "extension chunk")
        records = list(payload["records"])
        for raw in records:
            digest, digest_hex, descriptor_components = _validate_descriptor_record(
                raw, "extension"
            )
            if (
                extension_previous is not None
                and digest_hex <= extension_previous
                or digest in base_hashes
            ):
                raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                    "extension order, uniqueness, or base disjointness changed"
                )
            extension_previous = digest_hex
            if digest in wanted:
                if digest in components:
                    raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                        "selected descriptor occurs in both dictionaries"
                    )
                components[digest] = descriptor_components
                extension_covered.add(digest)
            if not extension_first:
                extension_hasher.update(b",")
            extension_hasher.update(b'"' + digest_hex.encode("ascii") + b'"')
            extension_first = False
            records_first = _canonical_array_hasher_update(
                records_hasher, raw, first=records_first
            )
        if (
            commitment.get("chunk_index") != chunk_index
            or commitment.get("record_offset") != extension_offset
            or commitment.get("record_count") != len(records)
            or commitment.get("records_sha256") != canonical_json_hash(records)
            or payload.get("record_offset") != extension_offset
            or payload.get("records_sha256") != canonical_json_hash(records)
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                "extension chunk partition changed"
            )
        extension_offset += len(records)
        extension_chunk_hashes.append(chunk_hash)
    extension_hasher.update(b"]")
    records_hasher.update(b"]")
    if (
        extension_offset != extension["descriptor_count"]
        or extension_hasher.hexdigest()
        != extension["ordered_descriptor_hashes_sha256"]
        or records_hasher.hexdigest()
        != extension["ordered_descriptor_records_sha256"]
        or len(components) != len(wanted)
        or set(components) != wanted
        or len(base_covered) != dictionaries["particular_base_covered_count"]
        or _ordered_digest_hash(base_covered)
        != dictionaries["particular_base_covered_sha256"]
        or len(extension_covered)
        != dictionaries["particular_extension_covered_count"]
        or _ordered_digest_hash(extension_covered)
        != dictionaries["particular_extension_covered_sha256"]
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "complete extension/particular coverage audit changed"
        )
    audit = {
        "base_descriptor_count": base_offset,
        "base_ordered_descriptor_hashes_sha256": base_hasher.hexdigest(),
        "base_chunk_count": len(base_chunk_hashes),
        "extension_descriptor_count": extension_offset,
        "extension_ordered_descriptor_hashes_sha256": extension_hasher.hexdigest(),
        "extension_chunk_count": len(extension_chunk_hashes),
        "all_728_dictionary_chunks_replayed": True,
        "all_2977878_descriptor_preimages_rehashed": True,
        "unselected_descriptor_count_order_and_hash_audited": (
            base_offset + extension_offset - len(wanted)
        ),
        "particular_component_record_count_retained": len(components),
        "particular_base_covered_count": len(base_covered),
        "particular_extension_covered_count": len(extension_covered),
        "base_and_extension_strictly_disjoint": True,
        "dictionary_modified_or_selected_by_profile_result": False,
    }
    del base_hashes
    return _DescriptorInputs(components=components, audit=audit)


@dataclass(frozen=True, slots=True)
class _FrozenProfile:
    profile_index: int
    prime_index: int
    profile_id: str
    artifact_hash: str
    selection_seed: int
    adjacent_invariants_mod_prime: dict[str, int]
    profile: Any


def _load_frozen_profiles(
    spec: Mapping[str, Any], root: Path
) -> tuple[tuple[_FrozenProfile, ...], dict[str, Any]]:
    frozen = spec["frozen_profile_matrix"]
    matrix = _strict_artifact(
        root,
        frozen["matrix_type"],
        frozen["matrix_sha256"],
        frozen["stage_spec_sha256"],
    )
    clean = _strict_artifact(
        root,
        frozen["clean_replay_type"],
        frozen["clean_replay_sha256"],
        frozen["stage_spec_sha256"],
    )
    matrix_payload = _mapping(matrix["payload"], "frozen profile matrix")
    if (
        matrix_payload.get("profile_sha256s") != frozen["profile_sha256s"]
        or matrix_payload.get("profile_count") != 16
        or matrix_payload.get("selection_contract_sha256")
        != frozen["selection_canonical_sha256"]
        or clean["payload"].get("matrix_sha256") != frozen["matrix_sha256"]
        or clean["payload"].get("all_16_profiles_live_regenerated") is not True
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "frozen matrix/clean profile closure changed"
        )
    frozen_spec = _load_yaml(
        ROOT / frozen["stage_spec_path"], "frozen profile StageSpec"
    )
    commitments = frozen_spec["profile_commitments"]
    expected_upstreams = sorted(set(frozen["profile_upstream_hashes"]))
    profiles: list[_FrozenProfile] = []
    for profile_index, content_hash in enumerate(frozen["profile_sha256s"]):
        artifact = _strict_artifact(
            root,
            frozen["profile_type"],
            content_hash,
            frozen["stage_spec_sha256"],
        )
        payload = _mapping(artifact["payload"], "frozen profile")
        commitment = commitments[profile_index]
        if (
            artifact["upstream_hashes"] != expected_upstreams
            or any(payload.get(key) != value for key, value in commitment.items())
            or payload.get("profile_index") != profile_index
            or payload.get("no_retry_or_adaptive_selection") is not True
            or payload.get("selection_frozen_before_map_evaluation") is not True
            or canonical_json_hash(payload["spinor_point_payload"])
            != payload["spinor_point_payload_sha256"]
            or canonical_json_hash(payload["momenta"])
            != payload["momenta_sha256"]
            or canonical_json_hash(payload["polarizations"])
            != payload["polarizations_sha256"]
            or canonical_json_hash(payload["first_four_gram_matrix"])
            != payload["first_four_gram_matrix_sha256"]
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"frozen profile {profile_index} changed"
            )
        prime = payload["prime"]
        ops = FFOps(prime, 4)
        momenta = tuple(tuple(value) for value in payload["momenta"])
        polarizations = tuple(tuple(value) for value in payload["polarizations"])
        coordinates = stage_s._CanonicalYCoordinates(ops, momenta)
        if (
            [list(row) for row in coordinates.gram]
            != payload["first_four_gram_matrix"]
            or any(
                ops.dot(momentum, polarization)
                or ops.dot(polarization, polarization)
                for momentum, polarization in zip(momenta, polarizations)
            )
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"frozen profile {profile_index} finite-field geometry changed"
            )
        stage_profile = stage_s._Profile(
            payload["spinor_point_payload"],
            ops,
            momenta,
            polarizations,
            coordinates,
            artifact,
        )
        adjacent_pairs = (
            ("s12", 0, 1),
            ("s23", 1, 2),
            ("s34", 2, 3),
            ("s45", 3, 4),
            ("s51", 4, 0),
        )
        adjacent_invariants = {
            label: 2 * ops.dot(momenta[left], momenta[right]) % prime
            for label, left, right in adjacent_pairs
        }
        if set(adjacent_invariants) != {"s12", "s23", "s34", "s45", "s51"}:
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"frozen profile {profile_index} adjacent invariants changed"
            )
        profiles.append(
            _FrozenProfile(
                profile_index=profile_index,
                prime_index=payload["prime_index"],
                profile_id=payload["profile_id"],
                artifact_hash=content_hash,
                selection_seed=payload["seed"],
                adjacent_invariants_mod_prime=adjacent_invariants,
                profile=stage_profile,
            )
        )
    audit = {
        "matrix_sha256": frozen["matrix_sha256"],
        "clean_replay_sha256": frozen["clean_replay_sha256"],
        "selection_raw_sha256": frozen["selection_raw_sha256"],
        "selection_canonical_sha256": frozen["selection_canonical_sha256"],
        "profile_count": len(profiles),
        "profile_sha256s_sha256": canonical_json_hash(
            frozen["profile_sha256s"]
        ),
        "all_16_frozen_profile_artifacts_verified": True,
        "spinor_point_generation_call_count": 0,
        "retry_replacement_or_adaptive_selection_count": 0,
    }
    return tuple(profiles), audit


def _freeze(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, _freeze(item)) for key, item in value.items()))
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


GroupKey = tuple[Exponent, str, str, str]


@dataclass(slots=True)
class _ParticularStructure:
    group_coefficients: dict[GroupKey, tuple[Fraction, Fraction]]
    group_witnesses: dict[GroupKey, bytes]
    tensor_signatures: dict[str, Any]
    route_signatures: dict[str, Any]
    prefactor_signatures: dict[str, tuple[Any, Any]]
    pending_records: tuple[list[list[Any]], list[list[Any]]]
    audit: dict[str, Any]


def _build_particular_structure(
    spec: Mapping[str, Any],
    support: _SupportInputs,
    descriptors: _DescriptorInputs,
) -> _ParticularStructure:
    tensor_signatures: dict[str, Any] = {}
    route_signatures: dict[str, Any] = {}
    prefactor_signatures: dict[str, tuple[Any, Any]] = {}
    mutable_groups: dict[GroupKey, list[Fraction]] = {}
    group_witnesses: dict[GroupKey, bytes] = {}
    pending_records: tuple[list[list[Any]], list[list[Any]]] = ([], [])
    direct_counts = [0, 0]
    pending_counts = [0, 0]
    category_direct_counts = [[0] * 5 for _ in range(2)]
    category_pending_counts = [[0] * 5 for _ in range(2)]

    for digest in sorted(support.support_union):
        components = descriptors.components[digest]
        zero_tree_pending = bool(components[2])
        for vector_index in range(2):
            coefficient = support.coefficients[vector_index].get(digest)
            if coefficient is None:
                continue
            category = support.categories[vector_index].get(digest)
            if category is None:
                raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                    "aggregate descriptor lacks category provenance"
                )
            if zero_tree_pending != (category == 1):
                raise _ScientificBlocker(
                    "CATEGORY1_ZERO_TREE_PROVENANCE_EQUIVALENCE_FAILED",
                    {
                        "vector_kind": VECTOR_KINDS[vector_index],
                        "physical_source_descriptor_sha256": digest.hex(),
                        "category_index": category,
                        "unresolved_zero_tree_factors": components[2],
                    },
                )
            if zero_tree_pending:
                pending_counts[vector_index] += 1
                category_pending_counts[vector_index][category] += 1
                pending_records[vector_index].append(
                    [
                        digest.hex(),
                        coefficient.numerator,
                        coefficient.denominator,
                        category,
                        PENDING_STATUS,
                    ]
                )
                continue
            direct_counts[vector_index] += 1
            category_direct_counts[vector_index][category] += 1

        if zero_tree_pending:
            continue
        tensor_hash = stage_s._signature_hash(
            stage_s.TENSOR_SIGNATURE_SCHEMA, components[4]
        )
        route_hash = stage_s._signature_hash(
            stage_s.ROUTE_SIGNATURE_SCHEMA, components[3]
        )
        prefactor_signature = (_freeze(components[1]), _freeze(components[5]))
        prefactor_hash = canonical_json_hash(
            ["AFFINE-PARTICULAR-EXTERNAL-PREFACTOR-v1", components[1], components[5]]
        )
        frozen_tensor = _freeze(components[4])
        frozen_route = _freeze(components[3])
        if tensor_hash in tensor_signatures and tensor_signatures[tensor_hash] != frozen_tensor:
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                "tensor signature collision"
            )
        if route_hash in route_signatures and route_signatures[route_hash] != frozen_route:
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                "route signature collision"
            )
        if (
            prefactor_hash in prefactor_signatures
            and prefactor_signatures[prefactor_hash] != prefactor_signature
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                "external prefactor signature collision"
            )
        tensor_signatures.setdefault(tensor_hash, frozen_tensor)
        route_signatures.setdefault(route_hash, frozen_route)
        prefactor_signatures.setdefault(prefactor_hash, prefactor_signature)
        powers: Exponent = tuple(components[0])  # type: ignore[assignment]
        group_key = (powers, tensor_hash, route_hash, prefactor_hash)
        values = mutable_groups.setdefault(group_key, [Fraction(), Fraction()])
        for vector_index in range(2):
            coefficient = support.coefficients[vector_index].get(digest)
            if coefficient is not None:
                values[vector_index] += coefficient
        group_witnesses.setdefault(group_key, digest)

    group_coefficients: dict[GroupKey, tuple[Fraction, Fraction]] = {}
    exact_zero_group_count = 0
    for key, values in mutable_groups.items():
        if not values[0] and not values[1]:
            exact_zero_group_count += 1
            continue
        group_coefficients[key] = (values[0], values[1])
    expected_direct = []
    expected_direct_categories = []
    for vector_kind in VECTOR_KINDS:
        counts = spec["support_contract"][vector_kind]["category_counts"]
        expected_direct.append(sum(counts[index] for index in (0, 2, 3, 4)))
        expected_direct_categories.append(
            [counts[0], 0, counts[2], counts[3], counts[4]]
        )
    if (
        pending_counts
        != [
            spec["support_contract"][kind]["formal_external_graph_count"]
            for kind in VECTOR_KINDS
        ]
        or direct_counts != expected_direct
        or category_direct_counts != expected_direct_categories
        or any(
            category_pending_counts[index]
            != [0, pending_counts[index], 0, 0, 0]
            for index in range(2)
        )
    ):
        raise _ScientificBlocker(
            "P_LSZ_PENDING_OR_DIRECT_CATEGORY_PARTITION_CHANGED",
            {
                "direct_counts": direct_counts,
                "pending_counts": pending_counts,
                "category_direct_counts": category_direct_counts,
                "category_pending_counts": category_pending_counts,
            },
        )
    group_records = [
        [
            list(key[0]),
            key[1],
            key[2],
            key[3],
            values[0].numerator,
            values[0].denominator,
            values[1].numerator,
            values[1].denominator,
        ]
        for key, values in sorted(group_coefficients.items())
    ]
    audit = {
        "direct_descriptor_count_by_vector": direct_counts,
        "P_LSZ_pending_descriptor_count_by_vector": pending_counts,
        "P_LSZ_pending_records_sha256_by_vector": [
            canonical_json_hash(records) for records in pending_records
        ],
        "category_direct_counts_by_vector": category_direct_counts,
        "category_pending_counts_by_vector": category_pending_counts,
        "tensor_signature_count": len(tensor_signatures),
        "route_signature_count": len(route_signatures),
        "external_prefactor_signature_count": len(prefactor_signatures),
        "nonzero_exact_structural_group_count": len(group_coefficients),
        "exact_zero_structural_group_count": exact_zero_group_count,
        "ordered_exact_structural_groups_sha256": canonical_json_hash(group_records),
        "components_2_nonempty_called_scaleless_count": 0,
        "P_LSZ_particular_proof_complete": False,
    }
    return _ParticularStructure(
        group_coefficients=group_coefficients,
        group_witnesses=group_witnesses,
        tensor_signatures=tensor_signatures,
        route_signatures=route_signatures,
        prefactor_signatures=prefactor_signatures,
        pending_records=pending_records,
        audit=audit,
    )


def _load_pre_registered_472(spec: Mapping[str, Any]) -> tuple[set[Exponent], dict[str, Any]]:
    registered = spec["pre_registered_472"]
    stage_a_spec = stage_a.load_stage_spec(ROOT / registered["stage_a_spec_path"])
    inventory = stage_a.generate_pre_registered_472_inventory(
        stage_a_spec["pre_registered_472_structural_inventory"]
    )
    route_scaleless = tuple(
        exponent
        for exponent in inventory
        if stage_a.route_scaleless_class(exponent) is not None
    )
    if (
        len(inventory) != registered["ordered_exponent_count"]
        or canonical_json_hash([list(value) for value in inventory])
        != registered["ordered_exponents_sha256"]
        or len(route_scaleless) != registered["route_scaleless_exponent_count"]
        or canonical_json_hash([list(value) for value in route_scaleless])
        != registered["route_scaleless_exponents_sha256"]
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "live pre-registered 472 inventory changed"
        )
    return set(inventory), {
        "ordered_exponent_count": len(inventory),
        "ordered_exponents_sha256": registered["ordered_exponents_sha256"],
        "route_scaleless_exponent_count": len(route_scaleless),
        "route_scaleless_exponents_sha256": registered[
            "route_scaleless_exponents_sha256"
        ],
        "coverage_compared_only_after_each_actual_map_complete": True,
        "used_to_select_filter_or_modify_actual_maps": False,
    }


def _rational_mod(value: Fraction, prime: int, label: str) -> int:
    denominator = value.denominator % prime
    if not denominator:
        raise _ScientificBlocker(
            "AFFINE_SUPPORT_DENOMINATOR_ZERO_MOD_FROZEN_PROFILE_PRIME",
            {"label": label, "prime": prime, "denominator": value.denominator},
        )
    return value.numerator % prime * pow(denominator, -1, prime) % prime


def _map_records(values: Mapping[Exponent, int]) -> list[list[Any]]:
    return [[list(exponent), coefficient] for exponent, coefficient in sorted(values.items())]


def _first_exponent_witness(
    exponents: Iterable[Exponent],
    maps: tuple[Mapping[Exponent, int], Mapping[Exponent, int]],
    witnesses: Mapping[Exponent, bytes],
    inventory: set[Exponent],
) -> dict[str, Any] | None:
    ordered = sorted(exponents)
    if not ordered:
        return None
    exponent = ordered[0]
    return {
        "exponent": list(exponent),
        "intercept_coefficient_mod_prime": maps[0].get(exponent, 0),
        "slope_coefficient_mod_prime": maps[1].get(exponent, 0),
        "source_descriptor_sha256": witnesses[exponent].hex(),
        "route_scaleless_class": stage_a.route_scaleless_class(exponent),
        "inside_pre_registered_472": exponent in inventory,
    }


def _evaluate_profile(
    profile: _FrozenProfile,
    structure: _ParticularStructure,
    inventory: set[Exponent],
    *,
    retain_affine_records: bool = False,
) -> dict[str, Any]:
    stage_profile = profile.profile
    prime = stage_profile.ops.prime
    tensor_polynomials = {
        signature_hash: stage_s._tensor_polynomial(
            stage_profile, _thaw(signature)
        )
        for signature_hash, signature in structure.tensor_signatures.items()
    }
    route_polynomials = {
        signature_hash: stage_s._route_polynomial(
            stage_profile, _thaw(signature)
        )
        for signature_hash, signature in structure.route_signatures.items()
    }
    prefactors: dict[str, int] = {}
    for prefactor_hash, (trees, s_factors) in structure.prefactor_signatures.items():
        components = [[], _thaw(trees), [], [], [], _thaw(s_factors)]
        try:
            prefactors[prefactor_hash] = stage_s._external_scalar_prefactor(
                stage_profile, components, prefactor_hash
            )
        except Exception as exc:
            raise _ScientificBlocker(
                "FROZEN_PROFILE_EXTERNAL_PREFACTOR_FAILED",
                {
                    "profile_index": profile.profile_index,
                    "profile_id": profile.profile_id,
                    "prefactor_sha256": prefactor_hash,
                    "exception_type": type(exc).__name__,
                    "exception": str(exc),
                },
            ) from exc
    combo_polynomials: dict[tuple[str, str], Any] = {}
    scalar_maps: tuple[dict[Exponent, int], dict[Exponent, int]] = ({}, {})
    exponent_witnesses: dict[Exponent, bytes] = {}
    update_counts = [0, 0]
    zero_combination_count = 0
    for group_key, exact_coefficients in sorted(structure.group_coefficients.items()):
        powers, tensor_hash, route_hash, prefactor_hash = group_key
        combo_key = (tensor_hash, route_hash)
        polynomial = combo_polynomials.get(combo_key)
        if polynomial is None:
            polynomial = stage_s._poly_multiply(
                prime,
                tensor_polynomials[tensor_hash],
                route_polynomials[route_hash],
            )
            combo_polynomials[combo_key] = polynomial
            if not polynomial:
                zero_combination_count += 1
        scalars = [0, 0]
        for vector_index, exact in enumerate(exact_coefficients):
            if exact:
                scalars[vector_index] = (
                    _rational_mod(
                        exact,
                        prime,
                        f"{profile.profile_id}:{VECTOR_KINDS[vector_index]}",
                    )
                    * prefactors[prefactor_hash]
                    % prime
                )
        for polynomial_exponent, polynomial_coefficient in polynomial:
            exponent: Exponent = tuple(
                power - numerator_power
                for power, numerator_power in zip(powers, polynomial_exponent)
            )  # type: ignore[assignment]
            any_update = False
            for vector_index, scalar in enumerate(scalars):
                if not scalar:
                    continue
                updated = (
                    scalar_maps[vector_index].get(exponent, 0)
                    + scalar * polynomial_coefficient
                ) % prime
                if updated:
                    scalar_maps[vector_index][exponent] = updated
                else:
                    scalar_maps[vector_index].pop(exponent, None)
                update_counts[vector_index] += 1
                any_update = True
            if any_update:
                exponent_witnesses.setdefault(
                    exponent, structure.group_witnesses[group_key]
                )

    vector_results: dict[str, Any] = {}
    for vector_index, vector_kind in enumerate(VECTOR_KINDS):
        records = _map_records(scalar_maps[vector_index])
        exponent_union = sorted(scalar_maps[vector_index])
        route_scaleless = [
            exponent
            for exponent in exponent_union
            if stage_a.route_scaleless_class(exponent) is not None
        ]
        non_scaleless = [
            exponent
            for exponent in exponent_union
            if stage_a.route_scaleless_class(exponent) is None
        ]
        outside = [exponent for exponent in exponent_union if exponent not in inventory]
        pending_hasher = sha256()
        pending_hasher.update(b"[")
        pending_first = True
        pending_count = 0
        for digest, numerator, denominator, category, status in structure.pending_records[
            vector_index
        ]:
            exact = Fraction(numerator, denominator)
            pending_record = [
                digest,
                _rational_mod(
                    exact, prime, f"{profile.profile_id}:{vector_kind}:pending"
                ),
                category,
                status,
            ]
            pending_first = _canonical_array_hasher_update(
                pending_hasher, pending_record, first=pending_first
            )
            pending_count += 1
        pending_hasher.update(b"]")
        vector_results[vector_kind] = {
            "scalar_exponent_record_count": len(records),
            "scalar_exponent_records_sha256": canonical_json_hash(records),
            "actual_exponent_union_count": len(exponent_union),
            "actual_exponent_union_sha256": canonical_json_hash(
                [list(value) for value in exponent_union]
            ),
            "inside_pre_registered_472_count": len(exponent_union) - len(outside),
            "outside_pre_registered_472_count": len(outside),
            "outside_pre_registered_472_sha256": canonical_json_hash(
                [list(value) for value in outside]
            ),
            "route_scaleless_actual_count": len(route_scaleless),
            "route_scaleless_actual_sha256": canonical_json_hash(
                [list(value) for value in route_scaleless]
            ),
            "non_scaleless_actual_count": len(non_scaleless),
            "non_scaleless_actual_sha256": canonical_json_hash(
                [list(value) for value in non_scaleless]
            ),
            "first_non_scaleless_witness": _first_exponent_witness(
                non_scaleless, scalar_maps, exponent_witnesses, inventory
            ),
            "first_out_of_472_witness": _first_exponent_witness(
                outside, scalar_maps, exponent_witnesses, inventory
            ),
            "P_LSZ_pending_support_count": pending_count,
            "P_LSZ_pending_support_mod_prime_sha256": pending_hasher.hexdigest(),
            "P_LSZ_pending_status": PENDING_STATUS,
            "P_LSZ_pending_called_scaleless_count": 0,
            "preaggregation_polynomial_update_count": update_counts[vector_index],
        }

    combined_union = sorted(set(scalar_maps[0]) | set(scalar_maps[1]))
    combined_records = [
        [
            list(exponent),
            scalar_maps[0].get(exponent, 0),
            scalar_maps[1].get(exponent, 0),
        ]
        for exponent in combined_union
    ]
    combined_route_scaleless = [
        exponent
        for exponent in combined_union
        if stage_a.route_scaleless_class(exponent) is not None
    ]
    combined_non_scaleless = [
        exponent
        for exponent in combined_union
        if stage_a.route_scaleless_class(exponent) is None
    ]
    combined_outside = [
        exponent for exponent in combined_union if exponent not in inventory
    ]
    result = {
        "profile_index": profile.profile_index,
        "prime_index": profile.prime_index,
        "profile_id": profile.profile_id,
        "profile_sha256": profile.artifact_hash,
        "prime": prime,
        "vector_maps": vector_results,
        "Dspin_affine_record_format": [
            "scalar_exponent",
            "affine_intercept_coefficient_mod_prime",
            "affine_slope_coefficient_mod_prime",
        ],
        "Dspin_affine_record_count": len(combined_records),
        "Dspin_affine_records_sha256": canonical_json_hash(combined_records),
        "Dspin_affine_interpretation": "c_intercept + Dspin*c_slope",
        "combined_actual_union_count": len(combined_union),
        "combined_actual_union_sha256": canonical_json_hash(
            [list(value) for value in combined_union]
        ),
        "combined_inside_pre_registered_472_count": len(combined_union)
        - len(combined_outside),
        "combined_outside_pre_registered_472_count": len(combined_outside),
        "combined_outside_pre_registered_472_sha256": canonical_json_hash(
            [list(value) for value in combined_outside]
        ),
        "combined_route_scaleless_count": len(combined_route_scaleless),
        "combined_route_scaleless_sha256": canonical_json_hash(
            [list(value) for value in combined_route_scaleless]
        ),
        "combined_non_scaleless_count": len(combined_non_scaleless),
        "combined_non_scaleless_sha256": canonical_json_hash(
            [list(value) for value in combined_non_scaleless]
        ),
        "first_combined_non_scaleless_witness": _first_exponent_witness(
            combined_non_scaleless, scalar_maps, exponent_witnesses, inventory
        ),
        "first_combined_out_of_472_witness": _first_exponent_witness(
            combined_outside, scalar_maps, exponent_witnesses, inventory
        ),
        "tensor_polynomial_count": len(tensor_polynomials),
        "route_polynomial_count": len(route_polynomials),
        "external_prefactor_value_count": len(prefactors),
        "tensor_route_combination_polynomial_count": len(combo_polynomials),
        "zero_tensor_route_combination_polynomial_count": zero_combination_count,
        "intercept_and_slope_accumulators_separate": True,
        "cross_prime_residue_consumed": False,
    }
    if retain_affine_records:
        result.update(
            {
                "selection_seed": profile.selection_seed,
                "adjacent_invariants_mod_prime": dict(
                    profile.adjacent_invariants_mod_prime
                ),
                "source_basis_id": "pentagon_adjacent_5pt",
                "Dspin_affine_records": combined_records,
            }
        )
    return result


def _compact_profile_registration_result(result: Mapping[str, Any]) -> dict[str, Any]:
    vector_maps = result["vector_maps"]
    return {
        "profile_index": result["profile_index"],
        "prime_index": result["prime_index"],
        "profile_id": result["profile_id"],
        "profile_sha256": result["profile_sha256"],
        "prime": result["prime"],
        "Dspin_affine_record_count": result["Dspin_affine_record_count"],
        "Dspin_affine_records_sha256": result["Dspin_affine_records_sha256"],
        "combined_actual_union_count": result["combined_actual_union_count"],
        "combined_actual_union_sha256": result["combined_actual_union_sha256"],
        "combined_inside_pre_registered_472_count": result[
            "combined_inside_pre_registered_472_count"
        ],
        "combined_outside_pre_registered_472_count": result[
            "combined_outside_pre_registered_472_count"
        ],
        "combined_outside_pre_registered_472_sha256": result[
            "combined_outside_pre_registered_472_sha256"
        ],
        "combined_route_scaleless_count": result["combined_route_scaleless_count"],
        "combined_route_scaleless_sha256": result[
            "combined_route_scaleless_sha256"
        ],
        "combined_non_scaleless_count": result["combined_non_scaleless_count"],
        "combined_non_scaleless_sha256": result[
            "combined_non_scaleless_sha256"
        ],
        "first_combined_non_scaleless_witness": result[
            "first_combined_non_scaleless_witness"
        ],
        "first_combined_out_of_472_witness": result[
            "first_combined_out_of_472_witness"
        ],
        "tensor_polynomial_count": result["tensor_polynomial_count"],
        "route_polynomial_count": result["route_polynomial_count"],
        "external_prefactor_value_count": result["external_prefactor_value_count"],
        "tensor_route_combination_polynomial_count": result[
            "tensor_route_combination_polynomial_count"
        ],
        "zero_tensor_route_combination_polynomial_count": result[
            "zero_tensor_route_combination_polynomial_count"
        ],
        "vector_maps": {
            vector_kind: dict(vector_maps[vector_kind]) for vector_kind in VECTOR_KINDS
        },
    }


def _pilot_registration_record(
    *,
    discovery_payload_sha256: str,
    scientific_outcome: str,
    support_union_count: int,
    dictionary_rehashed_descriptor_count: int,
    pending_counts: Sequence[int],
    support_audit: Mapping[str, Any],
    dictionary_audit: Mapping[str, Any],
    structure_audit: Mapping[str, Any],
    profile_audit: Mapping[str, Any],
    inventory_audit: Mapping[str, Any],
    profile_results: Sequence[Mapping[str, Any]],
    first_non_scaleless: Mapping[str, Any] | None,
    first_outside: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Return the complete result-only pilot record frozen in the StageSpec."""

    compact_profiles = [
        _compact_profile_registration_result(result) for result in profile_results
    ]
    return {
        "schema_version": 1,
        "discovery_payload_sha256": discovery_payload_sha256,
        "hash_scope": (
            "canonical_discovery_payload_without_stage_spec_hash_or_registration_mutation"
        ),
        "scientific_outcome": scientific_outcome,
        "support_union_count": support_union_count,
        "dictionary_rehashed_descriptor_count": dictionary_rehashed_descriptor_count,
        "P_LSZ_pending_descriptor_count_by_vector": list(pending_counts),
        "promotion_support_audit": dict(support_audit),
        "dictionary_audit": dict(dictionary_audit),
        "particular_structure_audit": dict(structure_audit),
        "frozen_profile_audit": dict(profile_audit),
        "pre_registered_472_audit": dict(inventory_audit),
        "profile_results": compact_profiles,
        "profile_results_sha256": canonical_json_hash(compact_profiles),
        "first_non_scaleless_actual_witness": first_non_scaleless,
        "first_out_of_pre_registered_472_witness": first_outside,
        "two_profile_two_vector_pilot_complete": True,
        "pilot_artifact_write_count": 0,
        "canonical_kernel_vector_artifact_open_count": 0,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "known_formula_target_or_validation_protocol_consumed": False,
        "P_LSZ_particular_proof_complete": False,
        "unresolved_zero_tree_support_called_scaleless": False,
        "scientific_full_numerator_certificate": False,
    }


def _max_rss_kib() -> int:
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def _self_swap_kib() -> int:
    try:
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
            if line.startswith("VmSwap:"):
                fields = line.split()
                if len(fields) == 3 and fields[2] == "kB":
                    return int(fields[1])
                break
    except (OSError, UnicodeError, ValueError) as exc:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"cannot audit process swap usage: {exc}"
        ) from exc
    raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
        "cannot audit process swap usage from /proc/self/status"
    )


def _enforce_full16_rss_budget(spec: Mapping[str, Any], phase: str) -> int:
    observed = _max_rss_kib()
    ceiling = spec["pilot_gate"]["full_16_execution_plan"]["hard_max_rss_kib"]
    if observed > ceiling:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"full 16-profile RSS ceiling exceeded after {phase}: "
            f"{observed} > {ceiling} KiB"
        )
    return observed


def _enforce_full16_swap_budget(
    spec: Mapping[str, Any], initial_swap_kib: int, phase: str
) -> int:
    observed = _self_swap_kib()
    delta = observed - initial_swap_kib
    required = spec["pilot_gate"]["full_16_execution_plan"][
        "required_process_swap_delta_kib"
    ]
    if delta != required:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"full 16-profile swap delta changed after {phase}: "
            f"{delta} != {required} KiB"
        )
    return observed


def _validate_full16_profile_result(
    spec: Mapping[str, Any], result: Mapping[str, Any]
) -> None:
    plan = spec["pilot_gate"]["full_16_execution_plan"]
    expected_count = plan["expected_actual_union_count_per_vector"]
    expected_hash = plan["expected_actual_union_sha256"]
    outside_count = plan["expected_outside_pre_registered_472_count"]
    outside_hash = plan["expected_outside_pre_registered_472_sha256"]
    pending_counts = plan["expected_P_LSZ_pending_count_by_vector"]
    if (
        result["Dspin_affine_record_count"] != expected_count
        or result["combined_actual_union_count"] != expected_count
        or result["combined_actual_union_sha256"] != expected_hash
        or result["combined_outside_pre_registered_472_count"] != outside_count
        or result["combined_outside_pre_registered_472_sha256"] != outside_hash
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"profile {result['profile_index']} combined union/472 boundary changed"
        )
    records = result.get("Dspin_affine_records")
    if not isinstance(records, list) or len(records) != expected_count:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"profile {result['profile_index']} exact affine records missing"
        )
    previous: tuple[int, int, int, int, int] | None = None
    exponents: list[list[int]] = []
    prime = result["prime"]
    for record in records:
        if not isinstance(record, list) or len(record) != 3:
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"profile {result['profile_index']} affine record schema changed"
            )
        raw_exponent, intercept, slope = record
        if (
            not isinstance(raw_exponent, list)
            or len(raw_exponent) != 5
            or any(type(value) is not int for value in raw_exponent)
            or type(intercept) is not int
            or type(slope) is not int
            or not 0 <= intercept < prime
            or not 0 <= slope < prime
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"profile {result['profile_index']} affine record value changed"
            )
        exponent = tuple(raw_exponent)
        if previous is not None and exponent <= previous:
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"profile {result['profile_index']} affine record order changed"
            )
        previous = exponent  # type: ignore[assignment]
        exponents.append(raw_exponent)
    if (
        canonical_json_hash(records) != result["Dspin_affine_records_sha256"]
        or canonical_json_hash(exponents) != expected_hash
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"profile {result['profile_index']} affine record commitment changed"
        )
    for vector_index, vector_kind in enumerate(VECTOR_KINDS):
        vector = result["vector_maps"][vector_kind]
        if (
            vector["actual_exponent_union_count"] != expected_count
            or vector["actual_exponent_union_sha256"] != expected_hash
            or vector["outside_pre_registered_472_count"] != outside_count
            or vector["outside_pre_registered_472_sha256"] != outside_hash
            or vector["P_LSZ_pending_support_count"] != pending_counts[vector_index]
            or vector["P_LSZ_pending_status"] != PENDING_STATUS
            or vector["P_LSZ_pending_called_scaleless_count"] != 0
        ):
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
                f"profile {result['profile_index']} {vector_kind} "
                "union/outside472/P_LSZ count changed"
            )


def run_two_profile_pilot(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    promotion_artifact_root: str | Path = DEFAULT_PROMOTION_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    extension_artifact_root: str | Path = DEFAULT_EXTENSION_ARTIFACT_ROOT,
    profile_artifact_root: str | Path = DEFAULT_PROFILE_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Run the discovery-only two-prime/two-vector pilot without writes."""

    resolved_spec = Path(spec_path).resolve(strict=True)
    frozen_spec_bytes = resolved_spec.read_bytes()
    frozen_cwd = Path.cwd().resolve(strict=False)
    spec = load_stage_spec(resolved_spec)
    support = _load_promoted_support(
        spec, Path(promotion_artifact_root).resolve(strict=True)
    )
    descriptors = _scan_dictionaries(
        spec,
        support,
        base_root=Path(base_dictionary_artifact_root).resolve(strict=True),
        extension_root=Path(extension_artifact_root).resolve(strict=True),
    )
    profiles, profile_audit = _load_frozen_profiles(
        spec, Path(profile_artifact_root).resolve(strict=True)
    )
    structure = _build_particular_structure(spec, support, descriptors)
    support_union_count = len(support.support_union)
    support_audit = dict(support.audit)
    dictionary_audit = dict(descriptors.audit)
    structure_audit = dict(structure.audit)
    del descriptors.components
    del descriptors
    del support
    gc.collect()

    # Actual maps are completed before the pre-registered 472 inventory is
    # opened for comparison.  The generator cannot select or filter rows.
    selected_profiles = [
        profiles[index] for index in spec["pilot_gate"]["selected_profile_indices"]
    ]
    # _evaluate_profile constructs both exact scalar maps before it performs
    # any membership or route-scaleless comparison against this inventory.
    # The inventory is pre-registered and is never allowed to select/filter a
    # descriptor, structural group, polynomial, or exponent-map update.
    inventory, inventory_audit = _load_pre_registered_472(spec)
    profile_results = [
        _evaluate_profile(profile, structure, inventory)
        for profile in selected_profiles
    ]
    first_non_scaleless = next(
        (
            result["first_combined_non_scaleless_witness"]
            for result in profile_results
            if result["first_combined_non_scaleless_witness"] is not None
        ),
        None,
    )
    first_outside = next(
        (
            result["first_combined_out_of_472_witness"]
            for result in profile_results
            if result["first_combined_out_of_472_witness"] is not None
        ),
        None,
    )
    scientific_outcome = (
        "PILOT_NON_SCALELESS_OR_OUT_OF_472_WITNESS_FOUND"
        if first_non_scaleless is not None or first_outside is not None
        else "PILOT_ALL_ACTUAL_ROWS_ROUTE_SCALELESS_AND_INSIDE_472"
    )
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PILOT_DISCOVERY_STATUS,
        "scientific_outcome": scientific_outcome,
        "promotion_support_audit": support_audit,
        "dictionary_audit": dictionary_audit,
        "frozen_profile_audit": profile_audit,
        "particular_structure_audit": structure_audit,
        "pre_registered_472_audit": inventory_audit,
        "selected_profile_indices": spec["pilot_gate"][
            "selected_profile_indices"
        ],
        "profile_results": profile_results,
        "profile_results_sha256": canonical_json_hash(profile_results),
        "first_non_scaleless_actual_witness": first_non_scaleless,
        "first_out_of_pre_registered_472_witness": first_outside,
        "two_profile_two_vector_pilot_complete": True,
        "pilot_result_pre_registered": False,
        "full_16_profile_matrix_complete": False,
        "full_16_profile_scratch_blocker": {
            "reason_code": "PILOT_RESULT_NOT_PRE_REGISTERED_IN_STAGESPEC",
            "registered_pilot_result_sha256": None,
            "full_16_profile_scratch_authorized": False,
        },
        "pilot_artifact_write_count": 0,
        "canonical_kernel_vector_artifact_open_count": 0,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "known_formula_target_or_validation_protocol_consumed": False,
        "P_LSZ_particular_proof_complete": False,
        "unresolved_zero_tree_support_called_scaleless": False,
        "scientific_full_numerator_certificate": False,
    }
    pilot_hash = canonical_json_hash(payload)
    registration = _pilot_registration_record(
        discovery_payload_sha256=pilot_hash,
        scientific_outcome=scientific_outcome,
        support_union_count=support_union_count,
        dictionary_rehashed_descriptor_count=(
            dictionary_audit["base_descriptor_count"]
            + dictionary_audit["extension_descriptor_count"]
        ),
        pending_counts=structure_audit[
            "P_LSZ_pending_descriptor_count_by_vector"
        ],
        support_audit=support_audit,
        dictionary_audit=dictionary_audit,
        structure_audit=structure_audit,
        profile_audit=profile_audit,
        inventory_audit=inventory_audit,
        profile_results=profile_results,
        first_non_scaleless=first_non_scaleless,
        first_outside=first_outside,
    )
    if (
        pilot_hash != spec["pilot_gate"]["registered_pilot_result_sha256"]
        or registration != spec["pilot_gate"]["registered_pilot_result"]
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "live pilot does not reproduce the pre-registered result"
        )
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "CWD or StageSpec changed during pilot"
        )
    return {
        "ok": True,
        "status": PILOT_STATUS,
        "pilot_result_sha256": pilot_hash,
        "scientific_outcome": scientific_outcome,
        "profile_results": profile_results,
        "profile_results_sha256": canonical_json_hash(profile_results),
        "support_union_count": support_union_count,
        "dictionary_rehashed_descriptor_count": dictionary_audit[
            "base_descriptor_count"
        ]
        + dictionary_audit["extension_descriptor_count"],
        "P_LSZ_pending_descriptor_count_by_vector": structure_audit[
            "P_LSZ_pending_descriptor_count_by_vector"
        ],
        "promotion_support_audit": support_audit,
        "dictionary_audit": dictionary_audit,
        "particular_structure_audit": structure_audit,
        "frozen_profile_audit": profile_audit,
        "pre_registered_472_audit": inventory_audit,
        "first_non_scaleless_actual_witness": first_non_scaleless,
        "first_out_of_pre_registered_472_witness": first_outside,
        "pilot_result_pre_registered": True,
        "full_16_profile_scratch_authorized": True,
        "full_16_profile_scratch_blocker": None,
        "registered_pilot_result_reproduced": True,
        "pilot_artifact_write_count": 0,
        "scientific_full_numerator_certificate": False,
    }


def build_full_16_profile_matrix(**kwargs: Any) -> dict[str, Any]:
    """Build the bounded no-write 16-profile scratch matrix sequentially."""

    total_started = time.perf_counter()
    initial_swap_kib = _self_swap_kib()
    initial_rss_kib = _max_rss_kib()
    resolved_spec = Path(kwargs.get("spec_path", DEFAULT_SPEC_PATH)).resolve(
        strict=True
    )
    frozen_spec_bytes = resolved_spec.read_bytes()
    frozen_cwd = Path.cwd().resolve(strict=False)
    spec = load_stage_spec(resolved_spec)
    if (
        spec["pilot_gate"]["pilot_result_registered"] is not True
        or spec["pilot_gate"]["full_16_profile_scratch_authorized"] is not True
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "full 16-profile scratch is blocked until pilot pre-registration"
        )
    particular_p_lsz_audit = _load_particular_p_lsz_lineage(
        spec,
        Path(
            kwargs.get(
                "particular_p_lsz_artifact_root",
                DEFAULT_PARTICULAR_PLSZ_ARTIFACT_ROOT,
            )
        ).resolve(strict=True),
    )
    support = _load_promoted_support(
        spec,
        Path(
            kwargs.get(
                "promotion_artifact_root", DEFAULT_PROMOTION_ARTIFACT_ROOT
            )
        ).resolve(strict=True),
    )
    descriptors = _scan_dictionaries(
        spec,
        support,
        base_root=Path(
            kwargs.get(
                "base_dictionary_artifact_root",
                DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
            )
        ).resolve(strict=True),
        extension_root=Path(
            kwargs.get(
                "extension_artifact_root", DEFAULT_EXTENSION_ARTIFACT_ROOT
            )
        ).resolve(strict=True),
    )
    profiles, profile_audit = _load_frozen_profiles(
        spec,
        Path(
            kwargs.get("profile_artifact_root", DEFAULT_PROFILE_ARTIFACT_ROOT)
        ).resolve(strict=True),
    )
    structure = _build_particular_structure(spec, support, descriptors)
    support_union_count = len(support.support_union)
    support_audit = dict(support.audit)
    dictionary_audit = dict(descriptors.audit)
    structure_audit = dict(structure.audit)
    del descriptors.components
    del descriptors
    del support
    gc.collect()
    peak_rss_kib = _enforce_full16_rss_budget(spec, "shared structure build")
    _enforce_full16_swap_budget(spec, initial_swap_kib, "shared structure build")

    inventory, inventory_audit = _load_pre_registered_472(spec)
    execution_plan = spec["pilot_gate"]["full_16_execution_plan"]
    if [profile.profile_index for profile in profiles] != execution_plan[
        "profile_evaluation_order"
    ]:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "frozen profile order changed from the bounded execution plan"
        )
    profile_results: list[dict[str, Any]] = []
    profile_execution_records: list[dict[str, Any]] = []
    for profile in profiles:
        profile_started = time.perf_counter()
        profile_rss_before_kib = _max_rss_kib()
        profile_swap_before_kib = _self_swap_kib()
        profile_result = _evaluate_profile(
            profile, structure, inventory, retain_affine_records=True
        )
        _validate_full16_profile_result(spec, profile_result)
        profile_results.append(profile_result)
        del profile_result
        gc.collect()
        profile_rss_after_kib = _enforce_full16_rss_budget(
            spec, f"profile {profile.profile_index} cache release"
        )
        profile_swap_after_kib = _enforce_full16_swap_budget(
            spec,
            initial_swap_kib,
            f"profile {profile.profile_index} cache release",
        )
        peak_rss_kib = max(peak_rss_kib, profile_rss_after_kib)
        profile_execution_records.append(
            {
                "profile_index": profile.profile_index,
                "prime_index": profile.prime_index,
                "elapsed_seconds": round(time.perf_counter() - profile_started, 6),
                "ru_maxrss_before_kib": profile_rss_before_kib,
                "ru_maxrss_after_kib": profile_rss_after_kib,
                "ru_maxrss_delta_kib": (
                    profile_rss_after_kib - profile_rss_before_kib
                ),
                "process_swap_before_kib": profile_swap_before_kib,
                "process_swap_after_kib": profile_swap_after_kib,
                "process_swap_delta_from_start_kib": (
                    profile_swap_after_kib - initial_swap_kib
                ),
                "union_outside472_and_P_LSZ_counts_match_registered_pilot": True,
                "profile_local_polynomial_and_scalar_map_caches_released": True,
            }
        )

    first_non_scaleless = next(
        (
            result["first_combined_non_scaleless_witness"]
            for result in profile_results
            if result["first_combined_non_scaleless_witness"] is not None
        ),
        None,
    )
    first_outside = next(
        (
            result["first_combined_out_of_472_witness"]
            for result in profile_results
            if result["first_combined_out_of_472_witness"] is not None
        ),
        None,
    )
    scientific_outcome = (
        "FULL16_NON_SCALELESS_OR_OUT_OF_472_ROWS_REPORTED"
        if first_non_scaleless is not None or first_outside is not None
        else "FULL16_ALL_ACTUAL_ROWS_ROUTE_SCALELESS_AND_INSIDE_472"
    )
    final_swap_kib = _enforce_full16_swap_budget(
        spec, initial_swap_kib, "complete matrix"
    )
    total_elapsed_seconds = round(time.perf_counter() - total_started, 6)
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "CWD or StageSpec changed during full 16-profile scratch"
        )
    return {
        "ok": True,
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": FULL16_STATUS,
        "scientific_outcome": scientific_outcome,
        "registered_pilot_result_sha256": spec["pilot_gate"][
            "registered_pilot_result_sha256"
        ],
        "profile_results": profile_results,
        "profile_results_sha256": canonical_json_hash(profile_results),
        "profile_count": len(profile_results),
        "vector_count_per_profile": 2,
        "support_union_count": support_union_count,
        "dictionary_rehashed_descriptor_count": (
            dictionary_audit["base_descriptor_count"]
            + dictionary_audit["extension_descriptor_count"]
        ),
        "P_LSZ_pending_descriptor_count_by_vector": structure_audit[
            "P_LSZ_pending_descriptor_count_by_vector"
        ],
        "promotion_support_audit": support_audit,
        "dictionary_audit": dictionary_audit,
        "particular_structure_audit": structure_audit,
        "particular_p_lsz_audit": particular_p_lsz_audit,
        "frozen_profile_audit": profile_audit,
        "pre_registered_472_audit": inventory_audit,
        "first_non_scaleless_actual_witness": first_non_scaleless,
        "first_out_of_pre_registered_472_witness": first_outside,
        "execution_plan_audit": {
            "profile_evaluation_order": [
                result["profile_index"] for result in profile_results
            ],
            "worker_count": 1,
            "shared_909517_structure_build_count": 1,
            "maximum_concurrent_profile_polynomial_caches": 1,
            "profile_polynomial_or_scalar_map_cache_retained_after_return": 0,
            "maximum_observed_ru_maxrss_kib": peak_rss_kib,
            "initial_ru_maxrss_kib": initial_rss_kib,
            "hard_max_rss_kib": execution_plan["hard_max_rss_kib"],
            "initial_process_swap_kib": initial_swap_kib,
            "final_process_swap_kib": final_swap_kib,
            "process_swap_delta_kib": final_swap_kib - initial_swap_kib,
            "profile_execution_records": profile_execution_records,
            "total_elapsed_seconds": total_elapsed_seconds,
            "every_profile_union_outside472_and_P_LSZ_counts_match_registered_pilot": True,
        },
        "full_16_profile_matrix_complete": True,
        "full_16_profile_scratch_only": True,
        "artifact_write_count": 0,
        "non_scaleless_rows_are_reported_not_failure": True,
        "canonical_kernel_vector_artifact_open_count": 0,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "known_formula_target_or_validation_protocol_consumed": False,
        "P_LSZ_particular_proof_complete": False,
        "unresolved_zero_tree_support_called_scaleless": False,
        "scientific_full_numerator_certificate": False,
    }


def _matrix_common_upstreams(spec: Mapping[str, Any]) -> list[str]:
    promotion_upstream = spec["upstream_promotion"]
    p_lsz_upstream = spec["upstream_particular_p_lsz"]
    frozen = spec["frozen_profile_matrix"]
    return [
        spec["pilot_gate"]["registered_pilot_result_sha256"],
        promotion_upstream["certificate_sha256"],
        promotion_upstream["clean_replay_sha256"],
        *p_lsz_upstream["vector_projection_sha256s"],
        p_lsz_upstream["certificate_sha256"],
        p_lsz_upstream["clean_replay_sha256"],
        frozen["matrix_sha256"],
        frozen["clean_replay_sha256"],
    ]


def _make_profile_map_artifact(
    spec: Mapping[str, Any], result: Mapping[str, Any]
) -> dict[str, Any]:
    plan = spec["reserved_artifact_plan"]
    records = result["Dspin_affine_records"]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": FULL16_STATUS,
        "profile_index": result["profile_index"],
        "prime_index": result["prime_index"],
        "profile_id": result["profile_id"],
        "profile_sha256": result["profile_sha256"],
        "selection_seed": result["selection_seed"],
        "prime": result["prime"],
        "coefficient_field": {
            "field_id": f"GF({result['prime']})",
            "kind": "prime_field",
            "modulus": result["prime"],
        },
        "adjacent_invariants_mod_prime": dict(
            result["adjacent_invariants_mod_prime"]
        ),
        "source_basis_id": plan["source_basis_id"],
        "Dspin_convention": {
            "symbol": "Dspin",
            "affine_formula": "c_intercept + Dspin*c_slope",
            "intercept_vector_kind": "AFFINE_INTERCEPT",
            "slope_vector_kind": "AFFINE_SLOPE",
        },
        "record_format": list(plan["record_format"]),
        "record_count": len(records),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "ordered_exponents_sha256": plan["ordered_exponents_sha256"],
        "actual_exponent_union_count": result["combined_actual_union_count"],
        "actual_exponent_union_sha256": result["combined_actual_union_sha256"],
        "outside_pre_registered_472_count": result[
            "combined_outside_pre_registered_472_count"
        ],
        "outside_pre_registered_472_sha256": result[
            "combined_outside_pre_registered_472_sha256"
        ],
        "route_scaleless_count": result["combined_route_scaleless_count"],
        "route_scaleless_sha256": result["combined_route_scaleless_sha256"],
        "non_scaleless_count": result["combined_non_scaleless_count"],
        "non_scaleless_sha256": result["combined_non_scaleless_sha256"],
        "first_non_scaleless_witness": result[
            "first_combined_non_scaleless_witness"
        ],
        "P_LSZ_projected_category1_count_by_vector": [504_940, 254_840],
        "P_LSZ_projected_category1_records_excluded_from_scalar_map": True,
        "P_LSZ_category1_called_scaleless_or_IBP_zero": False,
        "direct_reduction_still_pending": True,
        "canonical_kernel_vector_artifact_open_count": 0,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    if (
        set(payload["adjacent_invariants_mod_prime"])
        != {"s12", "s23", "s34", "s45", "s51"}
        or payload["record_count"] != plan["profile_affine_record_count"]
        or payload["records_sha256"] != result["Dspin_affine_records_sha256"]
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            f"profile {result['profile_index']} CAS payload changed"
        )
    return make_artifact(
        artifact_type=PROFILE_MAP_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[*_matrix_common_upstreams(spec), result["profile_sha256"]],
    )


def _make_matrix_artifacts(
    spec: Mapping[str, Any], full_result: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    results = list(full_result["profile_results"])
    if [result["profile_index"] for result in results] != list(range(16)):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "matrix profile order changed"
        )
    profile_maps = [_make_profile_map_artifact(spec, result) for result in results]
    commitments = [
        {
            "profile_index": result["profile_index"],
            "prime_index": result["prime_index"],
            "profile_id": result["profile_id"],
            "prime": result["prime"],
            "profile_sha256": result["profile_sha256"],
            "profile_map_sha256": artifact["content_hash"],
            "records_sha256": result["Dspin_affine_records_sha256"],
            "ordered_exponents_sha256": spec["reserved_artifact_plan"][
                "ordered_exponents_sha256"
            ],
        }
        for result, artifact in zip(results, profile_maps)
    ]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": FULL16_STATUS,
        "registered_pilot_result_sha256": spec["pilot_gate"][
            "registered_pilot_result_sha256"
        ],
        "promotion_certificate_sha256": spec["upstream_promotion"][
            "certificate_sha256"
        ],
        "promotion_clean_replay_sha256": spec["upstream_promotion"][
            "clean_replay_sha256"
        ],
        "particular_P_LSZ_vector_projection_sha256s": spec[
            "upstream_particular_p_lsz"
        ]["vector_projection_sha256s"],
        "particular_P_LSZ_certificate_sha256": spec[
            "upstream_particular_p_lsz"
        ]["certificate_sha256"],
        "particular_P_LSZ_clean_replay_sha256": spec[
            "upstream_particular_p_lsz"
        ]["clean_replay_sha256"],
        "profile_count": len(profile_maps),
        "record_count_per_profile": 472,
        "total_affine_record_count": 16 * 472,
        "profile_map_commitment_format": [
            "profile_index",
            "prime_index",
            "profile_id",
            "prime",
            "profile_sha256",
            "profile_map_sha256",
            "records_sha256",
            "ordered_exponents_sha256",
        ],
        "profile_map_commitments": commitments,
        "profile_map_commitments_sha256": canonical_json_hash(commitments),
        "profile_map_sha256s": [artifact["content_hash"] for artifact in profile_maps],
        "profile_map_sha256s_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in profile_maps]
        ),
        "ordered_exponents_sha256": spec["reserved_artifact_plan"][
            "ordered_exponents_sha256"
        ],
        "all_16_profile_maps_contain_exact_472_affine_records": True,
        "profile_results_sha256": full_result["profile_results_sha256"],
        "every_profile_union_outside472_and_P_LSZ_counts_match_registered_pilot": True,
        "P_LSZ_projected_category1_records_excluded_from_all_scalar_maps": True,
        "P_LSZ_category1_called_scaleless_or_IBP_zero": False,
        "non_scaleless_rows_are_reported_not_failure": True,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    matrix = make_artifact(
        artifact_type=MATRIX_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[
            *_matrix_common_upstreams(spec),
            *[artifact["content_hash"] for artifact in profile_maps],
        ],
    )
    return profile_maps, matrix


def build_full_16_profile_matrix_scratch(
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    **kwargs: Any,
) -> dict[str, Any]:
    """Create 16 exact profile maps and their matrix root under /tmp only."""

    resolved_root = _require_tmp_scratch_root(artifact_root)
    full_result = build_full_16_profile_matrix(**kwargs)
    spec = load_stage_spec(kwargs.get("spec_path", DEFAULT_SPEC_PATH))
    profile_maps, matrix = _make_matrix_artifacts(spec, full_result)
    for artifact in [*profile_maps, matrix]:
        _store_or_verify(
            resolved_root, artifact, store=True, verify_existing=False
        )
    return {
        "ok": True,
        "status": FULL16_STATUS,
        "artifact_root": str(resolved_root),
        "profile_map_count": len(profile_maps),
        "profile_map_sha256s": [artifact["content_hash"] for artifact in profile_maps],
        "profile_map_sha256s_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in profile_maps]
        ),
        "matrix_sha256": matrix["content_hash"],
        "profile_results_sha256": full_result["profile_results_sha256"],
        "exact_affine_record_count": 16 * 472,
        "execution_plan_audit": full_result["execution_plan_audit"],
        "clean_replay_written": False,
        "formal_CAS_promotion_authorized": False,
        "scientific_full_numerator_certificate": False,
    }


def replay_full_16_profile_matrix_scratch(
    matrix_sha256: str,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    **kwargs: Any,
) -> dict[str, Any]:
    """Live-rebuild and byte-compare all 16x472 scratch records, then clean."""

    resolved_root = _require_tmp_scratch_root(artifact_root)
    full_result = build_full_16_profile_matrix(**kwargs)
    spec = load_stage_spec(kwargs.get("spec_path", DEFAULT_SPEC_PATH))
    profile_maps, matrix = _make_matrix_artifacts(spec, full_result)
    if matrix["content_hash"] != matrix_sha256:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixError(
            "requested matrix differs from live full-16 rebuild"
        )
    for artifact in [*profile_maps, matrix]:
        _store_or_verify(
            resolved_root, artifact, store=False, verify_existing=True
        )
    map_hashes = [artifact["content_hash"] for artifact in profile_maps]
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": FULL16_STATUS,
        "matrix_sha256": matrix_sha256,
        "profile_map_sha256s": map_hashes,
        "profile_map_sha256s_sha256": canonical_json_hash(map_hashes),
        "profile_map_count": 16,
        "record_count_per_profile": 472,
        "total_affine_record_count": 16 * 472,
        "all_16_profile_maps_live_rebuilt_byte_identical": True,
        "all_16_times_472_exact_affine_records_live_rebuilt_byte_identical": True,
        "profile_map_commitments_strictly_increasing_by_profile_index": True,
        "particular_P_LSZ_certificate_and_clean_strictly_reopened": True,
        "process_swap_delta_kib": full_result["execution_plan_audit"][
            "process_swap_delta_kib"
        ],
        "artifact_mutation_or_overwrite_count": 0,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=clean_payload,
        upstream_hashes=[matrix_sha256, *map_hashes, *_matrix_common_upstreams(spec)],
    )
    _atomic_store(resolved_root, clean)
    return {
        "ok": True,
        "status": FULL16_STATUS,
        "artifact_root": str(resolved_root),
        "matrix_sha256": matrix_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "profile_map_count": 16,
        "profile_map_sha256s_sha256": canonical_json_hash(map_hashes),
        "exact_affine_record_count": 16 * 472,
        "all_16_profile_maps_live_rebuilt_byte_identical": True,
        "execution_plan_audit": full_result["execution_plan_audit"],
        "formal_CAS_promotion_authorized": False,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT",
    "DEFAULT_EXTENSION_ARTIFACT_ROOT",
    "DEFAULT_PROFILE_ARTIFACT_ROOT",
    "DEFAULT_PARTICULAR_PLSZ_ARTIFACT_ROOT",
    "DEFAULT_PROMOTION_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FullBasisAffineParticularPhysicalHelicityProfileMatrixError",
    "FULL16_STATUS",
    "MATRIX_TYPE",
    "PENDING_STATUS",
    "PILOT_DISCOVERY_STATUS",
    "PILOT_STATUS",
    "PROFILE_MAP_TYPE",
    "SPEC_STATUS",
    "STAGE_ID",
    "build_full_16_profile_matrix",
    "build_full_16_profile_matrix_scratch",
    "load_stage_spec",
    "run_two_profile_pilot",
    "replay_full_16_profile_matrix_scratch",
    "stage_spec_hash",
    "validate_stage_spec",
]
