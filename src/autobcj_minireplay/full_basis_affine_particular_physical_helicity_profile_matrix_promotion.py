"""Root-last formal promotion of the exact affine profile matrix.

The discovery StageSpec remains immutable and keeps formal promotion disabled.
This stage registers its 16 exact profile maps, matrix root, and discovery
clean replay, then independently live-rebuilds those objects from repository
upstreams before any READY certificate is emitted.  No /tmp artifact is a
formal input.
"""

from __future__ import annotations

import ast
from hashlib import sha256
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
from . import full_basis_affine_particular_physical_helicity_profile_matrix as discovery


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/full_basis_affine_particular_physical_helicity_profile_matrix_promotion_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT
    / "artifacts/full-basis-affine-particular-physical-helicity-profile-matrix-promotion"
)
STAGE_ID = (
    "5pt-full-basis-affine-particular-physical-helicity-profile-matrix-promotion-v1"
)
STATUS = "FULL_BASIS_AFFINE_PARTICULAR_PHYSICAL_HELICITY_PROFILE_MATRIX_READY"
READY_TYPE = "FullBasisAffineParticularPhysicalHelicityProfileMatrixReady"
CLEAN_REPLAY_TYPE = (
    "FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionCleanReplay"
)
_HASH_CHARS = set("0123456789abcdef")


class FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
    ValueError
):
    """A registered discovery object, formal rebuild, or root-last rule changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            f"{label} must be an array"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or set(value) - _HASH_CHARS
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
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
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            f"cannot hash {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _source_sha256(relative_path: str) -> str:
    return _sha256_file(ROOT / relative_path)


def _load_yaml(path: Path, label: str) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            f"cannot load {label}: {exc}"
        ) from exc
    return dict(_mapping(parsed, label))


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


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "registered_discovery",
            "upstream_closure",
            "formal_execution_contract",
            "artifact_plan",
            "claim_boundary",
        },
        "profile-matrix promotion StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "root_last_formal_promotion_of_exact_16_profile_472_source_affine_maps"
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "promotion StageSpec identity changed"
        )
    pins = _mapping(spec["source_pins"], "source pins")
    for prefix in (
        "module",
        "script",
        "artifact_dag",
        "discovery_module",
        "discovery_script",
    ):
        if _source_sha256(pins[f"{prefix}_path"]) != pins[f"{prefix}_sha256"]:
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
                f"source pin {prefix} changed"
            )
    imports = _imported_modules((ROOT / pins["module_path"]).read_text(encoding="utf-8"))
    forbidden = set(_sequence(pins["forbidden_production_imports"], "forbidden imports"))
    forbidden_suffixes = {value.rsplit(".", 1)[-1] for value in forbidden}
    opened = {
        value
        for value in imports
        if value in forbidden or value.rsplit(".", 1)[-1] in forbidden_suffixes
    }
    if opened:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            f"forbidden production import opened: {sorted(opened)}"
        )

    registered = _mapping(spec["registered_discovery"], "registered discovery")
    discovery_spec_path = ROOT / registered["stage_spec_path"]
    discovery_spec = discovery.load_stage_spec(discovery_spec_path)
    map_hashes = list(
        _sequence(registered["profile_map_sha256s"], "profile map hashes")
    )
    if (
        _sha256_file(discovery_spec_path) != registered["stage_spec_raw_sha256"]
        or discovery.stage_spec_hash(discovery_spec)
        != registered["stage_spec_sha256"]
        or registered["pilot_result_sha256"]
        != "b510ec11d29a3e55a210301b79616b908d8cb38c5add9309b70265d33fe273d2"
        or registered["profile_map_type"] != discovery.PROFILE_MAP_TYPE
        or len(map_hashes) != 16
        or any(_require_hash(value, "profile map") != value for value in map_hashes)
        or canonical_json_hash(map_hashes)
        != registered["profile_map_sha256s_sha256"]
        or registered["profile_map_sha256s_sha256"]
        != "7c3ba8cd9cfceb467ab3c640b73ee6a42607bc7b6cb8e59189db19f8e67ac7ad"
        or registered["profile_results_sha256"]
        != "379cbc1bc8b7baf483d9b53a64d6ba1048dc3c7f46a1dbbc5b534ac1938f9654"
        or registered["matrix_type"] != discovery.MATRIX_TYPE
        or registered["matrix_sha256"]
        != "1c1078023818a525f456b0d1400fc63d6f65e8f38dc2f0c3e7f9857e41da2411"
        or registered["discovery_clean_replay_type"] != discovery.CLEAN_REPLAY_TYPE
        or registered["discovery_clean_replay_sha256"]
        != "8c29208b9026a713197c76dea622139b910c6d59b54693c579c6b4678ae46609"
        or registered["profile_count"] != 16
        or registered["record_count_per_profile"] != 472
        or registered["total_affine_record_count"] != 7_552
        or registered["scratch_object_count"] != 18
        or registered["scratch_total_bytes"] != 344_607
        or registered["scratch_manifest_sha256"]
        != "f95095c007f907189a24b11ad5114a342fff835598626000942c7536869f9692"
        or registered["scratch_path_is_not_a_formal_input"] is not True
        or registered["discovery_formal_CAS_promotion_authorized"] is not False
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "registered discovery closure changed"
        )

    closure = _mapping(spec["upstream_closure"], "upstream closure")
    if (
        closure["promotion_certificate_sha256"]
        != discovery_spec["upstream_promotion"]["certificate_sha256"]
        or closure["promotion_clean_replay_sha256"]
        != discovery_spec["upstream_promotion"]["clean_replay_sha256"]
        or closure["particular_P_LSZ_vector_projection_sha256s"]
        != discovery_spec["upstream_particular_p_lsz"][
            "vector_projection_sha256s"
        ]
        or closure["particular_P_LSZ_certificate_sha256"]
        != discovery_spec["upstream_particular_p_lsz"]["certificate_sha256"]
        or closure["particular_P_LSZ_clean_replay_sha256"]
        != discovery_spec["upstream_particular_p_lsz"]["clean_replay_sha256"]
        or closure["frozen_profile_matrix_sha256"]
        != discovery_spec["frozen_profile_matrix"]["matrix_sha256"]
        or closure["frozen_profile_matrix_clean_replay_sha256"]
        != discovery_spec["frozen_profile_matrix"]["clean_replay_sha256"]
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "formal upstream closure changed"
        )

    execution = _mapping(spec["formal_execution_contract"], "execution contract")
    if dict(execution) != {
        "scratch_path_must_not_be_read_or_required": True,
        "formal_inputs_are_repository_upstreams_only": True,
        "first_live_rebuild_writes_exactly_16_maps_plus_matrix": True,
        "second_live_rebuild_byte_compares_all_16_times_472_records": True,
        "discovery_clean_written_only_after_second_live_rebuild": True,
        "READY_certificate_written_after_all_18_discovery_objects": True,
        "promotion_clean_replay_written_last": True,
        "profile_order": list(range(16)),
        "worker_count": 1,
        "hard_max_rss_kib": 5_242_880,
        "required_process_swap_delta_kib": 0,
        "content_addressed_create_once": True,
    }:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "formal execution contract changed"
        )
    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if dict(plan) != {
        "profile_map_type": discovery.PROFILE_MAP_TYPE,
        "profile_map_count": 16,
        "matrix_type": discovery.MATRIX_TYPE,
        "discovery_clean_replay_type": discovery.CLEAN_REPLAY_TYPE,
        "READY_type": READY_TYPE,
        "promotion_clean_replay_type": CLEAN_REPLAY_TYPE,
        "formal_object_count": 20,
        "READY_is_root_last_after_discovery_clean": True,
        "promotion_clean_is_terminal_object": True,
    }:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "promotion artifact plan changed"
        )
    expected_claim = {
        "status": STATUS,
        "exact_16_profile_472_source_affine_maps_formally_promoted": True,
        "matrix_first_affine_Kira_reduction_ready": True,
        "particular_P_LSZ_graph_space_projection_bound": True,
        "direct_reduction_complete": False,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "candidate_MI_artifact_opened": False,
        "known_formula_target_or_validation_protocol_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    if dict(spec["claim_boundary"]) != expected_claim:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "promotion claim boundary changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = _load_yaml(Path(path), "promotion StageSpec")
    validate_stage_spec(spec)
    return spec


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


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
                raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
                    "create-once formal CAS path differs"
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
            raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
                f"stored {artifact['artifact_type']} differs from live rebuild"
            )


def _formal_upstreams(spec: Mapping[str, Any]) -> list[str]:
    registered = spec["registered_discovery"]
    closure = spec["upstream_closure"]
    return [
        registered["pilot_result_sha256"],
        closure["promotion_certificate_sha256"],
        closure["promotion_clean_replay_sha256"],
        *closure["particular_P_LSZ_vector_projection_sha256s"],
        closure["particular_P_LSZ_certificate_sha256"],
        closure["particular_P_LSZ_clean_replay_sha256"],
        closure["frozen_profile_matrix_sha256"],
        closure["frozen_profile_matrix_clean_replay_sha256"],
    ]


def _make_ready_artifact(spec: Mapping[str, Any]) -> dict[str, Any]:
    registered = spec["registered_discovery"]
    map_hashes = list(registered["profile_map_sha256s"])
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "discovery_stage_spec_raw_sha256": registered["stage_spec_raw_sha256"],
        "discovery_stage_spec_sha256": registered["stage_spec_sha256"],
        "registered_pilot_result_sha256": registered["pilot_result_sha256"],
        "profile_map_count": 16,
        "profile_map_sha256s": map_hashes,
        "profile_map_sha256s_sha256": registered["profile_map_sha256s_sha256"],
        "record_count_per_profile": 472,
        "total_affine_record_count": 7_552,
        "matrix_sha256": registered["matrix_sha256"],
        "discovery_clean_replay_sha256": registered[
            "discovery_clean_replay_sha256"
        ],
        "all_16_profile_maps_formally_live_rebuilt_from_repository_upstreams": True,
        "all_16_times_472_exact_affine_records_formally_stored": True,
        "formal_matrix_and_discovery_clean_byte_identical_to_registered_discovery": True,
        "scratch_path_read_or_required": False,
        "READY_certificate_is_root_last_after_all_18_discovery_objects": True,
        "particular_P_LSZ_graph_space_projection_bound": True,
        "direct_reduction_complete": False,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[
            *map_hashes,
            registered["matrix_sha256"],
            registered["discovery_clean_replay_sha256"],
            *_formal_upstreams(spec),
        ],
    )


def _make_promotion_clean(
    spec: Mapping[str, Any], ready: Mapping[str, Any]
) -> dict[str, Any]:
    registered = spec["registered_discovery"]
    map_hashes = list(registered["profile_map_sha256s"])
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "READY_certificate_sha256": ready["content_hash"],
        "matrix_sha256": registered["matrix_sha256"],
        "discovery_clean_replay_sha256": registered[
            "discovery_clean_replay_sha256"
        ],
        "profile_map_sha256s_sha256": registered["profile_map_sha256s_sha256"],
        "all_20_formal_objects_dependency_closed": True,
        "all_16_profile_maps_and_matrix_live_rebuilt_twice": True,
        "all_16_times_472_exact_affine_records_second_rebuild_byte_identical": True,
        "discovery_clean_written_after_second_live_rebuild": True,
        "READY_certificate_read_back_and_verified_before_promotion_clean": True,
        "scratch_path_read_or_required": False,
        "promotion_clean_replay_written_last": True,
        "artifact_mutation_or_overwrite_count": 0,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[
            ready["content_hash"],
            *map_hashes,
            registered["matrix_sha256"],
            registered["discovery_clean_replay_sha256"],
            *_formal_upstreams(spec),
        ],
    )


def _make_discovery_clean(
    discovery_spec: Mapping[str, Any],
    profile_maps: Sequence[Mapping[str, Any]],
    matrix: Mapping[str, Any],
) -> dict[str, Any]:
    map_hashes = [artifact["content_hash"] for artifact in profile_maps]
    payload = {
        "schema_version": 1,
        "stage_id": discovery.STAGE_ID,
        "status": discovery.FULL16_STATUS,
        "matrix_sha256": matrix["content_hash"],
        "profile_map_sha256s": map_hashes,
        "profile_map_sha256s_sha256": canonical_json_hash(map_hashes),
        "profile_map_count": 16,
        "record_count_per_profile": 472,
        "total_affine_record_count": 16 * 472,
        "all_16_profile_maps_live_rebuilt_byte_identical": True,
        "all_16_times_472_exact_affine_records_live_rebuilt_byte_identical": True,
        "profile_map_commitments_strictly_increasing_by_profile_index": True,
        "particular_P_LSZ_certificate_and_clean_strictly_reopened": True,
        "process_swap_delta_kib": 0,
        "artifact_mutation_or_overwrite_count": 0,
        "Kira_backend_or_artifact_opened": False,
        "IBP_or_reduction_table_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=discovery.CLEAN_REPLAY_TYPE,
        spec_hash=discovery.stage_spec_hash(discovery_spec),
        payload=payload,
        upstream_hashes=[
            matrix["content_hash"],
            *map_hashes,
            *discovery._matrix_common_upstreams(discovery_spec),
        ],
    )


def _validate_registered_rebuild(
    spec: Mapping[str, Any],
    profile_maps: Sequence[Mapping[str, Any]],
    matrix: Mapping[str, Any],
) -> None:
    registered = spec["registered_discovery"]
    map_hashes = [artifact["content_hash"] for artifact in profile_maps]
    if (
        map_hashes != registered["profile_map_sha256s"]
        or canonical_json_hash(map_hashes)
        != registered["profile_map_sha256s_sha256"]
        or matrix["content_hash"] != registered["matrix_sha256"]
        or matrix["payload"].get("profile_results_sha256")
        != registered["profile_results_sha256"]
        or any(artifact["payload"].get("record_count") != 472 for artifact in profile_maps)
    ):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "live discovery rebuild differs from registered 16-map matrix"
        )


def _live_rebuild(
    spec: Mapping[str, Any],
    *,
    promotion_artifact_root: Path,
    particular_p_lsz_artifact_root: Path,
    base_dictionary_artifact_root: Path,
    extension_artifact_root: Path,
    profile_artifact_root: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    discovery_spec = discovery.load_stage_spec(
        ROOT / spec["registered_discovery"]["stage_spec_path"]
    )
    result = discovery.build_full_16_profile_matrix(
        spec_path=ROOT / spec["registered_discovery"]["stage_spec_path"],
        promotion_artifact_root=promotion_artifact_root,
        particular_p_lsz_artifact_root=particular_p_lsz_artifact_root,
        base_dictionary_artifact_root=base_dictionary_artifact_root,
        extension_artifact_root=extension_artifact_root,
        profile_artifact_root=profile_artifact_root,
    )
    profile_maps, matrix = discovery._make_matrix_artifacts(discovery_spec, result)
    _validate_registered_rebuild(spec, profile_maps, matrix)
    return profile_maps, matrix, result


def audit_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> dict[str, Any]:
    """Construct the root-last manifest without reading scratch or writing files."""

    spec = load_stage_spec(Path(spec_path).resolve(strict=True))
    ready = _make_ready_artifact(spec)
    clean = _make_promotion_clean(spec, ready)
    registered = spec["registered_discovery"]
    ordered_hashes = [
        *registered["profile_map_sha256s"],
        registered["matrix_sha256"],
        registered["discovery_clean_replay_sha256"],
        ready["content_hash"],
        clean["content_hash"],
    ]
    return {
        "ok": True,
        "status": STATUS,
        "artifact_write_count": 0,
        "scratch_path_read_or_required": False,
        "formal_object_count": len(ordered_hashes),
        "ordered_formal_object_sha256s": ordered_hashes,
        "ordered_formal_object_sha256s_sha256": canonical_json_hash(ordered_hashes),
        "READY_certificate_sha256": ready["content_hash"],
        "promotion_clean_replay_sha256": clean["content_hash"],
        "READY_is_penultimate_object": ordered_hashes[-2] == ready["content_hash"],
        "promotion_clean_is_terminal_object": ordered_hashes[-1]
        == clean["content_hash"],
        "scientific_full_numerator_certificate": False,
    }


def _resolve_formal_paths(
    spec_path: str | Path,
    artifact_root: str | Path,
    promotion_artifact_root: str | Path,
    particular_p_lsz_artifact_root: str | Path,
    base_dictionary_artifact_root: str | Path,
    extension_artifact_root: str | Path,
    profile_artifact_root: str | Path,
) -> tuple[Path, ...]:
    return (
        Path.cwd().resolve(strict=False),
        Path(spec_path).resolve(strict=True),
        Path(artifact_root).resolve(strict=False),
        Path(promotion_artifact_root).resolve(strict=True),
        Path(particular_p_lsz_artifact_root).resolve(strict=True),
        Path(base_dictionary_artifact_root).resolve(strict=True),
        Path(extension_artifact_root).resolve(strict=True),
        Path(profile_artifact_root).resolve(strict=True),
    )


def build_formal_discovery_objects(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    promotion_artifact_root: str | Path = discovery.DEFAULT_PROMOTION_ARTIFACT_ROOT,
    particular_p_lsz_artifact_root: str | Path = discovery.DEFAULT_PARTICULAR_PLSZ_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = discovery.DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    extension_artifact_root: str | Path = discovery.DEFAULT_EXTENSION_ARTIFACT_ROOT,
    profile_artifact_root: str | Path = discovery.DEFAULT_PROFILE_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """First formal live rebuild: create exactly 16 maps plus matrix."""

    paths = _resolve_formal_paths(
        spec_path,
        artifact_root,
        promotion_artifact_root,
        particular_p_lsz_artifact_root,
        base_dictionary_artifact_root,
        extension_artifact_root,
        profile_artifact_root,
    )
    cwd, spec_path_r, root, promotion_root, p_lsz_root, base_root, ext_root, profiles_root = paths
    frozen_spec_bytes = spec_path_r.read_bytes()
    spec = load_stage_spec(spec_path_r)
    profile_maps, matrix, result = _live_rebuild(
        spec,
        promotion_artifact_root=promotion_root,
        particular_p_lsz_artifact_root=p_lsz_root,
        base_dictionary_artifact_root=base_root,
        extension_artifact_root=ext_root,
        profile_artifact_root=profiles_root,
    )
    for artifact in [*profile_maps, matrix]:
        _store_or_verify(root, artifact, store=True, verify_existing=False)
    if Path.cwd().resolve(strict=False) != cwd or spec_path_r.read_bytes() != frozen_spec_bytes:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "CWD or promotion StageSpec changed during first formal rebuild"
        )
    return {
        "ok": True,
        "status": STATUS,
        "formal_artifact_root": str(root),
        "profile_map_count": 16,
        "matrix_sha256": matrix["content_hash"],
        "first_live_rebuild_complete": True,
        "discovery_clean_written": False,
        "READY_certificate_written": False,
        "promotion_clean_written": False,
        "execution_plan_audit": result["execution_plan_audit"],
        "scientific_full_numerator_certificate": False,
    }


def replay_and_promote_formal(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    promotion_artifact_root: str | Path = discovery.DEFAULT_PROMOTION_ARTIFACT_ROOT,
    particular_p_lsz_artifact_root: str | Path = discovery.DEFAULT_PARTICULAR_PLSZ_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = discovery.DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    extension_artifact_root: str | Path = discovery.DEFAULT_EXTENSION_ARTIFACT_ROOT,
    profile_artifact_root: str | Path = discovery.DEFAULT_PROFILE_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Second live rebuild, discovery clean, READY root, and terminal clean."""

    paths = _resolve_formal_paths(
        spec_path,
        artifact_root,
        promotion_artifact_root,
        particular_p_lsz_artifact_root,
        base_dictionary_artifact_root,
        extension_artifact_root,
        profile_artifact_root,
    )
    cwd, spec_path_r, root, promotion_root, p_lsz_root, base_root, ext_root, profiles_root = paths
    frozen_spec_bytes = spec_path_r.read_bytes()
    spec = load_stage_spec(spec_path_r)
    discovery_spec = discovery.load_stage_spec(
        ROOT / spec["registered_discovery"]["stage_spec_path"]
    )
    profile_maps, matrix, result = _live_rebuild(
        spec,
        promotion_artifact_root=promotion_root,
        particular_p_lsz_artifact_root=p_lsz_root,
        base_dictionary_artifact_root=base_root,
        extension_artifact_root=ext_root,
        profile_artifact_root=profiles_root,
    )
    for artifact in [*profile_maps, matrix]:
        _store_or_verify(root, artifact, store=False, verify_existing=True)
    discovery_clean = _make_discovery_clean(discovery_spec, profile_maps, matrix)
    if discovery_clean["content_hash"] != spec["registered_discovery"][
        "discovery_clean_replay_sha256"
    ]:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "second rebuild discovery clean differs from registration"
        )
    _atomic_store(root, discovery_clean)
    ready = _make_ready_artifact(spec)
    _atomic_store(root, ready)
    stored_ready = read_artifact(
        _cas_path(root, READY_TYPE, ready["content_hash"]),
        expected_content_hash=ready["content_hash"],
    )
    if canonical_json_bytes(stored_ready) != canonical_json_bytes(ready):
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "stored READY certificate differs before terminal clean"
        )
    clean = _make_promotion_clean(spec, ready)
    _atomic_store(root, clean)
    if Path.cwd().resolve(strict=False) != cwd or spec_path_r.read_bytes() != frozen_spec_bytes:
        raise FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError(
            "CWD or promotion StageSpec changed during formal replay"
        )
    return {
        "ok": True,
        "status": STATUS,
        "formal_artifact_root": str(root),
        "profile_map_count": 16,
        "matrix_sha256": matrix["content_hash"],
        "discovery_clean_replay_sha256": discovery_clean["content_hash"],
        "READY_certificate_sha256": ready["content_hash"],
        "promotion_clean_replay_sha256": clean["content_hash"],
        "formal_object_count": 20,
        "all_16_times_472_records_second_rebuild_byte_identical": True,
        "READY_certificate_read_back_verified": True,
        "promotion_clean_written_last": True,
        "scratch_path_read_or_required": False,
        "execution_plan_audit": result["execution_plan_audit"],
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FullBasisAffineParticularPhysicalHelicityProfileMatrixPromotionError",
    "READY_TYPE",
    "STAGE_ID",
    "STATUS",
    "audit_no_store",
    "build_formal_discovery_objects",
    "load_stage_spec",
    "replay_and_promote_formal",
    "stage_spec_hash",
    "validate_stage_spec",
]
