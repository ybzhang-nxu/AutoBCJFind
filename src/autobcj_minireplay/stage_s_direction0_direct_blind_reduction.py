"""Blind reduction of the fixed-profile Stage-S direction-zero direct image.

The upstream Stage-S inventory leaves five nonzero scalar-integral exponent
records after the zero-tree-obstructed terms have been separated.  This stage
rebuilds those five records before it opens any Kira input, then requires two
independent zero witnesses for every record:

* the frozen raw Kira output and normalized table both contain an explicit
  zero row; and
* the canonical propagator routes show a two-propagator bubble separated by
  one massless external momentum, hence a scaleless integral in ordinary
  dimensional regularization.

The 8,960 direction-zero sources with unresolved on-shell zero tree factors
remain an off-shell/LSZ blocker.  No other affine direction, known numerator,
benchmark, nonzero Kira coefficient, or cross-prime reweighting is opened.
"""

from __future__ import annotations

import ast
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
    verify_bundle_manifest,
)
from . import stage_s_4d_scalarization_inventory as stage_s


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/stage_s_direction0_direct_blind_reduction_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/stage-s-direction0-direct-blind-reduction"
)
DEFAULT_STAGE_S_ARTIFACT_ROOT = stage_s.DEFAULT_ARTIFACT_ROOT
DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT = ROOT / "artifacts"

STAGE_ID = "5pt-stage-s-direction0-direct-blind-reduction-v1"
STATUS = "S_DIRECTION0_DIRECT_BLIND_REDUCTION_DIMREG_ZERO_OFFSHELL_LSZ_PENDING"

LIVE_MAP_TYPE = "StageSDirection0LiveMapRebuild"
ROUTE_WITNESS_TYPE = "StageSDirection0CanonicalRouteScalelessWitness"
KIRA_WITNESS_TYPE = "StageSDirection0DynamicKiraFiveZeroWitness"
CERTIFICATE_TYPE = "StageSDirection0DirectBlindReductionCertificate"
CLEAN_REPLAY_TYPE = "StageSDirection0DirectBlindReductionCleanReplay"

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
_KIRA_HEAD_RE = re.compile(
    r"pentagon_adjacent_5pt\[(?P<indices>[+-]?\d+(?:\s*,\s*[+-]?\d+){4})\]\s*->"
)
_KIRA_TARGET_RE = re.compile(
    r"pentagon_adjacent_5pt\[(?P<indices>[+-]?\d+(?:\s*,\s*[+-]?\d+){4})\]"
)


class StageSDirection0DirectBlindReductionError(ValueError):
    """A source pin, live map, raw Kira row, route proof, or CAS root changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise StageSDirection0DirectBlindReductionError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSDirection0DirectBlindReductionError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise StageSDirection0DirectBlindReductionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise StageSDirection0DirectBlindReductionError(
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
        raise StageSDirection0DirectBlindReductionError(
            f"cannot hash {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _source_sha256(relative_path: str) -> str:
    return _sha256_file(ROOT / relative_path)


def _imported_modules(source: str) -> set[str]:
    tree = ast.parse(source)
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module)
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
            "upstream_stage_s_4D",
            "live_direction0_map",
            "upstream_dynamic_kira",
            "canonical_route_scaleless_proof",
            "blocked_obligation",
            "artifact_plan",
            "claim_boundary",
        },
        "Direction0 blind-reduction StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "fixed_all_plus_profile_direction0_direct_image_rowwise_dimreg_scaleless_zero_with_zero_tree_blocker_retained"
    ):
        raise StageSDirection0DirectBlindReductionError("StageSpec identity changed")

    pins = _mapping(spec["source_pins"], "source pins")
    for path_key in (
        "module_path",
        "script_path",
        "artifact_dag_path",
        "stage_s_module_path",
    ):
        hash_key = path_key.replace("path", "sha256")
        if _source_sha256(pins[path_key]) != pins[hash_key]:
            raise StageSDirection0DirectBlindReductionError(
                f"source pin {path_key} changed"
            )
    forbidden = set(
        _sequence(pins["forbidden_production_imports"], "forbidden imports")
    )
    source = (ROOT / pins["module_path"]).read_text(encoding="utf-8")
    imports = _imported_modules(source)
    if imports & forbidden:
        raise StageSDirection0DirectBlindReductionError(
            f"forbidden production import opened: {sorted(imports & forbidden)}"
        )

    upstream = _mapping(spec["upstream_stage_s_4D"], "Stage-S upstream")
    stage_spec_path = ROOT / upstream["stage_spec_path"]
    stage_spec = stage_s.load_stage_spec(stage_spec_path)
    if (
        sha256(stage_spec_path.read_bytes()).hexdigest()
        != upstream["stage_spec_raw_sha256"]
        or stage_s.stage_spec_hash(stage_spec) != upstream["stage_spec_sha256"]
        or upstream["production_artifact_root"]
        != "artifacts/stage-s-4d-scalarization-inventory"
        or upstream["required_status"] != stage_s.STATUS
        or upstream["fixed_profile_prime"] != 1_000_273
        or upstream["fixed_profile_seed"] != 73_100_273
        or upstream["live_map_must_be_rebuilt_before_dynamic_kira_is_opened"]
        is not True
        or upstream["production_default_must_not_fallback_to_preflight_root"]
        is not True
    ):
        raise StageSDirection0DirectBlindReductionError(
            "Stage-S upstream contract changed"
        )

    live = _mapping(spec["live_direction0_map"], "live direction-zero map")
    records = list(_sequence(live["ordered_records"], "expected live map"))
    if (
        live["record_format"]
        != [
            "integral_denominator_exponents_a1_to_a5",
            "coefficient_mod_1000273",
        ]
        or canonical_json_hash(records) != live["ordered_records_sha256"]
        or len(records) != live["nonzero_record_count"] != 5
        or any(
            not isinstance(record, list)
            or len(record) != 2
            or not isinstance(record[0], list)
            or len(record[0]) != 5
            or any(type(value) is not int for value in record[0])
            or type(record[1]) is not int
            or not 0 < record[1] < 1_000_273
            for record in records
        )
        or records != sorted(records)
        or live["all_coefficients_nonzero"] is not True
        or live["no_dynamic_kira_row_may_select_filter_or_modify_this_map"]
        is not True
    ):
        raise StageSDirection0DirectBlindReductionError(
            "live direction-zero map contract changed"
        )

    kira = _mapping(spec["upstream_dynamic_kira"], "DynamicKira upstream")
    for key, value in kira.items():
        if key.endswith("sha256"):
            _require_hash(value, key)
    if (
        kira["artifact_root"] != "artifacts"
        or kira["family_id"] != "pentagon_adjacent_5pt"
        or kira["coefficient_field"] != "GF(1000033)(d)"
        or kira["preserved_dimension_symbol"] != "d"
        or kira["source_count"] != 472
        or kira["raw_rule_count"] != 461
        or kira["selected_source_ordinals"] != [222, 239, 289, 386, 444]
        or kira["bridge_coefficient_mod_prime_is_ignored"] is not True
        or kira["no_cross_prime_arithmetic"] is not True
        or kira["strict_raw_files_and_table_are_both_verified"] is not True
    ):
        raise StageSDirection0DirectBlindReductionError(
            "DynamicKira upstream contract changed"
        )

    proof = _mapping(spec["canonical_route_scaleless_proof"], "route proof")
    if (
        proof["canonical_Y_order"] != ["Y1", "Y2", "Y3", "Y4", "Y5"]
        or proof["canonical_route_shift_coefficients_in_k1_to_k5_basis"]
        != [
            [0, 0, 0, 0, 0],
            [1, 0, 0, 0, 0],
            [1, 1, 0, 0, 0],
            [1, 1, 1, 0, 0],
            [1, 1, 1, 1, 0],
        ]
        or proof["allowed_positive_denominator_pairs_zero_based"]
        != [[0, 1], [1, 2], [2, 3], [3, 4], [0, 4]]
        or proof["required_positive_denominator_power"] != 1
        or proof["required_negative_numerator_power"] != 0
        or proof["proof_record_count"] != 5
        or proof["raw_integralfamily_routes_and_kinematics_are_parsed_live"]
        is not True
        or proof["kira_zero_and_independent_route_proof_are_both_required"]
        is not True
    ):
        raise StageSDirection0DirectBlindReductionError(
            "canonical-route proof contract changed"
        )

    blocked = _mapping(spec["blocked_obligation"], "blocked obligation")
    if (
        blocked["global_zero_tree_blocked_descriptor_count"] != 906_315
        or blocked["direction0_zero_tree_blocked_support_record_count"] != 8_960
        or blocked["blocked_status"] != stage_s.ZERO_TREE_BLOCKED_STATUS
        or any(
            blocked[key] is not True
            for key in (
                "blocked_records_are_not_opened_as_dynamic_kira_targets",
                "blocked_records_are_not_called_zero_scaleless_or_IBP_reducible",
                "formal_external_graph_and_direct_loop_external_bubble_are_distinct_objects",
                "regulated_offshell_or_LSZ_resolution_pending",
            )
        )
    ):
        raise StageSDirection0DirectBlindReductionError(
            "zero-tree blocker contract changed"
        )

    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if plan != {
        "live_map_type": LIVE_MAP_TYPE,
        "route_witness_type": ROUTE_WITNESS_TYPE,
        "kira_witness_type": KIRA_WITNESS_TYPE,
        "certificate_type": CERTIFICATE_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "content_addressed_create_once": True,
        "strict_clean_replay_rebuilds_live_map_raw_kira_and_route_proof": True,
    }:
        raise StageSDirection0DirectBlindReductionError("artifact plan changed")

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    true_claims = {
        "S_layer_opened",
        "direction0_direct_fixed_profile_reduction_complete",
        "five_adjacent_unit_bubble_rows_dimreg_scaleless_zero",
        "dynamic_kira_zero_rows_consumed",
        "scaleless_dimreg_rule_consumed",
    }
    false_claims = set(claim) - {"status"} - true_claims
    if (
        claim["status"] != STATUS
        or any(claim[key] is not True for key in true_claims)
        or any(claim[key] is not False for key in false_claims)
    ):
        raise StageSDirection0DirectBlindReductionError("claim boundary changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSDirection0DirectBlindReductionError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _strict_artifact(
    path: Path,
    *,
    artifact_type: str,
    content_hash: str,
    spec_hash: str,
) -> dict[str, Any]:
    artifact = read_artifact(path, expected_content_hash=content_hash)
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
    if artifact["artifact_type"] != artifact_type or artifact["spec_hash"] != spec_hash:
        raise StageSDirection0DirectBlindReductionError(
            f"foreign {artifact_type} artifact"
        )
    return artifact


def _cas_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


def _strict_cas_read(
    root: Path, artifact_type: str, content_hash: str, spec_hash: str
) -> dict[str, Any]:
    return _strict_artifact(
        _cas_path(root, artifact_type, content_hash),
        artifact_type=artifact_type,
        content_hash=content_hash,
        spec_hash=spec_hash,
    )


@dataclass(frozen=True, slots=True)
class _LiveRebuild:
    payload: dict[str, Any]
    profile_artifact: Mapping[str, Any]
    descriptor_chunk_hashes: tuple[str, ...]
    direction_support_chunk_hashes: tuple[str, ...]


def _precheck_stage_s_root(spec: Mapping[str, Any], root: Path) -> None:
    upstream = spec["upstream_stage_s_4D"]
    required = (
        (upstream["profile_type"], upstream["profile_sha256"]),
        (upstream["direction0_type"], upstream["direction0_sha256"]),
        (upstream["certificate_type"], upstream["certificate_sha256"]),
        (upstream["clean_replay_type"], upstream["clean_replay_sha256"]),
    )
    missing = [
        str(_cas_path(root, artifact_type, content_hash))
        for artifact_type, content_hash in required
        if not _cas_path(root, artifact_type, content_hash).is_file()
    ]
    if missing:
        raise StageSDirection0DirectBlindReductionError(
            "Stage-S CAS is incomplete; no promotable reduction may be issued: "
            + ", ".join(missing)
        )


def _direction_components_from_live_descriptor_chunks(
    stage_spec: Mapping[str, Any],
    frozen: Any,
) -> tuple[dict[str, list[Any]], tuple[str, ...]]:
    residual = stage_spec["upstream_residual_support"]
    regular = stage_spec["upstream_regular_map"]
    residual_root = (ROOT / residual["artifact_root"]).resolve(strict=True)
    dictionary_payload = _mapping(
        frozen.descriptor_dictionary["payload"], "descriptor dictionary"
    )
    commitments = list(
        _sequence(
            dictionary_payload["ordered_chunk_commitments"],
            "descriptor chunk commitments",
        )
    )
    if (
        len(commitments) != residual["descriptor_ordered_chunk_count"]
        or canonical_json_hash(commitments)
        != residual["descriptor_ordered_chunk_commitments_sha256"]
    ):
        raise StageSDirection0DirectBlindReductionError(
            "descriptor dictionary commitment changed"
        )
    target_hashes = {record[1] for record in frozen.direction0_records}
    found: dict[str, list[Any]] = {}
    chunk_hashes: list[str] = []
    offset = 0
    for chunk_index, raw_commitment in enumerate(commitments):
        commitment = _mapping(raw_commitment, "descriptor chunk commitment")
        chunk_hash = _require_hash(commitment["chunk_sha256"], "descriptor chunk")
        chunk = _strict_cas_read(
            residual_root,
            stage_s.DESCRIPTOR_CHUNK_TYPE,
            chunk_hash,
            residual["stage_spec_sha256"],
        )
        payload = _mapping(chunk["payload"], "descriptor chunk payload")
        records = list(_sequence(payload["records"], "descriptor records"))
        if (
            chunk["upstream_hashes"] != [regular["certificate_sha256"]]
            or commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != offset
            or commitment["record_count"] != len(records)
            or commitment["records_sha256"] != canonical_json_hash(records)
            or payload["chunk_index"] != chunk_index
            or payload["record_offset"] != offset
            or payload["record_count"] != len(records)
            or payload["records_sha256"] != canonical_json_hash(records)
            or not records
            or records[0][0]
            != commitment["first_physical_source_descriptor_sha256"]
            or records[-1][0]
            != commitment["last_physical_source_descriptor_sha256"]
        ):
            raise StageSDirection0DirectBlindReductionError(
                "descriptor chunk partition or lineage changed"
            )
        for raw_record in records:
            if not isinstance(raw_record, list) or len(raw_record) != 2:
                raise StageSDirection0DirectBlindReductionError(
                    "descriptor record width changed"
                )
            descriptor_hash = raw_record[0]
            if descriptor_hash not in target_hashes:
                continue
            if descriptor_hash in found:
                raise StageSDirection0DirectBlindReductionError(
                    "direction-zero descriptor appeared more than once"
                )
            components = stage_s._validate_descriptor_components(raw_record[1])
            if descriptor_hash != sha256(
                canonical_json_bytes([stage_s.DESCRIPTOR_SCHEMA_ID, components])
            ).hexdigest():
                raise StageSDirection0DirectBlindReductionError(
                    "direction-zero descriptor hash preimage changed"
                )
            found[descriptor_hash] = components
        offset += len(records)
        chunk_hashes.append(chunk_hash)
    if offset != 1_591_610 or set(found) != target_hashes:
        raise StageSDirection0DirectBlindReductionError(
            "live descriptor chunks do not cover direction zero exactly"
        )
    return found, tuple(chunk_hashes)


def _rebuild_live_direction0_map(
    spec: Mapping[str, Any], stage_s_artifact_root: Path
) -> _LiveRebuild:
    """Recompute the five-row map without opening any DynamicKira path."""

    upstream = spec["upstream_stage_s_4D"]
    stage_spec_path = (ROOT / upstream["stage_spec_path"]).resolve(strict=True)
    stage_spec = stage_s.load_stage_spec(stage_spec_path)
    stage_hash = stage_s.stage_spec_hash(stage_spec)
    profile = stage_s._build_profile(stage_spec, stage_hash)
    if profile.artifact["content_hash"] != upstream["profile_sha256"]:
        raise StageSDirection0DirectBlindReductionError(
            "live fixed profile differs from the frozen Stage-S profile"
        )
    frozen = stage_s._load_frozen_inputs(stage_spec)
    components_by_hash, descriptor_chunk_hashes = (
        _direction_components_from_live_descriptor_chunks(stage_spec, frozen)
    )

    category_counts = {
        category: {"total": 0, "direct": 0, "zero_tree_blocked": 0}
        for category in stage_s.CATEGORIES
    }
    blocked_records: list[list[Any]] = []
    direct_category_count = 0
    for raw_record in frozen.direction0_records:
        category_index, descriptor_hash, numerator, denominator = raw_record
        components = components_by_hash[descriptor_hash]
        direct = not components[2]
        summary = category_counts[stage_s.CATEGORIES[category_index]]
        summary["total"] += 1
        summary["direct" if direct else "zero_tree_blocked"] += 1
        if direct:
            direct_category_count += 1
        else:
            blocked_records.append(
                [
                    category_index,
                    descriptor_hash,
                    numerator,
                    denominator,
                    components[2],
                    stage_s.ZERO_TREE_BLOCKED_STATUS,
                ]
            )

    prime = profile.ops.prime
    tensor_cache: dict[str, Any] = {}
    route_cache: dict[str, Any] = {}
    combo_cache: dict[str, Any] = {}
    combo_hashes: set[str] = set()
    direct_scalarization_records: list[list[Any]] = []
    scalar_exponents: dict[tuple[int, int, int, int, int], int] = {}
    update_count = 0
    for raw_record in frozen.direction0_aggregate_records:
        descriptor_hash, numerator, denominator = raw_record
        components = components_by_hash[descriptor_hash]
        if components[2]:
            continue
        tensor_hash = stage_s._signature_hash(
            stage_s.TENSOR_SIGNATURE_SCHEMA, components[4]
        )
        route_hash = stage_s._signature_hash(
            stage_s.ROUTE_SIGNATURE_SCHEMA, components[3]
        )
        combo_hash = stage_s._combination_hash(tensor_hash, route_hash)
        combo_hashes.add(combo_hash)
        if tensor_hash not in tensor_cache:
            tensor_cache[tensor_hash] = stage_s._tensor_polynomial(
                profile, components[4]
            )
        if route_hash not in route_cache:
            route_cache[route_hash] = stage_s._route_polynomial(profile, components[3])
        if combo_hash not in combo_cache:
            combo_cache[combo_hash] = stage_s._poly_multiply(
                prime, tensor_cache[tensor_hash], route_cache[route_hash]
            )
        polynomial = combo_cache[combo_hash]
        denominator_mod = denominator % prime
        if denominator_mod == 0:
            raise StageSDirection0DirectBlindReductionError(
                "direction-zero rational denominator vanished at the fixed prime"
            )
        rational_mod = numerator % prime * pow(denominator_mod, -1, prime) % prime
        external_prefactor = stage_s._external_scalar_prefactor(
            profile, components, descriptor_hash
        )
        scalar_coefficient = rational_mod * external_prefactor % prime
        direct_scalarization_records.append(
            [
                descriptor_hash,
                numerator,
                denominator,
                combo_hash,
                external_prefactor,
                scalar_coefficient,
                canonical_json_hash(stage_s._poly_payload(polynomial)),
                len(polynomial),
            ]
        )
        for exponent, coefficient in polynomial:
            scalar_exponent = tuple(
                power - numerator_power
                for power, numerator_power in zip(components[0], exponent)
            )
            if len(scalar_exponent) != 5:
                raise StageSDirection0DirectBlindReductionError(
                    "scalar exponent width changed"
                )
            updated = (
                scalar_exponents.get(scalar_exponent, 0)
                + scalar_coefficient * coefficient
            ) % prime
            if updated:
                scalar_exponents[scalar_exponent] = updated
            else:
                scalar_exponents.pop(scalar_exponent, None)
            update_count += 1

    records = [
        [list(exponent), coefficient]
        for exponent, coefficient in sorted(scalar_exponents.items())
    ]
    expected = spec["live_direction0_map"]
    blocked = spec["blocked_obligation"]
    category_partition = [
        {"category": category, **category_counts[category]}
        for category in stage_s.CATEGORIES
    ]
    if (
        records != expected["ordered_records"]
        or canonical_json_hash(records) != expected["ordered_records_sha256"]
        or direct_category_count != 7_660
        or len(blocked_records) != 8_960
        or len(combo_hashes) != 435
        or update_count != 14_200
        or canonical_json_hash(blocked_records)
        != blocked["direction0_zero_tree_blocked_support_records_sha256"]
        or canonical_json_hash(direct_scalarization_records)
        != "516bab3ce953e8e98548f2f97c28c0847fd428042ff2a3613fd377cf1f89e28a"
    ):
        raise StageSDirection0DirectBlindReductionError(
            "live direction-zero scalar map or blocker ledger changed"
        )

    # Only after the live scientific derivation is complete do we open the
    # downstream Stage-S CAS and require it to agree byte-for-byte in meaning.
    profile_artifact = _strict_cas_read(
        stage_s_artifact_root,
        upstream["profile_type"],
        upstream["profile_sha256"],
        upstream["stage_spec_sha256"],
    )
    direction_artifact = _strict_cas_read(
        stage_s_artifact_root,
        upstream["direction0_type"],
        upstream["direction0_sha256"],
        upstream["stage_spec_sha256"],
    )
    certificate = _strict_cas_read(
        stage_s_artifact_root,
        upstream["certificate_type"],
        upstream["certificate_sha256"],
        upstream["stage_spec_sha256"],
    )
    clean = _strict_cas_read(
        stage_s_artifact_root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        upstream["stage_spec_sha256"],
    )
    direction_payload = _mapping(direction_artifact["payload"], "Stage-S direction0")
    certificate_payload = _mapping(certificate["payload"], "Stage-S certificate")
    clean_payload = _mapping(clean["payload"], "Stage-S clean replay")
    if (
        canonical_json_bytes(profile_artifact)
        != canonical_json_bytes(dict(profile.artifact))
        or direction_payload.get("status") != upstream["required_status"]
        or direction_payload.get("direction_index") != 0
        or direction_payload.get("scalar_exponent_records") != records
        or direction_payload.get("scalar_exponent_records_sha256")
        != expected["ordered_records_sha256"]
        or direction_payload.get("scalar_exponent_nonzero_record_count") != 5
        or direction_payload.get("category_expanded_support_record_count") != 16_620
        or direction_payload.get("directly_scalarizable_support_record_count") != 7_660
        or direction_payload.get("zero_tree_blocked_support_record_count") != 8_960
        or direction_payload.get("zero_tree_blocked_support_records_sha256")
        != blocked["direction0_zero_tree_blocked_support_records_sha256"]
        or direction_payload.get("blocked_support_not_emitted_as_scalar_integrals")
        is not True
        or direction_payload.get("IBP_scaleless_LSZ_or_integration_rule_consumed")
        is not False
        or direction_payload.get("integration_zero_or_nonzero_claim_made")
        is not False
        or certificate_payload.get("all_plus_profile_sha256")
        != upstream["profile_sha256"]
        or certificate_payload.get("direction0_scalarization_inventory_sha256")
        != upstream["direction0_sha256"]
        or certificate_payload.get("direction0_scalar_exponent_records_sha256")
        != expected["ordered_records_sha256"]
        or certificate_payload.get("direction0_scalar_exponent_nonzero_record_count")
        != 5
        or certificate_payload.get("direction0_zero_tree_blocked_support_record_count")
        != 8_960
        or clean_payload.get("certificate_sha256")
        != upstream["certificate_sha256"]
        or clean_payload.get("direction0_scalar_exponent_records_sha256")
        != expected["ordered_records_sha256"]
        or clean_payload.get("direction0_scalar_exponent_nonzero_record_count") != 5
        or clean_payload.get("stored_certificate_exactly_equal_to_live_scientific_rebuild")
        is not True
    ):
        raise StageSDirection0DirectBlindReductionError(
            "frozen Stage-S CAS differs from the live direction-zero rebuild"
        )

    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "rebuild_order": "LIVE_STAGE_S_DIRECTION0_MAP_BEFORE_DYNAMIC_KIRA_OPEN",
        "stage_s_certificate_sha256": upstream["certificate_sha256"],
        "stage_s_clean_replay_sha256": upstream["clean_replay_sha256"],
        "stage_s_profile_sha256": upstream["profile_sha256"],
        "stage_s_direction0_sha256": upstream["direction0_sha256"],
        "fixed_profile_id": upstream["fixed_profile_id"],
        "fixed_profile_prime": prime,
        "fixed_profile_seed": upstream["fixed_profile_seed"],
        "scalar_exponent_record_format": expected["record_format"],
        "scalar_exponent_nonzero_record_count": len(records),
        "scalar_exponent_records": records,
        "scalar_exponent_records_sha256": canonical_json_hash(records),
        "all_input_coefficients_nonzero": all(record[1] for record in records),
        "descriptor_chunk_live_replay_count": len(descriptor_chunk_hashes),
        "descriptor_chunk_sha256s_sha256": canonical_json_hash(
            list(descriptor_chunk_hashes)
        ),
        "direction0_category_expanded_support_record_count": len(
            frozen.direction0_records
        ),
        "direction0_direct_support_record_count": direct_category_count,
        "direction0_zero_tree_blocked_support_record_count": len(blocked_records),
        "direction0_zero_tree_blocked_support_records_sha256": canonical_json_hash(
            blocked_records
        ),
        "direction0_direct_unique_combination_count": len(combo_hashes),
        "direction0_preaggregation_polynomial_update_count": update_count,
        "direction0_direct_scalarization_records_sha256": canonical_json_hash(
            direct_scalarization_records
        ),
        "category_partition": category_partition,
        "category_partition_sha256": canonical_json_hash(category_partition),
        "dynamic_kira_artifact_opened_during_live_rebuild": False,
        "affine_intercept_slope_or_other_kernel_direction_opened": False,
        "blocked_support_called_zero_scaleless_or_IBP_reducible": False,
        "known_numerator_formula_or_benchmark_consumed": False,
    }
    residual = stage_spec["upstream_residual_support"]
    return _LiveRebuild(
        payload=payload,
        profile_artifact=profile_artifact,
        descriptor_chunk_hashes=descriptor_chunk_hashes,
        direction_support_chunk_hashes=tuple(
            residual["direction0_support_chunk_sha256s"]
        ),
    )


def _safe_raw_path(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise StageSDirection0DirectBlindReductionError("unsafe raw Kira path")
    candidate = (root / relative).resolve(strict=True)
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StageSDirection0DirectBlindReductionError(
            "raw Kira path escaped the artifact root"
        ) from exc
    return candidate


def _parse_indices(text: str) -> tuple[int, int, int, int, int]:
    values = tuple(int(value.strip()) for value in text.split(","))
    if len(values) != 5:
        raise StageSDirection0DirectBlindReductionError("Kira index width changed")
    return values  # type: ignore[return-value]


def _raw_rule_zero_map(text: str) -> dict[tuple[int, ...], bool]:
    matches = list(_KIRA_HEAD_RE.finditer(text))
    rows: dict[tuple[int, ...], bool] = {}
    for index, match in enumerate(matches):
        indices = _parse_indices(match.group("indices"))
        if indices in rows:
            raise StageSDirection0DirectBlindReductionError(
                "raw Kira output repeats a rule head"
            )
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end() : end].strip()
        body = re.sub(r"[,}]\s*\Z", "", body).strip()
        rows[indices] = re.fullmatch(r"\+\s*0", body) is not None
    return rows


def _selected_input_records(
    sources: Sequence[Mapping[str, Any]], expected_indices: set[tuple[int, ...]]
) -> list[dict[str, Any]]:
    selected = [
        {
            key: source[key]
            for key in ("source_ordinal", "indices", "topology", "scaleless")
        }
        for source in sources
        if tuple(source["indices"]) in expected_indices
    ]
    return selected


def _selected_normalized_rows(
    rows: Sequence[Mapping[str, Any]], expected_indices: set[tuple[int, ...]]
) -> list[dict[str, Any]]:
    selected = []
    for row in rows:
        if tuple(row["indices"]) not in expected_indices:
            continue
        witness = _mapping(row["scaleless_witness"], "Kira scaleless witness")
        selected.append(
            {
                "source_ordinal": row["source_ordinal"],
                "indices": row["indices"],
                "topology": row["topology"],
                "raw_kira_status": row["raw_kira_status"],
                "same_D_terms": row["same_D_terms"],
                "shifted_terms": row["shifted_terms"],
                "scaleless_witness": {
                    key: witness[key]
                    for key in (
                        "loop_shift_argument",
                        "positive_denominator_positions_zero_based",
                        "negative_numerator_power",
                        "nonzero_denominator_scale_count",
                        "independent_witness_passed",
                        "kira_raw_zero_confirmed",
                        "dimensional_regularization_conclusion",
                    )
                },
            }
        )
    return selected


@dataclass(frozen=True, slots=True)
class _KiraEvidence:
    payload: dict[str, Any]
    input_artifact_hash: str
    raw_output_artifact_hash: str
    table_hash: str
    manifest_hash: str
    integralfamilies: Mapping[str, Any]
    kinematics: Mapping[str, Any]


def _verify_dynamic_kira_after_live_map(
    spec: Mapping[str, Any],
    dynamic_root: Path,
    frozen_live_records: Sequence[Sequence[Any]],
) -> _KiraEvidence:
    """Open and verify DynamicKira only after ``frozen_live_records`` exists."""

    kira = spec["upstream_dynamic_kira"]
    live_records = json.loads(canonical_json_bytes(list(frozen_live_records)))
    if live_records != spec["live_direction0_map"]["ordered_records"]:
        raise StageSDirection0DirectBlindReductionError(
            "Kira verifier did not receive the frozen live map"
        )
    expected_indices = {tuple(record[0]) for record in live_records}
    manifest_path = _safe_raw_path(dynamic_root, kira["manifest_path"])
    graph = verify_bundle_manifest(manifest_path, bundle_root=dynamic_root)
    manifest = read_artifact(
        manifest_path, expected_content_hash=kira["manifest_sha256"]
    )
    if graph.manifest_hash != kira["manifest_sha256"] or graph.artifact_count != 7:
        raise StageSDirection0DirectBlindReductionError(
            "DynamicKira bundle closure changed"
        )

    spec_snapshot = _strict_artifact(
        _safe_raw_path(dynamic_root, kira["spec_snapshot_path"]),
        artifact_type="DynamicKiraReductionSpec",
        content_hash=kira["spec_snapshot_sha256"],
        spec_hash=kira["spec_sha256"],
    )
    input_artifact = _strict_artifact(
        _safe_raw_path(dynamic_root, kira["input_artifact_path"]),
        artifact_type="DynamicKiraReductionInputs",
        content_hash=kira["input_artifact_sha256"],
        spec_hash=kira["spec_sha256"],
    )
    raw_output = _strict_artifact(
        _safe_raw_path(dynamic_root, kira["raw_output_artifact_path"]),
        artifact_type="DynamicKiraRawOutputs",
        content_hash=kira["raw_output_artifact_sha256"],
        spec_hash=kira["spec_sha256"],
    )
    table = _strict_artifact(
        _safe_raw_path(dynamic_root, kira["reduction_table_path"]),
        artifact_type="DynamicKiraSourceReductionTable",
        content_hash=kira["reduction_table_sha256"],
        spec_hash=kira["spec_sha256"],
    )
    if spec_snapshot["payload"].get("dynamic_kira_spec", {}).get("stage_id") != (
        "5pt-graph-summed-dynamic-kira-reduction-v1"
    ):
        raise StageSDirection0DirectBlindReductionError(
            "DynamicKira embedded spec changed"
        )

    raw_specs = (
        ("raw_integralfamilies_path", "raw_integralfamilies_sha256"),
        ("raw_kinematics_path", "raw_kinematics_sha256"),
        ("raw_targets_path", "raw_targets_sha256"),
        ("raw_reduction_rules_path", "raw_reduction_rules_sha256"),
        ("raw_masters_path", "raw_masters_sha256"),
        ("raw_kira_log_path", "raw_kira_log_sha256"),
        ("raw_stdout_log_path", "raw_stdout_log_sha256"),
    )
    raw_paths: dict[str, Path] = {}
    for path_key, hash_key in raw_specs:
        path = _safe_raw_path(dynamic_root, kira[path_key])
        if _sha256_file(path) != kira[hash_key]:
            raise StageSDirection0DirectBlindReductionError(
                f"raw DynamicKira file changed: {path_key}"
            )
        raw_paths[path_key] = path

    input_payload = _mapping(input_artifact["payload"], "Kira inputs")
    sources = list(_sequence(input_payload["sources"], "Kira sources"))
    if (
        len(sources) != kira["source_count"]
        or len({tuple(source["indices"]) for source in sources}) != len(sources)
        or canonical_json_hash(sources) != input_payload["source_inventory_sha256"]
    ):
        raise StageSDirection0DirectBlindReductionError(
            "DynamicKira input source inventory changed"
        )
    selected_inputs = _selected_input_records(sources, expected_indices)
    if (
        canonical_json_hash(selected_inputs) != kira["selected_input_records_sha256"]
        or [record["source_ordinal"] for record in selected_inputs]
        != kira["selected_source_ordinals"]
        or any(
            record["topology"] != "external_bubble"
            or record["scaleless"] is not True
            for record in selected_inputs
        )
    ):
        raise StageSDirection0DirectBlindReductionError(
            "selected DynamicKira input rows changed"
        )

    output_run = _mapping(raw_output["payload"]["run"], "raw Kira output")
    stored_rules = list(_sequence(output_run["rules"], "stored raw Kira rules"))
    if (
        len(stored_rules) != kira["raw_rule_count"]
        or len({tuple(rule["lhs_indices"]) for rule in stored_rules})
        != len(stored_rules)
    ):
        raise StageSDirection0DirectBlindReductionError(
            "stored raw Kira rule inventory changed"
        )
    selected_stored_rules = [
        rule for rule in stored_rules if tuple(rule["lhs_indices"]) in expected_indices
    ]
    if (
        canonical_json_hash(selected_stored_rules)
        != kira["selected_raw_zero_rules_sha256"]
        or any(rule["terms"] != [] for rule in selected_stored_rules)
    ):
        raise StageSDirection0DirectBlindReductionError(
            "selected stored raw Kira zero rules changed"
        )

    raw_text = raw_paths["raw_reduction_rules_path"].read_text(encoding="utf-8")
    raw_zero_map = _raw_rule_zero_map(raw_text)
    if len(raw_zero_map) != kira["raw_rule_count"] or any(
        raw_zero_map.get(indices) is not True for indices in expected_indices
    ):
        raise StageSDirection0DirectBlindReductionError(
            "selected live raw Kira rules are not explicit zero rows"
        )
    selected_live_raw_rules = [
        {"lhs_indices": list(indices), "terms": []}
        for indices in sorted(expected_indices)
    ]
    if canonical_json_hash(selected_live_raw_rules) != kira["selected_raw_zero_rules_sha256"]:
        raise StageSDirection0DirectBlindReductionError(
            "live raw Kira selected-row commitment changed"
        )

    target_text = raw_paths["raw_targets_path"].read_text(encoding="utf-8")
    target_indices = [
        _parse_indices(match.group("indices"))
        for match in _KIRA_TARGET_RE.finditer(target_text)
    ]
    if (
        len(target_indices) != kira["source_count"]
        or len(set(target_indices)) != len(target_indices)
        or not expected_indices <= set(target_indices)
    ):
        raise StageSDirection0DirectBlindReductionError(
            "raw Kira targets do not contain the five live rows exactly"
        )

    table_payload = _mapping(table["payload"], "DynamicKira table")
    rows = list(_sequence(table_payload["rows"], "DynamicKira rows"))
    if (
        len(rows) != kira["source_count"]
        or len({tuple(row["indices"]) for row in rows}) != len(rows)
        or canonical_json_hash(rows) != table_payload["row_table_sha256"]
        or table_payload["coefficient_field"]["field"] != kira["coefficient_field"]
        or table_payload["coefficient_field"]["preserved_symbol"]
        != kira["preserved_dimension_symbol"]
    ):
        raise StageSDirection0DirectBlindReductionError(
            "normalized DynamicKira table changed"
        )
    selected_rows = _selected_normalized_rows(rows, expected_indices)
    if (
        canonical_json_hash(selected_rows)
        != kira["selected_normalized_zero_rows_sha256"]
        or [row["source_ordinal"] for row in selected_rows]
        != kira["selected_source_ordinals"]
        or any(
            row["raw_kira_status"] != "KIRA_EXPLICIT_ZERO"
            or row["same_D_terms"] != []
            or row["shifted_terms"] != []
            or row["topology"] != "external_bubble"
            or row["scaleless_witness"]["kira_raw_zero_confirmed"] is not True
            for row in selected_rows
        )
    ):
        raise StageSDirection0DirectBlindReductionError(
            "selected normalized DynamicKira rows changed"
        )

    output_hashes = _mapping(output_run["output_files_sha256"], "raw output hashes")
    expected_output_hashes = {
        "masters": kira["raw_masters_sha256"],
        "reduction_rules": kira["raw_reduction_rules_sha256"],
        "kira_log": kira["raw_kira_log_sha256"],
        "stdout_log": kira["raw_stdout_log_sha256"],
    }
    if dict(output_hashes) != expected_output_hashes:
        raise StageSDirection0DirectBlindReductionError(
            "raw Kira output artifact does not bind the live files"
        )

    try:
        integralfamilies = yaml.safe_load(
            raw_paths["raw_integralfamilies_path"].read_text(encoding="utf-8")
        )
        kinematics = yaml.safe_load(
            raw_paths["raw_kinematics_path"].read_text(encoding="utf-8")
        )
    except (UnicodeError, yaml.YAMLError) as exc:
        raise StageSDirection0DirectBlindReductionError(
            f"cannot parse raw Kira route configuration: {exc}"
        ) from exc
    if not isinstance(integralfamilies, Mapping) or not isinstance(kinematics, Mapping):
        raise StageSDirection0DirectBlindReductionError(
            "raw Kira route configuration is not an object"
        )

    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "opened_after_live_map_sha256": canonical_json_hash(live_records),
        "manifest_sha256": kira["manifest_sha256"],
        "bundle_artifact_count": graph.artifact_count,
        "input_artifact_sha256": kira["input_artifact_sha256"],
        "raw_output_artifact_sha256": kira["raw_output_artifact_sha256"],
        "reduction_table_sha256": kira["reduction_table_sha256"],
        "raw_integralfamilies_sha256": kira["raw_integralfamilies_sha256"],
        "raw_kinematics_sha256": kira["raw_kinematics_sha256"],
        "raw_targets_sha256": kira["raw_targets_sha256"],
        "raw_reduction_rules_sha256": kira["raw_reduction_rules_sha256"],
        "source_count": len(sources),
        "raw_rule_count": len(stored_rules),
        "selected_row_count": len(selected_rows),
        "selected_input_records": selected_inputs,
        "selected_input_records_sha256": canonical_json_hash(selected_inputs),
        "selected_raw_zero_rules": selected_live_raw_rules,
        "selected_raw_zero_rules_sha256": canonical_json_hash(
            selected_live_raw_rules
        ),
        "selected_normalized_zero_rows": selected_rows,
        "selected_normalized_zero_rows_sha256": canonical_json_hash(selected_rows),
        "all_five_raw_rules_are_explicit_zero": True,
        "all_five_same_D_and_shifted_rows_are_empty": True,
        "preserved_dimension_symbol": table_payload["coefficient_field"][
            "preserved_symbol"
        ],
        "stage_s_coefficient_field": "GF(1000273)",
        "dynamic_kira_coefficient_field": kira["coefficient_field"],
        "bridge_coefficient_mod_prime_read_for_arithmetic": False,
        "cross_prime_arithmetic_performed": False,
        "known_numerator_formula_or_benchmark_consumed": False,
    }
    return _KiraEvidence(
        payload=payload,
        input_artifact_hash=kira["input_artifact_sha256"],
        raw_output_artifact_hash=kira["raw_output_artifact_sha256"],
        table_hash=kira["reduction_table_sha256"],
        manifest_hash=kira["manifest_sha256"],
        integralfamilies=integralfamilies,
        kinematics=kinematics,
    )


def _canonical_route_proof_records(
    spec: Mapping[str, Any],
    live_records: Sequence[Sequence[Any]],
    integralfamilies: Mapping[str, Any],
    kinematics: Mapping[str, Any],
) -> list[dict[str, Any]]:
    proof = spec["canonical_route_scaleless_proof"]
    families = list(
        _sequence(integralfamilies.get("integralfamilies"), "integral families")
    )
    if len(families) != 1:
        raise StageSDirection0DirectBlindReductionError(
            "raw Kira integral-family count changed"
        )
    family = _mapping(families[0], "raw Kira integral family")
    if set(kinematics) != {"kinematics"}:
        raise StageSDirection0DirectBlindReductionError(
            "raw Kira kinematics wrapper changed"
        )
    kinematics = _mapping(kinematics["kinematics"], "raw Kira kinematics")
    propagators = list(_sequence(family.get("propagators"), "Kira propagators"))
    expected_momenta = [
        "ell_1",
        "ell_1+k1",
        "ell_1+k1+k2",
        "ell_1+k1+k2+k3",
        "ell_1+k1+k2+k3+k4",
    ]
    if (
        family.get("name") != spec["upstream_dynamic_kira"]["family_id"]
        or family.get("loop_momenta") != ["ell_1"]
        or family.get("top_level_sectors") != [31]
        or len(propagators) != 5
        or [propagator[0] for propagator in propagators] != expected_momenta
        or any(propagator[1] != 0 for propagator in propagators)
    ):
        raise StageSDirection0DirectBlindReductionError(
            "raw Kira canonical propagator routes changed"
        )
    if (
        kinematics.get("incoming_momenta") != ["k1", "k2", "k3", "k4", "k5"]
        or kinematics.get("momentum_conservation") != ["k5", "-k1-k2-k3-k4"]
    ):
        raise StageSDirection0DirectBlindReductionError(
            "raw Kira momentum-conservation convention changed"
        )
    scalar_rules = list(
        _sequence(kinematics.get("scalarproduct_rules"), "scalar-product rules")
    )
    massless = {
        tuple(rule[0]): rule[1]
        for rule in scalar_rules
        if isinstance(rule, list)
        and len(rule) == 2
        and isinstance(rule[0], list)
        and len(rule[0]) == 2
        and rule[0][0] == rule[0][1]
    }
    if any(massless.get((f"k{leg}", f"k{leg}")) != 0 for leg in range(1, 6)):
        raise StageSDirection0DirectBlindReductionError(
            "raw Kira external masslessness relations changed"
        )

    shifts = proof["canonical_route_shift_coefficients_in_k1_to_k5_basis"]
    allowed = {tuple(pair) for pair in proof["allowed_positive_denominator_pairs_zero_based"]}
    records: list[dict[str, Any]] = []
    for raw in live_records:
        exponents = list(raw[0])
        if (
            len(exponents) != 5
            or any(value not in (0, 1) for value in exponents)
            or sum(exponents) != 2
        ):
            raise StageSDirection0DirectBlindReductionError(
                "route proof only accepts two unit positive denominator powers"
            )
        positions = [index for index, value in enumerate(exponents) if value]
        pair = tuple(positions)
        if pair not in allowed:
            raise StageSDirection0DirectBlindReductionError(
                "nonadjacent or massive bubble cannot use the registered scaleless theorem"
            )
        left, right = positions
        if pair == (0, 4):
            raw_difference = [
                shifts[left][index] - shifts[right][index] for index in range(5)
            ]
            reduced_difference = [0, 0, 0, 0, 1]
            leg = 5
        else:
            raw_difference = [
                shifts[right][index] - shifts[left][index] for index in range(5)
            ]
            reduced_difference = list(raw_difference)
            leg = right
        expected_unit = [1 if index == leg - 1 else 0 for index in range(5)]
        if reduced_difference != expected_unit:
            raise StageSDirection0DirectBlindReductionError(
                "canonical route difference is not one external momentum"
            )
        records.append(
            {
                "indices": exponents,
                "positive_denominator_positions_zero_based": positions,
                "canonical_route_shifts": [shifts[left], shifts[right]],
                "oriented_difference_before_momentum_conservation": raw_difference,
                "difference_after_momentum_conservation": reduced_difference,
                "massless_external_leg_one_based": leg,
                "only_available_external_scale": f"k{leg}^2=0",
                "independent_dimreg_conclusion": "SCALELESS_ZERO",
            }
        )
    if (
        len(records) != proof["proof_record_count"]
        or canonical_json_hash(records) != proof["proof_records_sha256"]
    ):
        raise StageSDirection0DirectBlindReductionError(
            "canonical route scaleless proof commitment changed"
        )
    return records


@dataclass(frozen=True, slots=True)
class _ComputedReduction:
    live_map: Mapping[str, Any]
    kira_witness: Mapping[str, Any]
    route_witness: Mapping[str, Any]
    certificate: Mapping[str, Any]


def _base_stage_s_hashes(spec: Mapping[str, Any]) -> list[str]:
    upstream = spec["upstream_stage_s_4D"]
    return [
        upstream["certificate_sha256"],
        upstream["clean_replay_sha256"],
        upstream["profile_sha256"],
        upstream["direction0_sha256"],
    ]


def _compute_reduction(
    spec: Mapping[str, Any],
    *,
    stage_s_artifact_root: Path,
    dynamic_kira_artifact_root: Path,
) -> _ComputedReduction:
    spec_hash = stage_spec_hash(spec)
    live = _rebuild_live_direction0_map(spec, stage_s_artifact_root)
    live_artifact = make_artifact(
        artifact_type=LIVE_MAP_TYPE,
        spec_hash=spec_hash,
        payload=live.payload,
        upstream_hashes=[
            *_base_stage_s_hashes(spec),
            *live.descriptor_chunk_hashes,
            *live.direction_support_chunk_hashes,
            spec["upstream_stage_s_4D"]["descriptor_inventory_sha256"],
            spec["upstream_stage_s_4D"]["scalar_polynomial_cache_sha256"],
        ],
    )

    # This call is deliberately below the completed live-map artifact.
    kira = _verify_dynamic_kira_after_live_map(
        spec,
        dynamic_kira_artifact_root,
        live.payload["scalar_exponent_records"],
    )
    kira_artifact = make_artifact(
        artifact_type=KIRA_WITNESS_TYPE,
        spec_hash=spec_hash,
        payload=kira.payload,
        upstream_hashes=[
            live_artifact["content_hash"],
            kira.manifest_hash,
            kira.input_artifact_hash,
            kira.raw_output_artifact_hash,
            kira.table_hash,
        ],
    )

    proof_records = _canonical_route_proof_records(
        spec,
        live.payload["scalar_exponent_records"],
        kira.integralfamilies,
        kira.kinematics,
    )
    route_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "family_id": spec["upstream_dynamic_kira"]["family_id"],
        "canonical_Y_order": spec["canonical_route_scaleless_proof"][
            "canonical_Y_order"
        ],
        "canonical_route_shift_coefficients_in_k1_to_k5_basis": spec[
            "canonical_route_scaleless_proof"
        ]["canonical_route_shift_coefficients_in_k1_to_k5_basis"],
        "momentum_conservation_relation": spec[
            "canonical_route_scaleless_proof"
        ]["momentum_conservation_relation"],
        "masslessness_relations": spec["canonical_route_scaleless_proof"][
            "masslessness_relations"
        ],
        "theorem_id": spec["canonical_route_scaleless_proof"]["theorem_id"],
        "regularization_scope": spec["canonical_route_scaleless_proof"][
            "regularization_scope"
        ],
        "proof_record_count": len(proof_records),
        "proof_records": proof_records,
        "proof_records_sha256": canonical_json_hash(proof_records),
        "all_five_integrals_rowwise_scaleless_zero": True,
        "raw_integralfamily_routes_and_kinematics_parsed_live": True,
        "fixed_profile_coefficients_used_to_select_route_proof": False,
        "formal_zero_tree_external_graphs_entered_route_proof": False,
        "known_numerator_formula_or_benchmark_consumed": False,
    }
    route_artifact = make_artifact(
        artifact_type=ROUTE_WITNESS_TYPE,
        spec_hash=spec_hash,
        payload=route_payload,
        upstream_hashes=[
            live_artifact["content_hash"],
            kira_artifact["content_hash"],
            kira.input_artifact_hash,
        ],
    )

    blocked = spec["blocked_obligation"]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "stage_s_live_map_rebuild_sha256": live_artifact["content_hash"],
        "dynamic_kira_five_zero_witness_sha256": kira_artifact["content_hash"],
        "canonical_route_scaleless_witness_sha256": route_artifact["content_hash"],
        "fixed_profile_id": spec["upstream_stage_s_4D"]["fixed_profile_id"],
        "fixed_profile_prime": spec["upstream_stage_s_4D"][
            "fixed_profile_prime"
        ],
        "direction_index": 0,
        "direct_scalar_exponent_input_count": len(
            live.payload["scalar_exponent_records"]
        ),
        "direct_scalar_exponent_input_sha256": live.payload[
            "scalar_exponent_records_sha256"
        ],
        "all_input_coefficients_nonzero": True,
        "raw_kira_explicit_zero_row_count": 5,
        "normalized_same_D_zero_row_count": 5,
        "normalized_shifted_zero_row_count": 5,
        "independent_canonical_route_scaleless_proof_count": 5,
        "three_way_AND_raw_table_route_passed": True,
        "reduced_same_D_record_count": 0,
        "reduced_same_D_records": [],
        "reduced_same_D_records_sha256": canonical_json_hash([]),
        "reduced_shifted_record_count": 0,
        "reduced_shifted_records": [],
        "reduced_shifted_records_sha256": canonical_json_hash([]),
        "cross_row_cancellation_used": False,
        "cross_prime_arithmetic_performed": False,
        "dynamic_kira_bridge_coefficients_consumed": False,
        "global_zero_tree_blocked_descriptor_count": blocked[
            "global_zero_tree_blocked_descriptor_count"
        ],
        "direction0_zero_tree_blocked_support_record_count": blocked[
            "direction0_zero_tree_blocked_support_record_count"
        ],
        "direction0_zero_tree_blocked_support_records_sha256": blocked[
            "direction0_zero_tree_blocked_support_records_sha256"
        ],
        "blocked_status": blocked["blocked_status"],
        "blocked_support_not_called_zero_scaleless_or_IBP_reducible": True,
        "formal_external_graph_and_direct_loop_external_bubble_are_distinct_objects": True,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            *_base_stage_s_hashes(spec),
            spec["upstream_dynamic_kira"]["manifest_sha256"],
            spec["upstream_dynamic_kira"]["input_artifact_sha256"],
            spec["upstream_dynamic_kira"]["raw_output_artifact_sha256"],
            spec["upstream_dynamic_kira"]["reduction_table_sha256"],
            live_artifact["content_hash"],
            kira_artifact["content_hash"],
            route_artifact["content_hash"],
        ],
    )
    return _ComputedReduction(
        live_map=live_artifact,
        kira_witness=kira_artifact,
        route_witness=route_artifact,
        certificate=certificate,
    )


def _atomic_store(root: Path, artifact: Mapping[str, Any]) -> Path:
    verify_artifact(artifact)
    path = _cas_path(root, artifact["artifact_type"], artifact["content_hash"])
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (
        json.dumps(
            artifact,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{artifact['content_hash']}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            existing = read_artifact(path, expected_content_hash=artifact["content_hash"])
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise StageSDirection0DirectBlindReductionError(
                    "create-once CAS path contains a different artifact"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _store_computed(root: Path, computed: _ComputedReduction) -> None:
    for artifact in (
        computed.live_map,
        computed.kira_witness,
        computed.route_witness,
        computed.certificate,
    ):
        _atomic_store(root, artifact)


def _verify_stored_computed(root: Path, computed: _ComputedReduction) -> None:
    for artifact in (
        computed.live_map,
        computed.kira_witness,
        computed.route_witness,
        computed.certificate,
    ):
        stored = read_artifact(
            _cas_path(root, artifact["artifact_type"], artifact["content_hash"]),
            expected_content_hash=artifact["content_hash"],
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise StageSDirection0DirectBlindReductionError(
                f"stored {artifact['artifact_type']} differs from live rebuild"
            )


def _resolve_public_paths(
    spec_path: str | Path,
    artifact_root: str | Path,
    stage_s_artifact_root: str | Path,
    dynamic_kira_artifact_root: str | Path,
) -> tuple[Path, Path, Path, Path, Path]:
    cwd = Path.cwd().resolve(strict=False)
    resolved_spec = Path(spec_path).resolve(strict=True)
    resolved_output = Path(artifact_root).resolve(strict=False)
    resolved_stage_s = Path(stage_s_artifact_root).resolve(strict=True)
    resolved_dynamic = Path(dynamic_kira_artifact_root).resolve(strict=True)
    return cwd, resolved_spec, resolved_output, resolved_stage_s, resolved_dynamic


def build_stage_s_direction0_direct_blind_reduction(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    stage_s_artifact_root: str | Path = DEFAULT_STAGE_S_ARTIFACT_ROOT,
    dynamic_kira_artifact_root: str | Path = DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Build create-once roots and immediately perform a strict clean replay."""

    (
        frozen_cwd,
        resolved_spec,
        resolved_output,
        resolved_stage_s,
        resolved_dynamic,
    ) = _resolve_public_paths(
        spec_path,
        artifact_root,
        stage_s_artifact_root,
        dynamic_kira_artifact_root,
    )
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    _precheck_stage_s_root(spec, resolved_stage_s)
    computed = _compute_reduction(
        spec,
        stage_s_artifact_root=resolved_stage_s,
        dynamic_kira_artifact_root=resolved_dynamic,
    )
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise StageSDirection0DirectBlindReductionError(
            "CWD or StageSpec changed during blind reduction"
        )
    _store_computed(resolved_output, computed)
    replay = replay_stage_s_direction0_direct_blind_reduction(
        computed.certificate["content_hash"],
        spec_path=resolved_spec,
        artifact_root=resolved_output,
        stage_s_artifact_root=resolved_stage_s,
        dynamic_kira_artifact_root=resolved_dynamic,
    )
    return {
        "ok": True,
        "status": STATUS,
        "certificate_sha256": computed.certificate["content_hash"],
        "clean_replay_sha256": replay["clean_replay_sha256"],
        "direction_index": 0,
        "direct_input_row_count": 5,
        "direct_reduced_row_count": 0,
        "direction0_zero_tree_blocked_support_record_count": 8_960,
        "all_207_directions_reduced": False,
        "scientific_full_numerator_certificate": False,
    }


def replay_stage_s_direction0_direct_blind_reduction(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    stage_s_artifact_root: str | Path = DEFAULT_STAGE_S_ARTIFACT_ROOT,
    dynamic_kira_artifact_root: str | Path = DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Rebuild the live map, raw/table witness, and route proof from sources."""

    certificate_sha256 = _require_hash(certificate_sha256, "certificate")
    (
        frozen_cwd,
        resolved_spec,
        resolved_output,
        resolved_stage_s,
        resolved_dynamic,
    ) = _resolve_public_paths(
        spec_path,
        artifact_root,
        stage_s_artifact_root,
        dynamic_kira_artifact_root,
    )
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    _precheck_stage_s_root(spec, resolved_stage_s)
    expected = _compute_reduction(
        spec,
        stage_s_artifact_root=resolved_stage_s,
        dynamic_kira_artifact_root=resolved_dynamic,
    )
    if certificate_sha256 != expected.certificate["content_hash"]:
        raise StageSDirection0DirectBlindReductionError(
            "requested certificate differs from the live scientific rebuild"
        )
    _verify_stored_computed(resolved_output, expected)
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise StageSDirection0DirectBlindReductionError(
            "CWD or StageSpec changed during clean replay"
        )
    replay_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "stage_s_live_direction0_map_rebuilt_before_kira_open": True,
        "all_389_descriptor_chunks_replayed_for_direction0_components": True,
        "all_16620_direction0_support_records_rejoined": True,
        "all_7660_direct_records_recomputed_to_five_scalar_rows": True,
        "all_five_raw_kira_zero_rules_reparsed": True,
        "all_five_normalized_same_D_and_shifted_zero_rows_reverified": True,
        "all_five_canonical_route_scaleless_proofs_rebuilt": True,
        "three_way_AND_raw_table_route_reverified": True,
        "direction0_direct_reduced_same_D_and_shifted_records": [],
        "direction0_zero_tree_blocked_support_record_count": 8_960,
        "direction0_zero_tree_blocked_support_resolved": False,
        "cross_prime_arithmetic_performed": False,
        "all_207_directions_reduced": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    replay = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=replay_payload,
        upstream_hashes=[
            certificate_sha256,
            expected.live_map["content_hash"],
            expected.kira_witness["content_hash"],
            expected.route_witness["content_hash"],
            *_base_stage_s_hashes(spec),
            spec["upstream_dynamic_kira"]["manifest_sha256"],
            spec["upstream_dynamic_kira"]["reduction_table_sha256"],
            spec["upstream_dynamic_kira"]["raw_output_artifact_sha256"],
        ],
    )
    _atomic_store(resolved_output, replay)
    return {
        "ok": True,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": replay["content_hash"],
        "direct_input_row_count": 5,
        "direct_reduced_row_count": 0,
        "direction0_zero_tree_blocked_support_record_count": 8_960,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_DYNAMIC_KIRA_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DEFAULT_STAGE_S_ARTIFACT_ROOT",
    "KIRA_WITNESS_TYPE",
    "LIVE_MAP_TYPE",
    "ROUTE_WITNESS_TYPE",
    "STAGE_ID",
    "STATUS",
    "StageSDirection0DirectBlindReductionError",
    "build_stage_s_direction0_direct_blind_reduction",
    "load_stage_spec",
    "replay_stage_s_direction0_direct_blind_reduction",
    "stage_spec_hash",
    "validate_stage_spec",
]
