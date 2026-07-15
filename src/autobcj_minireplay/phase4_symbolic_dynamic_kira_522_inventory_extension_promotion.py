"""Root-last formal promotion of the scratch-certified 522-source Kira table.

The source builder intentionally can never write a formal CAS.  This separate
stage first calls its public strict scratch replay, receives a process-local
capability only after all four registered source objects rebuild identically,
then copies the raw/table/certificate bytes and appends promotion READY and
terminal-clean objects in that order.  No claim beyond the exact 522-source
reduction table is widened.
"""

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
from . import phase4_symbolic_dynamic_kira_522_inventory_extension as source


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / (
    "specs/phase4_symbolic_dynamic_kira_522_inventory_extension_promotion_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = ROOT / (
    "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension-promotion"
)

STAGE_ID = "5pt-phase4-symbolic-dynamic-kira-522-inventory-extension-promotion-v1"
STATUS = "PHASE4_SYMBOLIC_DYNAMIC_KIRA_522_INVENTORY_EXTENSION_PROMOTED_READY"
READY_TYPE = "Phase4SymbolicDynamicKira522InventoryExtensionPromotionReady"
CLEAN_TYPE = "Phase4SymbolicDynamicKira522InventoryExtensionPromotionCleanReplay"
FORMAL_OBJECT_COUNT = 5

SOURCE_SPEC_RAW_SHA256 = (
    "2394cd9c2e52f612b0d30cb04a5dee1d63bc8c558a25d878494922845bea0173"
)
SOURCE_SPEC_SCIENCE_SHA256 = (
    "f25939cb04b48f00c5e0dd7b19ac33a44e383bf9ea22775fd58a567dd7dc5c24"
)
SOURCE_RAW_SHA256 = (
    "ff51c3a70542953137199d7b833951728e0cf7f8caba19de5c9d277bfed3d45f"
)
SOURCE_TABLE_SHA256 = (
    "ef730c49c5371cd1f20d44e4f7a0ae2349a3b3d999a3c65d437c2c644798ab40"
)
SOURCE_CERTIFICATE_SHA256 = (
    "833327e2ea6351f2c82ce843b5950a2ca9f28a2183213bd3316e930cbe6b60b3"
)
SOURCE_CLEAN_SHA256 = (
    "0ff180b1beccdada289cf62ee251d565848838951f788d8bc64dc3f14e7842df"
)
SOURCE_RAW_BYTES_SHA256 = (
    "f2afc39c222d2b946bbf3bc6be2b5d48aaeb61bc0859d59a4abdb1a0fb3c0031"
)
SOURCE_TABLE_BYTES_SHA256 = (
    "44cf8f56a905d37911b8b9d79be35c63b537ddcd7619b88243cfd79d48afeade"
)
SOURCE_CERTIFICATE_BYTES_SHA256 = (
    "3e1ec6434e46bbaf19d340a5638f9e12aa27fcc136eab79bd4d69325f9094380"
)
SOURCE_CLEAN_BYTES_SHA256 = (
    "0421c2143ac601953376570496d0d28c894ef3c8e1f5883babca4868087b5da2"
)

_LIVE_CAPABILITY = object()


class Phase4SymbolicKira522PromotionError(RuntimeError):
    """A source proof, promotion envelope, or create-once root changed."""


class PromotionRegistrationPending(Phase4SymbolicKira522PromotionError):
    """No-store roots or formal authorization have not been registered."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase4SymbolicKira522PromotionError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase4SymbolicKira522PromotionError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise Phase4SymbolicKira522PromotionError(
            f"{label} schema changed: missing={missing}, extra={extra}"
        )


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4SymbolicKira522PromotionError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("source_pins", None)
    scientific.pop("execution_gate", None)
    return canonical_json_hash(scientific)


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase4SymbolicKira522PromotionError(
            f"cannot load promotion StageSpec: {exc}"
        ) from exc
    if not isinstance(parsed, Mapping):
        raise Phase4SymbolicKira522PromotionError("promotion StageSpec must be an object")
    return json.loads(json.dumps(dict(parsed)))


def validate_stage_spec(
    spec: Mapping[str, Any], *, allow_draft: bool = False
) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_closure",
            "live_proof_contract",
            "artifact_plan",
            "claim_boundary",
            "source_pins",
            "execution_gate",
        },
        "522 promotion StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "root_last_formal_copy_of_scratch_certified_522_reduction_only"
    ):
        raise Phase4SymbolicKira522PromotionError("promotion StageSpec identity changed")
    closure = spec["source_closure"]
    if closure != {
        "spec_path": "specs/phase4_symbolic_dynamic_kira_522_inventory_extension_5pt.yaml",
        "spec_raw_sha256": SOURCE_SPEC_RAW_SHA256,
        "spec_scientific_sha256": SOURCE_SPEC_SCIENCE_SHA256,
        "module_path": "src/autobcj_minireplay/phase4_symbolic_dynamic_kira_522_inventory_extension.py",
        "module_sha256": "b288f5ebd51a418635d59ffb0683d864974e18c1214906eda28ecf88fd8d3d51",
        "cli_path": "scripts/build_phase4_symbolic_dynamic_kira_522_inventory_extension.py",
        "cli_sha256": "7fa9ec9682db04f5924ec095fa10b0a2f1fe25ad805f64a52cd9d809a1d2eaf2",
        "test_path": "tests/test_phase4_symbolic_dynamic_kira_522_inventory_extension.py",
        "test_sha256": "ad149e8c342b5edafbc07e2a01f1c6f06da2f6d81a1728310ab1acf118e57db5",
        "raw_type": source.RAW_TYPE,
        "raw_sha256": SOURCE_RAW_SHA256,
        "raw_bytes_sha256": SOURCE_RAW_BYTES_SHA256,
        "table_type": source.TABLE_TYPE,
        "table_sha256": SOURCE_TABLE_SHA256,
        "table_bytes_sha256": SOURCE_TABLE_BYTES_SHA256,
        "certificate_type": source.CERTIFICATE_TYPE,
        "certificate_sha256": SOURCE_CERTIFICATE_SHA256,
        "certificate_bytes_sha256": SOURCE_CERTIFICATE_BYTES_SHA256,
        "clean_type": source.CLEAN_REPLAY_TYPE,
        "clean_sha256": SOURCE_CLEAN_SHA256,
        "clean_bytes_sha256": SOURCE_CLEAN_BYTES_SHA256,
        "source_scratch_object_count": 4,
        "unpromoted_formal_root_must_remain_absent": "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension",
    }:
        raise Phase4SymbolicKira522PromotionError("source closure changed")
    for prefix in ("spec", "module", "cli", "test"):
        if _sha256_file(ROOT / closure[f"{prefix}_path"]) != closure[f"{prefix}_raw_sha256" if prefix == "spec" else f"{prefix}_sha256"]:
            raise Phase4SymbolicKira522PromotionError(f"source {prefix} pin changed")
    source_spec = source.load_stage_spec(ROOT / closure["spec_path"])
    source.validate_stage_spec(source_spec)
    if source.stage_spec_scientific_hash(source_spec) != SOURCE_SPEC_SCIENCE_SHA256:
        raise Phase4SymbolicKira522PromotionError("source scientific hash changed")
    if (ROOT / closure["unpromoted_formal_root_must_remain_absent"]).exists():
        raise Phase4SymbolicKira522PromotionError(
            "the permanently forbidden unpromoted formal root exists"
        )
    if spec["live_proof_contract"] != {
        "public_source_clean_replay_required_before_every_READY": True,
        "hash_only_or_clean_only_promotion_forbidden": True,
        "source_scratch_bytes_and_mtimes_must_remain_unchanged": True,
        "copy_raw_table_certificate_byte_identical": True,
        "source_count": 522,
        "symbolic_zero_count": 296,
        "ordinary_nonzero_count": 226,
        "master_count": 11,
        "same_D_overlap_components": 5192,
        "shifted_overlap_components": 5192,
        "composition_components": 5742,
        "fresh_GF_same_D_components": 5742,
        "fresh_GF_shifted_components": 5742,
    }:
        raise Phase4SymbolicKira522PromotionError("live proof contract changed")
    if spec["artifact_plan"] != {
        "formal_root": "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension-promotion",
        "copied_source_types_in_order": [
            source.RAW_TYPE,
            source.TABLE_TYPE,
            source.CERTIFICATE_TYPE,
        ],
        "READY_type": READY_TYPE,
        "clean_type": CLEAN_TYPE,
        "formal_object_count": 5,
        "root_last_order": ["raw", "table", "certificate", "READY", "clean"],
        "content_addressed_create_once": True,
        "downstream_consumes_only_promotion_root": True,
    }:
        raise Phase4SymbolicKira522PromotionError("artifact plan changed")
    if spec["claim_boundary"] != {
        "status": STATUS,
        "only_522_inventory_extension_reduction_table_promoted": True,
        "old_same_472_table_or_API_modified": False,
        "P0": False,
        "P1": False,
        "P2": False,
        "integration_complete": False,
        "amplitude_complete": False,
        "scientific_full_numerator_certificate": False,
    }:
        raise Phase4SymbolicKira522PromotionError("promotion claim boundary changed")
    pins = spec["source_pins"]
    _exact_keys(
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
        "promotion source pins",
    )
    for prefix in ("module", "cli", "test", "artifact_dag"):
        expected = pins[f"{prefix}_sha256"]
        if expected == "DRAFT":
            if not allow_draft:
                raise PromotionRegistrationPending(f"promotion {prefix} pin is DRAFT")
        elif _sha256_file(ROOT / pins[f"{prefix}_path"]) != expected:
            raise Phase4SymbolicKira522PromotionError(f"promotion {prefix} pin changed")
    gate = spec["execution_gate"]
    _exact_keys(
        gate,
        {
            "no_store_live_proof_registered",
            "registered_READY_sha256",
            "registered_clean_sha256",
            "formal_artifact_write_authorized",
        },
        "execution gate",
    )
    registered = gate["no_store_live_proof_registered"] is True
    for key in ("registered_READY_sha256", "registered_clean_sha256"):
        if gate[key] == "DRAFT":
            if not allow_draft:
                raise PromotionRegistrationPending(f"{key} is DRAFT")
        elif not isinstance(gate[key], str) or len(gate[key]) != 64:
            raise Phase4SymbolicKira522PromotionError(f"{key} changed")
    if registered and "DRAFT" in (
        gate["registered_READY_sha256"], gate["registered_clean_sha256"]
    ):
        raise Phase4SymbolicKira522PromotionError("registered roots remain DRAFT")
    if gate["formal_artifact_write_authorized"] is True and not registered:
        raise Phase4SymbolicKira522PromotionError("formal authorization precedes registration")


def _source_paths(scratch_root: Path) -> list[tuple[str, str, str]]:
    closure = (
        (source.RAW_TYPE, SOURCE_RAW_SHA256, SOURCE_RAW_BYTES_SHA256),
        (source.TABLE_TYPE, SOURCE_TABLE_SHA256, SOURCE_TABLE_BYTES_SHA256),
        (
            source.CERTIFICATE_TYPE,
            SOURCE_CERTIFICATE_SHA256,
            SOURCE_CERTIFICATE_BYTES_SHA256,
        ),
        (source.CLEAN_REPLAY_TYPE, SOURCE_CLEAN_SHA256, SOURCE_CLEAN_BYTES_SHA256),
    )
    return [
        (kind, digest, byte_hash)
        for kind, digest, byte_hash in closure
    ]


def _require_source_scratch(root: str | Path) -> Path:
    resolved = Path(root).resolve(strict=True)
    tmp = Path("/tmp").resolve()
    if resolved != tmp and tmp not in resolved.parents:
        raise Phase4SymbolicKira522PromotionError("source CAS must be under /tmp")
    return resolved


def _scratch_snapshot(root: Path) -> tuple[tuple[str, int, int, str], ...]:
    expected = _source_paths(root)
    records = []
    for kind, digest, byte_hash in expected:
        path = root / kind / f"{digest}.json"
        if _sha256_file(path) != byte_hash:
            raise Phase4SymbolicKira522PromotionError("source serialized bytes changed")
        stat = path.stat()
        records.append((str(path.relative_to(root)), stat.st_size, stat.st_mtime_ns, byte_hash))
    actual = sorted(path for path in root.rglob("*") if path.is_file())
    expected_paths = sorted(root / kind / f"{digest}.json" for kind, digest, _ in expected)
    if actual != expected_paths:
        raise Phase4SymbolicKira522PromotionError("source scratch CAS is not exactly four objects")
    return tuple(records)


def _load_source_objects(root: Path) -> tuple[dict[str, Any], ...]:
    return tuple(
        read_artifact(root / kind / f"{digest}.json", expected_content_hash=digest)
        for kind, digest, _ in _source_paths(root)
    )


def _validate_source_witnesses(
    public: Mapping[str, Any], objects: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    if len(objects) != 4:
        raise Phase4SymbolicKira522PromotionError("source witness count changed")
    raw, table, certificate, clean = objects
    if [item["artifact_type"] for item in objects] != [
        source.RAW_TYPE,
        source.TABLE_TYPE,
        source.CERTIFICATE_TYPE,
        source.CLEAN_REPLAY_TYPE,
    ]:
        raise Phase4SymbolicKira522PromotionError("source witness types changed")
    if [item["content_hash"] for item in objects] != [
        SOURCE_RAW_SHA256,
        SOURCE_TABLE_SHA256,
        SOURCE_CERTIFICATE_SHA256,
        SOURCE_CLEAN_SHA256,
    ]:
        raise Phase4SymbolicKira522PromotionError("source witness roots changed")
    if (
        public.get("raw_sha256") != SOURCE_RAW_SHA256
        or public.get("table_sha256") != SOURCE_TABLE_SHA256
        or public.get("certificate_sha256") != SOURCE_CERTIFICATE_SHA256
        or public.get("clean_replay_sha256") != SOURCE_CLEAN_SHA256
        or public.get("formal_CAS_written") is not False
    ):
        raise Phase4SymbolicKira522PromotionError("public source replay changed")
    coverage = table["payload"]["source_coverage"]
    audits = table["payload"]["exact_audits"]
    symbolic_actual = raw["payload"]["symbolic_run"]["actual"]
    fresh_actual = raw["payload"]["fresh_GF_run"]["actual"]
    expected_actual = {
        "master_count": 11,
        "rule_count": 511,
        "explicit_zero_rule_count": 296,
        "coverage_count": 522,
        "unreduced_integrals": 0,
    }
    if (
        coverage.get("source_count") != 522
        or coverage.get("symbolic_zero_count") != 296
        or coverage.get("ordinary_nonzero_count") != 226
        or coverage.get("promoted_extension_count") != 50
        or coverage.get("ordered_exponents_sha256") != source.COMBINED_522_SHA256
        or symbolic_actual != expected_actual
        or fresh_actual != expected_actual
        or audits
        != {
            "old_472_same_D_canonical_object_component_checks": 5192,
            "old_472_shifted_canonical_object_component_checks": 5192,
            "promoted_50_rows_independently_nonzero": True,
            "same_D_to_shifted_composition_component_checks": 5742,
            "fresh_GF_same_D_component_checks": 5742,
            "fresh_GF_shifted_component_checks": 5742,
            "all_residuals_zero": True,
        }
    ):
        raise Phase4SymbolicKira522PromotionError("source scientific witnesses changed")
    cert = certificate["payload"]
    clean_payload = clean["payload"]
    if (
        cert.get("raw_sha256") != SOURCE_RAW_SHA256
        or cert.get("table_sha256") != SOURCE_TABLE_SHA256
        or cert.get("new_50_rows_independently_reduced") is not True
        or cert.get("fresh_GF_all_522_times_11_residuals_zero") is not True
        or cert.get("old_same_472_API_or_root_modified") is not False
        or cert.get("P0") is not False
        or cert.get("P1") is not False
        or cert.get("P2") is not False
        or clean_payload.get("all_three_artifacts_rebuilt_byte_identical") is not True
        or clean_payload.get("both_Kira_profiles_rerun_fresh") is not True
        or clean_payload.get("formal_CAS_written") is not False
    ):
        raise Phase4SymbolicKira522PromotionError("source certificate/clean changed")
    return {
        "source_count": 522,
        "symbolic_zero_count": 296,
        "ordinary_nonzero_count": 226,
        "promoted_extension_count": 50,
        "master_count": 11,
        "rule_count": 511,
        "same_D_overlap_component_checks": 5192,
        "shifted_overlap_component_checks": 5192,
        "composition_component_checks": 5742,
        "fresh_GF_same_D_component_checks": 5742,
        "fresh_GF_shifted_component_checks": 5742,
        "all_residuals_zero": True,
        "old_same_472_API_or_root_modified": False,
    }


@dataclass(frozen=True)
class SourceLiveProof:
    capability: object
    public_replay: Mapping[str, Any]
    objects: tuple[Mapping[str, Any], ...]
    audit: Mapping[str, Any]
    scratch_root: Path
    source_paths: tuple[Path, ...]


def execute_source_live_proof(
    spec: Mapping[str, Any], *, source_scratch_root: str | Path
) -> SourceLiveProof:
    validate_stage_spec(spec, allow_draft=True)
    root = _require_source_scratch(source_scratch_root)
    before = _scratch_snapshot(root)
    public = source.replay_scratch(
        SOURCE_CERTIFICATE_SHA256,
        artifact_root=root,
    )
    after = _scratch_snapshot(root)
    if after != before:
        raise Phase4SymbolicKira522PromotionError(
            "public source replay modified scratch bytes or mtimes"
        )
    objects = _load_source_objects(root)
    audit = _validate_source_witnesses(public, objects)
    paths = tuple(
        root / kind / f"{digest}.json"
        for kind, digest, _ in _source_paths(root)
    )
    return SourceLiveProof(
        capability=_LIVE_CAPABILITY,
        public_replay=public,
        objects=objects,
        audit=audit,
        scratch_root=root,
        source_paths=paths,
    )


def _require_live_proof(spec: Mapping[str, Any], proof: Any) -> SourceLiveProof:
    if not isinstance(proof, SourceLiveProof) or proof.capability is not _LIVE_CAPABILITY:
        raise Phase4SymbolicKira522PromotionError(
            "READY requires the concrete public source live-replay capability"
        )
    audit = _validate_source_witnesses(proof.public_replay, proof.objects)
    if dict(audit) != dict(proof.audit):
        raise Phase4SymbolicKira522PromotionError("source live-proof audit changed")
    return proof


def _make_ready(spec: Mapping[str, Any], proof: Any) -> dict[str, Any]:
    proof = _require_live_proof(spec, proof)
    return make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "source_stage_spec_scientific_sha256": SOURCE_SPEC_SCIENCE_SHA256,
            "source_raw_sha256": SOURCE_RAW_SHA256,
            "source_table_sha256": SOURCE_TABLE_SHA256,
            "source_certificate_sha256": SOURCE_CERTIFICATE_SHA256,
            "source_clean_replay_sha256": SOURCE_CLEAN_SHA256,
            "public_source_clean_replay_completed_before_READY": True,
            "public_source_clean_replay_wrote_or_retimed_objects": False,
            "source_scratch_bytes_and_mtimes_unchanged": True,
            "raw_table_certificate_copy_plan_byte_identical": True,
            "live_source_audit": dict(proof.audit),
            "formal_object_order": ["raw", "table", "certificate", "READY", "clean"],
            "downstream_consumes_only_promotion_root": True,
            "claim_boundary": dict(spec["claim_boundary"]),
        },
        upstream_hashes=[
            SOURCE_RAW_SHA256,
            SOURCE_TABLE_SHA256,
            SOURCE_CERTIFICATE_SHA256,
            SOURCE_CLEAN_SHA256,
        ],
    )


def _make_clean(
    spec: Mapping[str, Any], proof: Any, ready: Mapping[str, Any]
) -> dict[str, Any]:
    _require_live_proof(spec, proof)
    if verify_artifact(ready) != ready.get("content_hash") or ready.get("artifact_type") != READY_TYPE:
        raise Phase4SymbolicKira522PromotionError("READY changed before clean")
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "READY_sha256": ready["content_hash"],
            "source_raw_sha256": SOURCE_RAW_SHA256,
            "source_table_sha256": SOURCE_TABLE_SHA256,
            "source_certificate_sha256": SOURCE_CERTIFICATE_SHA256,
            "source_clean_replay_sha256": SOURCE_CLEAN_SHA256,
            "public_source_clean_replay_completed_before_READY": True,
            "all_three_copied_source_objects_byte_identical": True,
            "READY_readback_required_before_terminal_clean": True,
            "promotion_clean_is_fifth_and_terminal_object": True,
            "downstream_consumes_only_promotion_root": True,
            "P0": False,
            "P1": False,
            "P2": False,
            "integration_complete": False,
            "amplitude_complete": False,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[
            SOURCE_RAW_SHA256,
            SOURCE_TABLE_SHA256,
            SOURCE_CERTIFICATE_SHA256,
            ready["content_hash"],
        ],
    )


def _compute_promotion(
    spec: Mapping[str, Any], *, source_scratch_root: str | Path
) -> tuple[dict[str, Any], dict[str, Any], SourceLiveProof]:
    proof = execute_source_live_proof(spec, source_scratch_root=source_scratch_root)
    ready = _make_ready(spec, proof)
    clean = _make_clean(spec, proof, ready)
    return ready, clean, proof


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
        "source_live_replay_count": 0,
        "artifact_write_count": 0,
    }


def build_no_store(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    source_scratch_root: str | Path,
    allow_draft: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    ready, clean, _proof = _compute_promotion(
        spec, source_scratch_root=source_scratch_root
    )
    gate = spec["execution_gate"]
    if not allow_draft and (
        ready["content_hash"] != gate["registered_READY_sha256"]
        or clean["content_hash"] != gate["registered_clean_sha256"]
    ):
        raise Phase4SymbolicKira522PromotionError("registered promotion roots changed")
    return {
        "ok": True,
        "mode": "NO_STORE_PUBLIC_SOURCE_LIVE_PROOF",
        "status": STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "READY_sha256": ready["content_hash"],
        "clean_sha256": clean["content_hash"],
        "source_live_replay_count": 1,
        "artifact_write_count": 0,
        "formal_CAS_written": False,
    }


def _cas_path(root: Path, artifact_type: str, digest: str) -> Path:
    return root / artifact_type / f"{digest}.json"


def _atomic_create_once(path: Path, encoded: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != encoded:
                raise Phase4SymbolicKira522PromotionError(
                    f"immutable promotion CAS conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(
            dict(artifact), ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True
        )
        + "\n"
    ).encode("utf-8")


def _formal_paths(
    root: Path, ready_sha256: str, clean_sha256: str
) -> tuple[Path, ...]:
    return (
        _cas_path(root, source.RAW_TYPE, SOURCE_RAW_SHA256),
        _cas_path(root, source.TABLE_TYPE, SOURCE_TABLE_SHA256),
        _cas_path(root, source.CERTIFICATE_TYPE, SOURCE_CERTIFICATE_SHA256),
        _cas_path(root, READY_TYPE, ready_sha256),
        _cas_path(root, CLEAN_TYPE, clean_sha256),
    )


def _require_registered(spec: Mapping[str, Any]) -> None:
    if spec["execution_gate"]["no_store_live_proof_registered"] is not True:
        raise PromotionRegistrationPending("no-store promotion roots are not registered")


def build_promotion(
    *,
    source_scratch_root: str | Path,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_formal_cas: bool = False,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    _require_registered(spec)
    root = Path(output_root).resolve(strict=False)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=False):
        raise Phase4SymbolicKira522PromotionError("formal output root changed")
    if not authorize_formal_cas:
        raise Phase4SymbolicKira522PromotionError("formal CAS requires explicit authorization")
    if spec["execution_gate"]["formal_artifact_write_authorized"] is not True:
        raise PromotionRegistrationPending("StageSpec has not authorized formal writes")
    ready, clean, proof = _compute_promotion(
        spec, source_scratch_root=source_scratch_root
    )
    gate = spec["execution_gate"]
    if (
        ready["content_hash"] != gate["registered_READY_sha256"]
        or clean["content_hash"] != gate["registered_clean_sha256"]
    ):
        raise Phase4SymbolicKira522PromotionError("live formal roots changed")
    paths = _formal_paths(root, ready["content_hash"], clean["content_hash"])
    existing = sorted(path for path in root.rglob("*") if path.is_file()) if root.exists() else []
    allowed_prefixes = [sorted(paths[:count]) for count in range(FORMAL_OBJECT_COUNT + 1)]
    if existing not in allowed_prefixes:
        raise Phase4SymbolicKira522PromotionError("formal root is not a root-last prefix")
    for path, source_path in zip(paths[:3], proof.source_paths[:3]):
        _atomic_create_once(path, source_path.read_bytes())
    _atomic_create_once(paths[3], _artifact_bytes(ready))
    stored_ready = read_artifact(paths[3], expected_content_hash=ready["content_hash"])
    if canonical_json_bytes(stored_ready) != canonical_json_bytes(ready):
        raise Phase4SymbolicKira522PromotionError("READY readback changed")
    _atomic_create_once(paths[4], _artifact_bytes(clean))
    actual = sorted(path for path in root.rglob("*") if path.is_file())
    if actual != sorted(paths):
        raise Phase4SymbolicKira522PromotionError("formal root did not close at five objects")
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if not all(left < right for left, right in zip(mtimes, mtimes[1:])):
        raise Phase4SymbolicKira522PromotionError("formal root-last mtime order changed")
    return {
        "ok": True,
        "status": STATUS,
        "mode": "BUILD_ROOT_LAST_5_OBJECT_PROMOTION",
        "artifact_root": str(root),
        "READY_sha256": ready["content_hash"],
        "clean_sha256": clean["content_hash"],
        "artifact_count": 5,
        "root_last_order_verified": True,
        "source_live_replay_count": 1,
    }


def replay_promotion(
    ready_sha256: str,
    *,
    source_scratch_root: str | Path,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    _require_registered(spec)
    gate = spec["execution_gate"]
    if ready_sha256 != gate["registered_READY_sha256"]:
        raise PromotionRegistrationPending("READY is not registered")
    ready, clean, proof = _compute_promotion(
        spec, source_scratch_root=source_scratch_root
    )
    if ready["content_hash"] != ready_sha256 or clean["content_hash"] != gate["registered_clean_sha256"]:
        raise Phase4SymbolicKira522PromotionError("live replay roots changed")
    root = Path(output_root).resolve(strict=True)
    if root != DEFAULT_OUTPUT_ROOT.resolve(strict=True):
        raise Phase4SymbolicKira522PromotionError("formal replay root changed")
    paths = _formal_paths(root, ready_sha256, clean["content_hash"])
    if sorted(path for path in root.rglob("*") if path.is_file()) != sorted(paths):
        raise Phase4SymbolicKira522PromotionError("formal promotion inventory changed")
    for path, source_path in zip(paths[:3], proof.source_paths[:3]):
        if path.read_bytes() != source_path.read_bytes():
            raise Phase4SymbolicKira522PromotionError("formal source copy bytes changed")
    if (
        paths[3].read_bytes() != _artifact_bytes(ready)
        or paths[4].read_bytes() != _artifact_bytes(clean)
    ):
        raise Phase4SymbolicKira522PromotionError("formal READY/clean bytes changed")
    mtimes = [path.stat().st_mtime_ns for path in paths]
    if not all(left < right for left, right in zip(mtimes, mtimes[1:])):
        raise Phase4SymbolicKira522PromotionError("formal root-last order changed")
    return {
        "ok": True,
        "status": STATUS,
        "mode": "STRICT_PUBLIC_LIVE_REPLAY_NO_WRITE",
        "READY_sha256": ready_sha256,
        "clean_sha256": clean["content_hash"],
        "all_five_stored_objects_byte_identical": True,
        "root_last_order_verified": True,
        "source_live_replay_count": 1,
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
    "Phase4SymbolicKira522PromotionError",
    "build_no_store",
    "build_promotion",
    "execute_source_live_proof",
    "load_stage_spec",
    "readiness",
    "replay_promotion",
    "stage_spec_hash",
    "validate_stage_spec",
]
