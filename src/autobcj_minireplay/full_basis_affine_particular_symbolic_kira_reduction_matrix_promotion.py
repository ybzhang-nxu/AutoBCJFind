"""Live successor proof for the affine-particular symbolic-Kira matrix.

The frozen v1 matrix deliberately retained three conservative ``false`` claim
flags even though its concrete payloads contain the corresponding evidence.
This stage never relabels those v1 objects.  Before constructing its own READY
artifact it runs the complete public v1 strict replay against repository
formal roots, checks that the old 18-object CAS was not modified, and then
independently derives exactly three narrow claims from the byte-identical
profile, matrix, and clean-replay payloads.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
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
from . import full_basis_affine_particular_symbolic_kira_reduction_matrix as v1


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / (
    "specs/full_basis_affine_particular_symbolic_kira_reduction_matrix_promotion_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = ROOT / (
    "artifacts/full-basis-affine-particular-symbolic-kira-reduction-matrix-promotion"
)

STAGE_ID = (
    "5pt-full-basis-affine-particular-symbolic-kira-reduction-matrix-promotion-v1"
)
STATUS = "FULL_BASIS_AFFINE_PARTICULAR_SYMBOLIC_KIRA_MATRIX_PROMOTED_READY"
READY_TYPE = "FullBasisAffineParticularSymbolicKiraReductionMatrixPromotionReady"
CLEAN_TYPE = (
    "FullBasisAffineParticularSymbolicKiraReductionMatrixPromotionCleanReplay"
)

SOURCE_COUNT = 472
SYMBOLIC_ZERO_COUNT = 296
ORDINARY_COUNT = 176
MASTER_COUNT = 11
PROFILE_COUNT = 16
V1_OBJECT_COUNT = 18
V1_TOTAL_BYTES = 138_541

PROMOTED_CLAIMS = {
    "exact_16_profile_source_matrix_validated",
    "particular_P_LSZ_projection_validated",
    "affine_intercept_and_slope_reduced_to_11_MI_pairs",
}
ALWAYS_TRUE_CLAIMS = {
    "live_v1_strict_replay_required_before_READY",
    "supersedes_v1_conservative_claim_boundary_without_relabeling_v1",
}
REQUIRED_FALSE_CLAIMS = {
    "cross_prime_arithmetic_performed",
    "fixed_all_plus_207_direction_quotient_consumed",
    "master_integrals_evaluated",
    "partial_amplitude_assembled",
    "H1_H6_validated",
    "generic_Stage_S_certified",
    "generic_representative_equivalence_certified",
    "Phase4_prescription_equivalence_certified",
    "scientific_full_numerator_certificate",
}

_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
_LIVE_CAPABILITY = object()


class SymbolicKiraMatrixPromotionError(ValueError):
    """A successor spec, live replay, witness, or create-once root changed."""


class PromotionRegistrationPending(SymbolicKiraMatrixPromotionError):
    """The no-store successor roots or formal authorization are not registered."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(k, str) for k in value):
        raise SymbolicKiraMatrixPromotionError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise SymbolicKiraMatrixPromotionError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise SymbolicKiraMatrixPromotionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise SymbolicKiraMatrixPromotionError(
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
        raise SymbolicKiraMatrixPromotionError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    """Hash the successor science, excluding only implementation/execution state."""

    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("source_pins", None)
    scientific.pop("execution_gate", None)
    return canonical_json_hash(scientific)


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "v1_closure",
            "formal_upstream_roots",
            "live_successor_proof_contract",
            "execution_gate",
            "artifact_plan",
            "claim_boundary",
        },
        "symbolic-Kira matrix promotion StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "live_successor_proof_of_three_narrow_v1_affine_matrix_claims"
    ):
        raise SymbolicKiraMatrixPromotionError("promotion StageSpec identity changed")

    pins = _mapping(spec["source_pins"], "source pins")
    _exact_keys(
        pins,
        {
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "test_path",
            "test_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
        },
        "source pins",
    )
    for prefix in ("module", "script", "test", "artifact_dag"):
        path = ROOT / str(pins[f"{prefix}_path"])
        if _sha256_file(path) != pins[f"{prefix}_sha256"]:
            raise SymbolicKiraMatrixPromotionError(
                f"promotion source pin {prefix} changed"
            )

    closure = _mapping(spec["v1_closure"], "v1 closure")
    _exact_keys(
        closure,
        {
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "test_path",
            "test_sha256",
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_scientific_sha256",
            "artifact_root",
            "profile_reduction_type",
            "profile_reduction_count",
            "ordered_profile_reduction_sha256s_sha256",
            "matrix_type",
            "matrix_sha256",
            "clean_replay_type",
            "clean_replay_sha256",
            "formal_object_count",
            "formal_total_bytes",
            "three_promoted_claims_were_conservatively_false",
        },
        "v1 closure",
    )
    for prefix in ("module", "script", "test"):
        if _sha256_file(ROOT / closure[f"{prefix}_path"]) != closure[
            f"{prefix}_sha256"
        ]:
            raise SymbolicKiraMatrixPromotionError(f"frozen v1 {prefix} changed")
    v1_spec_path = ROOT / closure["stage_spec_path"]
    if _sha256_file(v1_spec_path) != closure["stage_spec_raw_sha256"]:
        raise SymbolicKiraMatrixPromotionError("frozen v1 StageSpec bytes changed")
    v1_spec = v1.load_stage_spec(v1_spec_path)
    if v1.stage_spec_hash(v1_spec) != closure["stage_spec_scientific_sha256"]:
        raise SymbolicKiraMatrixPromotionError("frozen v1 scientific hash changed")
    if (
        closure["profile_reduction_type"] != v1.PROFILE_REDUCTION_TYPE
        or closure["profile_reduction_count"] != PROFILE_COUNT
        or closure["matrix_type"] != v1.MATRIX_TYPE
        or closure["clean_replay_type"] != v1.CLEAN_REPLAY_TYPE
        or closure["formal_object_count"] != V1_OBJECT_COUNT
        or closure["formal_total_bytes"] != V1_TOTAL_BYTES
        or closure["three_promoted_claims_were_conservatively_false"] is not True
    ):
        raise SymbolicKiraMatrixPromotionError("frozen v1 closure contract changed")
    for key in (
        "ordered_profile_reduction_sha256s_sha256",
        "matrix_sha256",
        "clean_replay_sha256",
    ):
        _require_hash(closure[key], f"v1 {key}")
    v1_claim = v1_spec["claim_boundary"]
    if any(v1_claim[key] is not False for key in PROMOTED_CLAIMS):
        raise SymbolicKiraMatrixPromotionError(
            "v1 conservative claim history was relabeled"
        )
    registered_profiles = v1_spec["execution_gate"][
        "registered_profile_reduction_sha256s"
    ]
    if (
        canonical_json_hash(registered_profiles)
        != closure["ordered_profile_reduction_sha256s_sha256"]
        or v1_spec["execution_gate"]["registered_matrix_sha256"]
        != closure["matrix_sha256"]
    ):
        raise SymbolicKiraMatrixPromotionError("v1 registered roots changed")

    roots = _mapping(spec["formal_upstream_roots"], "formal upstream roots")
    _exact_keys(
        roots,
        {
            "profile_matrix_root",
            "particular_support_promotion_root",
            "particular_p_lsz_root",
        },
        "formal upstream roots",
    )
    if dict(roots) != {
        "profile_matrix_root": "artifacts/full-basis-affine-particular-physical-helicity-profile-matrix-promotion",
        "particular_support_promotion_root": "artifacts/full-basis-affine-particular-support-promotion",
        "particular_p_lsz_root": "artifacts/full-basis-affine-particular-p-lsz-projection",
    }:
        raise SymbolicKiraMatrixPromotionError("formal upstream roots changed")

    contract = _mapping(
        spec["live_successor_proof_contract"], "live successor proof contract"
    )
    if dict(contract) != {
        "public_v1_strict_replay_required_before_every_READY": True,
        "hash_only_or_clean_only_promotion_forbidden": True,
        "v1_formal_CAS_must_remain_byte_and_mtime_unchanged": True,
        "all_16_profile_payloads_independently_rechecked": True,
        "matrix_pre_Kira_closure_witnesses_independently_rechecked": True,
        "clean_replay_witnesses_independently_rechecked": True,
        "source_count_per_vector": SOURCE_COUNT,
        "symbolic_zero_source_count": SYMBOLIC_ZERO_COUNT,
        "ordinary_reduced_source_count": ORDINARY_COUNT,
        "canonical_shifted_master_count": MASTER_COUNT,
        "affine_vector_count_per_profile": 2,
    }:
        raise SymbolicKiraMatrixPromotionError("live successor proof changed")

    gate = _mapping(spec["execution_gate"], "execution gate")
    _exact_keys(
        gate,
        {
            "no_store_live_proof_registered",
            "registered_READY_sha256",
            "registered_clean_replay_sha256",
            "formal_artifact_write_authorized",
        },
        "execution gate",
    )
    registered = gate["no_store_live_proof_registered"] is True
    if gate["no_store_live_proof_registered"] not in (True, False):
        raise SymbolicKiraMatrixPromotionError("registration flag must be boolean")
    if registered:
        _require_hash(gate["registered_READY_sha256"], "registered READY")
        _require_hash(gate["registered_clean_replay_sha256"], "registered clean")
    elif (
        gate["registered_READY_sha256"] is not None
        or gate["registered_clean_replay_sha256"] is not None
    ):
        raise SymbolicKiraMatrixPromotionError(
            "promotion roots must remain null before no-store registration"
        )
    if gate["formal_artifact_write_authorized"] not in (True, False) or (
        gate["formal_artifact_write_authorized"] is True and not registered
    ):
        raise SymbolicKiraMatrixPromotionError("formal execution gate changed")

    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if dict(plan) != {
        "READY_type": READY_TYPE,
        "clean_replay_type": CLEAN_TYPE,
        "formal_object_count": 2,
        "READY_written_before_terminal_clean": True,
        "content_addressed_create_once": True,
    }:
        raise SymbolicKiraMatrixPromotionError("artifact plan changed")

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    expected_claim_keys = {
        "status",
        *PROMOTED_CLAIMS,
        *ALWAYS_TRUE_CLAIMS,
        *REQUIRED_FALSE_CLAIMS,
    }
    _exact_keys(claim, expected_claim_keys, "claim boundary")
    if claim["status"] != STATUS:
        raise SymbolicKiraMatrixPromotionError("promotion claim status changed")
    for key in PROMOTED_CLAIMS | ALWAYS_TRUE_CLAIMS:
        if claim[key] is not True:
            raise SymbolicKiraMatrixPromotionError(
                f"required narrow successor claim {key} changed"
            )
    for key in REQUIRED_FALSE_CLAIMS:
        if claim[key] is not False:
            raise SymbolicKiraMatrixPromotionError(
                f"claim boundary crossed at {key}"
            )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise SymbolicKiraMatrixPromotionError(f"cannot load StageSpec: {exc}") from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return json.loads(canonical_json_bytes(spec))


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


def _strict_artifact(
    root: Path, artifact_type: str, content_hash: str, *, spec_hash: str
) -> dict[str, Any]:
    artifact = read_artifact(
        _cas_path(root, artifact_type, content_hash),
        expected_content_hash=content_hash,
    )
    if artifact["artifact_type"] != artifact_type or artifact["spec_hash"] != spec_hash:
        raise SymbolicKiraMatrixPromotionError(
            f"frozen {artifact_type} envelope changed"
        )
    return artifact


def _tree_snapshot(root: Path) -> tuple[tuple[str, int, int, str], ...]:
    return tuple(
        (
            str(path.relative_to(root)),
            path.stat().st_size,
            path.stat().st_mtime_ns,
            _sha256_file(path),
        )
        for path in sorted(root.glob("*/*.json"))
    )


def _required_root(supplied: str | Path, relative: str, label: str) -> Path:
    expected = (ROOT / relative).resolve(strict=True)
    try:
        actual = Path(supplied).resolve(strict=True)
    except OSError as exc:
        raise SymbolicKiraMatrixPromotionError(
            f"{label} must be the repository formal root {expected}: {exc}"
        ) from exc
    if actual != expected:
        raise SymbolicKiraMatrixPromotionError(
            f"{label} must be the repository formal root {expected}, got {actual}"
        )
    return actual


def _load_v1_artifacts(
    spec: Mapping[str, Any], v1_root: Path
) -> tuple[tuple[dict[str, Any], ...], dict[str, Any], dict[str, Any]]:
    closure = spec["v1_closure"]
    v1_spec = v1.load_stage_spec(ROOT / closure["stage_spec_path"])
    v1_spec_hash = v1.stage_spec_hash(v1_spec)
    roots = list(
        v1_spec["execution_gate"]["registered_profile_reduction_sha256s"]
    )
    profiles = tuple(
        _strict_artifact(
            v1_root,
            closure["profile_reduction_type"],
            digest,
            spec_hash=v1_spec_hash,
        )
        for digest in roots
    )
    matrix = _strict_artifact(
        v1_root,
        closure["matrix_type"],
        closure["matrix_sha256"],
        spec_hash=v1_spec_hash,
    )
    clean = _strict_artifact(
        v1_root,
        closure["clean_replay_type"],
        closure["clean_replay_sha256"],
        spec_hash=v1_spec_hash,
    )
    paths = sorted(v1_root.glob("*/*.json"))
    if len(paths) != V1_OBJECT_COUNT or sum(p.stat().st_size for p in paths) != V1_TOTAL_BYTES:
        raise SymbolicKiraMatrixPromotionError("v1 formal CAS inventory changed")
    return profiles, matrix, clean


def _validate_live_witnesses(
    spec: Mapping[str, Any],
    public_replay: Mapping[str, Any],
    profiles: Sequence[Mapping[str, Any]],
    matrix: Mapping[str, Any],
    clean: Mapping[str, Any],
) -> dict[str, Any]:
    """Derive the three successor claims from concrete, byte-replayed payloads."""

    closure = spec["v1_closure"]
    profile_roots = [str(item["content_hash"]) for item in profiles]
    if (
        public_replay.get("ok") is not True
        or public_replay.get("clean_replay_written") is not False
        or public_replay.get("profile_reduction_sha256s") != profile_roots
        or public_replay.get("matrix_sha256") != closure["matrix_sha256"]
        or public_replay.get("clean_replay_sha256")
        != closure["clean_replay_sha256"]
    ):
        raise SymbolicKiraMatrixPromotionError(
            "public v1 strict replay did not return the complete no-write closure"
        )
    if len(profiles) != PROFILE_COUNT or canonical_json_hash(profile_roots) != closure[
        "ordered_profile_reduction_sha256s_sha256"
    ]:
        raise SymbolicKiraMatrixPromotionError("v1 ordered profile roots changed")

    matrix_payload = _mapping(matrix.get("payload"), "v1 matrix payload")
    master_order = list(
        _sequence(
            matrix_payload.get("canonical_shifted_master_order"), "master order"
        )
    )
    pre = _mapping(
        matrix_payload.get("pre_kira_closure_audit"), "pre-Kira closure audit"
    )
    matrix_audit = _mapping(pre.get("profile_matrix"), "profile-matrix audit")
    plsz_audit = _mapping(pre.get("particular_p_lsz"), "particular P_LSZ audit")
    kira_audit = _mapping(
        matrix_payload.get("symbolic_kira_audit"), "symbolic Kira audit"
    )
    if (
        matrix_payload.get("profile_count") != PROFILE_COUNT
        or matrix_payload.get("vector_count_per_profile") != 2
        or matrix_payload.get("source_count_per_vector") != SOURCE_COUNT
        or matrix_payload.get("symbolic_zero_source_count") != SYMBOLIC_ZERO_COUNT
        or matrix_payload.get("non_scaleless_reduced_source_count") != ORDINARY_COUNT
        or matrix_payload.get("canonical_shifted_master_count") != MASTER_COUNT
        or len(master_order) != MASTER_COUNT
        or len(set(master_order)) != MASTER_COUNT
        or matrix_payload.get("ordered_profile_reduction_sha256s") != profile_roots
        or matrix_payload.get("ordered_profile_reduction_sha256s_sha256")
        != canonical_json_hash(profile_roots)
        or matrix_payload.get("symbolic_kira_opened_only_after_complete_pre_kira_closure")
        is not True
        or matrix_payload.get("symbolic_kira_reweight_call_count") != 32
        or matrix_payload.get("cross_prime_arithmetic_performed") is not False
        or matrix_payload.get("master_integrals_evaluated") is not False
        or matrix_payload.get("candidate_amplitude_assembled") is not False
        or pre.get("pre_kira_closure_complete") is not True
        or pre.get("Kira_artifact_or_module_open_count_before_closure") != 0
        or matrix_audit.get("profile_count") != PROFILE_COUNT
        or matrix_audit.get("exact_source_record_count") != PROFILE_COUNT * SOURCE_COUNT
        or matrix_audit.get("all_profile_records_opened_and_rehashed") is not True
        or plsz_audit.get("category1_projected_before_scalar_reduction") is not True
        or plsz_audit.get("retained_record_counts") != [404_577, 194_791]
        or len(plsz_audit.get("vector_projection_sha256s", [])) != 2
        or kira_audit.get("source_count") != SOURCE_COUNT
        or kira_audit.get("symbolic_zero_count") != SYMBOLIC_ZERO_COUNT
        or kira_audit.get("ordinary_nonzero_count") != ORDINARY_COUNT
        or kira_audit.get("shifted_master_order") != master_order
        or kira_audit.get("strict_raw_derived_bundle_verified_after_pre_kira_closure")
        is not True
    ):
        raise SymbolicKiraMatrixPromotionError(
            "matrix/profile/P_LSZ/symbolic-Kira live witness changed"
        )

    for index, artifact in enumerate(profiles):
        payload = _mapping(artifact.get("payload"), f"profile {index} payload")
        pairs = list(
            _sequence(
                payload.get("Dspin_affine_component_pairs"),
                f"profile {index} affine MI pairs",
            )
        )
        if (
            payload.get("profile_index") != index
            or payload.get("source_count_per_vector") != SOURCE_COUNT
            or payload.get("symbolic_zero_source_count") != SYMBOLIC_ZERO_COUNT
            or payload.get("non_scaleless_reduced_source_count") != ORDINARY_COUNT
            or payload.get("output_basis_id") != "exact_shifted_scalar_5pt_v2"
            or payload.get("master_count") != MASTER_COUNT
            or payload.get("master_order") != master_order
            or payload.get("Dspin_affine_interpretation")
            != "MI_intercept + Dspin*MI_slope"
            or len(pairs) != MASTER_COUNT
            or [row.get("master_id") for row in pairs] != master_order
            or any(
                set(row) != {"master_id", "affine_intercept", "affine_slope"}
                for row in pairs
            )
            or payload.get("Dspin_affine_component_pairs_sha256")
            != canonical_json_hash(pairs)
            or payload.get("intercept_and_slope_reduced_independently") is not True
            or payload.get("cross_prime_arithmetic_performed") is not False
            or payload.get("master_integrals_evaluated") is not False
            or payload.get("partial_amplitude_interpretation_claimed") is not False
            or _HASH_RE.fullmatch(str(payload.get("intercept_weight_vector_sha256")))
            is None
            or _HASH_RE.fullmatch(str(payload.get("slope_weight_vector_sha256")))
            is None
            or _HASH_RE.fullmatch(str(payload.get("intercept_component_vector_sha256")))
            is None
            or _HASH_RE.fullmatch(str(payload.get("slope_component_vector_sha256")))
            is None
        ):
            raise SymbolicKiraMatrixPromotionError(
                f"profile {index} concrete affine-to-11-MI witness changed"
            )

    clean_payload = _mapping(clean.get("payload"), "v1 clean payload")
    if (
        clean["content_hash"] != closure["clean_replay_sha256"]
        or clean_payload.get("matrix_sha256") != closure["matrix_sha256"]
        or clean_payload.get("ordered_profile_reduction_sha256s") != profile_roots
        or clean_payload.get("all_16_exact_affine_source_maps_reopened_and_rehashed")
        is not True
        or clean_payload.get("particular_promotion_certificate_and_clean_reopened")
        is not True
        or clean_payload.get("particular_P_LSZ_two_roots_certificate_and_clean_reopened")
        is not True
        or clean_payload.get("symbolic_Kira_raw_derived_bundle_reverified_after_pre_kira_closure")
        is not True
        or clean_payload.get("all_32_complete_472_weight_reductions_recomputed")
        is not True
        or clean_payload.get("all_16_profile_roots_and_matrix_rebuilt_byte_identical")
        is not True
        or clean_payload.get("cross_prime_arithmetic_performed") is not False
        or clean_payload.get("master_integrals_evaluated") is not False
        or clean_payload.get("partial_amplitude_assembled") is not False
        or clean_payload.get("scientific_full_numerator_certificate") is not False
    ):
        raise SymbolicKiraMatrixPromotionError("v1 clean live witness changed")

    return {
        "v1_profile_reduction_count": len(profiles),
        "complete_affine_weight_vector_count": len(profiles) * 2,
        "source_count_per_vector": SOURCE_COUNT,
        "total_weight_slots_rechecked": len(profiles) * 2 * SOURCE_COUNT,
        "symbolic_zero_source_count_per_vector": SYMBOLIC_ZERO_COUNT,
        "ordinary_reduced_source_count_per_vector": ORDINARY_COUNT,
        "canonical_shifted_master_count": MASTER_COUNT,
        "profile_matrix_exact_record_count": matrix_audit["exact_source_record_count"],
        "particular_P_LSZ_vector_root_count": len(
            plsz_audit["vector_projection_sha256s"]
        ),
        "all_16_profile_payloads_independently_rechecked": True,
        "matrix_pre_Kira_closure_witnesses_independently_rechecked": True,
        "clean_replay_witnesses_independently_rechecked": True,
    }


@dataclass(frozen=True)
class V1LiveProof:
    """Unforgeable-by-API capability returned only after public strict replay."""

    capability: object
    public_replay: Mapping[str, Any]
    profiles: tuple[Mapping[str, Any], ...]
    matrix: Mapping[str, Any]
    clean: Mapping[str, Any]
    audit: Mapping[str, Any]
    v1_tree_snapshot_sha256: str


def _execute_v1_strict_live_replay(
    spec: Mapping[str, Any],
    *,
    v1_artifact_root: str | Path,
    profile_matrix_root: str | Path,
    particular_promotion_root: str | Path,
    particular_p_lsz_root: str | Path,
) -> V1LiveProof:
    """Call the public v1 strict replay, then derive claims from concrete objects."""

    closure = spec["v1_closure"]
    formal_roots = spec["formal_upstream_roots"]
    v1_root = _required_root(v1_artifact_root, closure["artifact_root"], "v1 CAS")
    matrix_root = _required_root(
        profile_matrix_root, formal_roots["profile_matrix_root"], "profile matrix"
    )
    promotion_root = _required_root(
        particular_promotion_root,
        formal_roots["particular_support_promotion_root"],
        "particular promotion",
    )
    plsz_root = _required_root(
        particular_p_lsz_root,
        formal_roots["particular_p_lsz_root"],
        "particular P_LSZ",
    )
    before = _tree_snapshot(v1_root)
    if len(before) != V1_OBJECT_COUNT:
        raise SymbolicKiraMatrixPromotionError("v1 CAS is not the frozen 18-object root")
    public = v1.replay_formal(
        closure["matrix_sha256"],
        output_root=v1_root,
        spec_path=ROOT / closure["stage_spec_path"],
        profile_matrix_root=matrix_root,
        particular_promotion_root=promotion_root,
        particular_p_lsz_root=plsz_root,
        store_clean_replay=False,
        authorize_formal_cas=False,
    )
    after = _tree_snapshot(v1_root)
    if after != before:
        raise SymbolicKiraMatrixPromotionError(
            "public v1 strict replay modified the frozen 18-object CAS"
        )
    profiles, matrix, clean = _load_v1_artifacts(spec, v1_root)
    audit = _validate_live_witnesses(spec, public, profiles, matrix, clean)
    return V1LiveProof(
        capability=_LIVE_CAPABILITY,
        public_replay=public,
        profiles=profiles,
        matrix=matrix,
        clean=clean,
        audit=audit,
        v1_tree_snapshot_sha256=canonical_json_hash(
            [list(record) for record in before]
        ),
    )


def _require_live_proof(spec: Mapping[str, Any], proof: Any) -> V1LiveProof:
    if not isinstance(proof, V1LiveProof) or proof.capability is not _LIVE_CAPABILITY:
        raise SymbolicKiraMatrixPromotionError(
            "READY requires the concrete public-v1 live-replay capability; hashes/clean alone are forbidden"
        )
    audit = _validate_live_witnesses(
        spec,
        proof.public_replay,
        proof.profiles,
        proof.matrix,
        proof.clean,
    )
    if dict(audit) != dict(proof.audit):
        raise SymbolicKiraMatrixPromotionError("live successor audit changed")
    return proof


def _make_ready(spec: Mapping[str, Any], proof: Any) -> dict[str, Any]:
    proof = _require_live_proof(spec, proof)
    closure = spec["v1_closure"]
    profile_roots = [str(item["content_hash"]) for item in proof.profiles]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "supersedes_v1_conservative_claim_boundary_without_relabeling_v1": True,
        "v1_stage_spec_scientific_sha256": closure[
            "stage_spec_scientific_sha256"
        ],
        "v1_matrix_sha256": closure["matrix_sha256"],
        "v1_clean_replay_sha256": closure["clean_replay_sha256"],
        "ordered_v1_profile_reduction_sha256s": profile_roots,
        "ordered_v1_profile_reduction_sha256s_sha256": canonical_json_hash(
            profile_roots
        ),
        "public_v1_strict_live_replay_completed_before_READY": True,
        "public_v1_strict_live_replay_wrote_artifacts": False,
        "v1_formal_CAS_byte_and_mtime_snapshot_sha256": proof.v1_tree_snapshot_sha256,
        "live_successor_audit": dict(proof.audit),
        "promoted_claim_boundary": dict(spec["claim_boundary"]),
        "v1_three_claim_flags_remain_historically_false": True,
        "master_integrals_evaluated": False,
        "partial_amplitude_assembled": False,
        "H1_H6_validated": False,
        "generic_Stage_S_certified": False,
        "generic_representative_equivalence_certified": False,
        "Phase4_prescription_equivalence_certified": False,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[
            *profile_roots,
            closure["matrix_sha256"],
            closure["clean_replay_sha256"],
        ],
    )


def _make_clean(
    spec: Mapping[str, Any], proof: Any, ready: Mapping[str, Any]
) -> dict[str, Any]:
    proof = _require_live_proof(spec, proof)
    if verify_artifact(ready) != ready.get("content_hash") or ready.get(
        "artifact_type"
    ) != READY_TYPE:
        raise SymbolicKiraMatrixPromotionError("READY envelope changed before clean")
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "READY_sha256": ready["content_hash"],
            "v1_matrix_sha256": spec["v1_closure"]["matrix_sha256"],
            "v1_clean_replay_sha256": spec["v1_closure"]["clean_replay_sha256"],
            "public_v1_strict_live_replay_completed_before_READY": True,
            "all_three_promoted_claims_rederived_from_concrete_live_witnesses": True,
            "all_16_profile_payloads_independently_rechecked": True,
            "matrix_pre_Kira_closure_witnesses_independently_rechecked": True,
            "clean_replay_witnesses_independently_rechecked": True,
            "supersedes_v1_conservative_claim_boundary_without_relabeling_v1": True,
            "READY_readback_required_before_terminal_clean": True,
            "promotion_clean_is_terminal_object": True,
            "master_integrals_evaluated": False,
            "partial_amplitude_assembled": False,
            "H1_H6_validated": False,
            "generic_Stage_S_certified": False,
            "generic_representative_equivalence_certified": False,
            "Phase4_prescription_equivalence_certified": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[
            ready["content_hash"],
            spec["v1_closure"]["matrix_sha256"],
            spec["v1_closure"]["clean_replay_sha256"],
        ],
    )


def _compute_promotion(
    spec: Mapping[str, Any], **kwargs: Any
) -> tuple[dict[str, Any], dict[str, Any], V1LiveProof]:
    proof = _execute_v1_strict_live_replay(spec, **kwargs)
    ready = _make_ready(spec, proof)
    clean = _make_clean(spec, proof, ready)
    return ready, clean, proof


def readiness(spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    registered = spec["execution_gate"]["no_store_live_proof_registered"] is True
    return {
        "ok": registered,
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "no_store_live_proof_registered": registered,
        "formal_artifact_write_authorized": spec["execution_gate"][
            "formal_artifact_write_authorized"
        ],
        "v1_live_replay_count": 0,
        "artifact_write_count": 0,
    }


def build_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, **kwargs: Any
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    ready, clean, proof = _compute_promotion(spec, **kwargs)
    return {
        "ok": True,
        "mode": "NO_STORE_LIVE_SUCCESSOR_PROOF",
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "READY_sha256": ready["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "v1_matrix_sha256": spec["v1_closure"]["matrix_sha256"],
        "v1_clean_replay_sha256": spec["v1_closure"]["clean_replay_sha256"],
        "v1_live_replay_count": 1,
        "total_weight_slots_rechecked": proof.audit["total_weight_slots_rechecked"],
        "artifact_write_count": 0,
    }


def _is_under_tmp(path: Path) -> bool:
    tmp = Path("/tmp").resolve()
    return path == tmp or tmp in path.parents


def _authorize_output_root(
    root: str | Path,
    spec: Mapping[str, Any],
    *,
    authorize_formal_cas: bool,
) -> Path:
    resolved = Path(root).resolve(strict=False)
    if _is_under_tmp(resolved):
        return resolved
    if resolved != DEFAULT_OUTPUT_ROOT.resolve(strict=False):
        raise SymbolicKiraMatrixPromotionError(
            "non-/tmp output must be the registered promotion root"
        )
    if not authorize_formal_cas:
        raise SymbolicKiraMatrixPromotionError(
            "formal promotion CAS requires explicit CLI authorization"
        )
    if spec["execution_gate"]["formal_artifact_write_authorized"] is not True:
        raise PromotionRegistrationPending(
            "StageSpec has not authorized formal promotion CAS"
        )
    return resolved


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    digest = verify_artifact(artifact)
    target = _cas_path(root, str(artifact["artifact_type"]), digest)
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = canonical_json_bytes(dict(artifact)) + b"\n"
    descriptor, name = tempfile.mkstemp(
        prefix=f".{digest}.", suffix=".tmp", dir=target.parent
    )
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, target)
        except FileExistsError:
            stored = read_artifact(target, expected_content_hash=digest)
            if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
                raise SymbolicKiraMatrixPromotionError(
                    f"immutable promotion CAS conflict at {target}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return target


def _require_registered(spec: Mapping[str, Any]) -> None:
    if spec["execution_gate"]["no_store_live_proof_registered"] is not True:
        raise PromotionRegistrationPending(
            "no-store live successor proof roots are not registered"
        )


def build_promotion(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_formal_cas: bool = False,
    **kwargs: Any,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    _require_registered(spec)
    root = _authorize_output_root(
        output_root, spec, authorize_formal_cas=authorize_formal_cas
    )
    ready, clean, _ = _compute_promotion(spec, **kwargs)
    gate = spec["execution_gate"]
    if (
        ready["content_hash"] != gate["registered_READY_sha256"]
        or clean["content_hash"] != gate["registered_clean_replay_sha256"]
    ):
        raise SymbolicKiraMatrixPromotionError(
            "live promotion differs from registered no-store roots"
        )
    _atomic_store(root, ready)
    stored_ready = read_artifact(
        _cas_path(root, READY_TYPE, ready["content_hash"]),
        expected_content_hash=ready["content_hash"],
    )
    if canonical_json_bytes(stored_ready) != canonical_json_bytes(ready):
        raise SymbolicKiraMatrixPromotionError("READY readback changed before clean")
    _atomic_store(root, clean)
    return {
        "ok": True,
        "status": STATUS,
        "mode": "BUILD_LIVE_SUCCESSOR_READY_AND_TERMINAL_CLEAN",
        "artifact_root": str(root),
        "READY_sha256": ready["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "artifact_count": 2,
        "READY_written_before_terminal_clean": True,
        "promotion_clean_is_terminal_object": True,
        "v1_live_replay_count": 1,
    }


def replay_promotion(
    ready_sha256: str,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    _require_registered(spec)
    root = Path(output_root).resolve(strict=True)
    gate = spec["execution_gate"]
    if ready_sha256 != gate["registered_READY_sha256"]:
        raise PromotionRegistrationPending("READY is not the registered successor root")
    ready, clean, _ = _compute_promotion(spec, **kwargs)
    if (
        ready["content_hash"] != ready_sha256
        or clean["content_hash"] != gate["registered_clean_replay_sha256"]
    ):
        raise SymbolicKiraMatrixPromotionError("live successor roots changed")
    stored_ready = read_artifact(
        _cas_path(root, READY_TYPE, ready_sha256), expected_content_hash=ready_sha256
    )
    stored_clean = read_artifact(
        _cas_path(root, CLEAN_TYPE, clean["content_hash"]),
        expected_content_hash=clean["content_hash"],
    )
    if (
        canonical_json_bytes(stored_ready) != canonical_json_bytes(ready)
        or canonical_json_bytes(stored_clean) != canonical_json_bytes(clean)
    ):
        raise SymbolicKiraMatrixPromotionError(
            "stored successor promotion differs from live proof"
        )
    return {
        "ok": True,
        "status": STATUS,
        "mode": "STRICT_LIVE_SUCCESSOR_REPLAY_NO_WRITE",
        "READY_sha256": ready_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "all_two_stored_objects_byte_identical": True,
        "v1_live_replay_count": 1,
        "artifact_write_count": 0,
    }


__all__ = [
    "CLEAN_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "PromotionRegistrationPending",
    "READY_TYPE",
    "STAGE_ID",
    "STATUS",
    "SymbolicKiraMatrixPromotionError",
    "build_no_store",
    "build_promotion",
    "load_stage_spec",
    "readiness",
    "replay_promotion",
    "stage_spec_hash",
    "validate_stage_spec",
]
