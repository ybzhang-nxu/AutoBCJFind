"""Coefficient-free physical-descriptor extension for all ring channels.

The construction is deliberately split into two ordered phases.  Phase A
rebuilds the complete physical-descriptor union from the twelve frozen
all-ring route/source maps and writes a sorted scratch record stream.  Only
after that stream has reproduced the registered all-ring count and hash may
Phase B open the frozen base dictionary and the R_12345-only extension.

The production extension stores only the exact set difference

    all-ring global union - (base dictionary union R_12345 extension).

No affine solution, kernel vector, reduction table, known numerator, or
benchmark is part of this module's dependency cone.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import heapq
import json
import multiprocessing as mp
import os
from pathlib import Path
import re
import struct
import tempfile
from typing import Any, Iterable, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from . import full_basis_all_ring_regular_integrand_map as all_ring
from . import full_basis_residual_support_classification as residual


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/full_basis_all_ring_physical_descriptor_dictionary_extension_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/full-basis-all-ring-physical-descriptor-dictionary-extension"
)
DEFAULT_ALL_RING_ARTIFACT_ROOT = all_ring.DEFAULT_ARTIFACT_ROOT
DEFAULT_MAP_ARTIFACT_ROOT = all_ring.DEFAULT_MAP_ARTIFACT_ROOT
DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT = residual.DEFAULT_ARTIFACT_ROOT
DEFAULT_R_EXTENSION_ARTIFACT_ROOT = (
    ROOT / "artifacts/full-basis-all-orbit-physical-descriptor-dictionary-extension"
)

STAGE_ID = "5pt-full-basis-all-ring-physical-descriptor-dictionary-extension-v1"
STATUS_PENDING = (
    "FULL_BASIS_ALL_RING_PHYSICAL_DESCRIPTOR_DICTIONARY_EXTENSION_"
    "AWAITING_LIVE_FULL_DIFFERENCE"
)
STATUS_REGISTERED = (
    "FULL_BASIS_ALL_RING_PHYSICAL_DESCRIPTOR_DICTIONARY_EXTENSION_"
    "LIVE_DIFFERENCE_REGISTERED_CREATE_ONCE_PENDING"
)
STATUS_READY = "FULL_BASIS_ALL_RING_PHYSICAL_DESCRIPTOR_DICTIONARY_EXTENSION_READY"

CHUNK_TYPE = "FullBasisAllRingPhysicalDescriptorExtensionChunk"
EXTENSION_TYPE = "FullBasisAllRingPhysicalDescriptorDictionaryExtension"
CLEAN_REPLAY_TYPE = (
    "FullBasisAllRingPhysicalDescriptorDictionaryExtensionCleanReplay"
)

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
_DESCRIPTOR_HASH_PREFIX = b'["FB-RSC-PHYSICAL-SOURCE-v1",'
_DESCRIPTOR_HASH_SUFFIX = b"]"
_STREAM_MAGIC = b"FBARPD1\0"
_LENGTH = struct.Struct(">I")


class FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(ValueError):
    """A stage pin, stream, set proof, or create-once contract changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            f"{label} must be an array"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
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
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            f"cannot hash {path}: {exc}"
        ) from exc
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
            "upstream_all_ring_map",
            "upstream_base_dictionary",
            "upstream_R_only_extension",
            "coefficient_free_global_scan",
            "stream_and_difference_contract",
            "registered_pilot",
            "registered_full_result",
            "registered_formal_artifacts",
            "artifact_plan",
            "execution",
            "claim_boundary",
        },
        "all-ring dictionary-extension StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "coefficient_free_all_ring_global_descriptor_union_create_once_difference_extension"
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "StageSpec identity changed"
        )

    pins = _mapping(spec["source_pins"], "source pins")
    for prefix in (
        "module",
        "script",
        "artifact_dag",
        "all_ring_map",
        "residual_classifier",
        "R_only_extension",
    ):
        if _source_sha256(pins[f"{prefix}_path"]) != pins[f"{prefix}_sha256"]:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                f"source pin {prefix} changed"
            )
    imports = _imported_modules(
        (ROOT / pins["module_path"]).read_text(encoding="utf-8")
    )
    forbidden = set(
        _sequence(pins["forbidden_production_imports"], "forbidden imports")
    )
    suffixes = {name.rsplit(".", 1)[-1] for name in forbidden}
    opened = {
        name
        for name in imports
        if name in forbidden or name.rsplit(".", 1)[-1] in suffixes
    }
    if opened:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            f"forbidden production import opened: {sorted(opened)}"
        )

    upstream = _mapping(spec["upstream_all_ring_map"], "all-ring upstream")
    if (
        upstream["certificate_type"] != all_ring.CERTIFICATE_TYPE
        or upstream["certificate_sha256"]
        != "5ca11043fd77c7972a9903a50132ad8b5c2cbe0154525aaec0638b3014b2fdd2"
        or upstream["clean_replay_type"] != all_ring.CLEAN_REPLAY_TYPE
        or upstream["clean_replay_sha256"]
        != "1c20411272cdde011106960055f6d99ed5a559bf8fbf312e42bda0f9547d87ec"
        or upstream["coverage_blocker_type"] != all_ring.COVERAGE_BLOCKER_TYPE
        or upstream["coverage_blocker_sha256"]
        != "1512cc4e7b0f95297f8b0e53681e4ad61b955342b02fc04ba63dc3cb8e424c1f"
        or upstream["crossing_type"] != all_ring.CROSSING_TYPE
        or upstream["crossing_sha256"]
        != "40f1a0eeeb9d8bd87c7b8ed0fe02173c2b25647ec8cef0048a6165404ffb1b53"
        or upstream["channel_map_type"] != all_ring.CHANNEL_MAP_TYPE
        or upstream["channel_map_count"] != 12
        or upstream["global_descriptor_union_count"] != 20_983_712
        or upstream["global_descriptor_union_sha256"]
        != "a7d393ae8b96b95fae4c4608637a5c8873aa93d117392e61dda51784a74a9ee9"
        or upstream["full_descriptor_records_serialized"] is not False
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "formal all-ring upstream contract changed"
        )

    base = _mapping(spec["upstream_base_dictionary"], "base dictionary")
    if (
        base["dictionary_sha256"]
        != "d1bec8584a866250309ce031cdaa7cc6363ea12ad026dc95f346df0d8e6c1c8e"
        or base["descriptor_count"] != 1_591_610
        or base["ordered_descriptor_hashes_sha256"]
        != "72827ef3fa9b4f76089c26b661bedf07de68e4bbe205d01fe72e8e5ba67eb325"
        or base["ordered_chunk_count"] != 389
        or base["must_open_only_after_global_union_freeze"] is not True
        or base["records_copied_or_rewritten"] is not False
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "base dictionary contract changed"
        )

    r_only = _mapping(spec["upstream_R_only_extension"], "R-only extension")
    if (
        r_only["extension_sha256"]
        != "6d470b3147ac75663529b73bd4b8fb5099bedd2fdfd0296d7ecd0d9eab4c8947"
        or r_only["new_descriptor_count"] != 1_386_268
        or r_only["new_ordered_descriptor_hashes_sha256"]
        != "1ade5607e3c4a07659aeb2e6e79919ed7c7f3a22706a8ea9d8d8b21da024b46e"
        or r_only["new_ordered_chunk_count"] != 339
        or r_only["base_union_extension_descriptor_count"] != 2_977_878
        or r_only["base_union_extension_sha256"]
        != "d8962a60c4c99c72c222c961a96f50cd0d88c376b33847dc877a9c12947f7e5a"
        or r_only["must_open_only_after_global_union_freeze"] is not True
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "R-only extension contract changed"
        )
    promotion = r_only["promotion_confirmed"]
    clean_hash = r_only["clean_replay_sha256"]
    if promotion is False:
        if clean_hash is not None:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "pending R-only promotion cannot pin a clean replay"
            )
    elif promotion is True:
        _require_hash(clean_hash, "R-only clean replay")
    else:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "R-only promotion flag must be boolean"
        )

    scan = _mapping(spec["coefficient_free_global_scan"], "global scan")
    if (
        scan["coordinate_indices"] != list(range(1127))
        or scan["pilot_coordinate_indices"] != [0, 1, 2, 3, 7, 11, 19, 31]
        or scan["ring_channel_count"] != 12
        or scan["per_channel_selected_graph_count"] != 56
        or scan["per_channel_graph_descendant_pair_count"] != 351
        or scan["per_channel_raw_structural_atom_count"] != 3_672_513
        or scan["all_channel_raw_structural_atom_count"] != 44_070_156
        or scan["descriptor_schema_id"] != residual.DESCRIPTOR_SCHEMA_ID
        or scan["descriptor_component_format"]
        != list(residual.DESCRIPTOR_COMPONENT_FORMAT)
        or any(
            scan[key] is not False
            for key in (
                "orbit_or_solution_coefficients_used_to_select_descriptor",
                "Q_lift_particular_opened",
                "kernel_coefficients_opened",
                "Kira_or_IBP_opened",
                "known_numerator_or_benchmark_opened",
                "integration_or_scaleless_filter_applied",
            )
        )
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "coefficient-free global-scan contract changed"
        )

    stream = _mapping(spec["stream_and_difference_contract"], "stream contract")
    if stream != {
        "binary_record_format": [
            "32_byte_descriptor_sha256",
            "4_byte_big_endian_component_length",
            "canonical_descriptor_component_bytes",
        ],
        "per_channel_records_sorted_and_unique": True,
        "global_union_is_exact_12_way_ordered_merge": True,
        "equal_hashes_require_byte_identical_components": True,
        "global_union_must_be_fsync_frozen_before_late_inputs_open": True,
        "late_input_union_is_exact_base_plus_R_only_extension": True,
        "late_input_union_must_be_strict_subset_of_global_union": True,
        "output_is_exact_global_minus_late_input_union": True,
        "base_or_R_only_records_serialized_in_output": False,
        "full_global_descriptor_records_serialized_in_output": False,
    }:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "stream/difference contract changed"
        )

    pilot = spec["registered_pilot"]
    if pilot is not None:
        pilot = _mapping(pilot, "registered pilot")
        for key in (
            "channel_summaries_sha256",
            "global_descriptor_union_sha256",
            "global_ordered_descriptor_records_sha256",
            "pilot_sha256",
        ):
            _require_hash(pilot.get(key), f"pilot {key}")
        if (
            pilot.get("coordinate_indices") != scan["pilot_coordinate_indices"]
            or pilot.get("channel_count") != 12
            or pilot.get("late_base_or_R_extension_artifact_open_count") != 0
            or pilot.get("formal_CAS_written") is not False
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "registered pilot contract changed"
            )

    full = spec["registered_full_result"]
    if full is not None:
        full = _mapping(full, "registered full result")
        for key in (
            "global_descriptor_union_sha256",
            "late_input_union_sha256",
            "difference_ordered_descriptor_hashes_sha256",
            "difference_ordered_descriptor_records_sha256",
            "full_result_sha256",
        ):
            _require_hash(full.get(key), f"full result {key}")
        if (
            full.get("global_descriptor_union_count") != 20_983_712
            or full.get("global_descriptor_union_sha256")
            != upstream["global_descriptor_union_sha256"]
            or full.get("difference_descriptor_count", 0) <= 0
            or full.get("late_input_union_count", 0)
            + full.get("difference_descriptor_count", 0)
            != full.get("global_descriptor_union_count")
            or full.get("difference_is_live_proved_not_capacity_assumed") is not True
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "registered full set result changed"
            )

    formal = spec["registered_formal_artifacts"]
    if formal is not None:
        formal = _mapping(formal, "registered formal artifacts")
        _exact_keys(
            formal,
            {
                "extension_sha256",
                "clean_replay_sha256",
                "chunk_count",
                "ordered_chunk_sha256s_sha256",
                "CAS_object_count",
                "CAS_total_bytes",
            },
            "registered formal artifacts",
        )
        for key in (
            "extension_sha256",
            "clean_replay_sha256",
            "ordered_chunk_sha256s_sha256",
        ):
            _require_hash(formal.get(key), f"formal artifacts {key}")
        if (
            full is None
            or formal.get("chunk_count")
            != full.get("difference_chunk_count_at_registered_limit")
            or formal.get("CAS_object_count") != formal.get("chunk_count") + 2
            or formal.get("CAS_total_bytes", 0) <= 0
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "registered formal artifact result changed"
            )

    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if plan != {
        "chunk_type": CHUNK_TYPE,
        "extension_type": EXTENSION_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "chunk_record_limit": 16384,
        "expected_chunk_count_before_live_difference_proof": None,
        "chunks_store_only_live_proved_difference_records": True,
        "base_and_R_only_records_are_not_duplicated": True,
        "content_addressed_create_once": True,
        "restart_rebuilds_phase_A_then_verifies_or_creates_each_chunk": True,
        "extension_root_written_only_after_every_chunk": True,
        "strict_clean_replay_required": True,
    }:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "artifact plan changed"
        )

    execution = _mapping(spec["execution"], "execution")
    if (
        execution["process_start_method"] != "fork"
        or not isinstance(execution["channel_worker_count"], int)
        or not 1 <= execution["channel_worker_count"] <= 12
        or not isinstance(execution["chunk_worker_count"], int)
        or not 1 <= execution["chunk_worker_count"] <= 16
        or execution["scratch_streams_are_non_authoritative"] is not True
        or execution["scratch_streams_removed_after_run"] is not True
        or execution["execution_tuning_has_no_effect_on_scientific_payload"]
        is not True
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "execution contract changed"
        )

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    full_registered = promotion is True and full is not None
    ready = full_registered and formal is not None
    expected_status = (
        STATUS_READY if ready else STATUS_REGISTERED if full_registered else STATUS_PENDING
    )
    if (
        claim["status"] != expected_status
        or claim["coefficient_free_global_union_constructed"] is not full_registered
        or claim["exact_global_minus_base_union_R_extension_constructed"]
        is not full_registered
        or claim["create_once_difference_extension_complete"] is not ready
        or any(
            claim[key] is not False
            for key in (
                "Q_lift_particular_consumed",
                "kernel_coefficients_consumed",
                "Kira_or_IBP_consumed",
                "known_numerator_or_benchmark_consumed",
                "coverage_success_artifact_emitted",
                "integration_reduction_complete",
                "integration_zero_claim_made",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "claim boundary changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            f"cannot load StageSpec: {exc}"
        ) from exc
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
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            f"foreign {artifact_type} artifact"
        )
    return artifact


@dataclass(frozen=True, slots=True)
class _AllRingScanInputs:
    channel_maps: tuple[Mapping[str, Any], ...]
    orbit_payload: Mapping[str, Any]
    upstream_hashes: tuple[str, ...]


def _load_all_ring_scan_inputs(
    spec: Mapping[str, Any],
    *,
    all_ring_artifact_root: Path,
    map_artifact_root: Path,
) -> _AllRingScanInputs:
    """Open only coefficient-free all-ring inputs; never base/R extension."""

    upstream = spec["upstream_all_ring_map"]
    upstream_spec_path = ROOT / upstream["stage_spec_path"]
    all_ring_spec = all_ring.load_stage_spec(upstream_spec_path)
    if (
        _sha256_file(upstream_spec_path) != upstream["stage_spec_raw_sha256"]
        or all_ring.stage_spec_hash(all_ring_spec) != upstream["stage_spec_sha256"]
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "all-ring StageSpec pin changed"
        )
    spec_hash = upstream["stage_spec_sha256"]
    certificate = _strict_artifact(
        all_ring_artifact_root,
        upstream["certificate_type"],
        upstream["certificate_sha256"],
        spec_hash,
    )
    clean = _strict_artifact(
        all_ring_artifact_root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        spec_hash,
    )
    blocker = _strict_artifact(
        all_ring_artifact_root,
        upstream["coverage_blocker_type"],
        upstream["coverage_blocker_sha256"],
        spec_hash,
    )
    crossing = _strict_artifact(
        all_ring_artifact_root,
        upstream["crossing_type"],
        upstream["crossing_sha256"],
        spec_hash,
    )
    certificate_payload = _mapping(certificate["payload"], "all-ring certificate")
    global_union = _mapping(
        blocker["payload"]["global_descriptor_union"], "all-ring global union"
    )
    map_hashes = list(
        _sequence(certificate_payload["channel_map_sha256s"], "channel map hashes")
    )
    if (
        certificate_payload.get("status") != all_ring.STATUS_READY
        or certificate_payload.get("coverage_artifact_type")
        != all_ring.COVERAGE_BLOCKER_TYPE
        or certificate_payload.get("coverage_sha256")
        != upstream["coverage_blocker_sha256"]
        or certificate_payload.get("coverage_complete") is not False
        or len(map_hashes) != 12
        or clean["payload"].get("certificate_sha256")
        != upstream["certificate_sha256"]
        or clean["payload"].get("all_full_descriptor_source_unions_recomputed")
        is not True
        or clean["payload"].get("integration_reduction_or_amplitude_verified")
        is not False
        or crossing["payload"].get(
            "base_R_route_source_map_matches_frozen_anchor_byte_for_byte"
        )
        is not True
        or global_union.get("global_descriptor_union_count")
        != upstream["global_descriptor_union_count"]
        or global_union.get("global_descriptor_union_sha256")
        != upstream["global_descriptor_union_sha256"]
        or global_union.get("full_descriptor_records_serialized") is not False
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "formal all-ring closure changed"
        )

    channel_maps = tuple(
        _strict_artifact(
            all_ring_artifact_root,
            upstream["channel_map_type"],
            _require_hash(content_hash, "channel map"),
            spec_hash,
        )["payload"]
        for content_hash in map_hashes
    )
    expected_ids = [row["ring_id"] for row in all_ring_spec["ring_channels"]]
    if (
        [row.get("ring_id") for row in channel_maps] != expected_ids
        or any(row.get("graph_count") != 297 for row in channel_maps)
        or any(len(row.get("selected_graph_ids", [])) != 56 for row in channel_maps)
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "formal channel-map inventory changed"
        )

    map_upstream = all_ring_spec["upstream_regular_map"]
    orbit = _strict_artifact(
        map_artifact_root,
        map_upstream["orbit_inventory_type"],
        map_upstream["orbit_inventory_sha256"],
        map_upstream["stage_spec_sha256"],
    )
    orbit_payload = orbit["payload"]
    if (
        orbit_payload.get("orbit_coordinate_count") != 1127
        or orbit_payload.get("active_standard_column_count") != 10_463
        or orbit_payload.get("orbit_coordinates_sha256")
        != map_upstream["orbit_coordinates_sha256"]
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "frozen orbit inventory changed"
        )
    return _AllRingScanInputs(
        channel_maps=channel_maps,
        orbit_payload=orbit_payload,
        upstream_hashes=(
            upstream["certificate_sha256"],
            upstream["clean_replay_sha256"],
            upstream["coverage_blocker_sha256"],
            upstream["crossing_sha256"],
            map_upstream["orbit_inventory_sha256"],
            *map_hashes,
        ),
    )


def _digest_list_hash_start() -> tuple[Any, bool]:
    hasher = sha256()
    hasher.update(b"[")
    return hasher, True


def _digest_list_hash_add(hasher: Any, first: bool, digest: bytes) -> bool:
    if not first:
        hasher.update(b",")
    hasher.update(b'"' + digest.hex().encode("ascii") + b'"')
    return False


def _record_list_hash_add(
    hasher: Any, first: bool, digest: bytes, components: bytes
) -> bool:
    if not first:
        hasher.update(b",")
    hasher.update(b'["' + digest.hex().encode("ascii") + b'",' + components + b"]")
    return False


def _descriptor_digest(components: bytes) -> bytes:
    return sha256(
        _DESCRIPTOR_HASH_PREFIX + components + _DESCRIPTOR_HASH_SUFFIX
    ).digest()


class _RecordStreamWriter:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.temporary = path.with_name(path.name + ".tmp")
        self.handle = self.temporary.open("wb")
        self.file_hasher = sha256()
        self._write(_STREAM_MAGIC)
        self.digest_hasher, self.digest_first = _digest_list_hash_start()
        self.record_hasher = sha256()
        self.record_hasher.update(b"[")
        self.record_first = True
        self.count = 0
        self.component_bytes = 0
        self.min_component_bytes: int | None = None
        self.max_component_bytes = 0
        self.previous: bytes | None = None

    def _write(self, value: bytes) -> None:
        self.handle.write(value)
        self.file_hasher.update(value)

    def add(self, digest: bytes, components: bytes) -> None:
        if len(digest) != 32 or _descriptor_digest(components) != digest:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "descriptor record preimage changed"
            )
        if self.previous is not None and digest <= self.previous:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "record stream is not strictly ordered"
            )
        self.previous = digest
        self._write(digest)
        self._write(_LENGTH.pack(len(components)))
        self._write(components)
        self.digest_first = _digest_list_hash_add(
            self.digest_hasher, self.digest_first, digest
        )
        self.record_first = _record_list_hash_add(
            self.record_hasher, self.record_first, digest, components
        )
        self.count += 1
        self.component_bytes += len(components)
        self.min_component_bytes = (
            len(components)
            if self.min_component_bytes is None
            else min(self.min_component_bytes, len(components))
        )
        self.max_component_bytes = max(self.max_component_bytes, len(components))

    def finish(self) -> dict[str, Any]:
        self.digest_hasher.update(b"]")
        self.record_hasher.update(b"]")
        self.handle.flush()
        os.fsync(self.handle.fileno())
        self.handle.close()
        os.replace(self.temporary, self.path)
        directory_fd = os.open(self.path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return {
            "record_count": self.count,
            "ordered_descriptor_hashes_sha256": self.digest_hasher.hexdigest(),
            "ordered_descriptor_records_sha256": self.record_hasher.hexdigest(),
            "binary_stream_sha256": self.file_hasher.hexdigest(),
            "binary_stream_bytes": self.path.stat().st_size,
            "canonical_component_bytes": self.component_bytes,
            "minimum_component_bytes": self.min_component_bytes or 0,
            "maximum_component_bytes": self.max_component_bytes,
        }

    def abort(self) -> None:
        if not self.handle.closed:
            self.handle.close()
        self.temporary.unlink(missing_ok=True)


class _RecordStreamReader:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.handle = path.open("rb")
        if self.handle.read(len(_STREAM_MAGIC)) != _STREAM_MAGIC:
            self.handle.close()
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "record stream magic changed"
            )
        self.previous: bytes | None = None
        self.count = 0

    def read(self) -> tuple[bytes, bytes] | None:
        digest = self.handle.read(32)
        if not digest:
            return None
        if len(digest) != 32:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "record stream digest is truncated"
            )
        length_bytes = self.handle.read(_LENGTH.size)
        if len(length_bytes) != _LENGTH.size:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "record stream length is truncated"
            )
        length = _LENGTH.unpack(length_bytes)[0]
        components = self.handle.read(length)
        if len(components) != length:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "record stream components are truncated"
            )
        if self.previous is not None and digest <= self.previous:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "record stream ordering changed"
            )
        if _descriptor_digest(components) != digest:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "record stream descriptor preimage changed"
            )
        self.previous = digest
        self.count += 1
        return digest, components

    def close(self) -> None:
        self.handle.close()


_WORKER_CHANNEL_MAPS: tuple[Mapping[str, Any], ...] = ()
_WORKER_COORDINATES: tuple[Mapping[str, Any], ...] = ()
_WORKER_DESCRIPTORS: Mapping[str, Mapping[str, Any]] = {}
_WORKER_COORDINATE_INDICES: frozenset[int] = frozenset()
_WORKER_STREAM_DIR: Path | None = None


def _scan_channel_to_stream(channel_index: int) -> dict[str, Any]:
    if not _WORKER_CHANNEL_MAPS or _WORKER_STREAM_DIR is None:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "channel-stream worker was not initialized"
        )
    channel_map = _WORKER_CHANNEL_MAPS[channel_index]
    graphs = [
        graph
        for graph in channel_map["graphs"]
        if graph["channel_class"]
        in {"REGULAR_RETAINED", "FORMAL_EXTERNAL_BUBBLE_RETAINED"}
    ]
    records: dict[bytes, bytes] = {}
    raw_count = 0
    category_counts = [0] * len(residual.CATEGORIES)
    for coordinate in _WORKER_COORDINATES:
        if coordinate["coordinate_index"] not in _WORKER_COORDINATE_INDICES:
            continue
        for member in coordinate["members"]:
            standard = _WORKER_DESCRIPTORS[member["standard_column_id"]]
            for graph in graphs:
                for descendant in graph["descendant_master_terms"]:
                    components, _sign, category = residual._physical_descriptor(
                        graph, descendant, standard
                    )
                    component_bytes = canonical_json_bytes(components)
                    digest = _descriptor_digest(component_bytes)
                    existing = records.get(digest)
                    if existing is None:
                        residual._validate_physical_descriptor_components(components)
                        records[digest] = component_bytes
                    elif existing != component_bytes:
                        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                            "physical descriptor SHA-256 collision in channel worker"
                        )
                    category_counts[residual.CATEGORY_INDEX[category]] += 1
                    raw_count += 1
    path = _WORKER_STREAM_DIR / f"channel-{channel_index:02d}.records-bin"
    writer = _RecordStreamWriter(path)
    try:
        for digest in sorted(records):
            writer.add(digest, records[digest])
        stream = writer.finish()
    except BaseException:
        writer.abort()
        raise
    return {
        "ring_id": channel_map["ring_id"],
        "channel_word": channel_map["channel_word"],
        "raw_structural_atom_count": raw_count,
        "raw_structural_atom_category_counts": [
            [category, count]
            for category, count in zip(residual.CATEGORIES, category_counts)
        ],
        "descriptor_count": len(records),
        "stream_file_name": path.name,
        **stream,
    }


def _merge_channel_streams(
    channel_summaries: Sequence[Mapping[str, Any]],
    *,
    stream_dir: Path,
    output_path: Path,
) -> dict[str, Any]:
    readers: list[_RecordStreamReader] = []
    heap: list[tuple[bytes, int, bytes]] = []
    writer = _RecordStreamWriter(output_path)
    occurrence_histogram: Counter[int] = Counter()
    try:
        for index, summary in enumerate(channel_summaries):
            reader = _RecordStreamReader(stream_dir / summary["stream_file_name"])
            readers.append(reader)
            record = reader.read()
            if record is not None:
                heapq.heappush(heap, (record[0], index, record[1]))
        while heap:
            digest, channel_index, components = heapq.heappop(heap)
            channels = {channel_index}
            next_record = readers[channel_index].read()
            if next_record is not None:
                heapq.heappush(
                    heap, (next_record[0], channel_index, next_record[1])
                )
            while heap and heap[0][0] == digest:
                _same, other_index, other_components = heapq.heappop(heap)
                if other_components != components:
                    raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                        "cross-channel descriptor components differ for one hash"
                    )
                channels.add(other_index)
                next_record = readers[other_index].read()
                if next_record is not None:
                    heapq.heappush(
                        heap, (next_record[0], other_index, next_record[1])
                    )
            writer.add(digest, components)
            occurrence_histogram[len(channels)] += 1
        stream = writer.finish()
    except BaseException:
        writer.abort()
        raise
    finally:
        for reader in readers:
            reader.close()
    if any(
        reader.count != summary["descriptor_count"]
        for reader, summary in zip(readers, channel_summaries)
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "channel stream count changed during global merge"
        )
    return {
        "sum_channel_descriptor_counts": sum(
            int(summary["descriptor_count"]) for summary in channel_summaries
        ),
        "cross_channel_repeated_descriptor_count": sum(
            int(summary["descriptor_count"]) for summary in channel_summaries
        )
        - stream["record_count"],
        "channel_occurrence_multiplicity_histogram": {
            str(key): value for key, value in sorted(occurrence_histogram.items())
        },
        "global_stream_file_name": output_path.name,
        **stream,
    }


def _scan_global_union_to_scratch(
    spec: Mapping[str, Any],
    inputs: _AllRingScanInputs,
    *,
    coordinate_indices: Sequence[int],
    stream_dir: Path,
    workers: int | None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    coordinates = tuple(
        sorted(
            inputs.orbit_payload["orbit_coordinates"],
            key=lambda row: row["coordinate_index"],
        )
    )
    descriptors = {
        row["standard_column_id"]: row
        for row in inputs.orbit_payload["standard_descriptors"]
    }
    selected = frozenset(int(index) for index in coordinate_indices)
    if len(selected) != len(coordinate_indices) or not selected <= set(range(1127)):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "coordinate selection changed"
        )
    global _WORKER_CHANNEL_MAPS
    global _WORKER_COORDINATES
    global _WORKER_DESCRIPTORS
    global _WORKER_COORDINATE_INDICES
    global _WORKER_STREAM_DIR
    _WORKER_CHANNEL_MAPS = inputs.channel_maps
    _WORKER_COORDINATES = coordinates
    _WORKER_DESCRIPTORS = descriptors
    _WORKER_COORDINATE_INDICES = selected
    _WORKER_STREAM_DIR = stream_dir
    worker_count = min(
        workers or spec["execution"]["channel_worker_count"],
        12,
        os.cpu_count() or 1,
    )
    try:
        if worker_count == 1:
            summaries = [_scan_channel_to_stream(index) for index in range(12)]
        else:
            context = mp.get_context(spec["execution"]["process_start_method"])
            with context.Pool(processes=worker_count) as pool:
                summaries = pool.map(_scan_channel_to_stream, range(12))
        global_summary = _merge_channel_streams(
            summaries,
            stream_dir=stream_dir,
            output_path=stream_dir / "global.records-bin",
        )
    finally:
        _WORKER_CHANNEL_MAPS = ()
        _WORKER_COORDINATES = ()
        _WORKER_DESCRIPTORS = {}
        _WORKER_COORDINATE_INDICES = frozenset()
        _WORKER_STREAM_DIR = None
    return summaries, global_summary


def _capacity_estimate(
    spec: Mapping[str, Any],
    channel_summaries: Sequence[Mapping[str, Any]],
    global_summary: Mapping[str, Any],
) -> dict[str, Any]:
    sum_channel = sum(int(row["descriptor_count"]) for row in channel_summaries)
    channel_bytes = sum(int(row["binary_stream_bytes"]) for row in channel_summaries)
    global_count = int(global_summary["record_count"])
    global_bytes = int(global_summary["binary_stream_bytes"])
    registered_all_ring = spec["upstream_all_ring_map"]
    full_sum_channel = 35_734_536
    full_global = registered_all_ring["global_descriptor_union_count"]
    # Capacity arithmetic only.  It is not a set-difference result and cannot
    # promote the claim boundary; Phase B must prove the live count.
    late_capacity = (
        spec["upstream_base_dictionary"]["descriptor_count"]
        + spec["upstream_R_only_extension"]["new_descriptor_count"]
    )
    provisional_difference_capacity = full_global - late_capacity
    limit = spec["artifact_plan"]["chunk_record_limit"]
    return {
        "capacity_planning_only_not_a_scientific_set_proof": True,
        "pilot_sum_channel_descriptor_count": sum_channel,
        "pilot_channel_stream_bytes": channel_bytes,
        "estimated_full_channel_stream_bytes": round(
            channel_bytes * full_sum_channel / sum_channel
        ),
        "pilot_global_descriptor_count": global_count,
        "pilot_global_stream_bytes": global_bytes,
        "estimated_full_global_stream_bytes": round(
            global_bytes * full_global / global_count
        ),
        "estimated_peak_scratch_bytes_channels_plus_global": round(
            channel_bytes * full_sum_channel / sum_channel
            + global_bytes * full_global / global_count
        ),
        "late_union_capacity_from_registered_upstream_cardinalities": late_capacity,
        "provisional_difference_capacity_not_yet_live_proved": provisional_difference_capacity,
        "provisional_chunk_count_at_16384_not_yet_live_proved": (
            provisional_difference_capacity + limit - 1
        )
        // limit,
        "estimated_difference_record_stream_bytes": round(
            global_bytes * provisional_difference_capacity / global_count
        ),
    }


def run_pilot(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    all_ring_artifact_root: str | Path = DEFAULT_ALL_RING_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    workers: int | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    inputs = _load_all_ring_scan_inputs(
        spec,
        all_ring_artifact_root=Path(all_ring_artifact_root),
        map_artifact_root=Path(map_artifact_root),
    )
    indices = spec["coefficient_free_global_scan"]["pilot_coordinate_indices"]
    with tempfile.TemporaryDirectory(prefix="all-ring-dictionary-extension-pilot-") as tmp:
        summaries, global_summary = _scan_global_union_to_scratch(
            spec,
            inputs,
            coordinate_indices=indices,
            stream_dir=Path(tmp),
            workers=workers,
        )
        estimate = _capacity_estimate(spec, summaries, global_summary)
    for row in summaries:
        row.pop("stream_file_name")
    global_summary.pop("global_stream_file_name")
    payload = {
        "stage_id": STAGE_ID,
        "coordinate_indices": list(indices),
        "channel_count": 12,
        "channel_summaries": summaries,
        "channel_summaries_sha256": canonical_json_hash(summaries),
        "global_descriptor_union_count": global_summary["record_count"],
        "global_descriptor_union_sha256": global_summary[
            "ordered_descriptor_hashes_sha256"
        ],
        "global_ordered_descriptor_records_sha256": global_summary[
            "ordered_descriptor_records_sha256"
        ],
        "global_summary": global_summary,
        "capacity_estimate": estimate,
        "global_union_fsync_frozen_before_late_inputs": True,
        "late_base_or_R_extension_artifact_open_count": 0,
        "Q_lift_kernel_Kira_known_answer_open_count": 0,
        "formal_CAS_written": False,
    }
    payload["pilot_sha256"] = canonical_json_hash(payload)
    registered = spec["registered_pilot"]
    if registered is not None:
        projection = {
            "coordinate_indices": payload["coordinate_indices"],
            "channel_count": payload["channel_count"],
            "channel_summaries_sha256": payload["channel_summaries_sha256"],
            "global_descriptor_union_count": payload[
                "global_descriptor_union_count"
            ],
            "global_descriptor_union_sha256": payload[
                "global_descriptor_union_sha256"
            ],
            "global_ordered_descriptor_records_sha256": payload[
                "global_ordered_descriptor_records_sha256"
            ],
            "capacity_estimate": payload["capacity_estimate"],
            "late_base_or_R_extension_artifact_open_count": 0,
            "formal_CAS_written": False,
            "pilot_sha256": payload["pilot_sha256"],
        }
        if canonical_json_bytes(projection) != canonical_json_bytes(registered):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "live pilot differs from registered commitment"
            )
    return payload


def require_R_only_promotion(spec: Mapping[str, Any]) -> None:
    r_only = spec["upstream_R_only_extension"]
    if r_only["promotion_confirmed"] is not True:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "R-only extension clean replay is not yet formally confirmed"
        )
    _require_hash(r_only["clean_replay_sha256"], "R-only clean replay")


@dataclass(frozen=True, slots=True)
class _LateInputs:
    base_commitments: tuple[Mapping[str, Any], ...]
    R_commitments: tuple[Mapping[str, Any], ...]
    base_spec_sha256: str
    R_spec_sha256: str
    upstream_hashes: tuple[str, ...]


def _open_late_inputs_after_global_freeze(
    spec: Mapping[str, Any],
    *,
    base_dictionary_artifact_root: Path,
    R_extension_artifact_root: Path,
) -> _LateInputs:
    """Open late inputs only after the caller has frozen the global stream."""

    require_R_only_promotion(spec)
    base = spec["upstream_base_dictionary"]
    R_only = spec["upstream_R_only_extension"]
    base_spec_path = ROOT / base["stage_spec_path"]
    R_spec_path = ROOT / R_only["stage_spec_path"]
    if (
        _sha256_file(base_spec_path) != base["stage_spec_raw_sha256"]
        or _sha256_file(R_spec_path) != R_only["stage_spec_raw_sha256"]
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "late-input StageSpec raw pin changed"
        )

    dictionary = _strict_artifact(
        base_dictionary_artifact_root,
        base["dictionary_type"],
        base["dictionary_sha256"],
        base["stage_spec_sha256"],
    )
    dictionary_payload = _mapping(dictionary["payload"], "base dictionary")
    base_commitments = tuple(
        _mapping(row, "base chunk commitment")
        for row in _sequence(
            dictionary_payload["ordered_chunk_commitments"],
            "base chunk commitments",
        )
    )
    if (
        dictionary_payload.get("descriptor_schema_id")
        != residual.DESCRIPTOR_SCHEMA_ID
        or dictionary_payload.get("physical_source_descriptor_count")
        != base["descriptor_count"]
        or dictionary_payload.get("ordered_chunk_count")
        != base["ordered_chunk_count"]
        or len(base_commitments) != base["ordered_chunk_count"]
        or canonical_json_hash(list(base_commitments))
        != base["ordered_chunk_commitments_sha256"]
        or dictionary_payload.get("integration_or_scaleless_quotient_applied")
        is not False
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "late base dictionary root changed"
        )

    R_extension = _strict_artifact(
        R_extension_artifact_root,
        R_only["extension_type"],
        R_only["extension_sha256"],
        R_only["stage_spec_sha256"],
    )
    R_clean = _strict_artifact(
        R_extension_artifact_root,
        R_only["clean_replay_type"],
        R_only["clean_replay_sha256"],
        R_only["stage_spec_sha256"],
    )
    R_payload = _mapping(R_extension["payload"], "R-only extension")
    R_proof = _mapping(
        R_payload["base_complete_new_set_proof"], "R-only set proof"
    )
    R_commitments = tuple(
        _mapping(row, "R-only chunk commitment")
        for row in _sequence(
            R_payload["new_ordered_chunk_commitments"],
            "R-only chunk commitments",
        )
    )
    if (
        R_payload.get("descriptor_schema_id") != residual.DESCRIPTOR_SCHEMA_ID
        or R_payload.get("new_descriptor_record_count")
        != R_only["new_descriptor_count"]
        or R_payload.get("new_ordered_descriptor_hashes_sha256")
        != R_only["new_ordered_descriptor_hashes_sha256"]
        or R_payload.get("new_ordered_chunk_count")
        != R_only["new_ordered_chunk_count"]
        or len(R_commitments) != R_only["new_ordered_chunk_count"]
        or R_payload.get("new_ordered_chunk_commitments_sha256")
        != canonical_json_hash(list(R_commitments))
        or R_payload.get("base_dictionary_records_copied_modified_or_rewritten")
        is not False
        or R_payload.get("chunks_contain_only_exact_complete_minus_base_records")
        is not True
        or R_proof.get("base_dictionary_sha256") != base["dictionary_sha256"]
        or R_proof.get("base_descriptor_count") != base["descriptor_count"]
        or R_proof.get("new_descriptor_count") != R_only["new_descriptor_count"]
        or R_proof.get("new_ordered_descriptor_hashes_sha256")
        != R_only["new_ordered_descriptor_hashes_sha256"]
        or R_proof.get("complete_descriptor_count")
        != R_only["base_union_extension_descriptor_count"]
        or R_proof.get("complete_ordered_descriptor_hashes_sha256")
        != R_only["base_union_extension_sha256"]
        or R_proof.get("new_is_exact_complete_minus_base") is not True
        or R_clean["payload"].get("extension_sha256")
        != R_only["extension_sha256"]
        or R_clean["payload"].get("base_strict_subset_and_exact_difference_reproved")
        is not True
        or R_clean["payload"].get("canonical_kernel_vector_artifact_open_count")
        != 0
        or R_clean["payload"].get("integration_or_scaleless_rule_consumed")
        is not False
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "formal R-only extension closure changed"
        )
    return _LateInputs(
        base_commitments=base_commitments,
        R_commitments=R_commitments,
        base_spec_sha256=base["stage_spec_sha256"],
        R_spec_sha256=R_only["stage_spec_sha256"],
        upstream_hashes=(
            base["dictionary_sha256"],
            R_only["extension_sha256"],
            R_only["clean_replay_sha256"],
            *(
                row["chunk_sha256"]
                for row in [*base_commitments, *R_commitments]
            ),
        ),
    )


def _iter_artifact_chunk_records(
    *,
    root: Path,
    artifact_type: str,
    spec_hash: str,
    commitments: Sequence[Mapping[str, Any]],
    expected_count: int,
    expected_hash: str,
    first_key: str,
    last_key: str,
) -> Iterable[tuple[bytes, bytes]]:
    previous: str | None = None
    offset = 0
    digest_hasher, digest_first = _digest_list_hash_start()
    for chunk_index, commitment in enumerate(commitments):
        chunk_hash = _require_hash(commitment["chunk_sha256"], "late chunk")
        chunk = _strict_artifact(root, artifact_type, chunk_hash, spec_hash)
        payload = _mapping(chunk["payload"], "late chunk payload")
        records = list(_sequence(payload["records"], "late chunk records"))
        if (
            commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != offset
            or commitment["record_count"] != len(records)
            or commitment["records_sha256"] != canonical_json_hash(records)
            or payload.get("chunk_index") != chunk_index
            or payload.get("record_offset") != offset
            or payload.get("record_count") != len(records)
            or payload.get("records_sha256") != canonical_json_hash(records)
            or not records
            or commitment[first_key] != records[0][0]
            or commitment[last_key] != records[-1][0]
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "late chunk partition changed"
            )
        for raw_record in records:
            if not isinstance(raw_record, list) or len(raw_record) != 2:
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                    "late descriptor record shape changed"
                )
            digest_hex = _require_hash(raw_record[0], "late descriptor")
            if previous is not None and digest_hex <= previous:
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                    "late descriptor ordering changed"
                )
            components = canonical_json_bytes(raw_record[1])
            digest = bytes.fromhex(digest_hex)
            if _descriptor_digest(components) != digest:
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                    "late descriptor preimage changed"
                )
            previous = digest_hex
            digest_first = _digest_list_hash_add(
                digest_hasher, digest_first, digest
            )
            offset += 1
            yield digest, components
    digest_hasher.update(b"]")
    if offset != expected_count or digest_hasher.hexdigest() != expected_hash:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "late descriptor complete-union commitment changed"
        )


@dataclass(slots=True)
class _LateUnionStats:
    count: int = 0
    ordered_descriptor_hashes_sha256: str | None = None
    ordered_descriptor_records_sha256: str | None = None
    complete: bool = False


def _iter_late_union(
    spec: Mapping[str, Any],
    late: _LateInputs,
    *,
    base_dictionary_artifact_root: Path,
    R_extension_artifact_root: Path,
    stats: _LateUnionStats,
) -> Iterable[tuple[bytes, bytes]]:
    base = spec["upstream_base_dictionary"]
    R_only = spec["upstream_R_only_extension"]
    base_iterator = iter(
        _iter_artifact_chunk_records(
            root=base_dictionary_artifact_root,
            artifact_type=base["chunk_type"],
            spec_hash=late.base_spec_sha256,
            commitments=late.base_commitments,
            expected_count=base["descriptor_count"],
            expected_hash=base["ordered_descriptor_hashes_sha256"],
            first_key="first_physical_source_descriptor_sha256",
            last_key="last_physical_source_descriptor_sha256",
        )
    )
    R_iterator = iter(
        _iter_artifact_chunk_records(
            root=R_extension_artifact_root,
            artifact_type=R_only["chunk_type"],
            spec_hash=late.R_spec_sha256,
            commitments=late.R_commitments,
            expected_count=R_only["new_descriptor_count"],
            expected_hash=R_only["new_ordered_descriptor_hashes_sha256"],
            first_key="first_new_descriptor_sha256",
            last_key="last_new_descriptor_sha256",
        )
    )
    current = [next(base_iterator, None), next(R_iterator, None)]
    digest_hasher, digest_first = _digest_list_hash_start()
    record_hasher = sha256()
    record_hasher.update(b"[")
    record_first = True
    previous: bytes | None = None
    while current[0] is not None or current[1] is not None:
        candidates = [
            (record[0], index)
            for index, record in enumerate(current)
            if record is not None
        ]
        digest, index = min(candidates)
        record = current[index]
        assert record is not None
        if current[1 - index] is not None and current[1 - index][0] == digest:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "base and R-only extension are not disjoint"
            )
        if previous is not None and digest <= previous:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "combined late union is not strictly ordered"
            )
        previous = digest
        digest_first = _digest_list_hash_add(digest_hasher, digest_first, digest)
        record_first = _record_list_hash_add(
            record_hasher, record_first, digest, record[1]
        )
        stats.count += 1
        yield record
        current[index] = next(
            base_iterator if index == 0 else R_iterator,
            None,
        )
    digest_hasher.update(b"]")
    record_hasher.update(b"]")
    stats.ordered_descriptor_hashes_sha256 = digest_hasher.hexdigest()
    stats.ordered_descriptor_records_sha256 = record_hasher.hexdigest()
    stats.complete = True
    if (
        stats.count != R_only["base_union_extension_descriptor_count"]
        or stats.ordered_descriptor_hashes_sha256
        != R_only["base_union_extension_sha256"]
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "combined base plus R-only union changed"
        )


def _exact_stream_difference(
    global_stream: Path,
    late_union: Iterable[tuple[bytes, bytes]],
    output_stream: Path,
    *,
    chunk_record_limit: int | None = None,
) -> dict[str, Any]:
    """Prove and write ``global_stream - late_union`` in one ordered pass.

    This pure streaming primitive is used by the pending production Phase B
    and by synthetic tests.  A late record absent from the global stream or a
    component mismatch is a hard failure.
    """

    reader = _RecordStreamReader(global_stream)
    writer = _RecordStreamWriter(output_stream)
    late_iterator = iter(late_union)
    late_record = next(late_iterator, None)
    late_previous: bytes | None = None
    matched = 0
    difference_first: bytes | None = None
    difference_last: bytes | None = None
    chunk_ranges: list[dict[str, int]] = []
    chunk_start_byte = len(_STREAM_MAGIC)
    chunk_start_record = 0
    try:
        while True:
            global_record = reader.read()
            if global_record is None:
                break
            digest, components = global_record
            while late_record is not None and late_record[0] < digest:
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                    "late input union is not a subset of the global union"
                )
            if late_record is not None and late_record[0] == digest:
                if late_previous is not None and late_record[0] <= late_previous:
                    raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                        "late input union is not strictly ordered and disjoint"
                    )
                if late_record[1] != components:
                    raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                        "late/global descriptor components differ"
                    )
                late_previous = late_record[0]
                matched += 1
                late_record = next(late_iterator, None)
            else:
                writer.add(digest, components)
                if difference_first is None:
                    difference_first = digest
                difference_last = digest
                if (
                    chunk_record_limit is not None
                    and writer.count % chunk_record_limit == 0
                ):
                    chunk_ranges.append(
                        {
                            "chunk_index": len(chunk_ranges),
                            "record_offset": chunk_start_record,
                            "record_count": writer.count - chunk_start_record,
                            "byte_start": chunk_start_byte,
                            "byte_end": writer.handle.tell(),
                        }
                    )
                    chunk_start_record = writer.count
                    chunk_start_byte = writer.handle.tell()
        if late_record is not None or next(late_iterator, None) is not None:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "late input union extends beyond the global union"
            )
        if chunk_record_limit is not None and writer.count > chunk_start_record:
            chunk_ranges.append(
                {
                    "chunk_index": len(chunk_ranges),
                    "record_offset": chunk_start_record,
                    "record_count": writer.count - chunk_start_record,
                    "byte_start": chunk_start_byte,
                    "byte_end": writer.handle.tell(),
                }
            )
        output = writer.finish()
    except BaseException:
        writer.abort()
        raise
    finally:
        reader.close()
    if matched + output["record_count"] != reader.count:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "global/late/difference set identity failed"
        )
    return {
        "global_descriptor_count": reader.count,
        "late_input_union_count": matched,
        "difference_descriptor_count": output["record_count"],
        "difference_first_descriptor_sha256": (
            difference_first.hex() if difference_first is not None else None
        ),
        "difference_last_descriptor_sha256": (
            difference_last.hex() if difference_last is not None else None
        ),
        "late_input_is_subset_of_global": True,
        "difference_is_exact_global_minus_late_input": True,
        "difference_chunk_byte_ranges": chunk_ranges,
        **{
            f"difference_{key}": value
            for key, value in output.items()
            if key != "record_count"
        },
    }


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
            existing = read_artifact(
                path, expected_content_hash=artifact["content_hash"]
            )
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                    f"immutable artifact conflict at {path}"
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
    if store and verify_existing:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "cannot store and verify an artifact simultaneously"
        )
    if store:
        _atomic_store(root, artifact)
    if verify_existing:
        existing = _strict_artifact(
            root,
            artifact["artifact_type"],
            artifact["content_hash"],
            artifact["spec_hash"],
        )
        if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                f"strict replay differs for {artifact['artifact_type']}"
            )


@dataclass(frozen=True, slots=True)
class _BuiltDifference:
    extension: dict[str, Any]
    chunk_hashes: tuple[str, ...]
    total_record_json_bytes: int


def _index_record_stream(path: Path, limit: int) -> list[dict[str, int]]:
    if limit <= 0:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "chunk record limit must be positive"
        )
    reader = _RecordStreamReader(path)
    result: list[dict[str, int]] = []
    start_byte = len(_STREAM_MAGIC)
    start_record = 0
    try:
        while reader.read() is not None:
            if reader.count % limit == 0:
                result.append(
                    {
                        "chunk_index": len(result),
                        "record_offset": start_record,
                        "record_count": reader.count - start_record,
                        "byte_start": start_byte,
                        "byte_end": reader.handle.tell(),
                    }
                )
                start_record = reader.count
                start_byte = reader.handle.tell()
        if reader.count > start_record:
            result.append(
                {
                    "chunk_index": len(result),
                    "record_offset": start_record,
                    "record_count": reader.count - start_record,
                    "byte_start": start_byte,
                    "byte_end": reader.handle.tell(),
                }
            )
    finally:
        reader.close()
    return result


def _validate_chunk_byte_ranges(
    ranges: Sequence[Mapping[str, int]],
    *,
    stream_path: Path,
    expected_record_count: int,
    limit: int,
) -> list[dict[str, int]]:
    ordered = [dict(row) for row in sorted(ranges, key=lambda row: row["chunk_index"])]
    if not ordered:
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "difference chunk byte-range index is empty"
        )
    record_offset = 0
    byte_offset = len(_STREAM_MAGIC)
    for index, row in enumerate(ordered):
        if (
            set(row)
            != {"chunk_index", "record_offset", "record_count", "byte_start", "byte_end"}
            or row["chunk_index"] != index
            or row["record_offset"] != record_offset
            or not 1 <= row["record_count"] <= limit
            or row["byte_start"] != byte_offset
            or row["byte_end"] <= row["byte_start"]
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "difference chunk byte ranges are not contiguous"
            )
        record_offset += row["record_count"]
        byte_offset = row["byte_end"]
    if (
        record_offset != expected_record_count
        or byte_offset != stream_path.stat().st_size
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "difference chunk byte ranges do not cover the complete stream"
        )
    return ordered


def _build_chunk_from_fixed_range(task: Mapping[str, Any]) -> dict[str, Any]:
    stream_path = Path(task["stream_path"])
    row = task["range"]
    records: list[list[Any]] = []
    encoded_record_bytes = 0
    previous: bytes | None = None
    with stream_path.open("rb") as handle:
        handle.seek(row["byte_start"])
        for _ in range(row["record_count"]):
            digest = handle.read(32)
            length_bytes = handle.read(_LENGTH.size)
            if len(digest) != 32 or len(length_bytes) != _LENGTH.size:
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                    "fixed-range chunk record header is truncated"
                )
            length = _LENGTH.unpack(length_bytes)[0]
            components = handle.read(length)
            if len(components) != length:
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                    "fixed-range chunk components are truncated"
                )
            if previous is not None and digest <= previous:
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                    "fixed-range chunk records are not ordered"
                )
            if _descriptor_digest(components) != digest:
                raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                    "fixed-range chunk descriptor preimage changed"
                )
            previous = digest
            records.append([digest.hex(), json.loads(components)])
            encoded_record_bytes += 69 + len(components)
        if handle.tell() != row["byte_end"]:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "fixed-range chunk did not end at its frozen byte boundary"
            )
    records_hash = canonical_json_hash(records)
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS_REGISTERED,
        "extension_kind": "EXACT_ALL_RING_GLOBAL_MINUS_BASE_UNION_R_ONLY_EXTENSION",
        "descriptor_schema_id": residual.DESCRIPTOR_SCHEMA_ID,
        "descriptor_record_format": [
            "physical_source_descriptor_sha256",
            "canonical_descriptor_components",
        ],
        "canonical_descriptor_component_format": list(
            residual.DESCRIPTOR_COMPONENT_FORMAT
        ),
        "chunk_index": row["chunk_index"],
        "record_offset": row["record_offset"],
        "record_count": len(records),
        "first_difference_descriptor_sha256": records[0][0],
        "last_difference_descriptor_sha256": records[-1][0],
        "records": records,
        "records_sha256": records_hash,
        "base_or_R_only_descriptor_record_duplicated": False,
        "Q_lift_kernel_Kira_benchmark_consumed": False,
    }
    artifact = make_artifact(
        artifact_type=CHUNK_TYPE,
        spec_hash=task["spec_hash"],
        payload=payload,
        upstream_hashes=task["common_upstreams"],
    )
    _store_or_verify(
        Path(task["artifact_root"]),
        artifact,
        store=task["store"],
        verify_existing=task["verify_existing"],
    )
    return {
        "chunk_index": row["chunk_index"],
        "commitment": {
            "chunk_index": row["chunk_index"],
            "record_offset": row["record_offset"],
            "record_count": len(records),
            "first_difference_descriptor_sha256": records[0][0],
            "last_difference_descriptor_sha256": records[-1][0],
            "records_sha256": records_hash,
            "chunk_sha256": artifact["content_hash"],
        },
        "chunk_sha256": artifact["content_hash"],
        "encoded_record_bytes": encoded_record_bytes,
    }


def _order_chunk_results(
    results: Sequence[Mapping[str, Any]],
    ranges: Sequence[Mapping[str, int]],
) -> list[dict[str, Any]]:
    ordered = [dict(row) for row in sorted(results, key=lambda row: row["chunk_index"])]
    if len(ordered) != len(ranges):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "chunk worker result count changed"
        )
    for index, (result, byte_range) in enumerate(zip(ordered, ranges)):
        commitment = result.get("commitment")
        if (
            result.get("chunk_index") != index
            or not isinstance(commitment, Mapping)
            or commitment.get("chunk_index") != index
            or commitment.get("record_offset") != byte_range["record_offset"]
            or commitment.get("record_count") != byte_range["record_count"]
            or result.get("chunk_sha256") != commitment.get("chunk_sha256")
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "out-of-order chunk worker results did not reassemble canonically"
            )
    return ordered


def _build_difference_artifacts(
    spec: Mapping[str, Any],
    *,
    difference_stream: Path,
    full_result: Mapping[str, Any],
    artifact_root: Path,
    upstream_hashes: Sequence[str],
    store: bool,
    verify_existing: bool,
    chunk_byte_ranges: Sequence[Mapping[str, int]] | None = None,
    chunk_workers: int | None = None,
) -> _BuiltDifference:
    spec_hash = stage_spec_hash(spec)
    limit = spec["artifact_plan"]["chunk_record_limit"]
    common_upstreams = [
        spec["upstream_all_ring_map"]["certificate_sha256"],
        spec["upstream_all_ring_map"]["clean_replay_sha256"],
        spec["upstream_base_dictionary"]["dictionary_sha256"],
        spec["upstream_R_only_extension"]["extension_sha256"],
        spec["upstream_R_only_extension"]["clean_replay_sha256"],
    ]
    raw_ranges = (
        list(chunk_byte_ranges)
        if chunk_byte_ranges is not None
        else _index_record_stream(difference_stream, limit)
    )
    ranges = _validate_chunk_byte_ranges(
        raw_ranges,
        stream_path=difference_stream,
        expected_record_count=full_result["difference_descriptor_count"],
        limit=limit,
    )
    tasks = [
        {
            "stream_path": str(difference_stream),
            "range": row,
            "spec_hash": spec_hash,
            "artifact_root": str(artifact_root),
            "common_upstreams": common_upstreams,
            "store": store,
            "verify_existing": verify_existing,
        }
        for row in ranges
    ]
    worker_count = min(
        chunk_workers or spec["execution"]["chunk_worker_count"],
        len(tasks),
        os.cpu_count() or 1,
    )
    if worker_count == 1:
        raw_results = [_build_chunk_from_fixed_range(task) for task in tasks]
    else:
        context = mp.get_context(spec["execution"]["process_start_method"])
        with context.Pool(processes=worker_count) as pool:
            raw_results = list(
                pool.imap_unordered(
                    _build_chunk_from_fixed_range,
                    tasks,
                    chunksize=1,
                )
            )
    ordered_results = _order_chunk_results(raw_results, ranges)
    commitments = [dict(row["commitment"]) for row in ordered_results]
    chunk_hashes = [row["chunk_sha256"] for row in ordered_results]
    offset = sum(row["record_count"] for row in commitments)
    total_record_json_bytes = (
        2
        + sum(int(row["encoded_record_bytes"]) for row in ordered_results)
        + max(0, offset - 1)
    )
    if (
        offset != full_result["difference_descriptor_count"]
        or len(commitments)
        != full_result["difference_chunk_count_at_registered_limit"]
        or commitments[0]["first_difference_descriptor_sha256"]
        != full_result["difference_first_descriptor_sha256"]
        or commitments[-1]["last_difference_descriptor_sha256"]
        != full_result["difference_last_descriptor_sha256"]
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "difference chunk partition changed"
        )
    extension_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS_REGISTERED,
        "descriptor_schema_id": residual.DESCRIPTOR_SCHEMA_ID,
        "descriptor_record_format": [
            "physical_source_descriptor_sha256",
            "canonical_descriptor_components",
        ],
        "live_registered_set_result": dict(full_result),
        "difference_record_count": offset,
        "difference_ordered_descriptor_hashes_sha256": full_result[
            "difference_ordered_descriptor_hashes_sha256"
        ],
        "difference_ordered_descriptor_records_sha256": full_result[
            "difference_ordered_descriptor_records_sha256"
        ],
        "difference_chunk_record_limit": limit,
        "difference_chunk_count": len(commitments),
        "difference_chunk_commitments": commitments,
        "difference_chunk_commitments_sha256": canonical_json_hash(commitments),
        "difference_chunk_sha256s_sha256": canonical_json_hash(chunk_hashes),
        "base_and_R_only_records_copied_or_rewritten": False,
        "chunks_store_only_exact_global_minus_late_union": True,
        "global_union_and_difference_selected_by_solution_coefficients": False,
        "Q_lift_particular_kernel_Kira_benchmark_consumed": False,
        "integration_or_scaleless_filter_applied": False,
        "claim_boundary_at_scratch_build": dict(spec["claim_boundary"]),
    }
    extension = make_artifact(
        artifact_type=EXTENSION_TYPE,
        spec_hash=spec_hash,
        payload=extension_payload,
        upstream_hashes=[*upstream_hashes, *chunk_hashes],
    )
    _store_or_verify(
        artifact_root,
        extension,
        store=store,
        verify_existing=verify_existing,
    )
    return _BuiltDifference(
        extension=extension,
        chunk_hashes=tuple(chunk_hashes),
        total_record_json_bytes=total_record_json_bytes,
    )


def run_scratch_full_scan(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    all_ring_artifact_root: str | Path = DEFAULT_ALL_RING_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    R_extension_artifact_root: str | Path = DEFAULT_R_EXTENSION_ARTIFACT_ROOT,
    workers: int | None = None,
    chunk_workers: int | None = None,
    _artifact_root: Path | None = None,
    _store_artifacts: bool = False,
    _verify_existing_artifacts: bool = False,
) -> dict[str, Any]:
    """Run the no-store full proof after the R-only promotion gate opens."""

    spec = load_stage_spec(spec_path)
    # This gate is deliberately before the all-ring scan.  While promotion is
    # pending, the public full entry point performs no scientific work at all.
    require_R_only_promotion(spec)
    inputs = _load_all_ring_scan_inputs(
        spec,
        all_ring_artifact_root=Path(all_ring_artifact_root),
        map_artifact_root=Path(map_artifact_root),
    )
    scan_spec = spec["coefficient_free_global_scan"]
    built: _BuiltDifference | None = None
    with tempfile.TemporaryDirectory(
        prefix="all-ring-physical-descriptor-extension-full-"
    ) as tmp:
        scratch = Path(tmp)
        channel_summaries, global_summary = _scan_global_union_to_scratch(
            spec,
            inputs,
            coordinate_indices=scan_spec["coordinate_indices"],
            stream_dir=scratch,
            workers=workers,
        )
        upstream = spec["upstream_all_ring_map"]
        if (
            global_summary["record_count"]
            != upstream["global_descriptor_union_count"]
            or global_summary["ordered_descriptor_hashes_sha256"]
            != upstream["global_descriptor_union_sha256"]
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "live coefficient-free all-ring global union changed"
            )
        # The global stream was fsync'ed by its writer.  Channel streams are no
        # longer needed and are removed before any late artifact is opened.
        channel_stream_bytes = sum(
            int(row["binary_stream_bytes"]) for row in channel_summaries
        )
        for row in channel_summaries:
            (scratch / row["stream_file_name"]).unlink()

        # This is the first call in the workflow allowed to open base/R-only.
        late = _open_late_inputs_after_global_freeze(
            spec,
            base_dictionary_artifact_root=Path(base_dictionary_artifact_root),
            R_extension_artifact_root=Path(R_extension_artifact_root),
        )
        late_stats = _LateUnionStats()
        limit = spec["artifact_plan"]["chunk_record_limit"]
        difference = _exact_stream_difference(
            scratch / global_summary["global_stream_file_name"],
            _iter_late_union(
                spec,
                late,
                base_dictionary_artifact_root=Path(
                    base_dictionary_artifact_root
                ),
                R_extension_artifact_root=Path(R_extension_artifact_root),
                stats=late_stats,
            ),
            scratch / "difference.records-bin",
            chunk_record_limit=limit,
        )
        if not late_stats.complete:
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "late union was not completely consumed"
            )
        full_result = {
            "global_descriptor_union_count": global_summary["record_count"],
            "global_descriptor_union_sha256": global_summary[
                "ordered_descriptor_hashes_sha256"
            ],
            "global_ordered_descriptor_records_sha256": global_summary[
                "ordered_descriptor_records_sha256"
            ],
            "late_input_union_count": late_stats.count,
            "late_input_union_sha256": late_stats.ordered_descriptor_hashes_sha256,
            "late_input_ordered_descriptor_records_sha256": (
                late_stats.ordered_descriptor_records_sha256
            ),
            "difference_descriptor_count": difference[
                "difference_descriptor_count"
            ],
            "difference_ordered_descriptor_hashes_sha256": difference[
                "difference_ordered_descriptor_hashes_sha256"
            ],
            "difference_ordered_descriptor_records_sha256": difference[
                "difference_ordered_descriptor_records_sha256"
            ],
            "difference_first_descriptor_sha256": difference[
                "difference_first_descriptor_sha256"
            ],
            "difference_last_descriptor_sha256": difference[
                "difference_last_descriptor_sha256"
            ],
            "difference_chunk_count_at_registered_limit": (
                difference["difference_descriptor_count"] + limit - 1
            )
            // limit,
            "global_equals_late_disjoint_union_difference": True,
            "late_input_is_live_proved_subset_of_global": True,
            "difference_is_live_proved_not_capacity_assumed": True,
            "base_or_R_only_records_copied_to_difference": False,
        }
        if (
            full_result["difference_first_descriptor_sha256"] is None
            or full_result["difference_last_descriptor_sha256"] is None
        ):
            raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
                "live difference is unexpectedly empty"
            )
        full_result["full_result_sha256"] = canonical_json_hash(full_result)
        if _artifact_root is not None:
            built = _build_difference_artifacts(
                spec,
                difference_stream=scratch / "difference.records-bin",
                full_result=full_result,
                artifact_root=_artifact_root,
                upstream_hashes=[*inputs.upstream_hashes, *late.upstream_hashes],
                store=_store_artifacts,
                verify_existing=_verify_existing_artifacts,
                chunk_byte_ranges=difference["difference_chunk_byte_ranges"],
                chunk_workers=chunk_workers,
            )
        resource = {
            "channel_stream_bytes": channel_stream_bytes,
            "global_stream_bytes": global_summary["binary_stream_bytes"],
            "difference_stream_bytes": difference[
                "difference_binary_stream_bytes"
            ],
            "phase_A_peak_scratch_bytes": (
                channel_stream_bytes + global_summary["binary_stream_bytes"]
            ),
            "phase_B_peak_scratch_bytes": (
                global_summary["binary_stream_bytes"]
                + difference["difference_binary_stream_bytes"]
            ),
        }
    registered = spec["registered_full_result"]
    if registered is not None and canonical_json_bytes(full_result) != canonical_json_bytes(
        registered
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "live full result differs from registered commitment"
        )
    payload = {
        "stage_id": STAGE_ID,
        "worker_count": min(
            workers or spec["execution"]["channel_worker_count"],
            12,
            os.cpu_count() or 1,
        ),
        "all_12_channel_streams_rebuilt_before_late_inputs": True,
        "global_union_fsync_frozen_before_late_inputs": True,
        "base_and_R_only_artifacts_opened_only_after_global_freeze": True,
        "full_result": full_result,
        "resource_record": resource,
        "Q_lift_particular_kernel_Kira_known_answer_open_count": 0,
        "formal_CAS_written": _store_artifacts,
    }
    if built is not None:
        payload["artifact_result"] = {
            "extension_sha256": built.extension["content_hash"],
            "chunk_count": len(built.chunk_hashes),
            "ordered_chunk_sha256s_sha256": canonical_json_hash(
                list(built.chunk_hashes)
            ),
            "total_record_json_bytes": built.total_record_json_bytes,
            "artifacts_stored": _store_artifacts,
            "existing_artifacts_strictly_verified": _verify_existing_artifacts,
            "chunk_worker_count": min(
                chunk_workers or spec["execution"]["chunk_worker_count"],
                len(built.chunk_hashes),
                os.cpu_count() or 1,
            ),
        }
    payload["scratch_full_sha256"] = canonical_json_hash(payload)
    return payload


def replay_full_basis_all_ring_physical_descriptor_dictionary_extension(
    extension_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    all_ring_artifact_root: str | Path = DEFAULT_ALL_RING_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    R_extension_artifact_root: str | Path = DEFAULT_R_EXTENSION_ARTIFACT_ROOT,
    workers: int | None = None,
    chunk_workers: int | None = None,
) -> dict[str, Any]:
    extension_sha256 = _require_hash(extension_sha256, "all-ring extension")
    output = Path(artifact_root).resolve(strict=True)
    result = run_scratch_full_scan(
        spec_path=spec_path,
        all_ring_artifact_root=all_ring_artifact_root,
        map_artifact_root=map_artifact_root,
        base_dictionary_artifact_root=base_dictionary_artifact_root,
        R_extension_artifact_root=R_extension_artifact_root,
        workers=workers,
        chunk_workers=chunk_workers,
        _artifact_root=output,
        _verify_existing_artifacts=True,
    )
    artifact_result = result.get("artifact_result")
    if (
        not isinstance(artifact_result, Mapping)
        or artifact_result.get("extension_sha256") != extension_sha256
        or artifact_result.get("chunk_count") != 1099
        or artifact_result.get("existing_artifacts_strictly_verified") is not True
    ):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "requested extension differs from strict live replay"
        )
    spec = load_stage_spec(spec_path)
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS_REGISTERED,
        "extension_sha256": extension_sha256,
        "all_12_channel_descriptor_streams_rebuilt": True,
        "all_44070156_structural_atoms_retranscribed": True,
        "global_20983712_descriptor_union_rebuilt": True,
        "global_union_frozen_before_late_inputs_reproved": True,
        "all_389_base_chunks_replayed": True,
        "all_339_R_only_extension_chunks_replayed": True,
        "late_union_strict_subset_of_global_reproved": True,
        "exact_18005834_difference_reproved": True,
        "all_1099_difference_chunks_rebuilt_byte_identical": True,
        "base_or_R_only_descriptor_record_copy_count": 0,
        "Q_lift_particular_kernel_Kira_benchmark_open_count": 0,
        "integration_or_scaleless_filter_applied": False,
        "scientific_full_numerator_certificate": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=clean_payload,
        upstream_hashes=[extension_sha256],
    )
    _atomic_store(output, clean)
    return {
        "ok": True,
        "status": STATUS_REGISTERED,
        "extension_sha256": extension_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "difference_descriptor_count": result["full_result"][
            "difference_descriptor_count"
        ],
        "chunk_count": artifact_result["chunk_count"],
        "strict_replay_complete": True,
        "scientific_full_numerator_certificate": False,
    }


def build_full_basis_all_ring_physical_descriptor_dictionary_extension(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    all_ring_artifact_root: str | Path = DEFAULT_ALL_RING_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    R_extension_artifact_root: str | Path = DEFAULT_R_EXTENSION_ARTIFACT_ROOT,
    workers: int | None = None,
    chunk_workers: int | None = None,
    clean_replay: bool = True,
) -> dict[str, Any]:
    """Create the difference CAS and immediately perform a full strict replay."""

    output = Path(artifact_root).resolve(strict=False)
    output.mkdir(parents=True, exist_ok=True)
    result = run_scratch_full_scan(
        spec_path=spec_path,
        all_ring_artifact_root=all_ring_artifact_root,
        map_artifact_root=map_artifact_root,
        base_dictionary_artifact_root=base_dictionary_artifact_root,
        R_extension_artifact_root=R_extension_artifact_root,
        workers=workers,
        chunk_workers=chunk_workers,
        _artifact_root=output,
        _store_artifacts=True,
    )
    artifact_result = result.get("artifact_result")
    if not isinstance(artifact_result, Mapping):
        raise FullBasisAllRingPhysicalDescriptorDictionaryExtensionError(
            "build omitted its artifact result"
        )
    replay = None
    if clean_replay:
        replay = replay_full_basis_all_ring_physical_descriptor_dictionary_extension(
            artifact_result["extension_sha256"],
            spec_path=spec_path,
            artifact_root=output,
            all_ring_artifact_root=all_ring_artifact_root,
            map_artifact_root=map_artifact_root,
            base_dictionary_artifact_root=base_dictionary_artifact_root,
            R_extension_artifact_root=R_extension_artifact_root,
            workers=workers,
            chunk_workers=chunk_workers,
        )
    return {
        "ok": True,
        "status": STATUS_REGISTERED,
        "extension_sha256": artifact_result["extension_sha256"],
        "clean_replay_sha256": (
            replay["clean_replay_sha256"] if replay is not None else None
        ),
        "difference_descriptor_count": result["full_result"][
            "difference_descriptor_count"
        ],
        "chunk_count": artifact_result["chunk_count"],
        "ordered_chunk_sha256s_sha256": artifact_result[
            "ordered_chunk_sha256s_sha256"
        ],
        "total_record_json_bytes": artifact_result["total_record_json_bytes"],
        "strict_replay_complete": replay is not None,
        "formal_promotion_performed": False,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "CHUNK_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EXTENSION_TYPE",
    "FullBasisAllRingPhysicalDescriptorDictionaryExtensionError",
    "STATUS_PENDING",
    "STATUS_REGISTERED",
    "STATUS_READY",
    "build_full_basis_all_ring_physical_descriptor_dictionary_extension",
    "load_stage_spec",
    "require_R_only_promotion",
    "replay_full_basis_all_ring_physical_descriptor_dictionary_extension",
    "run_pilot",
    "run_scratch_full_scan",
    "stage_spec_hash",
    "validate_stage_spec",
]
