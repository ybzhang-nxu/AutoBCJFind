"""Public-live, root-last promotion of the frozen global-difference LSZ pilot."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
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
from . import phase4_b6_reference_pair_promotion as pair_promotion
from . import phase4_global_difference_lsz as source


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase4_global_difference_lsz_promotion_5pt.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase4-global-difference-lsz-promotion"
STAGE_ID = "5pt-phase4-global-difference-lsz-promotion-v1"
STATUS = "PHASE4_GLOBAL_DIFFERENCE_LSZ_PROMOTED_READY"
READY_TYPE = "Phase4GlobalDifferenceLSZPromotionReady"
CLEAN_TYPE = "Phase4GlobalDifferenceLSZPromotionCleanReplay"

SOURCE_SPEC_RAW = "cf30abe61b0ac860142dcfbc65fadb3c094f63d0c721959d90a31d17c38d1d28"
SOURCE_SPEC_SCIENCE = "ad8545283529cb88b3649bb4bd831153fb9e36ab2d578c16a27cc30d1aaaf634"
PROJECTOR = "711d77efbe12a5f573e1c5b5c3c6fc25ca42bed119a784ea58b8519ff439f4c3"
CERTIFICATE = "6326f500968889b9d7ad5094a3bbac44815357879b3cc9b152e113e0ed1fea84"
SOURCE_CLEAN = "4d0b6d2968c7a0863e8873e768b75ab1f08c5e0c0c63938fd9279fdee4b6c8ba"
SOURCE_BYTES = {
    source.PROJECTOR_TYPE: "0b7147f8bd9c7dab68c09a032ebc9a1d22fafea15112b21798736a425844725d",
    source.CERTIFICATE_TYPE: "a99feb231aefa2bbf103e648fb5f38ea754e388c1efb4d4e21ec0d2e8d9a6c05",
    source.CLEAN_REPLAY_TYPE: "4ff12eedac6cdb22ffe5bd8b919392e82cf45954e309152571c5997fa922d01f",
}

PAIR_SPEC_RAW = "159fdaefc12c9f8459a44690410deb540744253f2ff8a5959a65c337638cfb2e"
PAIR_SPEC_SCIENCE = "dbcf04a3c5358d5c3a9b530b1f7b75f7a45d7097ffece5a4cf0877cf4e9fadb3"
PAIR_READY = "e4a0ee4ce558cff963c196bf5dec16757166f99ed9d6b2975262ad75b9d7eb88"
PAIR_CLEAN = "a9d55ae446ee4f4111d8123d37bd9fb658deb2c73f381280b85dbdabab26e926"
PAIR_READY_BYTES = "d02be16ab64c832cd8d5e71ef42642a8e4158ef1365107046a381ec4d579948e"
PAIR_CLEAN_BYTES = "72e84f6e5c5607922084ae11601514e0a4e8396e1dac25af3907301fcb982255"

_CAPABILITY = object()


class Phase4GlobalLSZPromotionError(RuntimeError):
    """A source proof, pair bridge, or create-once successor root changed."""


class PromotionRegistrationPending(Phase4GlobalLSZPromotionError):
    """Registered successor roots or formal authorization are absent."""


def _sha(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4GlobalLSZPromotionError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _exact(value: Mapping[str, Any], keys: set[str], label: str) -> None:
    if set(value) != keys:
        raise Phase4GlobalLSZPromotionError(
            f"{label} schema changed: missing={sorted(keys-set(value))}, "
            f"extra={sorted(set(value)-keys)}"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase4GlobalLSZPromotionError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise Phase4GlobalLSZPromotionError("StageSpec must be an object")
    return json.loads(json.dumps(dict(parsed)))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("source_pins", None)
    scientific.pop("execution_gate", None)
    return canonical_json_hash(scientific)


def validate_stage_spec(spec: Mapping[str, Any], *, allow_draft: bool = False) -> None:
    _exact(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_closure",
            "pair_promotion_closure",
            "live_proof_contract",
            "artifact_plan",
            "claim_boundary",
            "source_pins",
            "execution_gate",
        },
        "global-LSZ promotion StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "formal_pair_bridged_copy_of_frozen_global_difference_LSZ_projector_only"
    ):
        raise Phase4GlobalLSZPromotionError("StageSpec identity changed")

    closure = spec["source_closure"]
    expected_closure = {
        "spec_path": "specs/phase4_global_difference_lsz_5pt.yaml",
        "spec_raw_sha256": SOURCE_SPEC_RAW,
        "spec_scientific_sha256": SOURCE_SPEC_SCIENCE,
        "module_path": "src/autobcj_minireplay/phase4_global_difference_lsz.py",
        "module_sha256": "c4512dd0069de9eaebbaea80fa79bc1f01dae8ebe00fe643ed3de76d90c1c273",
        "cli_path": "scripts/build_phase4_global_difference_lsz.py",
        "cli_sha256": "1df71ffd739d132979f6dcec45f6b5a4487f081d2942d6179a97e18f8209d82e",
        "test_path": "tests/test_phase4_global_difference_lsz.py",
        "test_sha256": "61d079b4fd23976f44e5e88ccca8f184b412aa729ac744a731f8915cb47d3d4e",
        "projector_bytes_sha256": SOURCE_BYTES[source.PROJECTOR_TYPE],
        "projector_sha256": PROJECTOR,
        "certificate_bytes_sha256": SOURCE_BYTES[source.CERTIFICATE_TYPE],
        "certificate_sha256": CERTIFICATE,
        "clean_bytes_sha256": SOURCE_BYTES[source.CLEAN_REPLAY_TYPE],
        "clean_sha256": SOURCE_CLEAN,
        "source_scratch_object_count": 3,
        "old_formal_root_must_remain_absent": "artifacts/phase4-global-difference-lsz",
    }
    if closure != expected_closure:
        raise Phase4GlobalLSZPromotionError("source closure changed")
    for prefix in ("spec", "module", "cli", "test"):
        hash_key = "spec_raw_sha256" if prefix == "spec" else f"{prefix}_sha256"
        if _sha(ROOT / closure[f"{prefix}_path"]) != closure[hash_key]:
            raise Phase4GlobalLSZPromotionError(f"source {prefix} pin changed")
    source_spec = source.load_stage_spec(ROOT / closure["spec_path"])
    source.validate_stage_spec(source_spec)
    if source.stage_spec_scientific_hash(source_spec) != SOURCE_SPEC_SCIENCE:
        raise Phase4GlobalLSZPromotionError("source science changed")
    if (ROOT / closure["old_formal_root_must_remain_absent"]).exists():
        raise Phase4GlobalLSZPromotionError("old global-LSZ formal root must remain absent")

    pair = spec["pair_promotion_closure"]
    expected_pair = {
        "spec_path": "specs/phase4_b6_reference_pair_promotion_5pt.yaml",
        "spec_raw_sha256": PAIR_SPEC_RAW,
        "spec_scientific_sha256": PAIR_SPEC_SCIENCE,
        "module_path": "src/autobcj_minireplay/phase4_b6_reference_pair_promotion.py",
        "module_sha256": "c4108a749c18a08868af014de2d619e51b5c16e9cd64ae01472599c6049b2b5d",
        "cli_path": "scripts/build_phase4_b6_reference_pair_promotion.py",
        "cli_sha256": "5fb9e81866c1a8fce2896956003021bc5bf1d5f112684d2e14dd85e29f9d7b90",
        "test_path": "tests/test_phase4_b6_reference_pair_promotion.py",
        "test_sha256": "ef972563623f2700bac035d656e8723333f96534d23003effc709640bdea1b5c",
        "formal_root": "artifacts/phase4-b6-reference-pair-promotion",
        "formal_object_count": 6,
        "READY_sha256": PAIR_READY,
        "READY_bytes_sha256": PAIR_READY_BYTES,
        "clean_sha256": PAIR_CLEAN,
        "clean_bytes_sha256": PAIR_CLEAN_BYTES,
    }
    if pair != expected_pair:
        raise Phase4GlobalLSZPromotionError("pair-promotion closure changed")
    for prefix in ("spec", "module", "cli", "test"):
        hash_key = "spec_raw_sha256" if prefix == "spec" else f"{prefix}_sha256"
        if _sha(ROOT / pair[f"{prefix}_path"]) != pair[hash_key]:
            raise Phase4GlobalLSZPromotionError(f"pair-promotion {prefix} pin changed")
    pair_spec = pair_promotion.load_stage_spec(ROOT / pair["spec_path"])
    pair_promotion.validate_stage_spec(pair_spec)
    if pair_promotion.stage_spec_hash(pair_spec) != PAIR_SPEC_SCIENCE:
        raise Phase4GlobalLSZPromotionError("pair-promotion science changed")
    if spec["live_proof_contract"] != {
        "public_source_clean_replay_required_before_every_READY": True,
        "public_pair_promotion_replay_required_before_every_READY": True,
        "hash_only_or_clean_only_promotion_forbidden": True,
        "source_scratch_bytes_and_mtimes_unchanged": True,
        "pair_formal_bytes_and_mtimes_unchanged": True,
        "copy_projector_and_certificate_byte_identical": True,
        "historical_source_blocked_flags_preserved": True,
        "graph_origin_domain_dimension": 192,
        "global_rank": 117,
        "global_kernel_dimension": 75,
        "ring_channel_count": 12,
        "per_ring_rank": 31,
        "per_ring_kernel_dimension": 25,
        "helicity_independent": True,
        "idempotent": True,
    }:
        raise Phase4GlobalLSZPromotionError("live-proof contract changed")
    if spec["artifact_plan"] != {
        "formal_root": "artifacts/phase4-global-difference-lsz-promotion",
        "copied_source_types_in_order": [
            source.PROJECTOR_TYPE,
            source.CERTIFICATE_TYPE,
        ],
        "READY_type": READY_TYPE,
        "clean_type": CLEAN_TYPE,
        "formal_object_count": 4,
        "root_last_order": ["projector", "source_certificate", "READY", "clean"],
        "content_addressed_create_once": True,
        "source_clean_is_live_evidence_not_copied": True,
        "downstream_consumes_only_promotion_root": True,
    }:
        raise Phase4GlobalLSZPromotionError("artifact plan changed")
    if spec["claim_boundary"] != {
        "status": STATUS,
        "only_frozen_global_difference_LSZ_projector_promoted": True,
        "formal_pair_prerequisite_supplied_by_distinct_promotion": True,
        "historical_source_blocked_flags_preserved": True,
        "formal_projector_promotion_complete": True,
        "P_LSZ_global_difference_observable_well_defined": True,
        "raw_unregulated_graph_sum_equivalence": False,
        "strict_and_B6_prescription_equivalence": False,
        "source_comparison_started": False,
        "Kira_or_IBP_opened": False,
        "integration_complete": False,
        "P0": False,
        "P1": False,
        "P2": False,
        "scientific_full_numerator_certificate": False,
    }:
        raise Phase4GlobalLSZPromotionError("claim boundary changed")

    pins = spec["source_pins"]
    _exact(
        pins,
        {
            "module_path",
            "module_sha256",
            "cli_path",
            "cli_sha256",
            "test_path",
            "test_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
        },
        "source pins",
    )
    for prefix in ("module", "cli", "test", "artifact_dag"):
        expected = pins[f"{prefix}_sha256"]
        if expected == "DRAFT":
            if not allow_draft:
                raise PromotionRegistrationPending(f"{prefix} pin is DRAFT")
        elif _sha(ROOT / pins[f"{prefix}_path"]) != expected:
            raise Phase4GlobalLSZPromotionError(f"promotion {prefix} pin changed")
    gate = spec["execution_gate"]
    _exact(
        gate,
        {
            "no_store_live_proof_registered",
            "registered_READY_sha256",
            "registered_clean_sha256",
            "formal_artifact_write_authorized",
        },
        "execution gate",
    )
    for key in ("registered_READY_sha256", "registered_clean_sha256"):
        if gate[key] == "DRAFT":
            if not allow_draft:
                raise PromotionRegistrationPending(f"{key} is DRAFT")
        elif not isinstance(gate[key], str) or len(gate[key]) != 64:
            raise Phase4GlobalLSZPromotionError(f"{key} changed")
    if gate["no_store_live_proof_registered"] is True and "DRAFT" in (
        gate["registered_READY_sha256"],
        gate["registered_clean_sha256"],
    ):
        raise Phase4GlobalLSZPromotionError("registered roots remain DRAFT")
    if (
        gate["formal_artifact_write_authorized"] is True
        and gate["no_store_live_proof_registered"] is not True
    ):
        raise Phase4GlobalLSZPromotionError("formal authorization precedes registration")


def _source_rows() -> tuple[tuple[str, str], ...]:
    return (
        (source.PROJECTOR_TYPE, PROJECTOR),
        (source.CERTIFICATE_TYPE, CERTIFICATE),
        (source.CLEAN_REPLAY_TYPE, SOURCE_CLEAN),
    )


def _scratch_root(path: str | Path) -> Path:
    root = Path(path).resolve(strict=True)
    tmp = Path("/tmp").resolve()
    if root != tmp and tmp not in root.parents:
        raise Phase4GlobalLSZPromotionError("source scratch root must be under /tmp")
    return root


def _source_paths(root: Path) -> tuple[Path, ...]:
    return tuple(root / kind / f"{digest}.json" for kind, digest in _source_rows())


def _snapshot(
    root: Path,
    paths: Sequence[Path],
    *,
    expected_bytes: Mapping[str, str] | None = None,
    exact_count_label: str,
) -> tuple[tuple[str, int, int, str], ...]:
    actual = sorted(path for path in root.rglob("*") if path.is_file())
    if actual != sorted(paths):
        raise Phase4GlobalLSZPromotionError(f"{exact_count_label} inventory changed")
    records = []
    for path in paths:
        raw_hash = _sha(path)
        if expected_bytes is not None:
            kind = path.parent.name
            if raw_hash != expected_bytes[kind]:
                raise Phase4GlobalLSZPromotionError(
                    f"{exact_count_label} serialized bytes changed"
                )
        stat = path.stat()
        records.append(
            (str(path.relative_to(root)), stat.st_size, stat.st_mtime_ns, raw_hash)
        )
    return tuple(records)


def _source_snapshot(root: Path) -> tuple[tuple[str, int, int, str], ...]:
    return _snapshot(
        root,
        _source_paths(root),
        expected_bytes=SOURCE_BYTES,
        exact_count_label="source scratch",
    )


def _source_objects(root: Path) -> tuple[dict[str, Any], ...]:
    return tuple(
        read_artifact(path, expected_content_hash=digest)
        for (_kind, digest), path in zip(_source_rows(), _source_paths(root))
    )


def _pair_paths(root: Path) -> tuple[Path, ...]:
    return pair_promotion._formal_paths(root, PAIR_READY, PAIR_CLEAN)


def _pair_bytes() -> dict[str, str]:
    return {
        **pair_promotion.SOURCE_BYTES,
        pair_promotion.READY_TYPE: PAIR_READY_BYTES,
        pair_promotion.CLEAN_TYPE: PAIR_CLEAN_BYTES,
    }


def _pair_snapshot(root: Path) -> tuple[tuple[str, int, int, str], ...]:
    return _snapshot(
        root,
        _pair_paths(root),
        expected_bytes=_pair_bytes(),
        exact_count_label="pair-promotion formal root",
    )


def _validate_source_witnesses(
    public: Mapping[str, Any], objects: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    if [item["content_hash"] for item in objects] != [row[1] for row in _source_rows()]:
        raise Phase4GlobalLSZPromotionError("source roots changed")
    if [item["artifact_type"] for item in objects] != [row[0] for row in _source_rows()]:
        raise Phase4GlobalLSZPromotionError("source types changed")
    if (
        public.get("certificate_sha256") != CERTIFICATE
        or public.get("clean_replay_sha256") != SOURCE_CLEAN
        or public.get("formal_CAS_written") is not False
    ):
        raise Phase4GlobalLSZPromotionError("public source replay changed")
    projector, certificate, clean = objects
    if any(item["spec_hash"] != SOURCE_SPEC_SCIENCE for item in objects):
        raise Phase4GlobalLSZPromotionError("source spec binding changed")
    graph = projector["payload"].get("graph_origin_projector", {})
    pair_history = projector["payload"].get("pair_registration", {})
    runtime = projector["payload"].get("runtime_read_boundary", {})
    claim = certificate["payload"].get("claim_boundary", {})
    summary = certificate["payload"].get("global_projector_summary", {})
    if (
        graph.get("domain_dimension") != 192
        or graph.get("rank") != 117
        or graph.get("kernel_dimension") != 75
        or graph.get("helicity_independent") is not True
        or graph.get("idempotent") is not True
        or pair_history.get("registration_complete") is not False
        or pair_history.get("formal_stage_blocked") is not True
        or pair_history.get("formal_CAS_materialized") is not False
        or runtime.get("Kira_or_IBP_opened") is not False
        or runtime.get("numerator_or_runtime_reference_evaluator_used") is not False
        or summary.get("ring_channel_count") != 12
        or summary.get("per_ring_rank") != 31
        or summary.get("per_ring_kernel_dimension") != 25
        or claim.get("P_LSZ_global_difference_observable_well_defined") is not True
        or claim.get("formal_stage_blocked") is not True
        or claim.get("pair_registration_complete") is not False
        or claim.get("source_comparison_started") is not False
        or claim.get("Kira_or_IBP_opened") is not False
        or claim.get("integration_complete") is not False
        or any(claim.get(key) is not False for key in ("P0", "P1", "P2"))
        or clean["payload"].get("projector_rebuilt_byte_identical") is not True
        or clean["payload"].get("certificate_rebuilt_byte_identical") is not True
        or clean["payload"].get("graph_registry_color_and_all_ring_crossing_rebuilt_live")
        is not True
        or clean["payload"].get("pair_registration_complete") is not False
        or clean["payload"].get("formal_stage_blocked") is not True
        or clean["payload"].get("formal_CAS_written") is not False
    ):
        raise Phase4GlobalLSZPromotionError("source witness changed")
    return {
        "graph_origin_domain_dimension": 192,
        "global_rank": 117,
        "global_kernel_dimension": 75,
        "ring_channel_count": 12,
        "per_ring_rank": 31,
        "per_ring_kernel_dimension": 25,
        "helicity_independent": True,
        "idempotent": True,
        "source_historical_pair_registration_complete": False,
        "source_historical_formal_stage_blocked": True,
        "source_comparison_started": False,
    }


def _validate_pair_witness(public: Mapping[str, Any], root: Path) -> dict[str, Any]:
    if (
        public.get("READY_sha256") != PAIR_READY
        or public.get("clean_sha256") != PAIR_CLEAN
        or public.get("all_six_stored_objects_byte_identical") is not True
        or public.get("formal_bytes_and_mtimes_unchanged") is not True
        or public.get("artifact_write_count") != 0
    ):
        raise Phase4GlobalLSZPromotionError("public pair-promotion replay changed")
    paths = _pair_paths(root)
    ready = read_artifact(paths[4], expected_content_hash=PAIR_READY)
    clean = read_artifact(paths[5], expected_content_hash=PAIR_CLEAN)
    if (
        ready.get("artifact_type") != pair_promotion.READY_TYPE
        or clean.get("artifact_type") != pair_promotion.CLEAN_TYPE
        or ready.get("spec_hash") != PAIR_SPEC_SCIENCE
        or clean.get("spec_hash") != PAIR_SPEC_SCIENCE
        or ready["payload"].get("status") != pair_promotion.STATUS
        or ready["payload"].get("downstream_consumes_only_promotion_root") is not True
        or ready["payload"].get("claim_boundary", {}).get("P2") is not False
        or clean["payload"].get("READY_sha256") != PAIR_READY
        or clean["payload"].get("P2") is not False
    ):
        raise Phase4GlobalLSZPromotionError("stored pair-promotion witness changed")
    return {
        "pair_promotion_READY_sha256": PAIR_READY,
        "pair_promotion_clean_sha256": PAIR_CLEAN,
        "pair_formal_object_count": 6,
        "pair_public_live_replay_completed": True,
        "pair_formal_bytes_and_mtimes_unchanged": True,
        "pair_historical_claim_flags_unchanged": True,
    }


@dataclass(frozen=True)
class GlobalLiveProof:
    capability: object
    source_public: Mapping[str, Any]
    source_objects: tuple[Mapping[str, Any], ...]
    source_audit: Mapping[str, Any]
    source_root: Path
    source_paths: tuple[Path, ...]
    source_snapshot: tuple[tuple[str, int, int, str], ...]
    pair_public: Mapping[str, Any]
    pair_audit: Mapping[str, Any]
    pair_root: Path
    pair_paths: tuple[Path, ...]
    pair_snapshot: tuple[tuple[str, int, int, str], ...]


def execute_live_proof(
    spec: Mapping[str, Any],
    *,
    source_scratch_root: str | Path,
    pair_source_scratch_root: str | Path,
    pair_formal_root: str | Path = pair_promotion.DEFAULT_OUTPUT_ROOT,
) -> GlobalLiveProof:
    validate_stage_spec(spec, allow_draft=True)
    source_root = _scratch_root(source_scratch_root)
    pair_root = Path(pair_formal_root).resolve(strict=True)
    if pair_root != pair_promotion.DEFAULT_OUTPUT_ROOT.resolve(strict=True):
        raise Phase4GlobalLSZPromotionError("pair-promotion formal root changed")
    source_before = _source_snapshot(source_root)
    pair_before = _pair_snapshot(pair_root)
    source_public = source.replay_scratch(CERTIFICATE, artifact_root=source_root)
    pair_public = pair_promotion.replay_promotion(
        PAIR_READY,
        source_scratch_root=pair_source_scratch_root,
        output_root=pair_root,
    )
    source_after = _source_snapshot(source_root)
    pair_after = _pair_snapshot(pair_root)
    if source_after != source_before:
        raise Phase4GlobalLSZPromotionError("public source replay modified bytes or mtimes")
    if pair_after != pair_before:
        raise Phase4GlobalLSZPromotionError(
            "public pair-promotion replay modified bytes or mtimes"
        )
    source_objects = _source_objects(source_root)
    source_audit = _validate_source_witnesses(source_public, source_objects)
    pair_audit = _validate_pair_witness(pair_public, pair_root)
    return GlobalLiveProof(
        _CAPABILITY,
        source_public,
        source_objects,
        source_audit,
        source_root,
        _source_paths(source_root),
        source_after,
        pair_public,
        pair_audit,
        pair_root,
        _pair_paths(pair_root),
        pair_after,
    )


def _proof(value: Any) -> GlobalLiveProof:
    if not isinstance(value, GlobalLiveProof) or value.capability is not _CAPABILITY:
        raise Phase4GlobalLSZPromotionError(
            "READY requires the source and pair public-live proof capability"
        )
    if _source_snapshot(value.source_root) != value.source_snapshot:
        raise Phase4GlobalLSZPromotionError("source changed after live proof")
    if _pair_snapshot(value.pair_root) != value.pair_snapshot:
        raise Phase4GlobalLSZPromotionError("pair promotion changed after live proof")
    if dict(_validate_source_witnesses(value.source_public, value.source_objects)) != dict(
        value.source_audit
    ):
        raise Phase4GlobalLSZPromotionError("source live-proof audit changed")
    if dict(_validate_pair_witness(value.pair_public, value.pair_root)) != dict(
        value.pair_audit
    ):
        raise Phase4GlobalLSZPromotionError("pair live-proof audit changed")
    return value


def _ready(spec: Mapping[str, Any], proof: Any) -> dict[str, Any]:
    proof = _proof(proof)
    return make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "source_spec_scientific_sha256": SOURCE_SPEC_SCIENCE,
            "source_projector_sha256": PROJECTOR,
            "source_certificate_sha256": CERTIFICATE,
            "source_clean_sha256": SOURCE_CLEAN,
            "pair_promotion_READY_sha256": PAIR_READY,
            "pair_promotion_clean_sha256": PAIR_CLEAN,
            "public_source_clean_replay_completed_before_READY": True,
            "public_pair_promotion_replay_completed_before_READY": True,
            "source_scratch_bytes_and_mtimes_unchanged": True,
            "pair_formal_bytes_and_mtimes_unchanged": True,
            "copied_projector_and_certificate_byte_identical": True,
            "source_historical_blocked_flags_preserved": True,
            "formal_pair_prerequisite_supplied_by_distinct_promotion": True,
            "source_live_audit": dict(proof.source_audit),
            "pair_live_audit": dict(proof.pair_audit),
            "downstream_consumes_only_promotion_root": True,
            "claim_boundary": dict(spec["claim_boundary"]),
        },
        upstream_hashes=[PROJECTOR, CERTIFICATE, SOURCE_CLEAN, PAIR_READY, PAIR_CLEAN],
    )


def _clean(
    spec: Mapping[str, Any], proof: Any, ready: Mapping[str, Any]
) -> dict[str, Any]:
    _proof(proof)
    if verify_artifact(ready) != ready.get("content_hash") or ready.get(
        "artifact_type"
    ) != READY_TYPE:
        raise Phase4GlobalLSZPromotionError("READY changed before clean")
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "READY_sha256": ready["content_hash"],
            "source_clean_sha256": SOURCE_CLEAN,
            "pair_promotion_clean_sha256": PAIR_CLEAN,
            "both_copied_source_objects_byte_identical": True,
            "both_public_live_replays_completed_before_READY": True,
            "READY_readback_required_before_terminal_clean": True,
            "promotion_clean_is_fourth_and_terminal_object": True,
            "source_historical_blocked_flags_preserved": True,
            "P0": False,
            "P1": False,
            "P2": False,
            "integration_complete": False,
            "strict_and_B6_prescription_equivalence": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[PROJECTOR, CERTIFICATE, ready["content_hash"]],
    )


def _compute(
    spec: Mapping[str, Any],
    *,
    source_scratch_root: str | Path,
    pair_source_scratch_root: str | Path,
    pair_formal_root: str | Path = pair_promotion.DEFAULT_OUTPUT_ROOT,
) -> tuple[dict[str, Any], dict[str, Any], GlobalLiveProof]:
    proof = execute_live_proof(
        spec,
        source_scratch_root=source_scratch_root,
        pair_source_scratch_root=pair_source_scratch_root,
        pair_formal_root=pair_formal_root,
    )
    ready = _ready(spec, proof)
    clean = _clean(spec, proof, ready)
    return ready, clean, proof


def build_no_store(
    *,
    source_scratch_root: str | Path,
    pair_source_scratch_root: str | Path,
    pair_formal_root: str | Path = pair_promotion.DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    allow_draft: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    ready, clean, _proof_value = _compute(
        spec,
        source_scratch_root=source_scratch_root,
        pair_source_scratch_root=pair_source_scratch_root,
        pair_formal_root=pair_formal_root,
    )
    gate = spec["execution_gate"]
    if not allow_draft and (
        ready["content_hash"] != gate["registered_READY_sha256"]
        or clean["content_hash"] != gate["registered_clean_sha256"]
    ):
        raise Phase4GlobalLSZPromotionError("registered roots changed")
    return {
        "ok": True,
        "status": STATUS,
        "mode": "NO_STORE_PUBLIC_SOURCE_AND_PAIR_LIVE_PROOF",
        "stage_spec_sha256": stage_spec_hash(spec),
        "READY_sha256": ready["content_hash"],
        "clean_sha256": clean["content_hash"],
        "source_live_replay_count": 1,
        "pair_promotion_live_replay_count": 1,
        "artifact_write_count": 0,
        "formal_CAS_written": False,
    }


def readiness(spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=True)
    gate = spec["execution_gate"]
    return {
        "ok": gate["no_store_live_proof_registered"] is True,
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "no_store_live_proof_registered": gate["no_store_live_proof_registered"],
        "formal_artifact_write_authorized": gate["formal_artifact_write_authorized"],
        "artifact_write_count": 0,
    }


def _cas(root: Path, kind: str, digest: str) -> Path:
    return root / kind / f"{digest}.json"


def _create(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise Phase4GlobalLSZPromotionError(
                    f"create-once conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)


def _bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(
            dict(artifact),
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _formal_paths(root: Path, ready: str, clean: str) -> tuple[Path, ...]:
    return (
        _cas(root, source.PROJECTOR_TYPE, PROJECTOR),
        _cas(root, source.CERTIFICATE_TYPE, CERTIFICATE),
        _cas(root, READY_TYPE, ready),
        _cas(root, CLEAN_TYPE, clean),
    )


def _formal_snapshot(
    root: Path, paths: Sequence[Path]
) -> tuple[tuple[str, int, int, str], ...]:
    return _snapshot(root, paths, exact_count_label="global-LSZ promotion formal root")


def build_promotion(
    *,
    source_scratch_root: str | Path,
    pair_source_scratch_root: str | Path,
    pair_formal_root: str | Path = pair_promotion.DEFAULT_OUTPUT_ROOT,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_formal_cas: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    gate = spec["execution_gate"]
    if gate["no_store_live_proof_registered"] is not True:
        raise PromotionRegistrationPending("no-store roots are not registered")
    root = Path(output_root).resolve(strict=False)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=False):
        raise Phase4GlobalLSZPromotionError("formal root changed")
    if not authorize_formal_cas:
        raise Phase4GlobalLSZPromotionError("formal CAS requires explicit authorization")
    if gate["formal_artifact_write_authorized"] is not True:
        raise PromotionRegistrationPending("formal write is not StageSpec-authorized")
    ready, clean, proof = _compute(
        spec,
        source_scratch_root=source_scratch_root,
        pair_source_scratch_root=pair_source_scratch_root,
        pair_formal_root=pair_formal_root,
    )
    if (
        ready["content_hash"] != gate["registered_READY_sha256"]
        or clean["content_hash"] != gate["registered_clean_sha256"]
    ):
        raise Phase4GlobalLSZPromotionError("live roots changed")
    paths = _formal_paths(root, ready["content_hash"], clean["content_hash"])
    actual = sorted(path for path in root.rglob("*") if path.is_file()) if root.exists() else []
    if actual not in [sorted(paths[:count]) for count in range(5)]:
        raise Phase4GlobalLSZPromotionError("formal root is not a root-last prefix")
    for path, source_path in zip(paths[:2], proof.source_paths[:2]):
        _create(path, source_path.read_bytes())
    _create(paths[2], _bytes(ready))
    if canonical_json_bytes(
        read_artifact(paths[2], expected_content_hash=ready["content_hash"])
    ) != canonical_json_bytes(ready):
        raise Phase4GlobalLSZPromotionError("READY readback changed")
    _create(paths[3], _bytes(clean))
    _formal_snapshot(root, paths)
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if not all(a < b for a, b in zip(mtimes, mtimes[1:])):
        raise Phase4GlobalLSZPromotionError("formal mtime order changed")
    return {
        "ok": True,
        "status": STATUS,
        "mode": "BUILD_ROOT_LAST_4_OBJECT_GLOBAL_LSZ_PROMOTION",
        "artifact_root": str(root),
        "artifact_count": 4,
        "READY_sha256": ready["content_hash"],
        "clean_sha256": clean["content_hash"],
        "root_last_order_verified": True,
        "source_live_replay_count": 1,
        "pair_promotion_live_replay_count": 1,
    }


def replay_promotion(
    ready_sha256: str,
    *,
    source_scratch_root: str | Path,
    pair_source_scratch_root: str | Path,
    pair_formal_root: str | Path = pair_promotion.DEFAULT_OUTPUT_ROOT,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    gate = spec["execution_gate"]
    if ready_sha256 != gate["registered_READY_sha256"]:
        raise PromotionRegistrationPending("READY is not registered")
    root = Path(output_root).resolve(strict=True)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=True):
        raise Phase4GlobalLSZPromotionError("formal replay root changed")
    paths = _formal_paths(root, ready_sha256, gate["registered_clean_sha256"])
    formal_before = _formal_snapshot(root, paths)
    ready, clean, proof = _compute(
        spec,
        source_scratch_root=source_scratch_root,
        pair_source_scratch_root=pair_source_scratch_root,
        pair_formal_root=pair_formal_root,
    )
    if (
        ready["content_hash"] != ready_sha256
        or clean["content_hash"] != gate["registered_clean_sha256"]
    ):
        raise Phase4GlobalLSZPromotionError("live replay roots changed")
    if _formal_snapshot(root, paths) != formal_before:
        raise Phase4GlobalLSZPromotionError(
            "public live replays modified formal bytes, sizes, or mtimes"
        )
    for path, source_path in zip(paths[:2], proof.source_paths[:2]):
        if path.read_bytes() != source_path.read_bytes():
            raise Phase4GlobalLSZPromotionError("formal source copy changed")
    if paths[2].read_bytes() != _bytes(ready) or paths[3].read_bytes() != _bytes(clean):
        raise Phase4GlobalLSZPromotionError("formal READY/clean bytes changed")
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if not all(a < b for a, b in zip(mtimes, mtimes[1:])):
        raise Phase4GlobalLSZPromotionError("formal root-last order changed")
    if _formal_snapshot(root, paths) != formal_before:
        raise Phase4GlobalLSZPromotionError("formal replay modified bytes, sizes, or mtimes")
    return {
        "ok": True,
        "status": STATUS,
        "mode": "STRICT_PUBLIC_SOURCE_AND_PAIR_REPLAY_NO_WRITE",
        "READY_sha256": ready_sha256,
        "clean_sha256": clean["content_hash"],
        "all_four_stored_objects_byte_identical": True,
        "formal_bytes_and_mtimes_unchanged": True,
        "root_last_order_verified": True,
        "source_live_replay_count": 1,
        "pair_promotion_live_replay_count": 1,
        "artifact_write_count": 0,
    }


__all__ = [
    "CLEAN_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "GlobalLiveProof",
    "Phase4GlobalLSZPromotionError",
    "PromotionRegistrationPending",
    "READY_TYPE",
    "STAGE_ID",
    "STATUS",
    "build_no_store",
    "build_promotion",
    "execute_live_proof",
    "load_stage_spec",
    "readiness",
    "replay_promotion",
    "stage_spec_hash",
    "validate_stage_spec",
]
