"""Promote exact affine-particular support after complete dictionary coverage.

The exact affine intercept and slope are transcribed in full before either
descriptor dictionary is opened.  The frozen base and its create-once
all-orbit extension are then replayed record by record.  Support chunks are
created only after all 728 dictionary chunks have passed exact component-hash,
ordering, disjointness, and particular-union coverage checks.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Iterable, Iterator, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from . import full_basis_affine_particular_support as blocker
from . import (
    full_basis_all_orbit_physical_descriptor_dictionary_extension as extension,
)
from . import full_basis_regular_integrand_map as regular_map
from . import full_basis_residual_support_classification as residual


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/full_basis_affine_particular_support_promotion_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/full-basis-affine-particular-support-promotion"
)
DEFAULT_MAP_ARTIFACT_ROOT = regular_map.DEFAULT_ARTIFACT_ROOT
DEFAULT_QDS_ARTIFACT_ROOT = blocker.DEFAULT_QDS_ARTIFACT_ROOT
DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT = residual.DEFAULT_ARTIFACT_ROOT
DEFAULT_EXTENSION_ARTIFACT_ROOT = extension.DEFAULT_ARTIFACT_ROOT
DEFAULT_BLOCKER_ARTIFACT_ROOT = blocker.DEFAULT_ARTIFACT_ROOT

STAGE_ID = "5pt-full-basis-affine-particular-support-promotion-v1"
STATUS = "FULL_BASIS_AFFINE_PARTICULAR_SUPPORT_PROMOTED"
CATEGORY_CHUNK_TYPE = "FullBasisAffineParticularCategorySupportChunk"
AGGREGATE_CHUNK_TYPE = "FullBasisAffineParticularAggregateSupportChunk"
CATEGORY_SUPPORT_TYPE = "FullBasisAffineParticularCategorySupport"
AGGREGATE_SUPPORT_TYPE = "FullBasisAffineParticularAggregateSupport"
VECTOR_SUPPORT_TYPE = "FullBasisAffineParticularVectorSupport"
CERTIFICATE_TYPE = "FullBasisAffineParticularSupportPromotion"
CLEAN_REPLAY_TYPE = "FullBasisAffineParticularSupportPromotionCleanReplay"

VECTOR_KINDS = ("AFFINE_INTERCEPT", "AFFINE_SLOPE")
SUPPORT_KINDS = ("CATEGORY_EXPANDED", "AGGREGATE")
STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")


class FullBasisAffineParticularSupportPromotionError(ValueError):
    """A frozen input, exact support, dictionary proof, or CAS record changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAffineParticularSupportPromotionError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAffineParticularSupportPromotionError(
            f"{label} must be an array"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAffineParticularSupportPromotionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise FullBasisAffineParticularSupportPromotionError(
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
        raise FullBasisAffineParticularSupportPromotionError(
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


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_regular_map",
            "upstream_Q_Dspin_lift",
            "upstream_base_dictionary",
            "upstream_dictionary_extension",
            "upstream_blocker_evidence",
            "affine_vectors",
            "physical_descriptor_contract",
            "registered_live_transcription",
            "combined_dictionary_coverage",
            "artifact_plan",
            "promotion_proofs",
            "claim_boundary",
        },
        "affine support-promotion StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "exact_affine_intercept_slope_physical_support_promotion_after_base_plus_extension_coverage"
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "StageSpec identity changed"
        )

    pins = _mapping(spec["source_pins"], "source pins")
    for prefix in (
        "module",
        "script",
        "artifact_dag",
        "residual_classifier",
        "regular_map",
        "particular_support",
        "dictionary_extension",
    ):
        if _source_sha256(pins[f"{prefix}_path"]) != pins[f"{prefix}_sha256"]:
            raise FullBasisAffineParticularSupportPromotionError(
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
        raise FullBasisAffineParticularSupportPromotionError(
            f"forbidden production import opened: {sorted(opened)}"
        )

    evidence = _mapping(spec["upstream_blocker_evidence"], "blocker evidence")
    particular_spec_path = ROOT / evidence["stage_spec_path"]
    particular_spec = blocker.load_stage_spec(particular_spec_path)
    if (
        _sha256_file(particular_spec_path) != evidence["stage_spec_raw_sha256"]
        or blocker.stage_spec_hash(particular_spec) != evidence["stage_spec_sha256"]
        or spec["upstream_regular_map"] != particular_spec["upstream_regular_map"]
        or spec["upstream_Q_Dspin_lift"]
        != particular_spec["upstream_Q_Dspin_lift"]
        or spec["affine_vectors"] != particular_spec["affine_vectors"]
        or spec["registered_live_transcription"]
        != particular_spec["registered_live_transcription"]
        or evidence["blocker_sha256"]
        != "1961eb645e024d41a23f318e83cb2f958e873d939b6488616ebfd672193c4a3c"
        or evidence["base_covered_count"] != 585_880
        or evidence["base_missing_count"] != 323_637
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "frozen particular transcription/blocker contract changed"
        )

    base = _mapping(spec["upstream_base_dictionary"], "base dictionary")
    base_spec_path = ROOT / base["stage_spec_path"]
    base_spec = residual.load_stage_spec(base_spec_path)
    if (
        _sha256_file(base_spec_path) != base["stage_spec_raw_sha256"]
        or residual.stage_spec_hash(base_spec) != base["stage_spec_sha256"]
        or base["dictionary_sha256"]
        != "d1bec8584a866250309ce031cdaa7cc6363ea12ad026dc95f346df0d8e6c1c8e"
        or base["descriptor_count"] != 1_591_610
        or base["ordered_chunk_count"] != 389
        or base["ordered_descriptor_hashes_sha256"]
        != "72827ef3fa9b4f76089c26b661bedf07de68e4bbe205d01fe72e8e5ba67eb325"
        or base["base_dictionary_records_must_not_be_copied_modified_or_rewritten"]
        is not True
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "frozen base dictionary contract changed"
        )

    ext = _mapping(spec["upstream_dictionary_extension"], "dictionary extension")
    ext_spec_path = ROOT / ext["stage_spec_path"]
    ext_spec = extension.load_stage_spec(ext_spec_path)
    if (
        _sha256_file(ext_spec_path) != ext["stage_spec_raw_sha256"]
        or extension.stage_spec_hash(ext_spec) != ext["stage_spec_sha256"]
        or ext["extension_sha256"]
        != "6d470b3147ac75663529b73bd4b8fb5099bedd2fdfd0296d7ecd0d9eab4c8947"
        or ext["clean_replay_sha256"]
        != "12b35cd9c0b8af287d9bff599a534c1591592e053fd3afc5c0d23b1dfd53b09d"
        or ext["descriptor_count"] != 1_386_268
        or ext["ordered_chunk_count"] != 339
        or ext["ordered_descriptor_hashes_sha256"]
        != "1ade5607e3c4a07659aeb2e6e79919ed7c7f3a22706a8ea9d8d8b21da024b46e"
        or ext["base_dictionary_records_must_not_be_copied_modified_or_rewritten"]
        is not True
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "frozen dictionary extension contract changed"
        )

    descriptor = _mapping(
        spec["physical_descriptor_contract"], "physical descriptor contract"
    )
    if (
        descriptor["schema_id"] != residual.DESCRIPTOR_SCHEMA_ID
        or descriptor["component_format"]
        != list(residual.DESCRIPTOR_COMPONENT_FORMAT)
        or descriptor["category_expanded_support_record_format"]
        != [
            "category_index",
            "physical_source_descriptor_sha256",
            "reduced_numerator",
            "positive_denominator",
        ]
        or descriptor["aggregate_support_record_format"]
        != [
            "physical_source_descriptor_sha256",
            "reduced_numerator",
            "positive_denominator",
        ]
        or any(
            descriptor[key] is not True
            for key in (
                "category_expanded_records_are_preserved",
                "cross_category_coefficients_are_aggregated_as_exact_rationals",
                "exact_cross_category_zeros_are_removed_only_from_aggregate_support",
                "formal_zero_tree_support_is_retained",
            )
        )
        or descriptor["integration_or_scaleless_quotient_applied"] is not False
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "physical support record contract changed"
        )

    coverage = _mapping(spec["combined_dictionary_coverage"], "coverage")
    expected_coverage = {
        "scan_order": "live_transcription_then_base_root_and_389_chunks_then_extension_root_clean_and_339_chunks",
        "base_descriptor_count": 1_591_610,
        "base_ordered_descriptor_hashes_sha256": "72827ef3fa9b4f76089c26b661bedf07de68e4bbe205d01fe72e8e5ba67eb325",
        "extension_descriptor_count": 1_386_268,
        "extension_ordered_descriptor_hashes_sha256": "1ade5607e3c4a07659aeb2e6e79919ed7c7f3a22706a8ea9d8d8b21da024b46e",
        "combined_descriptor_count": 2_977_878,
        "combined_ordered_descriptor_hashes_sha256": "d8962a60c4c99c72c222c961a96f50cd0d88c376b33847dc877a9c12947f7e5a",
        "base_intersection_extension_count": 0,
        "output_descriptor_union_count": 909_517,
        "output_descriptor_union_sha256": "13aa9f2ee0f4f18595068dab9dfedf8c58af380a96fdeac336397d7d3026f9e5",
        "base_covered_output_descriptor_count": 585_880,
        "base_covered_output_descriptor_sha256": "e9444e407e039ff08b704fc73a3038fba87efbf8a561936d27be397b1914eabf",
        "extension_covered_output_descriptor_count": 323_637,
        "extension_covered_output_descriptor_sha256": "0efd0a9dce6c71d94d6f292051955b0e82949c2a7e6a190a8c265b8bf76cefbc",
        "missing_after_base_plus_extension_count": 0,
        "every_record_digest_recomputed_from_exact_six_components": True,
        "no_descriptor_digest_collision_or_duplicate": True,
        "base_and_extension_strictly_disjoint": True,
        "all_728_dictionary_chunks_replayed": True,
    }
    if dict(coverage) != expected_coverage:
        raise FullBasisAffineParticularSupportPromotionError(
            "combined dictionary coverage contract changed"
        )

    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if dict(plan) != {
        "category_chunk_type": CATEGORY_CHUNK_TYPE,
        "aggregate_chunk_type": AGGREGATE_CHUNK_TYPE,
        "category_support_type": CATEGORY_SUPPORT_TYPE,
        "aggregate_support_type": AGGREGATE_SUPPORT_TYPE,
        "vector_support_type": VECTOR_SUPPORT_TYPE,
        "certificate_type": CERTIFICATE_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "chunk_record_limit": 16_384,
        "expected_family_chunk_counts": {
            "AFFINE_INTERCEPT": {
                "CATEGORY_EXPANDED": 56,
                "AGGREGATE": 56,
            },
            "AFFINE_SLOPE": {
                "CATEGORY_EXPANDED": 28,
                "AGGREGATE": 28,
            },
        },
        "expected_total_chunk_count": 168,
        "support_chunks_store_no_descriptor_components": True,
        "all_168_chunks_written_before_any_support_root": True,
        "support_root_count": 4,
        "support_roots_bind_only_corresponding_chunks_and_dictionary_commitments": True,
        "vector_root_count": 2,
        "vector_roots_written_after_all_four_support_roots": True,
        "certificate_written_after_both_vector_roots": True,
        "clean_replay_written_only_after_full_rebuild": True,
        "content_addressed_create_once": True,
    }:
        raise FullBasisAffineParticularSupportPromotionError(
            "artifact topology changed"
        )
    proofs = _mapping(spec["promotion_proofs"], "promotion proofs")
    if not proofs or any(value is not True for value in proofs.values()):
        raise FullBasisAffineParticularSupportPromotionError(
            "promotion proof obligations changed"
        )
    claim = _mapping(spec["claim_boundary"], "claim boundary")
    true_claims = {
        "exact_affine_intercept_and_slope_transcribed",
        "base_plus_extension_descriptor_coverage_complete",
        "category_expanded_support_chunks_promoted",
        "aggregate_support_chunks_promoted",
        "vector_support_roots_promoted",
        "particular_support_certificate_promoted",
        "clean_replay_artifact_promoted",
        "formal_zero_tree_support_retained",
    }
    false_claims = set(claim) - {"status"} - true_claims
    if (
        claim["status"] != STATUS
        or any(claim[key] is not True for key in true_claims)
        or any(claim[key] is not False for key in false_claims)
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "claim boundary changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAffineParticularSupportPromotionError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


def _strict_artifact(
    root: Path,
    artifact_type: str,
    content_hash: str,
    spec_hash: str,
) -> dict[str, Any]:
    artifact = read_artifact(
        _cas_path(root, artifact_type, content_hash),
        expected_content_hash=content_hash,
    )
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
    if artifact["artifact_type"] != artifact_type or artifact["spec_hash"] != spec_hash:
        raise FullBasisAffineParticularSupportPromotionError(
            f"foreign {artifact_type} artifact"
        )
    return artifact


def _ordered_hashes_hash(values: Iterable[bytes]) -> str:
    hasher = sha256()
    hasher.update(b"[")
    first = True
    for value in sorted(values):
        if not first:
            hasher.update(b",")
        hasher.update(b'"' + value.hex().encode("ascii") + b'"')
        first = False
    hasher.update(b"]")
    return hasher.hexdigest()


def _append_canonical_array_value(
    hasher: Any, value: Any, *, first: bool
) -> bool:
    if not first:
        hasher.update(b",")
    hasher.update(canonical_json_bytes(value))
    return False


def _validate_descriptor_record(raw_record: Any, label: str) -> tuple[bytes, str]:
    if not isinstance(raw_record, list) or len(raw_record) != 2:
        raise FullBasisAffineParticularSupportPromotionError(
            f"{label} descriptor record width changed"
        )
    digest_hex = _require_hash(raw_record[0], f"{label} descriptor")
    components = raw_record[1]
    if not isinstance(components, list) or len(components) != 6:
        raise FullBasisAffineParticularSupportPromotionError(
            f"{label} descriptor must contain the exact six components"
        )
    residual._validate_physical_descriptor_components(components)
    recomputed = sha256(
        canonical_json_bytes([residual.DESCRIPTOR_SCHEMA_ID, components])
    ).hexdigest()
    if recomputed != digest_hex:
        raise FullBasisAffineParticularSupportPromotionError(
            f"{label} descriptor digest/preimage mismatch"
        )
    return bytes.fromhex(digest_hex), digest_hex


@dataclass(frozen=True, slots=True)
class _DictionaryCoverage:
    payload: dict[str, Any]
    base_chunk_hashes: tuple[str, ...]
    extension_chunk_hashes: tuple[str, ...]


def _scan_combined_dictionary_coverage(
    spec: Mapping[str, Any],
    *,
    base_root: Path,
    extension_root: Path,
    transcription: blocker._Transcription,
) -> _DictionaryCoverage:
    """Replay base then extension, after the caller froze both live supports."""

    base_spec = spec["upstream_base_dictionary"]
    base_artifact = _strict_artifact(
        base_root,
        base_spec["dictionary_type"],
        base_spec["dictionary_sha256"],
        base_spec["stage_spec_sha256"],
    )
    base_payload = _mapping(base_artifact["payload"], "base dictionary")
    base_commitments = list(
        _sequence(base_payload["ordered_chunk_commitments"], "base commitments")
    )
    if (
        base_payload.get("status") != residual.STATUS
        or base_payload.get("descriptor_schema_id") != residual.DESCRIPTOR_SCHEMA_ID
        or base_payload.get("canonical_descriptor_component_format")
        != list(residual.DESCRIPTOR_COMPONENT_FORMAT)
        or base_payload.get("physical_source_descriptor_count")
        != base_spec["descriptor_count"]
        or base_payload.get("ordered_chunk_count") != base_spec["ordered_chunk_count"]
        or base_payload.get("ordered_chunk_record_limit")
        != base_spec["ordered_chunk_record_limit"]
        or len(base_commitments) != base_spec["ordered_chunk_count"]
        or canonical_json_hash(base_commitments)
        != base_spec["ordered_chunk_commitments_sha256"]
        or base_payload.get("all_descriptor_hashes_bind_schema_and_components")
        is not True
        or base_payload.get("integration_or_scaleless_quotient_applied") is not False
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "base dictionary root changed"
        )

    particular_union = (
        transcription.descriptor_sets[0] | transcription.descriptor_sets[1]
    )
    missing = set(particular_union)
    base_covered: set[bytes] = set()
    extension_covered: set[bytes] = set()
    all_seen: set[bytes] = set()
    base_chunk_hashes: list[str] = []
    base_digest_hasher = sha256()
    base_digest_hasher.update(b"[")
    base_digest_first = True
    base_offset = 0
    base_previous: str | None = None
    for chunk_index, raw_commitment in enumerate(base_commitments):
        commitment = _mapping(raw_commitment, "base chunk commitment")
        chunk_hash = _require_hash(commitment["chunk_sha256"], "base chunk")
        chunk = _strict_artifact(
            base_root,
            base_spec["chunk_type"],
            chunk_hash,
            base_spec["stage_spec_sha256"],
        )
        chunk_payload = _mapping(chunk["payload"], "base chunk")
        records = list(_sequence(chunk_payload["records"], "base records"))
        first_digest: str | None = None
        last_digest: str | None = None
        for raw_record in records:
            digest, digest_hex = _validate_descriptor_record(raw_record, "base")
            if base_previous is not None and digest_hex <= base_previous:
                raise FullBasisAffineParticularSupportPromotionError(
                    "base descriptor ordering or uniqueness changed"
                )
            if digest in all_seen:
                raise FullBasisAffineParticularSupportPromotionError(
                    "base descriptor digest collision or duplicate"
                )
            base_previous = digest_hex
            first_digest = first_digest or digest_hex
            last_digest = digest_hex
            all_seen.add(digest)
            if digest in particular_union:
                base_covered.add(digest)
                missing.discard(digest)
            if not base_digest_first:
                base_digest_hasher.update(b",")
            base_digest_hasher.update(b'"' + digest_hex.encode("ascii") + b'"')
            base_digest_first = False
        if not records or first_digest is None or last_digest is None:
            raise FullBasisAffineParticularSupportPromotionError(
                "empty base dictionary chunk"
            )
        if (
            chunk["upstream_hashes"]
            != [spec["upstream_regular_map"]["certificate_sha256"]]
            or commitment.get("chunk_index") != chunk_index
            or commitment.get("record_offset") != base_offset
            or commitment.get("record_count") != len(records)
            or commitment.get("records_sha256") != canonical_json_hash(records)
            or commitment.get("first_physical_source_descriptor_sha256")
            != first_digest
            or commitment.get("last_physical_source_descriptor_sha256")
            != last_digest
            or chunk_payload.get("chunk_index") != chunk_index
            or chunk_payload.get("record_offset") != base_offset
            or chunk_payload.get("record_count") != len(records)
            or chunk_payload.get("records_sha256") != canonical_json_hash(records)
            or chunk_payload.get("first_physical_source_descriptor_sha256")
            != first_digest
            or chunk_payload.get("last_physical_source_descriptor_sha256")
            != last_digest
            or chunk_payload.get("descriptor_schema_id")
            != residual.DESCRIPTOR_SCHEMA_ID
        ):
            raise FullBasisAffineParticularSupportPromotionError(
                "base chunk partition, commitment, or lineage changed"
            )
        base_offset += len(records)
        base_chunk_hashes.append(chunk_hash)
    base_digest_hasher.update(b"]")
    expected_base_upstreams = sorted(
        {
            spec["upstream_regular_map"]["certificate_sha256"],
            *base_chunk_hashes,
        }
    )
    if (
        base_offset != base_spec["descriptor_count"]
        or len(all_seen) != base_offset
        or base_digest_hasher.hexdigest()
        != base_spec["ordered_descriptor_hashes_sha256"]
        or base_artifact["upstream_hashes"] != expected_base_upstreams
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "complete base dictionary replay changed"
        )

    # The extension root, clean replay, and chunks are deliberately not opened
    # until the base root and all 389 base chunks have finished replaying.
    ext_spec = spec["upstream_dictionary_extension"]
    ext_artifact = _strict_artifact(
        extension_root,
        ext_spec["extension_type"],
        ext_spec["extension_sha256"],
        ext_spec["stage_spec_sha256"],
    )
    ext_payload = _mapping(ext_artifact["payload"], "dictionary extension")
    ext_commitments = list(
        _sequence(
            ext_payload["new_ordered_chunk_commitments"],
            "extension commitments",
        )
    )
    clean = _strict_artifact(
        extension_root,
        ext_spec["clean_replay_type"],
        ext_spec["clean_replay_sha256"],
        ext_spec["stage_spec_sha256"],
    )
    if (
        ext_payload.get("status") != extension.STATUS
        or ext_payload.get("descriptor_schema_id") != residual.DESCRIPTOR_SCHEMA_ID
        or ext_payload.get("canonical_descriptor_component_format")
        != list(residual.DESCRIPTOR_COMPONENT_FORMAT)
        or ext_payload.get("new_descriptor_record_count")
        != ext_spec["descriptor_count"]
        or ext_payload.get("new_ordered_descriptor_hashes_sha256")
        != ext_spec["ordered_descriptor_hashes_sha256"]
        or ext_payload.get("new_ordered_descriptor_records_sha256")
        != ext_spec["ordered_descriptor_records_sha256"]
        or ext_payload.get("new_ordered_chunk_count")
        != ext_spec["ordered_chunk_count"]
        or ext_payload.get("new_ordered_chunk_record_limit")
        != ext_spec["ordered_chunk_record_limit"]
        or len(ext_commitments) != ext_spec["ordered_chunk_count"]
        or canonical_json_hash(ext_commitments)
        != ext_spec["ordered_chunk_commitments_sha256"]
        or ext_payload.get("base_dictionary_records_copied_modified_or_rewritten")
        is not False
        or ext_payload.get("integration_or_scaleless_rule_consumed") is not False
        or clean["payload"].get("extension_sha256") != ext_spec["extension_sha256"]
        or clean["payload"].get("all_389_base_dictionary_chunks_replayed")
        is not True
        or clean["payload"].get(
            "all_339_new_descriptor_chunks_rebuilt_byte_identical"
        )
        is not True
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "dictionary extension root or clean replay changed"
        )

    extension_chunk_hashes: list[str] = []
    ext_digest_hasher = sha256()
    ext_digest_hasher.update(b"[")
    ext_digest_first = True
    ext_records_hasher = sha256()
    ext_records_hasher.update(b"[")
    ext_records_first = True
    ext_offset = 0
    ext_previous: str | None = None
    for chunk_index, raw_commitment in enumerate(ext_commitments):
        commitment = _mapping(raw_commitment, "extension chunk commitment")
        chunk_hash = _require_hash(commitment["chunk_sha256"], "extension chunk")
        chunk = _strict_artifact(
            extension_root,
            ext_spec["chunk_type"],
            chunk_hash,
            ext_spec["stage_spec_sha256"],
        )
        chunk_payload = _mapping(chunk["payload"], "extension chunk")
        records = list(_sequence(chunk_payload["records"], "extension records"))
        first_digest: str | None = None
        last_digest: str | None = None
        for raw_record in records:
            digest, digest_hex = _validate_descriptor_record(raw_record, "extension")
            if ext_previous is not None and digest_hex <= ext_previous:
                raise FullBasisAffineParticularSupportPromotionError(
                    "extension descriptor ordering or uniqueness changed"
                )
            if digest in all_seen:
                raise FullBasisAffineParticularSupportPromotionError(
                    "base/extension intersection or descriptor digest collision"
                )
            ext_previous = digest_hex
            first_digest = first_digest or digest_hex
            last_digest = digest_hex
            all_seen.add(digest)
            if digest in particular_union:
                extension_covered.add(digest)
                missing.discard(digest)
            if not ext_digest_first:
                ext_digest_hasher.update(b",")
            ext_digest_hasher.update(b'"' + digest_hex.encode("ascii") + b'"')
            ext_digest_first = False
            ext_records_first = _append_canonical_array_value(
                ext_records_hasher, raw_record, first=ext_records_first
            )
        if not records or first_digest is None or last_digest is None:
            raise FullBasisAffineParticularSupportPromotionError(
                "empty extension dictionary chunk"
            )
        if (
            chunk["upstream_hashes"]
            != sorted(
                {
                    spec["upstream_regular_map"]["certificate_sha256"],
                    base_spec["dictionary_sha256"],
                }
            )
            or commitment.get("chunk_index") != chunk_index
            or commitment.get("record_offset") != ext_offset
            or commitment.get("record_count") != len(records)
            or commitment.get("records_sha256") != canonical_json_hash(records)
            or commitment.get("first_new_descriptor_sha256") != first_digest
            or commitment.get("last_new_descriptor_sha256") != last_digest
            or chunk_payload.get("chunk_index") != chunk_index
            or chunk_payload.get("record_offset") != ext_offset
            or chunk_payload.get("record_count") != len(records)
            or chunk_payload.get("records_sha256") != canonical_json_hash(records)
            or chunk_payload.get("first_new_descriptor_sha256") != first_digest
            or chunk_payload.get("last_new_descriptor_sha256") != last_digest
            or chunk_payload.get("descriptor_schema_id")
            != residual.DESCRIPTOR_SCHEMA_ID
            or chunk_payload.get("base_descriptor_record_duplicated") is not False
        ):
            raise FullBasisAffineParticularSupportPromotionError(
                "extension chunk partition, commitment, or lineage changed"
            )
        ext_offset += len(records)
        extension_chunk_hashes.append(chunk_hash)
    ext_digest_hasher.update(b"]")
    ext_records_hasher.update(b"]")

    map_upstreams = [
        spec["upstream_regular_map"][key]
        for key in (
            "graph_inventory_sha256",
            "orbit_inventory_sha256",
            "support_inventory_sha256",
            "certificate_sha256",
            "clean_replay_sha256",
        )
    ]
    expected_extension_upstreams = sorted(
        {
            *map_upstreams,
            base_spec["dictionary_sha256"],
            *base_chunk_hashes,
            spec["upstream_blocker_evidence"]["blocker_sha256"],
            *extension_chunk_hashes,
        }
    )
    expected_clean_upstreams = sorted(
        {
            ext_spec["extension_sha256"],
            spec["upstream_regular_map"]["certificate_sha256"],
            base_spec["dictionary_sha256"],
            spec["upstream_blocker_evidence"]["blocker_sha256"],
            *extension_chunk_hashes,
        }
    )
    if (
        ext_offset != ext_spec["descriptor_count"]
        or len(all_seen) != base_offset + ext_offset
        or ext_digest_hasher.hexdigest()
        != ext_spec["ordered_descriptor_hashes_sha256"]
        or ext_records_hasher.hexdigest()
        != ext_spec["ordered_descriptor_records_sha256"]
        or ext_artifact["upstream_hashes"] != expected_extension_upstreams
        or clean["upstream_hashes"] != expected_clean_upstreams
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "complete extension dictionary replay changed"
        )

    combined_hash = _ordered_hashes_hash(all_seen)
    output_hash = _ordered_hashes_hash(particular_union)
    base_covered_hash = _ordered_hashes_hash(base_covered)
    extension_covered_hash = _ordered_hashes_hash(extension_covered)
    registered = spec["combined_dictionary_coverage"]
    if (
        len(all_seen) != registered["combined_descriptor_count"]
        or combined_hash != registered["combined_ordered_descriptor_hashes_sha256"]
        or len(particular_union) != registered["output_descriptor_union_count"]
        or output_hash != registered["output_descriptor_union_sha256"]
        or len(base_covered)
        != registered["base_covered_output_descriptor_count"]
        or base_covered_hash
        != registered["base_covered_output_descriptor_sha256"]
        or len(extension_covered)
        != registered["extension_covered_output_descriptor_count"]
        or extension_covered_hash
        != registered["extension_covered_output_descriptor_sha256"]
        or missing
        or base_covered & extension_covered
        or base_covered | extension_covered != particular_union
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "particular support is not exactly covered by base plus extension"
        )

    per_vector: dict[str, Any] = {}
    for vector_kind, vector_set in zip(VECTOR_KINDS, transcription.descriptor_sets):
        vector_base = vector_set & base_covered
        vector_extension = vector_set & extension_covered
        vector_missing = vector_set - vector_base - vector_extension
        per_vector[vector_kind] = {
            "output_descriptor_count": len(vector_set),
            "output_descriptor_sha256": _ordered_hashes_hash(vector_set),
            "base_covered_count": len(vector_base),
            "base_covered_sha256": _ordered_hashes_hash(vector_base),
            "extension_covered_count": len(vector_extension),
            "extension_covered_sha256": _ordered_hashes_hash(vector_extension),
            "missing_after_base_plus_extension_count": len(vector_missing),
            "fully_covered": not vector_missing,
        }
        if vector_missing:
            raise FullBasisAffineParticularSupportPromotionError(
                f"{vector_kind} dictionary coverage is incomplete"
            )

    payload = {
        "scan_order": registered["scan_order"],
        "live_transcription_completed_before_any_dictionary_artifact_open": True,
        "base_dictionary_sha256": base_spec["dictionary_sha256"],
        "base_descriptor_count": base_offset,
        "base_ordered_descriptor_hashes_sha256": base_digest_hasher.hexdigest(),
        "base_ordered_chunk_count": len(base_chunk_hashes),
        "base_ordered_chunk_sha256s_sha256": canonical_json_hash(base_chunk_hashes),
        "extension_sha256": ext_spec["extension_sha256"],
        "extension_clean_replay_sha256": ext_spec["clean_replay_sha256"],
        "extension_descriptor_count": ext_offset,
        "extension_ordered_descriptor_hashes_sha256": ext_digest_hasher.hexdigest(),
        "extension_ordered_descriptor_records_sha256": ext_records_hasher.hexdigest(),
        "extension_ordered_chunk_count": len(extension_chunk_hashes),
        "extension_ordered_chunk_sha256s_sha256": canonical_json_hash(
            extension_chunk_hashes
        ),
        "combined_descriptor_count": len(all_seen),
        "combined_ordered_descriptor_hashes_sha256": combined_hash,
        "base_intersection_extension_count": 0,
        "output_descriptor_union_count": len(particular_union),
        "output_descriptor_union_sha256": output_hash,
        "base_covered_output_descriptor_count": len(base_covered),
        "base_covered_output_descriptor_sha256": base_covered_hash,
        "extension_covered_output_descriptor_count": len(extension_covered),
        "extension_covered_output_descriptor_sha256": extension_covered_hash,
        "missing_after_base_plus_extension_count": len(missing),
        "per_vector_coverage": per_vector,
        "descriptor_record_count_rehashed_from_exact_six_components": len(all_seen),
        "every_record_digest_recomputed_from_exact_six_components": True,
        "no_descriptor_digest_collision_or_duplicate": True,
        "base_and_extension_strictly_disjoint": True,
        "all_728_dictionary_chunks_replayed": True,
        "support_artifact_write_count_before_coverage_completion": 0,
        "base_or_extension_artifact_modified": False,
        "integration_or_scaleless_rule_consumed": False,
    }
    del all_seen
    return _DictionaryCoverage(
        payload=payload,
        base_chunk_hashes=tuple(base_chunk_hashes),
        extension_chunk_hashes=tuple(extension_chunk_hashes),
    )


def _verify_blocker_after_coverage(
    spec: Mapping[str, Any], root: Path, transcription: blocker._Transcription
) -> dict[str, Any]:
    evidence = spec["upstream_blocker_evidence"]
    artifact = _strict_artifact(
        root,
        evidence["blocker_type"],
        evidence["blocker_sha256"],
        evidence["stage_spec_sha256"],
    )
    payload = _mapping(artifact["payload"], "coverage blocker")
    old_coverage = _mapping(payload["frozen_dictionary_coverage"], "old coverage")
    if (
        payload.get("status") != evidence["blocker_status"]
        or payload.get("reason_code") != evidence["blocker_reason_code"]
        or payload.get("exact_support_commitments")
        != {
            VECTOR_KINDS[0]: transcription.support_metrics[0],
            VECTOR_KINDS[1]: transcription.support_metrics[1],
        }
        or old_coverage.get("covered_output_descriptor_count")
        != evidence["base_covered_count"]
        or old_coverage.get("covered_output_descriptor_sha256")
        != evidence["base_covered_sha256"]
        or old_coverage.get("missing_output_descriptor_count")
        != evidence["base_missing_count"]
        or old_coverage.get("ordered_missing_output_descriptor_sha256")
        != evidence["base_missing_sha256"]
        or payload.get("reserved_success_artifacts_promoted") is not False
        or payload.get("canonical_kernel_vector_artifact_open_count") != 0
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "frozen blocker evidence changed"
        )
    return {
        "blocker_sha256": evidence["blocker_sha256"],
        "old_status": evidence["blocker_status"],
        "old_reason_code": evidence["blocker_reason_code"],
        "old_base_covered_count": evidence["base_covered_count"],
        "old_base_covered_sha256": evidence["base_covered_sha256"],
        "old_base_missing_count": evidence["base_missing_count"],
        "old_base_missing_sha256": evidence["base_missing_sha256"],
        "old_missing_set_is_exactly_extension_covered_set": True,
        "opened_only_after_live_combined_coverage_completed": True,
    }


def _reduced_integer(coefficient: int, scale: int) -> tuple[int, int]:
    if coefficient == 0 or scale <= 0:
        raise FullBasisAffineParticularSupportPromotionError(
            "support coefficient or scale is invalid"
        )
    divisor = math.gcd(abs(coefficient), scale)
    return coefficient // divisor, scale // divisor


def _category_records(
    accumulator: Mapping[tuple[int, bytes], int], scale: int
) -> Iterator[list[Any]]:
    for (category_index, digest), coefficient in sorted(accumulator.items()):
        numerator, denominator = _reduced_integer(coefficient, scale)
        yield [category_index, digest.hex(), numerator, denominator]


def _aggregate_records(
    accumulator: Mapping[tuple[int, bytes], int],
    descriptors: set[bytes],
    scale: int,
    stats: dict[str, int],
) -> Iterator[list[Any]]:
    mixed_count = 0
    cross_zero_count = 0
    category_source_count = 0
    for digest in sorted(descriptors):
        values: list[Fraction] = []
        for category_index in range(len(residual.CATEGORIES)):
            coefficient = accumulator.get((category_index, digest))
            if coefficient is None:
                continue
            numerator, denominator = _reduced_integer(coefficient, scale)
            values.append(Fraction(numerator, denominator))
            category_source_count += 1
        if not values:
            raise FullBasisAffineParticularSupportPromotionError(
                "descriptor set is not backed by a category coefficient"
            )
        if len(values) > 1:
            mixed_count += 1
        total = sum(values, Fraction())
        if not total:
            cross_zero_count += 1
            continue
        yield [digest.hex(), total.numerator, total.denominator]
    stats.update(
        {
            "category_source_record_count": category_source_count,
            "mixed_provenance_descriptor_count": mixed_count,
            "cross_category_exact_zero_descriptor_count": cross_zero_count,
        }
    )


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
            stored = read_artifact(
                path, expected_content_hash=artifact["content_hash"]
            )
            if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
                raise FullBasisAffineParticularSupportPromotionError(
                    "create-once CAS path contains a different artifact"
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
        existing = read_artifact(
            _cas_path(root, artifact["artifact_type"], artifact["content_hash"]),
            expected_content_hash=artifact["content_hash"],
        )
        if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
            raise FullBasisAffineParticularSupportPromotionError(
                f"stored {artifact['artifact_type']} differs from live rebuild"
            )


@dataclass(frozen=True, slots=True)
class _FamilyChunks:
    vector_kind: str
    support_kind: str
    record_count: int
    records_sha256: str
    commitments: tuple[dict[str, Any], ...]
    chunk_hashes: tuple[str, ...]
    aggregate_stats: dict[str, int]


def _build_family_chunks(
    spec: Mapping[str, Any],
    *,
    artifact_root: Path,
    vector_kind: str,
    vector_index: int,
    vector_sha256: str,
    support_kind: str,
    records: Iterator[list[Any]],
    expected_record_count: int,
    expected_records_sha256: str,
    expected_chunk_count: int,
    coverage_sha256: str,
    aggregate_stats: dict[str, int],
    store: bool,
    verify_existing: bool,
) -> _FamilyChunks:
    plan = spec["artifact_plan"]
    chunk_limit = plan["chunk_record_limit"]
    artifact_type = (
        CATEGORY_CHUNK_TYPE
        if support_kind == "CATEGORY_EXPANDED"
        else AGGREGATE_CHUNK_TYPE
    )
    record_format = (
        spec["physical_descriptor_contract"][
            "category_expanded_support_record_format"
        ]
        if support_kind == "CATEGORY_EXPANDED"
        else spec["physical_descriptor_contract"][
            "aggregate_support_record_format"
        ]
    )
    common_upstreams = [
        spec["upstream_regular_map"]["certificate_sha256"],
        vector_sha256,
        spec["upstream_base_dictionary"]["dictionary_sha256"],
        spec["upstream_dictionary_extension"]["extension_sha256"],
        spec["upstream_dictionary_extension"]["clean_replay_sha256"],
    ]
    full_hasher = sha256()
    full_hasher.update(b"[")
    full_first = True
    commitments: list[dict[str, Any]] = []
    chunk_hashes: list[str] = []
    chunk_records: list[list[Any]] = []
    record_offset = 0
    total_count = 0

    def flush() -> None:
        nonlocal chunk_records, record_offset
        if not chunk_records:
            return
        chunk_index = len(commitments)
        records_sha256 = canonical_json_hash(chunk_records)
        first_sort_key = (
            chunk_records[0][:2]
            if support_kind == "CATEGORY_EXPANDED"
            else chunk_records[0][:1]
        )
        last_sort_key = (
            chunk_records[-1][:2]
            if support_kind == "CATEGORY_EXPANDED"
            else chunk_records[-1][:1]
        )
        payload = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "vector_kind": vector_kind,
            "vector_index": vector_index,
            "vector_sha256": vector_sha256,
            "support_kind": support_kind,
            "descriptor_schema_id": residual.DESCRIPTOR_SCHEMA_ID,
            "support_record_format": list(record_format),
            "chunk_index": chunk_index,
            "record_offset": record_offset,
            "record_count": len(chunk_records),
            "first_record_sort_key": first_sort_key,
            "last_record_sort_key": last_sort_key,
            "records": chunk_records,
            "records_sha256": records_sha256,
            "combined_dictionary_coverage_sha256": coverage_sha256,
            "descriptor_components_stored": False,
            "formal_zero_tree_records_retained": True,
            "integration_or_scaleless_rule_consumed": False,
        }
        artifact = make_artifact(
            artifact_type=artifact_type,
            spec_hash=stage_spec_hash(spec),
            payload=payload,
            upstream_hashes=common_upstreams,
        )
        _store_or_verify(
            artifact_root,
            artifact,
            store=store,
            verify_existing=verify_existing,
        )
        commitments.append(
            {
                "chunk_index": chunk_index,
                "record_offset": record_offset,
                "record_count": len(chunk_records),
                "first_record_sort_key": first_sort_key,
                "last_record_sort_key": last_sort_key,
                "records_sha256": records_sha256,
                "chunk_sha256": artifact["content_hash"],
            }
        )
        chunk_hashes.append(artifact["content_hash"])
        record_offset += len(chunk_records)
        chunk_records = []

    for record in records:
        full_first = _append_canonical_array_value(
            full_hasher, record, first=full_first
        )
        chunk_records.append(record)
        total_count += 1
        if len(chunk_records) == chunk_limit:
            flush()
    flush()
    full_hasher.update(b"]")
    records_sha256 = full_hasher.hexdigest()
    if (
        total_count != expected_record_count
        or record_offset != total_count
        or records_sha256 != expected_records_sha256
        or len(commitments) != expected_chunk_count
        or sum(item["record_count"] for item in commitments) != total_count
        or [item["record_offset"] for item in commitments]
        != list(range(0, total_count, chunk_limit))
        or any(item["record_count"] > chunk_limit for item in commitments)
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            f"{vector_kind} {support_kind} chunk coverage or hash changed"
        )
    return _FamilyChunks(
        vector_kind=vector_kind,
        support_kind=support_kind,
        record_count=total_count,
        records_sha256=records_sha256,
        commitments=tuple(commitments),
        chunk_hashes=tuple(chunk_hashes),
        aggregate_stats=dict(aggregate_stats),
    )


def _make_support_root(
    spec: Mapping[str, Any],
    *,
    artifact_root: Path,
    family: _FamilyChunks,
    vector_index: int,
    vector_sha256: str,
    coverage_sha256: str,
    store: bool,
    verify_existing: bool,
) -> dict[str, Any]:
    artifact_type = (
        CATEGORY_SUPPORT_TYPE
        if family.support_kind == "CATEGORY_EXPANDED"
        else AGGREGATE_SUPPORT_TYPE
    )
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "vector_kind": family.vector_kind,
        "vector_index": vector_index,
        "vector_sha256": vector_sha256,
        "support_kind": family.support_kind,
        "descriptor_schema_id": residual.DESCRIPTOR_SCHEMA_ID,
        "support_record_count": family.record_count,
        "ordered_support_records_sha256": family.records_sha256,
        "ordered_chunk_record_limit": spec["artifact_plan"]["chunk_record_limit"],
        "ordered_chunk_count": len(family.commitments),
        "ordered_chunk_commitments": [dict(item) for item in family.commitments],
        "ordered_chunk_commitments_sha256": canonical_json_hash(
            list(family.commitments)
        ),
        "ordered_chunk_sha256s_sha256": canonical_json_hash(
            list(family.chunk_hashes)
        ),
        "combined_dictionary_coverage_sha256": coverage_sha256,
        "aggregate_derivation_stats": family.aggregate_stats,
        "descriptor_components_stored": False,
        "all_chunk_offsets_contiguous_and_complete": True,
        "formal_zero_tree_records_retained": True,
        "integration_or_scaleless_rule_consumed": False,
    }
    dictionary_commitments = [
        spec["upstream_base_dictionary"]["dictionary_sha256"],
        spec["upstream_dictionary_extension"]["extension_sha256"],
    ]
    artifact = make_artifact(
        artifact_type=artifact_type,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[*dictionary_commitments, *family.chunk_hashes],
    )
    expected_upstreams = sorted({*dictionary_commitments, *family.chunk_hashes})
    if artifact["upstream_hashes"] != expected_upstreams:
        raise FullBasisAffineParticularSupportPromotionError(
            "support root contains foreign lineage"
        )
    _store_or_verify(
        artifact_root,
        artifact,
        store=store,
        verify_existing=verify_existing,
    )
    return artifact


def _make_vector_root(
    spec: Mapping[str, Any],
    *,
    artifact_root: Path,
    vector_index: int,
    vector_kind: str,
    category_root: Mapping[str, Any],
    aggregate_root: Mapping[str, Any],
    coverage_sha256: str,
    store: bool,
    verify_existing: bool,
) -> dict[str, Any]:
    vector_record = spec["affine_vectors"]["records"][vector_index]
    metrics = spec["registered_live_transcription"][vector_kind]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "vector_kind": vector_kind,
        "vector_index": vector_index,
        "vector_sha256": vector_record[1],
        "integer_normalization_scale": vector_record[5],
        "category_support_root_sha256": category_root["content_hash"],
        "aggregate_support_root_sha256": aggregate_root["content_hash"],
        "exact_support_commitments": dict(metrics),
        "combined_dictionary_coverage_sha256": coverage_sha256,
        "category_expanded_provenance_preserved": True,
        "aggregate_support_rederived_by_exact_cross_category_rational_sum": True,
        "exact_cross_category_zeros_removed_only_from_aggregate": True,
        "formal_zero_tree_support_retained": True,
        "canonical_kernel_vector_artifact_open_count": 0,
        "integration_or_scaleless_rule_consumed": False,
    }
    artifact = make_artifact(
        artifact_type=VECTOR_SUPPORT_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=payload,
        upstream_hashes=[
            category_root["content_hash"],
            aggregate_root["content_hash"],
            spec["upstream_regular_map"]["certificate_sha256"],
            vector_record[1],
            spec["upstream_base_dictionary"]["dictionary_sha256"],
            spec["upstream_dictionary_extension"]["extension_sha256"],
            spec["upstream_dictionary_extension"]["clean_replay_sha256"],
        ],
    )
    _store_or_verify(
        artifact_root,
        artifact,
        store=store,
        verify_existing=verify_existing,
    )
    return artifact


@dataclass(frozen=True, slots=True)
class _ComputedPromotion:
    certificate: dict[str, Any]
    chunk_hashes: tuple[str, ...]
    support_roots: tuple[dict[str, Any], ...]
    vector_roots: tuple[dict[str, Any], ...]
    coverage_payload: dict[str, Any]


def _build_support_artifacts(
    spec: Mapping[str, Any],
    *,
    artifact_root: Path,
    map_inputs: blocker._MapInputs,
    q_inputs: blocker._QInputs,
    transcription: blocker._Transcription,
    coverage: _DictionaryCoverage,
    blocker_proof: Mapping[str, Any],
    store: bool,
    verify_existing: bool,
) -> _ComputedPromotion:
    coverage_sha256 = canonical_json_hash(coverage.payload)
    plan = spec["artifact_plan"]
    families: list[_FamilyChunks] = []

    # Phase one writes/rebuilds all 168 chunks.  No support root is even
    # constructed until this loop has completed for all four families.
    for vector_index, vector_kind in enumerate(VECTOR_KINDS):
        accumulator = transcription.accumulators[vector_index]
        descriptors = transcription.descriptor_sets[vector_index]
        vector_record = spec["affine_vectors"]["records"][vector_index]
        vector_sha256 = vector_record[1]
        scale = vector_record[5]
        metrics = spec["registered_live_transcription"][vector_kind]
        category_counts = [0] * len(residual.CATEGORIES)

        def counted_category_records() -> Iterator[list[Any]]:
            for record in _category_records(accumulator, scale):
                category_counts[record[0]] += 1
                yield record

        category_family = _build_family_chunks(
            spec,
            artifact_root=artifact_root,
            vector_kind=vector_kind,
            vector_index=vector_index,
            vector_sha256=vector_sha256,
            support_kind="CATEGORY_EXPANDED",
            records=counted_category_records(),
            expected_record_count=metrics["category_expanded_support_record_count"],
            expected_records_sha256=metrics["category_expanded_support_sha256"],
            expected_chunk_count=plan["expected_family_chunk_counts"][vector_kind][
                "CATEGORY_EXPANDED"
            ],
            coverage_sha256=coverage_sha256,
            aggregate_stats={},
            store=store,
            verify_existing=verify_existing,
        )
        if (
            category_counts != metrics["category_nonzero_record_counts"]
            or category_counts[residual.CATEGORY_INDEX["FORMAL_EXTERNAL_GRAPH"]]
            != metrics["formal_zero_tree_support_record_count"]
        ):
            raise FullBasisAffineParticularSupportPromotionError(
                f"{vector_kind} category counts changed during serialization"
            )
        families.append(category_family)

        aggregate_stats: dict[str, int] = {}
        aggregate_family = _build_family_chunks(
            spec,
            artifact_root=artifact_root,
            vector_kind=vector_kind,
            vector_index=vector_index,
            vector_sha256=vector_sha256,
            support_kind="AGGREGATE",
            records=_aggregate_records(
                accumulator, descriptors, scale, aggregate_stats
            ),
            expected_record_count=metrics["aggregate_support_record_count"],
            expected_records_sha256=metrics["aggregate_support_sha256"],
            expected_chunk_count=plan["expected_family_chunk_counts"][vector_kind][
                "AGGREGATE"
            ],
            coverage_sha256=coverage_sha256,
            aggregate_stats=aggregate_stats,
            store=store,
            verify_existing=verify_existing,
        )
        if aggregate_stats != {
            "category_source_record_count": metrics[
                "category_expanded_support_record_count"
            ],
            "mixed_provenance_descriptor_count": metrics[
                "mixed_provenance_descriptor_count"
            ],
            "cross_category_exact_zero_descriptor_count": metrics[
                "cross_category_exact_zero_descriptor_count"
            ],
        }:
            raise FullBasisAffineParticularSupportPromotionError(
                f"{vector_kind} exact cross-category aggregation changed"
            )
        # The generator mutates aggregate_stats only when exhausted; retain the
        # final independently rederived values in the immutable family summary.
        aggregate_family = _FamilyChunks(
            vector_kind=aggregate_family.vector_kind,
            support_kind=aggregate_family.support_kind,
            record_count=aggregate_family.record_count,
            records_sha256=aggregate_family.records_sha256,
            commitments=aggregate_family.commitments,
            chunk_hashes=aggregate_family.chunk_hashes,
            aggregate_stats=dict(aggregate_stats),
        )
        families.append(aggregate_family)

    chunk_hashes = tuple(
        chunk_hash for family in families for chunk_hash in family.chunk_hashes
    )
    if (
        len(families) != 4
        or len(chunk_hashes) != plan["expected_total_chunk_count"]
        or len(set(chunk_hashes)) != len(chunk_hashes)
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "168-chunk phase did not finish exactly"
        )

    # Phase two creates exactly four roots, and each root's lineage is limited
    # to its own chunks plus the two frozen dictionary commitments.
    support_roots: list[dict[str, Any]] = []
    for family_index, family in enumerate(families):
        vector_index = family_index // 2
        support_roots.append(
            _make_support_root(
                spec,
                artifact_root=artifact_root,
                family=family,
                vector_index=vector_index,
                vector_sha256=spec["affine_vectors"]["records"][vector_index][1],
                coverage_sha256=coverage_sha256,
                store=store,
                verify_existing=verify_existing,
            )
        )
    if len(support_roots) != plan["support_root_count"]:
        raise FullBasisAffineParticularSupportPromotionError(
            "four support roots were not completed"
        )

    # Phase three creates both vector roots only after all four support roots.
    vector_roots: list[dict[str, Any]] = []
    for vector_index, vector_kind in enumerate(VECTOR_KINDS):
        vector_roots.append(
            _make_vector_root(
                spec,
                artifact_root=artifact_root,
                vector_index=vector_index,
                vector_kind=vector_kind,
                category_root=support_roots[2 * vector_index],
                aggregate_root=support_roots[2 * vector_index + 1],
                coverage_sha256=coverage_sha256,
                store=store,
                verify_existing=verify_existing,
            )
        )
    if len(vector_roots) != plan["vector_root_count"]:
        raise FullBasisAffineParticularSupportPromotionError(
            "two vector roots were not completed"
        )

    # The certificate is the final artifact of the build phase.  Clean replay
    # is intentionally absent here and is written only by the replay function.
    topology = {
        "support_chunk_count": len(chunk_hashes),
        "support_chunk_sha256s_sha256": canonical_json_hash(list(chunk_hashes)),
        "support_root_count": len(support_roots),
        "support_root_sha256s": [item["content_hash"] for item in support_roots],
        "support_root_sha256s_sha256": canonical_json_hash(
            [item["content_hash"] for item in support_roots]
        ),
        "vector_root_count": len(vector_roots),
        "vector_root_sha256s": [item["content_hash"] for item in vector_roots],
        "vector_root_sha256s_sha256": canonical_json_hash(
            [item["content_hash"] for item in vector_roots]
        ),
        "all_168_chunks_completed_before_four_support_roots": True,
        "all_four_support_roots_completed_before_two_vector_roots": True,
        "both_vector_roots_completed_before_certificate": True,
        "clean_replay_write_count_during_build_phase": 0,
    }
    certificate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "regular_map_certificate_sha256": spec["upstream_regular_map"][
            "certificate_sha256"
        ],
        "Q_Dspin_209_vector_closure": q_inputs.closure_payload,
        "affine_vector_sha256s": [
            record[1] for record in spec["affine_vectors"]["records"]
        ],
        "support_transcription_audit": transcription.audit_payload,
        "exact_support_commitments": {
            vector_kind: transcription.support_metrics[index]
            for index, vector_kind in enumerate(VECTOR_KINDS)
        },
        "combined_dictionary_coverage": coverage.payload,
        "combined_dictionary_coverage_sha256": coverage_sha256,
        "prior_blocker_evidence": dict(blocker_proof),
        "artifact_topology": topology,
        "support_chunks_contain_descriptor_components": False,
        "base_or_extension_artifact_copy_modify_or_rewrite_count": 0,
        "formal_zero_tree_support_retained": True,
        "canonical_kernel_vector_artifact_open_count": 0,
        "kernel_direction_used_to_select_or_modify_particular_support": False,
        "S_layer_opened": False,
        "IBP_scaleless_tensor_integration_or_LSZ_rule_consumed": False,
        "integration_zero_claim_made": False,
        "known_numerator_formula_Kira_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=certificate_payload,
        upstream_hashes=[
            *map_inputs.upstream_hashes,
            *q_inputs.upstream_hashes,
            spec["upstream_base_dictionary"]["dictionary_sha256"],
            spec["upstream_dictionary_extension"]["extension_sha256"],
            spec["upstream_dictionary_extension"]["clean_replay_sha256"],
            spec["upstream_blocker_evidence"]["blocker_sha256"],
            *[item["content_hash"] for item in support_roots],
            *[item["content_hash"] for item in vector_roots],
        ],
    )
    _store_or_verify(
        artifact_root,
        certificate,
        store=store,
        verify_existing=verify_existing,
    )
    return _ComputedPromotion(
        certificate=certificate,
        chunk_hashes=chunk_hashes,
        support_roots=tuple(support_roots),
        vector_roots=tuple(vector_roots),
        coverage_payload=coverage.payload,
    )


def _compute_promotion(
    spec: Mapping[str, Any],
    *,
    artifact_root: Path,
    map_artifact_root: Path,
    qds_artifact_root: Path,
    base_dictionary_artifact_root: Path,
    extension_artifact_root: Path,
    blocker_artifact_root: Path,
    store: bool,
    verify_existing: bool,
) -> _ComputedPromotion:
    particular_spec = blocker.load_stage_spec(
        ROOT / spec["upstream_blocker_evidence"]["stage_spec_path"]
    )
    map_inputs = blocker._load_map_inputs(particular_spec, map_artifact_root)
    q_inputs = blocker._load_q_inputs(particular_spec, qds_artifact_root)
    transcription = blocker._transcribe_affine_vectors(
        particular_spec, map_inputs, q_inputs
    )

    # Both exact live supports are now completely fixed.  Only below this line
    # may the base or extension artifact roots be opened.
    coverage = _scan_combined_dictionary_coverage(
        spec,
        base_root=base_dictionary_artifact_root,
        extension_root=extension_artifact_root,
        transcription=transcription,
    )
    if coverage.payload["missing_after_base_plus_extension_count"] != 0:
        raise FullBasisAffineParticularSupportPromotionError(
            "support promotion attempted before complete dictionary coverage"
        )
    blocker_proof = _verify_blocker_after_coverage(
        spec, blocker_artifact_root, transcription
    )
    return _build_support_artifacts(
        spec,
        artifact_root=artifact_root,
        map_inputs=map_inputs,
        q_inputs=q_inputs,
        transcription=transcription,
        coverage=coverage,
        blocker_proof=blocker_proof,
        store=store,
        verify_existing=verify_existing,
    )


def _resolve_public_paths(
    spec_path: str | Path,
    artifact_root: str | Path,
    map_artifact_root: str | Path,
    qds_artifact_root: str | Path,
    base_dictionary_artifact_root: str | Path,
    extension_artifact_root: str | Path,
    blocker_artifact_root: str | Path,
) -> tuple[Path, Path, Path, Path, Path, Path, Path, Path]:
    return (
        Path.cwd().resolve(strict=False),
        Path(spec_path).resolve(strict=True),
        Path(artifact_root).resolve(strict=False),
        Path(map_artifact_root).resolve(strict=True),
        Path(qds_artifact_root).resolve(strict=True),
        Path(base_dictionary_artifact_root).resolve(strict=True),
        Path(extension_artifact_root).resolve(strict=True),
        Path(blocker_artifact_root).resolve(strict=True),
    )


def build_full_basis_affine_particular_support_promotion(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    qds_artifact_root: str | Path = DEFAULT_QDS_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    extension_artifact_root: str | Path = DEFAULT_EXTENSION_ARTIFACT_ROOT,
    blocker_artifact_root: str | Path = DEFAULT_BLOCKER_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Build chunks/roots/certificate, full replay them, then write clean."""

    paths = _resolve_public_paths(
        spec_path,
        artifact_root,
        map_artifact_root,
        qds_artifact_root,
        base_dictionary_artifact_root,
        extension_artifact_root,
        blocker_artifact_root,
    )
    (
        frozen_cwd,
        resolved_spec,
        resolved_output,
        resolved_map,
        resolved_qds,
        resolved_base,
        resolved_extension,
        resolved_blocker,
    ) = paths
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    computed = _compute_promotion(
        spec,
        artifact_root=resolved_output,
        map_artifact_root=resolved_map,
        qds_artifact_root=resolved_qds,
        base_dictionary_artifact_root=resolved_base,
        extension_artifact_root=resolved_extension,
        blocker_artifact_root=resolved_blocker,
        store=True,
        verify_existing=False,
    )
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "CWD or StageSpec changed during promotion build"
        )
    replay = replay_full_basis_affine_particular_support_promotion(
        computed.certificate["content_hash"],
        spec_path=resolved_spec,
        artifact_root=resolved_output,
        map_artifact_root=resolved_map,
        qds_artifact_root=resolved_qds,
        base_dictionary_artifact_root=resolved_base,
        extension_artifact_root=resolved_extension,
        blocker_artifact_root=resolved_blocker,
    )
    return {
        "ok": True,
        "status": STATUS,
        "certificate_sha256": computed.certificate["content_hash"],
        "clean_replay_sha256": replay["clean_replay_sha256"],
        "support_chunk_count": len(computed.chunk_hashes),
        "support_root_count": len(computed.support_roots),
        "vector_root_count": len(computed.vector_roots),
        "output_descriptor_union_count": 909_517,
        "missing_after_base_plus_extension_count": 0,
        "scientific_full_numerator_certificate": False,
    }


def replay_full_basis_affine_particular_support_promotion(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    qds_artifact_root: str | Path = DEFAULT_QDS_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    extension_artifact_root: str | Path = DEFAULT_EXTENSION_ARTIFACT_ROOT,
    blocker_artifact_root: str | Path = DEFAULT_BLOCKER_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Full live rebuild; write clean only after every artifact is identical."""

    certificate_sha256 = _require_hash(certificate_sha256, "promotion certificate")
    paths = _resolve_public_paths(
        spec_path,
        artifact_root,
        map_artifact_root,
        qds_artifact_root,
        base_dictionary_artifact_root,
        extension_artifact_root,
        blocker_artifact_root,
    )
    (
        frozen_cwd,
        resolved_spec,
        resolved_output,
        resolved_map,
        resolved_qds,
        resolved_base,
        resolved_extension,
        resolved_blocker,
    ) = paths
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    computed = _compute_promotion(
        spec,
        artifact_root=resolved_output,
        map_artifact_root=resolved_map,
        qds_artifact_root=resolved_qds,
        base_dictionary_artifact_root=resolved_base,
        extension_artifact_root=resolved_extension,
        blocker_artifact_root=resolved_blocker,
        store=False,
        verify_existing=True,
    )
    if certificate_sha256 != computed.certificate["content_hash"]:
        raise FullBasisAffineParticularSupportPromotionError(
            "requested certificate differs from live scientific rebuild"
        )
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise FullBasisAffineParticularSupportPromotionError(
            "CWD or StageSpec changed during promotion replay"
        )
    support_root_hashes = [
        artifact["content_hash"] for artifact in computed.support_roots
    ]
    vector_root_hashes = [
        artifact["content_hash"] for artifact in computed.vector_roots
    ]
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "both_exact_affine_vectors_live_retranscribed_before_dictionary_open": True,
        "all_389_base_dictionary_chunks_replayed_with_component_rehash": True,
        "all_339_extension_chunks_replayed_with_component_rehash": True,
        "base_extension_disjointness_and_full_particular_coverage_reproved": True,
        "all_168_support_chunks_rebuilt_byte_identical": True,
        "all_four_support_roots_rebuilt_byte_identical": True,
        "both_vector_roots_rebuilt_byte_identical": True,
        "promotion_certificate_rebuilt_byte_identical": True,
        "support_chunk_sha256s_sha256": canonical_json_hash(
            list(computed.chunk_hashes)
        ),
        "support_root_sha256s_sha256": canonical_json_hash(support_root_hashes),
        "vector_root_sha256s_sha256": canonical_json_hash(vector_root_hashes),
        "base_or_extension_artifact_copy_modify_or_rewrite_count": 0,
        "canonical_kernel_vector_artifact_open_count": 0,
        "formal_zero_tree_support_retained": True,
        "integration_or_scaleless_rule_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=clean_payload,
        upstream_hashes=[
            certificate_sha256,
            *computed.chunk_hashes,
            *support_root_hashes,
            *vector_root_hashes,
            spec["upstream_base_dictionary"]["dictionary_sha256"],
            spec["upstream_dictionary_extension"]["extension_sha256"],
            spec["upstream_dictionary_extension"]["clean_replay_sha256"],
            spec["upstream_blocker_evidence"]["blocker_sha256"],
        ],
    )
    _atomic_store(resolved_output, clean)
    return {
        "ok": True,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "support_chunk_count": len(computed.chunk_hashes),
        "support_root_count": len(computed.support_roots),
        "vector_root_count": len(computed.vector_roots),
        "full_live_rebuild_verified": True,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "AGGREGATE_CHUNK_TYPE",
    "AGGREGATE_SUPPORT_TYPE",
    "CATEGORY_CHUNK_TYPE",
    "CATEGORY_SUPPORT_TYPE",
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT",
    "DEFAULT_BLOCKER_ARTIFACT_ROOT",
    "DEFAULT_EXTENSION_ARTIFACT_ROOT",
    "DEFAULT_MAP_ARTIFACT_ROOT",
    "DEFAULT_QDS_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FullBasisAffineParticularSupportPromotionError",
    "STAGE_ID",
    "STATUS",
    "VECTOR_SUPPORT_TYPE",
    "build_full_basis_affine_particular_support_promotion",
    "load_stage_spec",
    "replay_full_basis_affine_particular_support_promotion",
    "stage_spec_hash",
    "validate_stage_spec",
]
