"""Public-live, root-last promotion of the frozen Phase-4 strict/B6 pair."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash, make_artifact, read_artifact, verify_artifact
from . import phase4_b6_reference_pair as source


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase4_b6_reference_pair_promotion_5pt.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase4-b6-reference-pair-promotion"
STAGE_ID = "5pt-phase4-b6-reference-pair-promotion-v1"
STATUS = "PHASE4_B6_REFERENCE_PAIR_PROMOTED_READY"
READY_TYPE = "Phase4B6ReferencePairPromotionReady"
CLEAN_TYPE = "Phase4B6ReferencePairPromotionCleanReplay"

SOURCE_SPEC_RAW = "7f88dae631434865e6cd5af7c0e40d605435d2f8fdf4a384a45b869c82c49e73"
SOURCE_SPEC_SCIENCE = "f68b6dfe59df7b910f6aa06d8f08c2403ce38fe74305d14454e5918796448c0f"
PRETARGET = "34758615c9845810ae5774720defc763edf993be0410d57c499f315e1b63b414"
TARGET = "4d9680ad4ee718fb3196e1a7af36384eabd6c94490824af6cfa8bec31cbe4cdc"
VECTORS = "b8a770d3aecc40b3a286206effcb67514cd5d6ad74cecf186023cdec60da490f"
CERTIFICATE = "0c8e2f08a60d16a52fcbf164c9647898563a7e51975170d674453b170b8d56ff"
SOURCE_CLEAN = "8976577ae0ec9c17a43ed3b0303125d15e9be726b48109c18b65c5cd7707016e"

SOURCE_BYTES = {
    source.PRETARGET_TYPE: "824738a966894f341d449cd4aae5dd582bf949d1d4a7103833c9f02f96690a34",
    source.TARGET_TYPE: "e0a7fdbb7db10176db591aef9804644103397d49ea3c0be78ed5c1119892713f",
    source.VECTORS_TYPE: "a9dd423913a13556d795725e8ab65aa0864c9666f417998e0f88b26405a5ff4d",
    source.CERTIFICATE_TYPE: "3dbc8177cc4ff71effe1d262e5e28cd042a795c152fe28cad00ea26f3a442692",
    source.CLEAN_REPLAY_TYPE: "af7a5af054bace2121abf4b5d03f4032e26c34d2a1bbd4be7afea3e7e5d08813",
}
_CAPABILITY = object()


class Phase4B6PairPromotionError(RuntimeError):
    """A pair proof, successor envelope, or create-once root changed."""


class PromotionRegistrationPending(Phase4B6PairPromotionError):
    """Registered roots or formal authorization are absent."""


def _sha(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4B6PairPromotionError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _exact(value: Mapping[str, Any], keys: set[str], label: str) -> None:
    if set(value) != keys:
        raise Phase4B6PairPromotionError(
            f"{label} schema changed: missing={sorted(keys-set(value))}, extra={sorted(set(value)-keys)}"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase4B6PairPromotionError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise Phase4B6PairPromotionError("StageSpec must be an object")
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
            "schema_version", "stage_id", "scope", "source_closure",
            "live_proof_contract", "artifact_plan", "claim_boundary",
            "source_pins", "execution_gate",
        },
        "pair-promotion StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope") != "formal_copy_of_frozen_strict_B6_pair_only"
    ):
        raise Phase4B6PairPromotionError("StageSpec identity changed")
    closure = spec["source_closure"]
    expected_closure = {
        "spec_path": "specs/phase4_b6_reference_pair_5pt.yaml",
        "spec_raw_sha256": SOURCE_SPEC_RAW,
        "spec_scientific_sha256": SOURCE_SPEC_SCIENCE,
        "module_path": "src/autobcj_minireplay/phase4_b6_reference_pair.py",
        "module_sha256": "e47f350db744c939080daf88277eae01e6e42cae03a0bb672b6e5ddd09e0d5b4",
        "target_module_path": "src/autobcj_minireplay/phase4_b6_reference_target.py",
        "target_module_sha256": "f9f07cd3b374584063943569a26572d76411eb7aca224ca1c3d31c059e625f4c",
        "cli_path": "scripts/build_phase4_b6_reference_pair.py",
        "cli_sha256": "764d3ac990a780e650a8f1b6642cee322e2d62696cf2fb99cbe928fb50d33349",
        "test_path": "tests/test_phase4_b6_reference_pair.py",
        "test_sha256": "2dba3e7629a96af7afc3dc5b0fbb3e9edba6d7e55a8c16aed2943a6e16825e5f",
        "pretarget_bytes_sha256": SOURCE_BYTES[source.PRETARGET_TYPE],
        "pretarget_sha256": PRETARGET,
        "target_bytes_sha256": SOURCE_BYTES[source.TARGET_TYPE],
        "target_sha256": TARGET,
        "vectors_bytes_sha256": SOURCE_BYTES[source.VECTORS_TYPE],
        "vectors_sha256": VECTORS,
        "certificate_bytes_sha256": SOURCE_BYTES[source.CERTIFICATE_TYPE],
        "certificate_sha256": CERTIFICATE,
        "clean_bytes_sha256": SOURCE_BYTES[source.CLEAN_REPLAY_TYPE],
        "clean_sha256": SOURCE_CLEAN,
        "source_scratch_object_count": 5,
        "old_formal_root_must_remain_absent": "artifacts/phase4-b6-reference-pair",
    }
    if closure != expected_closure:
        raise Phase4B6PairPromotionError("source closure changed")
    for prefix in ("spec", "module", "target_module", "cli", "test"):
        key = f"{prefix}_raw_sha256" if prefix == "spec" else f"{prefix}_sha256"
        if _sha(ROOT / closure[f"{prefix}_path"]) != closure[key]:
            raise Phase4B6PairPromotionError(f"source {prefix} pin changed")
    source_spec = source.load_stage_spec(ROOT / closure["spec_path"])
    source.validate_stage_spec(source_spec, posttarget=True)
    if source.stage_spec_scientific_hash(source_spec) != SOURCE_SPEC_SCIENCE:
        raise Phase4B6PairPromotionError("source science changed")
    if (ROOT / closure["old_formal_root_must_remain_absent"]).exists():
        raise Phase4B6PairPromotionError("old pair formal root must remain absent")
    if spec["live_proof_contract"] != {
        "public_pair_clean_replay_required_before_every_READY": True,
        "hash_only_or_clean_only_promotion_forbidden": True,
        "scratch_bytes_and_mtimes_unchanged": True,
        "fresh_process_pretarget_repeated": True,
        "pretarget_precedes_every_lazy_target_open": True,
        "forbidden_pretarget_read_count": 0,
        "coordinate_count": 10724,
        "reference_column_count": 72,
        "delta_nonzero_Q_column_count": 14,
        "fresh_GF_holdout_count": 2,
    }:
        raise Phase4B6PairPromotionError("live-proof contract changed")
    if spec["artifact_plan"] != {
        "formal_root": "artifacts/phase4-b6-reference-pair-promotion",
        "copied_source_types_in_order": [
            source.PRETARGET_TYPE, source.TARGET_TYPE,
            source.VECTORS_TYPE, source.CERTIFICATE_TYPE,
        ],
        "READY_type": READY_TYPE,
        "clean_type": CLEAN_TYPE,
        "formal_object_count": 6,
        "root_last_order": ["pretarget", "target", "vectors", "certificate", "READY", "clean"],
        "content_addressed_create_once": True,
        "downstream_consumes_only_promotion_root": True,
    }:
        raise Phase4B6PairPromotionError("artifact plan changed")
    if spec["claim_boundary"] != {
        "status": STATUS,
        "only_frozen_strict_B6_reference_pair_promoted": True,
        "graph_sum_complete": False,
        "P_LSZ_complete": False,
        "Kira_or_IBP_opened": False,
        "integration_complete": False,
        "prescription_equivalence_complete": False,
        "P0": False, "P1": False, "P2": False,
        "scientific_full_numerator_certificate": False,
    }:
        raise Phase4B6PairPromotionError("claim boundary changed")
    pins = spec["source_pins"]
    _exact(
        pins,
        {
            "module_path", "module_sha256", "cli_path", "cli_sha256",
            "test_path", "test_sha256", "artifact_dag_path", "artifact_dag_sha256",
        },
        "source pins",
    )
    for prefix in ("module", "cli", "test", "artifact_dag"):
        expected = pins[f"{prefix}_sha256"]
        if expected == "DRAFT":
            if not allow_draft:
                raise PromotionRegistrationPending(f"{prefix} pin is DRAFT")
        elif _sha(ROOT / pins[f"{prefix}_path"]) != expected:
            raise Phase4B6PairPromotionError(f"promotion {prefix} pin changed")
    gate = spec["execution_gate"]
    _exact(
        gate,
        {
            "no_store_live_proof_registered", "registered_READY_sha256",
            "registered_clean_sha256", "formal_artifact_write_authorized",
        },
        "execution gate",
    )
    for key in ("registered_READY_sha256", "registered_clean_sha256"):
        if gate[key] == "DRAFT":
            if not allow_draft:
                raise PromotionRegistrationPending(f"{key} is DRAFT")
        elif not isinstance(gate[key], str) or len(gate[key]) != 64:
            raise Phase4B6PairPromotionError(f"{key} changed")
    if gate["no_store_live_proof_registered"] is True and "DRAFT" in (
        gate["registered_READY_sha256"], gate["registered_clean_sha256"]
    ):
        raise Phase4B6PairPromotionError("registered roots remain DRAFT")
    if gate["formal_artifact_write_authorized"] is True and gate["no_store_live_proof_registered"] is not True:
        raise Phase4B6PairPromotionError("formal authorization precedes registration")


def _source_rows() -> tuple[tuple[str, str], ...]:
    return (
        (source.PRETARGET_TYPE, PRETARGET),
        (source.TARGET_TYPE, TARGET),
        (source.VECTORS_TYPE, VECTORS),
        (source.CERTIFICATE_TYPE, CERTIFICATE),
        (source.CLEAN_REPLAY_TYPE, SOURCE_CLEAN),
    )


def _scratch_root(path: str | Path) -> Path:
    root = Path(path).resolve(strict=True)
    tmp = Path("/tmp").resolve()
    if root != tmp and tmp not in root.parents:
        raise Phase4B6PairPromotionError("source scratch root must be under /tmp")
    return root


def _paths(root: Path) -> tuple[Path, ...]:
    return tuple(root / kind / f"{digest}.json" for kind, digest in _source_rows())


def _snapshot(root: Path) -> tuple[tuple[str, int, int, str], ...]:
    paths = _paths(root)
    actual = sorted(path for path in root.rglob("*") if path.is_file())
    if actual != sorted(paths):
        raise Phase4B6PairPromotionError("source scratch is not exactly five objects")
    records = []
    for (kind, _digest), path in zip(_source_rows(), paths):
        raw_hash = _sha(path)
        if raw_hash != SOURCE_BYTES[kind]:
            raise Phase4B6PairPromotionError("source serialized bytes changed")
        stat = path.stat()
        records.append((str(path.relative_to(root)), stat.st_size, stat.st_mtime_ns, raw_hash))
    return tuple(records)


def _objects(root: Path) -> tuple[dict[str, Any], ...]:
    return tuple(
        read_artifact(path, expected_content_hash=digest)
        for (_kind, digest), path in zip(_source_rows(), _paths(root))
    )


def _validate_witnesses(public: Mapping[str, Any], objects: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if [item["content_hash"] for item in objects] != [row[1] for row in _source_rows()]:
        raise Phase4B6PairPromotionError("source roots changed")
    if [item["artifact_type"] for item in objects] != [row[0] for row in _source_rows()]:
        raise Phase4B6PairPromotionError("source types changed")
    if (
        public.get("certificate_sha256") != CERTIFICATE
        or public.get("clean_replay_sha256") != SOURCE_CLEAN
        or public.get("formal_CAS_written") is not False
    ):
        raise Phase4B6PairPromotionError("public pair replay changed")
    pretarget, target, vectors, certificate, clean = objects
    if any(item["spec_hash"] != SOURCE_SPEC_SCIENCE for item in objects):
        raise Phase4B6PairPromotionError("source spec binding changed")
    if (
        pretarget["payload"]["target_gate"].get("forbidden_file_read_count") != 0
        or pretarget["payload"].get("fresh_process_required_and_used") is not True
        or target["payload"].get("column_count") != 72
        or target["payload"].get("q_column_count") != 64
        or vectors["payload"].get("coordinate_count") != 10724
        or vectors["payload"].get("delta_nonzero_column_count") != 14
        or vectors["payload"].get("common_eight_equal") is not True
        or certificate["payload"].get("fresh_GF_holdout_count") != 2
        or certificate["payload"].get("target_generated_by_runtime_reference_evaluator") is not False
        or certificate["payload"].get("delta_exactly_14_Q_columns") is not True
        or clean["payload"].get("all_four_scientific_artifacts_byte_identical") is not True
        or clean["payload"].get("fresh_process_pretarget_repeated") is not True
        or clean["payload"].get("pretarget_stored_before_each_lazy_target_open") is not True
        or clean["payload"].get("P0") is not False
        or clean["payload"].get("P1") is not False
        or clean["payload"].get("P2") is not False
    ):
        raise Phase4B6PairPromotionError("source witness changed")
    return {
        "reference_column_count": 72,
        "q_column_count": 64,
        "delta_nonzero_Q_column_count": 14,
        "coordinate_count": 10724,
        "common_eight_equal": True,
        "fresh_GF_holdout_count": 2,
        "forbidden_pretarget_read_count": 0,
        "fresh_process_pretarget_repeated": True,
        "target_generated_by_runtime_reference_evaluator": False,
    }


@dataclass(frozen=True)
class PairLiveProof:
    capability: object
    public: Mapping[str, Any]
    objects: tuple[Mapping[str, Any], ...]
    audit: Mapping[str, Any]
    scratch_root: Path
    paths: tuple[Path, ...]


def execute_live_proof(spec: Mapping[str, Any], *, source_scratch_root: str | Path) -> PairLiveProof:
    validate_stage_spec(spec, allow_draft=True)
    root = _scratch_root(source_scratch_root)
    before = _snapshot(root)
    public = source.replay_pair_scratch(
        artifact_root=root,
        certificate_sha256=CERTIFICATE,
    )
    after = _snapshot(root)
    if after != before:
        raise Phase4B6PairPromotionError("public replay modified source bytes or mtimes")
    objects = _objects(root)
    audit = _validate_witnesses(public, objects)
    return PairLiveProof(_CAPABILITY, public, objects, audit, root, _paths(root))


def _proof(spec: Mapping[str, Any], value: Any) -> PairLiveProof:
    if not isinstance(value, PairLiveProof) or value.capability is not _CAPABILITY:
        raise Phase4B6PairPromotionError("READY requires the public pair live-proof capability")
    if dict(_validate_witnesses(value.public, value.objects)) != dict(value.audit):
        raise Phase4B6PairPromotionError("live-proof audit changed")
    return value


def _ready(spec: Mapping[str, Any], proof: Any) -> dict[str, Any]:
    proof = _proof(spec, proof)
    return make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "source_spec_scientific_sha256": SOURCE_SPEC_SCIENCE,
            "source_pretarget_sha256": PRETARGET,
            "source_target_sha256": TARGET,
            "source_vectors_sha256": VECTORS,
            "source_certificate_sha256": CERTIFICATE,
            "source_clean_sha256": SOURCE_CLEAN,
            "public_pair_clean_replay_completed_before_READY": True,
            "source_scratch_bytes_and_mtimes_unchanged": True,
            "copied_four_scientific_objects_byte_identical": True,
            "live_pair_audit": dict(proof.audit),
            "historical_source_claim_flags_unchanged": True,
            "downstream_consumes_only_promotion_root": True,
            "claim_boundary": dict(spec["claim_boundary"]),
        },
        upstream_hashes=[PRETARGET, TARGET, VECTORS, CERTIFICATE, SOURCE_CLEAN],
    )


def _clean(spec: Mapping[str, Any], proof: Any, ready: Mapping[str, Any]) -> dict[str, Any]:
    _proof(spec, proof)
    if verify_artifact(ready) != ready.get("content_hash") or ready.get("artifact_type") != READY_TYPE:
        raise Phase4B6PairPromotionError("READY changed before clean")
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "READY_sha256": ready["content_hash"],
            "source_clean_sha256": SOURCE_CLEAN,
            "all_four_copied_objects_byte_identical": True,
            "public_pair_clean_replay_completed_before_READY": True,
            "READY_readback_required_before_terminal_clean": True,
            "promotion_clean_is_sixth_and_terminal_object": True,
            "P0": False, "P1": False, "P2": False,
            "integration_complete": False,
            "prescription_equivalence_complete": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[PRETARGET, TARGET, VECTORS, CERTIFICATE, ready["content_hash"]],
    )


def _compute(spec: Mapping[str, Any], *, source_scratch_root: str | Path) -> tuple[dict[str, Any], dict[str, Any], PairLiveProof]:
    proof = execute_live_proof(spec, source_scratch_root=source_scratch_root)
    ready = _ready(spec, proof)
    clean = _clean(spec, proof, ready)
    return ready, clean, proof


def build_no_store(*, source_scratch_root: str | Path, spec_path: str | Path = DEFAULT_SPEC_PATH, allow_draft: bool = False) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    ready, clean, _value = _compute(spec, source_scratch_root=source_scratch_root)
    gate = spec["execution_gate"]
    if not allow_draft and (
        ready["content_hash"] != gate["registered_READY_sha256"]
        or clean["content_hash"] != gate["registered_clean_sha256"]
    ):
        raise Phase4B6PairPromotionError("registered roots changed")
    return {
        "ok": True,
        "status": STATUS,
        "mode": "NO_STORE_PUBLIC_PAIR_LIVE_PROOF",
        "stage_spec_sha256": stage_spec_hash(spec),
        "READY_sha256": ready["content_hash"],
        "clean_sha256": clean["content_hash"],
        "source_live_replay_count": 1,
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
    descriptor, name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent)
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
                raise Phase4B6PairPromotionError(f"create-once conflict at {path}")
    finally:
        temporary.unlink(missing_ok=True)


def _bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (json.dumps(dict(artifact), ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _formal_paths(root: Path, ready: str, clean: str) -> tuple[Path, ...]:
    return (
        _cas(root, source.PRETARGET_TYPE, PRETARGET),
        _cas(root, source.TARGET_TYPE, TARGET),
        _cas(root, source.VECTORS_TYPE, VECTORS),
        _cas(root, source.CERTIFICATE_TYPE, CERTIFICATE),
        _cas(root, READY_TYPE, ready),
        _cas(root, CLEAN_TYPE, clean),
    )


def _formal_snapshot(root: Path, paths: Sequence[Path]) -> tuple[tuple[str, int, int, str], ...]:
    actual = sorted(path for path in root.rglob("*") if path.is_file())
    if actual != sorted(paths):
        raise Phase4B6PairPromotionError("formal inventory changed")
    records = []
    for path in paths:
        stat = path.stat()
        records.append(
            (str(path.relative_to(root)), stat.st_size, stat.st_mtime_ns, _sha(path))
        )
    return tuple(records)


def build_promotion(*, source_scratch_root: str | Path, output_root: str | Path = DEFAULT_OUTPUT_ROOT, spec_path: str | Path = DEFAULT_SPEC_PATH, authorize_formal_cas: bool = False) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    gate = spec["execution_gate"]
    if gate["no_store_live_proof_registered"] is not True:
        raise PromotionRegistrationPending("no-store roots are not registered")
    root = Path(output_root).resolve(strict=False)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=False):
        raise Phase4B6PairPromotionError("formal root changed")
    if not authorize_formal_cas:
        raise Phase4B6PairPromotionError("formal CAS requires explicit authorization")
    if gate["formal_artifact_write_authorized"] is not True:
        raise PromotionRegistrationPending("formal write is not StageSpec-authorized")
    ready, clean, proof = _compute(spec, source_scratch_root=source_scratch_root)
    if ready["content_hash"] != gate["registered_READY_sha256"] or clean["content_hash"] != gate["registered_clean_sha256"]:
        raise Phase4B6PairPromotionError("live roots changed")
    paths = _formal_paths(root, ready["content_hash"], clean["content_hash"])
    actual = sorted(path for path in root.rglob("*") if path.is_file()) if root.exists() else []
    if actual not in [sorted(paths[:count]) for count in range(7)]:
        raise Phase4B6PairPromotionError("formal root is not a root-last prefix")
    for path, source_path in zip(paths[:4], proof.paths[:4]):
        _create(path, source_path.read_bytes())
    _create(paths[4], _bytes(ready))
    if canonical_json_bytes(read_artifact(paths[4], expected_content_hash=ready["content_hash"])) != canonical_json_bytes(ready):
        raise Phase4B6PairPromotionError("READY readback changed")
    _create(paths[5], _bytes(clean))
    actual = sorted(path for path in root.rglob("*") if path.is_file())
    if actual != sorted(paths):
        raise Phase4B6PairPromotionError("formal root did not close at six objects")
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if not all(a < b for a, b in zip(mtimes, mtimes[1:])):
        raise Phase4B6PairPromotionError("formal mtime order changed")
    return {
        "ok": True, "status": STATUS,
        "mode": "BUILD_ROOT_LAST_6_OBJECT_PAIR_PROMOTION",
        "artifact_root": str(root), "artifact_count": 6,
        "READY_sha256": ready["content_hash"], "clean_sha256": clean["content_hash"],
        "root_last_order_verified": True, "source_live_replay_count": 1,
    }


def replay_promotion(ready_sha256: str, *, source_scratch_root: str | Path, output_root: str | Path = DEFAULT_OUTPUT_ROOT, spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    gate = spec["execution_gate"]
    if ready_sha256 != gate["registered_READY_sha256"]:
        raise PromotionRegistrationPending("READY is not registered")
    root = Path(output_root).resolve(strict=True)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=True):
        raise Phase4B6PairPromotionError("formal replay root changed")
    paths = _formal_paths(root, ready_sha256, gate["registered_clean_sha256"])
    formal_before = _formal_snapshot(root, paths)
    ready, clean, proof = _compute(spec, source_scratch_root=source_scratch_root)
    if ready["content_hash"] != ready_sha256 or clean["content_hash"] != gate["registered_clean_sha256"]:
        raise Phase4B6PairPromotionError("live replay roots changed")
    if _formal_snapshot(root, paths) != formal_before:
        raise Phase4B6PairPromotionError(
            "public source replay modified formal bytes, sizes, or mtimes"
        )
    for path, source_path in zip(paths[:4], proof.paths[:4]):
        if path.read_bytes() != source_path.read_bytes():
            raise Phase4B6PairPromotionError("formal source copy changed")
    if paths[4].read_bytes() != _bytes(ready) or paths[5].read_bytes() != _bytes(clean):
        raise Phase4B6PairPromotionError("formal READY/clean bytes changed")
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if not all(a < b for a, b in zip(mtimes, mtimes[1:])):
        raise Phase4B6PairPromotionError("formal root-last order changed")
    if _formal_snapshot(root, paths) != formal_before:
        raise Phase4B6PairPromotionError("formal replay modified bytes, sizes, or mtimes")
    return {
        "ok": True, "status": STATUS,
        "mode": "STRICT_PUBLIC_PAIR_REPLAY_NO_WRITE",
        "READY_sha256": ready_sha256, "clean_sha256": clean["content_hash"],
        "all_six_stored_objects_byte_identical": True,
        "formal_bytes_and_mtimes_unchanged": True,
        "root_last_order_verified": True,
        "source_live_replay_count": 1, "artifact_write_count": 0,
    }


__all__ = [
    "CLEAN_TYPE", "DEFAULT_OUTPUT_ROOT", "DEFAULT_SPEC_PATH", "READY_TYPE",
    "STAGE_ID", "STATUS", "PairLiveProof", "Phase4B6PairPromotionError",
    "PromotionRegistrationPending", "build_no_store", "build_promotion",
    "execute_live_proof", "load_stage_spec", "readiness", "replay_promotion",
    "stage_spec_hash", "validate_stage_spec",
]
