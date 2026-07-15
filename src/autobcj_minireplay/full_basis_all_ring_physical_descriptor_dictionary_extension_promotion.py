"""Root-last promotion audit for the all-ring descriptor extension.

This stage never rebuilds descriptor atoms and never copies extension chunks.
It verifies the complete immutable CAS manifest produced by the registered
extension stage and emits a small READY promotion certificate.  Downstream
consumers must pin both the extension clean replay and this promotion root.
"""

from __future__ import annotations

import ast
from collections import Counter
from hashlib import sha256
import json
import multiprocessing as mp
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
from . import full_basis_all_ring_physical_descriptor_dictionary_extension as extension


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/full_basis_all_ring_physical_descriptor_dictionary_extension_promotion_5pt.yaml"
)
DEFAULT_EXTENSION_ARTIFACT_ROOT = extension.DEFAULT_ARTIFACT_ROOT
DEFAULT_ARTIFACT_ROOT = (
    ROOT
    / "artifacts/full-basis-all-ring-physical-descriptor-dictionary-extension-promotion"
)

STAGE_ID = (
    "5pt-full-basis-all-ring-physical-descriptor-dictionary-extension-promotion-v1"
)
STATUS = "FULL_BASIS_ALL_RING_PHYSICAL_DESCRIPTOR_DICTIONARY_EXTENSION_PROMOTED_READY"
PROMOTION_TYPE = "FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotion"
CLEAN_REPLAY_TYPE = (
    "FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionCleanReplay"
)
DEFAULT_AUDIT_WORKERS = 8

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")


class FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(ValueError):
    """The extension manifest, source pin, or promotion closure changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            f"{label} must be an array"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _source_sha256(relative_path: str) -> str:
    return _sha256_file(ROOT / relative_path)


def _imported_modules(source: str) -> set[str]:
    result: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            result.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                result.add(node.module)
            else:
                result.update(alias.name for alias in node.names)
    return result


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific["source_pins"].pop("module_sha256", None)
    scientific["source_pins"].pop("script_sha256", None)
    scientific.pop("execution", None)
    return canonical_json_hash(scientific)


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_extension",
            "registered_manifest",
            "artifact_plan",
            "claim_boundary",
            "execution",
        },
        "promotion StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "root_last_read_only_complete_CAS_manifest_promotion_without_descriptor_copy"
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "promotion StageSpec identity changed"
        )
    pins = _mapping(spec["source_pins"], "source pins")
    for prefix in (
        "module",
        "script",
        "artifact_dag",
        "extension",
        "extension_script",
    ):
        if _source_sha256(pins[f"{prefix}_path"]) != pins[f"{prefix}_sha256"]:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
                f"source pin {prefix} changed"
            )
    imports = _imported_modules(
        (ROOT / pins["module_path"]).read_text(encoding="utf-8")
    )
    forbidden = set(
        _sequence(pins["forbidden_production_imports"], "forbidden imports")
    )
    suffixes = {name.rsplit(".", 1)[-1] for name in forbidden}
    if {
        name
        for name in imports
        if name in forbidden or name.rsplit(".", 1)[-1] in suffixes
    }:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "forbidden production import opened"
        )

    upstream = _mapping(spec["upstream_extension"], "extension upstream")
    if (
        upstream["stage_spec_raw_sha256"]
        != "c30dc874bab4b842811108cde5c4331b55ffc00a1eec2945e25cdf57c3526b0d"
        or upstream["stage_spec_sha256"]
        != "759cf8e99a1fe157763a8b3570a4c917c8be5230d8d46cabf9e2833e3f4ce561"
        or upstream["extension_type"] != extension.EXTENSION_TYPE
        or upstream["extension_sha256"]
        != "d50a36089a4d3a61e2c342b0b2170fdc507e6cc6f0ed4bed2490e0a0262519f7"
        or upstream["clean_replay_type"] != extension.CLEAN_REPLAY_TYPE
        or upstream["clean_replay_sha256"]
        != "749a4343b42595a1ad99c05f14930551ebdeb73e2bbeff0e0294e813f16567b4"
        or upstream["chunk_type"] != extension.CHUNK_TYPE
        or upstream["chunk_count"] != 1099
        or upstream["difference_descriptor_count"] != 18_005_834
        or upstream["difference_ordered_descriptor_hashes_sha256"]
        != "c7087c033ac5a7f5b4d908f8c8b46c7c327ce3f49c8dbf4eb36426f10d948fa9"
        or upstream["difference_ordered_descriptor_records_sha256"]
        != "80b09e44b5ccaff726addef0dd08efc096930eb582afbae9c31e573f2d5f5bab"
        or upstream["ordered_chunk_sha256s_sha256"]
        != "20bddf921bd58a367e5417d56e8ba8055763b44ef67e6602d0c32f52f3bc1c6f"
        or upstream["chunk_commitments_sha256"]
        != "c6399b3534ea44bceeab770c0aa9b566abffa1caa0639976870f7da2a453c884"
        or upstream["large_stage_claim_status"] != extension.STATUS_REGISTERED
        or upstream["large_stage_formal_promotion_performed"] is not False
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "extension upstream contract changed"
        )

    manifest = _mapping(spec["registered_manifest"], "registered manifest")
    if manifest != {
        "object_count": 1101,
        "total_bytes": 3_499_469_109,
        "chunk_object_count": 1099,
        "chunk_total_bytes": 3_498_858_819,
        "extension_object_count": 1,
        "extension_bytes": 608_987,
        "clean_replay_object_count": 1,
        "clean_replay_bytes": 1_303,
        "extra_object_count": 0,
        "descriptor_records_copied_into_promotion": False,
    }:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "registered extension manifest changed"
        )
    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if plan != {
        "promotion_type": PROMOTION_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "read_and_verify_every_extension_chunk": True,
        "recompute_complete_manifest_object_count_and_bytes": True,
        "promotion_artifact_written_root_last": True,
        "descriptor_chunks_copied_or_rewritten": False,
        "content_addressed_create_once": True,
        "strict_clean_replay_required": True,
        "downstream_must_pin_extension_clean_and_promotion_certificate": True,
    }:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "promotion artifact plan changed"
        )
    execution = _mapping(spec["execution"], "execution")
    if execution != {
        "process_start_method": "fork",
        "audit_worker_count": DEFAULT_AUDIT_WORKERS,
        "execution_tuning_has_no_effect_on_scientific_payload": True,
    }:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "promotion execution contract changed"
        )
    claim = _mapping(spec["claim_boundary"], "claim boundary")
    if (
        claim["status"] != STATUS
        or claim["complete_extension_CAS_manifest_audited"] is not True
        or claim["extension_promoted_ready_for_downstream"] is not True
        or claim["downstream_dual_pin_required"] is not True
        or any(
            claim[key] is not False
            for key in (
                "descriptor_chunk_copied_or_rewritten",
                "coefficient_free_atoms_rebuilt",
                "Q_lift_particular_consumed",
                "kernel_coefficients_consumed",
                "Kira_or_IBP_consumed",
                "known_numerator_or_benchmark_consumed",
                "integration_reduction_complete",
                "integration_zero_claim_made",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "promotion claim boundary changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


def _strict_artifact(
    root: Path, artifact_type: str, content_hash: str, spec_hash: str
) -> dict[str, Any]:
    artifact = read_artifact(
        _cas_path(root, artifact_type, content_hash),
        expected_content_hash=content_hash,
    )
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
    if artifact["artifact_type"] != artifact_type or artifact["spec_hash"] != spec_hash:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            f"foreign {artifact_type} artifact"
        )
    return artifact


def _manifest_files(root: Path) -> list[Path]:
    expected_directories = {
        extension.CHUNK_TYPE,
        extension.EXTENSION_TYPE,
        extension.CLEAN_REPLAY_TYPE,
    }
    entries = list(os.scandir(root))
    if {entry.name for entry in entries} != expected_directories or any(
        not entry.is_dir(follow_symlinks=False) for entry in entries
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "extension CAS top-level manifest changed"
        )
    files: list[Path] = []
    for directory in sorted(expected_directories):
        children = list(os.scandir(root / directory))
        if any(
            not child.is_file(follow_symlinks=False)
            or not child.name.endswith(".json")
            for child in children
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
                "extension CAS contains a non-artifact object"
            )
        files.extend(root / directory / child.name for child in children)
    return sorted(files)


def _resolve_audit_workers(
    spec: Mapping[str, Any], audit_workers: int | None
) -> int:
    workers = (
        spec["execution"]["audit_worker_count"]
        if audit_workers is None
        else audit_workers
    )
    if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "audit worker count must be a positive integer"
        )
    return workers


def _audit_chunk_task(task: Mapping[str, Any]) -> dict[str, Any]:
    """Verify one immutable chunk and return only its small ordered summary."""

    root = Path(task["extension_artifact_root"])
    commitment = _mapping(task["commitment"], "chunk commitment")
    chunk_sha256 = _require_hash(commitment.get("chunk_sha256"), "chunk commitment")
    chunk = _strict_artifact(
        root,
        task["chunk_type"],
        chunk_sha256,
        task["spec_hash"],
    )
    chunk_payload = _mapping(chunk["payload"], "extension chunk")
    records = list(_sequence(chunk_payload.get("records"), "extension records"))
    hashes: list[str] = []
    for record_index, record in enumerate(records):
        row = _sequence(record, f"extension record {record_index}")
        if len(row) != 2:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
                f"extension record {record_index} must have two fields"
            )
        hashes.append(_require_hash(row[0], f"extension record {record_index} hash"))
    records_hash = canonical_json_hash(records)
    index = commitment.get("chunk_index")
    offset = commitment.get("record_offset")
    if (
        isinstance(index, bool)
        or not isinstance(index, int)
        or index < 0
        or isinstance(offset, bool)
        or not isinstance(offset, int)
        or offset < 0
        or commitment.get("record_count") != len(records)
        or commitment.get("records_sha256") != records_hash
        or chunk_payload.get("chunk_index") != index
        or chunk_payload.get("record_offset") != offset
        or chunk_payload.get("record_count") != len(records)
        or chunk_payload.get("records_sha256") != records_hash
        or not hashes
        or hashes != sorted(hashes)
        or len(hashes) != len(set(hashes))
        or commitment.get("first_difference_descriptor_sha256") != hashes[0]
        or commitment.get("last_difference_descriptor_sha256") != hashes[-1]
        or chunk_payload.get("first_difference_descriptor_sha256") != hashes[0]
        or chunk_payload.get("last_difference_descriptor_sha256") != hashes[-1]
        or chunk_payload.get("base_or_R_only_descriptor_record_duplicated") is not False
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            f"extension chunk audit failed at index {index}"
        )
    return {
        "chunk_index": index,
        "record_offset": offset,
        "record_count": len(records),
        "first_difference_descriptor_sha256": hashes[0],
        "last_difference_descriptor_sha256": hashes[-1],
        "records_sha256": records_hash,
        "chunk_sha256": chunk_sha256,
        "chunk_file_bytes": _cas_path(
            root, task["chunk_type"], chunk_sha256
        ).stat().st_size,
    }


def _order_chunk_audit_results(
    results: Sequence[Mapping[str, Any]],
    commitments: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], int, int]:
    """Canonicalise unordered worker output and verify the global partition."""

    expected_summary_keys = {
        "chunk_index",
        "record_offset",
        "record_count",
        "first_difference_descriptor_sha256",
        "last_difference_descriptor_sha256",
        "records_sha256",
        "chunk_sha256",
        "chunk_file_bytes",
    }
    ordered: list[dict[str, Any]] = []
    for position, result in enumerate(results):
        row = dict(_mapping(result, f"chunk audit result {position}"))
        _exact_keys(row, expected_summary_keys, f"chunk audit result {position}")
        ordered.append(row)
    try:
        ordered.sort(key=lambda row: row["chunk_index"])
    except TypeError as exc:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "chunk audit indices are not comparable integers"
        ) from exc
    if len(ordered) != len(commitments):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "parallel chunk audit result count changed"
        )

    previous: str | None = None
    offset = 0
    chunk_total_bytes = 0
    for index, (summary, raw_commitment) in enumerate(zip(ordered, commitments)):
        commitment = _mapping(raw_commitment, f"chunk commitment {index}")
        record_count = summary["record_count"]
        file_bytes = summary["chunk_file_bytes"]
        if (
            isinstance(record_count, bool)
            or not isinstance(record_count, int)
            or record_count < 1
            or isinstance(file_bytes, bool)
            or not isinstance(file_bytes, int)
            or file_bytes < 1
            or summary["chunk_index"] != index
            or commitment.get("chunk_index") != index
            or summary["record_offset"] != offset
            or commitment.get("record_offset") != offset
            or summary["record_count"] != commitment.get("record_count")
            or summary["records_sha256"] != commitment.get("records_sha256")
            or summary["chunk_sha256"] != commitment.get("chunk_sha256")
            or summary["first_difference_descriptor_sha256"]
            != commitment.get("first_difference_descriptor_sha256")
            or summary["last_difference_descriptor_sha256"]
            != commitment.get("last_difference_descriptor_sha256")
            or (
                previous is not None
                and summary["first_difference_descriptor_sha256"] <= previous
            )
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
                f"global extension chunk partition failed at index {index}"
            )
        previous = summary["last_difference_descriptor_sha256"]
        offset += record_count
        chunk_total_bytes += file_bytes
    return ordered, offset, chunk_total_bytes


def audit_extension_manifest(
    spec: Mapping[str, Any],
    extension_artifact_root: Path,
    *,
    audit_workers: int | None = None,
) -> dict[str, Any]:
    upstream = spec["upstream_extension"]
    source_spec = ROOT / upstream["stage_spec_path"]
    source = extension.load_stage_spec(source_spec)
    if (
        _sha256_file(source_spec) != upstream["stage_spec_raw_sha256"]
        or extension.stage_spec_hash(source) != upstream["stage_spec_sha256"]
        or source["claim_boundary"]["status"] != upstream["large_stage_claim_status"]
        or source["registered_formal_artifacts"] is not None
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "large extension StageSpec pin changed"
        )
    spec_hash = upstream["stage_spec_sha256"]
    root = _strict_artifact(
        extension_artifact_root,
        upstream["extension_type"],
        upstream["extension_sha256"],
        spec_hash,
    )
    clean = _strict_artifact(
        extension_artifact_root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        spec_hash,
    )
    payload = _mapping(root["payload"], "extension payload")
    commitments = list(
        _sequence(payload["difference_chunk_commitments"], "chunk commitments")
    )
    chunk_hashes = [row["chunk_sha256"] for row in commitments]
    if (
        root["content_hash"] != upstream["extension_sha256"]
        or payload.get("status") != extension.STATUS_REGISTERED
        or payload.get("difference_record_count")
        != upstream["difference_descriptor_count"]
        or payload.get("difference_ordered_descriptor_hashes_sha256")
        != upstream["difference_ordered_descriptor_hashes_sha256"]
        or payload.get("difference_ordered_descriptor_records_sha256")
        != upstream["difference_ordered_descriptor_records_sha256"]
        or payload.get("difference_chunk_count") != upstream["chunk_count"]
        or len(commitments) != upstream["chunk_count"]
        or payload.get("difference_chunk_commitments_sha256")
        != upstream["chunk_commitments_sha256"]
        or canonical_json_hash(commitments) != upstream["chunk_commitments_sha256"]
        or payload.get("difference_chunk_sha256s_sha256")
        != upstream["ordered_chunk_sha256s_sha256"]
        or canonical_json_hash(chunk_hashes)
        != upstream["ordered_chunk_sha256s_sha256"]
        or not set(chunk_hashes) <= set(root["upstream_hashes"])
        or payload.get("base_and_R_only_records_copied_or_rewritten") is not False
        or clean["payload"].get("extension_sha256") != upstream["extension_sha256"]
        or clean["payload"].get("all_1099_difference_chunks_rebuilt_byte_identical")
        is not True
        or clean["payload"].get("scientific_full_numerator_certificate") is not False
        or clean["upstream_hashes"] != [upstream["extension_sha256"]]
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "extension root/clean closure changed"
        )

    files = _manifest_files(extension_artifact_root)
    expected_paths = {
        *{
            f"{upstream['chunk_type']}/{content_hash}.json"
            for content_hash in chunk_hashes
        },
        f"{upstream['extension_type']}/{upstream['extension_sha256']}.json",
        f"{upstream['clean_replay_type']}/{upstream['clean_replay_sha256']}.json",
    }
    if {
        path.relative_to(extension_artifact_root).as_posix() for path in files
    } != expected_paths:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "extension CAS filenames differ from the committed manifest"
        )
    tasks = [
        {
            "extension_artifact_root": str(extension_artifact_root),
            "chunk_type": upstream["chunk_type"],
            "spec_hash": spec_hash,
            "commitment": dict(commitment),
        }
        for commitment in commitments
    ]
    workers = min(_resolve_audit_workers(spec, audit_workers), len(tasks))
    if workers == 1:
        unordered_results = [_audit_chunk_task(task) for task in tasks]
    else:
        context = mp.get_context(spec["execution"]["process_start_method"])
        with context.Pool(processes=workers) as pool:
            unordered_results = list(
                pool.imap_unordered(_audit_chunk_task, tasks, chunksize=1)
            )
    _, offset, chunk_total_bytes = _order_chunk_audit_results(
        unordered_results, commitments
    )
    counts = Counter(path.parent.name for path in files)
    manifest = spec["registered_manifest"]
    total_bytes = sum(path.stat().st_size for path in files)
    extension_bytes = _cas_path(
        extension_artifact_root,
        upstream["extension_type"],
        upstream["extension_sha256"],
    ).stat().st_size
    clean_replay_bytes = _cas_path(
        extension_artifact_root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
    ).stat().st_size
    if (
        offset != upstream["difference_descriptor_count"]
        or len(files) != manifest["object_count"]
        or total_bytes != manifest["total_bytes"]
        or counts[upstream["chunk_type"]] != manifest["chunk_object_count"]
        or chunk_total_bytes != manifest["chunk_total_bytes"]
        or counts[upstream["extension_type"]] != 1
        or extension_bytes != manifest["extension_bytes"]
        or counts[upstream["clean_replay_type"]] != 1
        or clean_replay_bytes != manifest["clean_replay_bytes"]
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "complete extension CAS manifest changed"
        )
    audit = {
        "extension_sha256": upstream["extension_sha256"],
        "extension_clean_replay_sha256": upstream["clean_replay_sha256"],
        "large_stage_spec_raw_sha256": upstream["stage_spec_raw_sha256"],
        "large_stage_spec_sha256": upstream["stage_spec_sha256"],
        "large_stage_claim_status": upstream["large_stage_claim_status"],
        "CAS_object_count": len(files),
        "CAS_total_bytes": total_bytes,
        "chunk_count": len(commitments),
        "chunk_total_bytes": chunk_total_bytes,
        "difference_descriptor_count": offset,
        "difference_ordered_descriptor_hashes_sha256": upstream[
            "difference_ordered_descriptor_hashes_sha256"
        ],
        "difference_ordered_descriptor_records_sha256": upstream[
            "difference_ordered_descriptor_records_sha256"
        ],
        "ordered_chunk_sha256s_sha256": canonical_json_hash(chunk_hashes),
        "chunk_commitments_sha256": canonical_json_hash(commitments),
        "extra_object_count": 0,
        "every_chunk_content_hash_envelope_and_partition_verified": True,
        "extension_root_and_clean_replay_verified": True,
        "descriptor_record_copy_or_rewrite_count": 0,
        "coefficient_free_atom_rebuild_count": 0,
    }
    audit["audit_sha256"] = canonical_json_hash(audit)
    return audit


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    verify_artifact(artifact)
    path = _cas_path(root, artifact["artifact_type"], artifact["content_hash"])
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (
        json.dumps(
            artifact,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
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
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
                    "immutable promotion artifact conflict"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _compute_promotion(
    spec: Mapping[str, Any],
    extension_artifact_root: Path,
    *,
    audit_workers: int | None = None,
) -> dict[str, Any]:
    audit = audit_extension_manifest(
        spec, extension_artifact_root, audit_workers=audit_workers
    )
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "complete_extension_CAS_audit": audit,
        "extension_ready_for_downstream": True,
        "downstream_required_pins": {
            "extension_clean_replay_sha256": spec["upstream_extension"][
                "clean_replay_sha256"
            ],
            "promotion_certificate_required": True,
        },
        "descriptor_chunks_copied_or_rewritten": False,
        "coefficient_free_atoms_rebuilt": False,
        "scientific_full_numerator_certificate": False,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    return make_artifact(
        artifact_type=PROMOTION_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[
            spec["upstream_extension"]["extension_sha256"],
            spec["upstream_extension"]["clean_replay_sha256"],
        ],
    )


def replay_promotion(
    promotion_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    extension_artifact_root: str | Path = DEFAULT_EXTENSION_ARTIFACT_ROOT,
    audit_workers: int | None = None,
) -> dict[str, Any]:
    promotion_sha256 = _require_hash(promotion_sha256, "promotion certificate")
    spec = load_stage_spec(spec_path)
    output = Path(artifact_root)
    stored = _strict_artifact(
        output, PROMOTION_TYPE, promotion_sha256, stage_spec_hash(spec)
    )
    live = _compute_promotion(
        spec, Path(extension_artifact_root), audit_workers=audit_workers
    )
    if canonical_json_bytes(stored) != canonical_json_bytes(live):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError(
            "strict promotion replay differs from stored certificate"
        )
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "promotion_sha256": promotion_sha256,
        "all_1101_extension_objects_reaudited": True,
        "all_1099_chunks_reopened_and_verified": True,
        "complete_manifest_count_and_bytes_reproved": True,
        "extension_root_and_clean_replay_reproved": True,
        "descriptor_record_copy_or_rewrite_count": 0,
        "coefficient_free_atom_rebuild_count": 0,
        "scientific_full_numerator_certificate": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=clean_payload,
        upstream_hashes=[
            promotion_sha256,
            spec["upstream_extension"]["clean_replay_sha256"],
        ],
    )
    _atomic_store(output, clean)
    return {
        "ok": True,
        "status": STATUS,
        "promotion_sha256": promotion_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "extension_sha256": spec["upstream_extension"]["extension_sha256"],
        "extension_clean_replay_sha256": spec["upstream_extension"][
            "clean_replay_sha256"
        ],
        "downstream_dual_pin_required": True,
    }


def build_promotion(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    extension_artifact_root: str | Path = DEFAULT_EXTENSION_ARTIFACT_ROOT,
    clean_replay: bool = True,
    audit_workers: int | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    output = Path(artifact_root)
    promotion = _compute_promotion(
        spec, Path(extension_artifact_root), audit_workers=audit_workers
    )
    _atomic_store(output, promotion)
    replay = None
    if clean_replay:
        replay = replay_promotion(
            promotion["content_hash"],
            spec_path=spec_path,
            artifact_root=output,
            extension_artifact_root=extension_artifact_root,
            audit_workers=audit_workers,
        )
    return {
        "ok": True,
        "status": STATUS,
        "promotion_sha256": promotion["content_hash"],
        "clean_replay_sha256": (
            replay["clean_replay_sha256"] if replay is not None else None
        ),
        "extension_sha256": spec["upstream_extension"]["extension_sha256"],
        "extension_clean_replay_sha256": spec["upstream_extension"][
            "clean_replay_sha256"
        ],
        "downstream_dual_pin_required": True,
        "descriptor_chunk_copy_count": 0,
        "coefficient_free_atom_rebuild_count": 0,
    }


__all__ = [
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_AUDIT_WORKERS",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_EXTENSION_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FullBasisAllRingPhysicalDescriptorDictionaryExtensionPromotionError",
    "PROMOTION_TYPE",
    "STATUS",
    "audit_extension_manifest",
    "build_promotion",
    "load_stage_spec",
    "replay_promotion",
    "stage_spec_hash",
    "validate_stage_spec",
]
