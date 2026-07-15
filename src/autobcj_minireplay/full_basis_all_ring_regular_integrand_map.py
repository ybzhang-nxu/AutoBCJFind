"""Coefficient-free FullBasis maps for all twelve one-loop ring channels.

The frozen :mod:`full_basis_regular_integrand_map` materializes the natural
``R_12345`` channel.  This module extends only its structural construction:
the same frozen 1,127 orbit coordinates are combined with every row of the
exact 297-by-12 graph-to-ring matrix.  No affine solution vector, kernel
coefficient, reduction table, known numerator, or amplitude target is read.

Each channel owns a natural five-denominator basis ordered by its ring word.
This distinction is essential: a non-standard ordering cannot in general be
forced into the hard-coded ``R_12345`` denominator prefixes.  Crossing back to
the base word is audited graph by graph and descendant by descendant.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Iterable, Mapping, Sequence
import heapq

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from .graph_color_registry import (
    build_graph_color_registry,
    graph_crossing_action,
    verify_graph_color_registry,
)
from . import full_basis_regular_integrand_map as regular_map
from . import full_basis_residual_support_classification as residual


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/full_basis_all_ring_regular_integrand_map_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/full-basis-all-ring-regular-integrand-map"
DEFAULT_MAP_ARTIFACT_ROOT = regular_map.DEFAULT_ARTIFACT_ROOT
DEFAULT_DICTIONARY_ARTIFACT_ROOT = residual.DEFAULT_ARTIFACT_ROOT

STAGE_ID = "5pt-full-basis-all-ring-regular-integrand-map-v1"
STATUS_READY = "FULL_BASIS_ALL_RING_STRUCTURAL_MAP_READY_DESCRIPTOR_COVERAGE_BLOCKED"
STATUS_PENDING = "FULL_BASIS_ALL_RING_SCRATCH_RESULT_PENDING"
CHANNEL_MAP_TYPE = "FullBasisAllRingRouteSourceMap"
CHANNEL_UNION_TYPE = "FullBasisAllRingDescriptorSourceUnion"
CROSSING_TYPE = "FullBasisAllRingCrossingCommitment"
COVERAGE_BLOCKER_TYPE = "FullBasisAllRingDescriptorCoverageBlocker"
COVERAGE_SUCCESS_TYPE = "FullBasisAllRingDescriptorCoverageSuccess"
CERTIFICATE_TYPE = "FullBasisAllRingRegularIntegrandMap"
CLEAN_REPLAY_TYPE = "FullBasisAllRingRegularIntegrandMapCleanReplay"
REGISTERED_FULL_SCAN_RESULTS_SHA256 = (
    "b26ff19db57f8b832636a8351643ab11e840f29f21e8ce50fa24d039e8a618a5"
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


class FullBasisAllRingRegularIntegrandMapError(ValueError):
    """A channel map, crossing audit, descriptor union, or coverage gate changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAllRingRegularIntegrandMapError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAllRingRegularIntegrandMapError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAllRingRegularIntegrandMapError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise FullBasisAllRingRegularIntegrandMapError(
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
        raise FullBasisAllRingRegularIntegrandMapError(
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
    return canonical_json_hash(scientific)


def _ordered_channel_entries(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [dict(_mapping(row, "ring channel")) for row in spec["ring_channels"]]


def validate_stage_spec(
    spec: Mapping[str, Any], *, allow_pending_results: bool = False
) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_regular_map",
            "upstream_graph_color",
            "coverage_dictionary",
            "ring_channels",
            "natural_channel_routing",
            "coefficient_free_scan",
            "crossing_contract",
            "registered_pilot",
            "registered_full_scan_results",
            "artifact_plan",
            "claim_boundary",
        },
        "all-ring StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "coefficient_free_all_12_ring_factorized_route_source_maps_and_descriptor_coverage"
    ):
        raise FullBasisAllRingRegularIntegrandMapError("StageSpec identity changed")

    pins = _mapping(spec["source_pins"], "source pins")
    for prefix in (
        "module",
        "script",
        "artifact_dag",
        "regular_map",
        "residual_classifier",
        "graph_registry",
        "color_projection",
    ):
        if _source_sha256(pins[f"{prefix}_path"]) != pins[f"{prefix}_sha256"]:
            raise FullBasisAllRingRegularIntegrandMapError(
                f"source pin {prefix} changed"
            )
    imports = _imported_modules(
        (ROOT / pins["module_path"]).read_text(encoding="utf-8")
    )
    forbidden = set(_sequence(pins["forbidden_production_imports"], "forbidden imports"))
    forbidden_suffixes = {name.rsplit(".", 1)[-1] for name in forbidden}
    opened = {
        name
        for name in imports
        if name in forbidden or name.rsplit(".", 1)[-1] in forbidden_suffixes
    }
    if opened:
        raise FullBasisAllRingRegularIntegrandMapError(
            f"forbidden production import opened: {sorted(opened)}"
        )

    map_upstream = _mapping(spec["upstream_regular_map"], "regular map upstream")
    map_spec_path = ROOT / map_upstream["stage_spec_path"]
    map_spec = regular_map.load_stage_spec(map_spec_path)
    if (
        _sha256_file(map_spec_path) != map_upstream["stage_spec_raw_sha256"]
        or regular_map.stage_spec_hash(map_spec)
        != map_upstream["stage_spec_sha256"]
        or map_upstream["target_ring_id"] != "R_12345"
        or map_upstream["target_word"] != [1, 2, 3, 4, 5]
        or map_upstream["graph_count"] != 297
        or map_upstream["selected_graph_count"] != 56
        or map_upstream["selected_graph_descendant_pair_count"] != 351
        or map_upstream["orbit_coordinate_count"] != 1127
        or map_upstream["active_standard_column_count"] != 10_463
        or map_upstream["selected_source_atom_count"] != 3_672_513
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "frozen R_12345 regular-map contract changed"
        )

    graph_upstream = _mapping(spec["upstream_graph_color"], "graph/color upstream")
    if (
        graph_upstream["graph_registry_sha256"]
        != map_upstream["graph_registry_sha256"]
        or graph_upstream["color_projection_certificate_sha256"]
        != map_upstream["color_projection_certificate_sha256"]
        or graph_upstream["graph_count"] != 297
        or graph_upstream["ring_channel_count"] != 12
        or graph_upstream["graph_to_ring_rank"] != 12
        or graph_upstream["graph_to_ring_zero_row_count"] != 105
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "graph/color projection contract changed"
        )

    coverage = _mapping(spec["coverage_dictionary"], "coverage dictionary")
    if (
        coverage["dictionary_sha256"]
        != "d1bec8584a866250309ce031cdaa7cc6363ea12ad026dc95f346df0d8e6c1c8e"
        or coverage["descriptor_count"] != 1_591_610
        or coverage["ordered_chunk_count"] != 389
        or coverage["descriptor_schema_id"] != residual.DESCRIPTOR_SCHEMA_ID
        or coverage["coverage_is_tested_independently_per_ring_channel"] is not True
        or coverage["R_12345_coverage_is_not_assumed_for_other_channels"] is not True
        or coverage["residual_direction_artifacts_opened"] is not False
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "coverage-dictionary boundary changed"
        )

    channels = _ordered_channel_entries(spec)
    expected_ids = [
        "R_12345",
        "R_12354",
        "R_12435",
        "R_12453",
        "R_12534",
        "R_12543",
        "R_13245",
        "R_13254",
        "R_13425",
        "R_13524",
        "R_14235",
        "R_14325",
    ]
    if [row.get("ring_id") for row in channels] != expected_ids:
        raise FullBasisAllRingRegularIntegrandMapError("ring channel order changed")
    for row in channels:
        word = row.get("word")
        if (
            not isinstance(word, list)
            or sorted(word) != [1, 2, 3, 4, 5]
            or row.get("base_to_channel_permutation") != word
            or row.get("natural_denominator_ids")
            != ["Y1", "Y2", "Y3", "Y4", "Y5"]
            or row.get("selected_graph_count") != 56
            or row.get("regular_graph_count") != 31
            or row.get("formal_external_graph_count") != 25
            or row.get("regular_descendant_pair_count") != 151
            or row.get("formal_external_descendant_pair_count") != 200
            or row.get("selected_source_atom_count") != 3_672_513
        ):
            raise FullBasisAllRingRegularIntegrandMapError(
                f"ring channel registration changed for {row.get('ring_id')}"
            )
        for key in ("selected_graph_ids_sha256", "channel_projection_sha256"):
            _require_hash(row.get(key), f"{row['ring_id']} {key}")

    routing = _mapping(spec["natural_channel_routing"], "natural routing")
    if routing != {
        "denominator_definition": "Y_i^(R)=(ell+sum_{j<i} k_{word_j})^2",
        "channel_word_order_is_not_replaced_by_12345": True,
        "shift_coefficients_are_stored_in_physical_label_order": True,
        "canonical_Y_index_is_computed_after_reordering_into_channel_word_order": True,
        "noncanonical_master_route_squares_are_retained": True,
        "alternate_route_supports_must_agree": True,
        "legacy_hardcoded_prefix_negative_control": {
            "ring_id": "R_12354",
            "graph_id": "G5L2-12a3c6262f800f0029025d6bd2f94b3d1a2062e0fb03a574f5a01c0dfe392663",
            "route": [1, [1, 1, 1, 0, 1]],
            "required_error": "selected graph loop edge left the canonical Y family",
        },
    }:
        raise FullBasisAllRingRegularIntegrandMapError(
            "natural-channel routing contract changed"
        )

    scan = _mapping(spec["coefficient_free_scan"], "coefficient-free scan")
    if (
        scan["coordinate_indices"] != list(range(1127))
        or scan["pilot_coordinate_indices"] != [0, 1, 2, 3, 7, 11, 19, 31]
        or scan["active_standard_column_count"] != 10_463
        or scan["per_channel_raw_structural_atom_count"] != 3_672_513
        or scan["all_channel_raw_structural_atom_count"] != 44_070_156
        or scan["descriptor_schema_id"] != residual.DESCRIPTOR_SCHEMA_ID
        or scan["descriptor_component_format"]
        != list(residual.DESCRIPTOR_COMPONENT_FORMAT)
        or scan["source_union_key"]
        != ["source_category", "physical_source_descriptor_sha256"]
        or scan["denominator_source_union_key"]
        != "natural_channel_Y_powers_a1_to_a5"
        or scan["maximum_parallel_channel_workers"] != 12
        or any(
            scan[key] is not False
            for key in (
                "Q_lift_particular_opened",
                "kernel_coefficients_opened",
                "Kira_or_IBP_opened",
                "known_numerator_or_benchmark_opened",
                "integration_or_scaleless_filter_applied",
            )
        )
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "coefficient-free full scan contract changed"
        )

    crossing = _mapping(spec["crossing_contract"], "crossing contract")
    if crossing != {
        "base_ring_id": "R_12345",
        "graph_crossing_uses_live_registry": True,
        "all_297_graph_rows_checked_per_channel": True,
        "selected_56_graph_bijection_checked_per_channel": True,
        "ring_coefficient_relation": "c_R(p(g))=canonical_graph_sign*c_12345(g)",
        "descendants_compared_after_required_D5_cyclic_plus_reflection_minus_canonicalization": True,
        "base_R_route_source_map_must_match_frozen_anchor_byte_for_byte": True,
    }:
        raise FullBasisAllRingRegularIntegrandMapError(
            "crossing contract changed"
        )

    pilot = _mapping(spec["registered_pilot"], "registered pilot")
    if pilot != {
        "coordinate_indices": [0, 1, 2, 3, 7, 11, 19, 31],
        "channel_count": 12,
        "per_channel_raw_structural_atom_count": 24570,
        "per_channel_descriptor_count": 20515,
        "per_channel_category_source_union_count": 20515,
        "per_channel_denominator_source_union_count": 127,
        "crossing_commitment_sha256": "6e13a88362aa4599f4787a8619fa367caf19679c3e41ce269a1f199d79732c3c",
        "channel_summaries_sha256": "ee1a16958c9cb65fb7d99f782f6a0777dbb6036488946b84261bcb9c728f1b9a",
        "pilot_sha256": "29ea2ee0562070440f7df945a16721f2ec9bf27d60b863d555f6858f276d88d4",
        "base_R_anchor_byte_identical": True,
        "formal_CAS_written": False,
    }:
        raise FullBasisAllRingRegularIntegrandMapError(
            "registered pilot commitment changed"
        )

    results = spec["registered_full_scan_results"]
    if results is None:
        if not allow_pending_results:
            raise FullBasisAllRingRegularIntegrandMapError(
                "full-scan results are not registered"
            )
    else:
        result_object = _mapping(results, "registered full-scan results")
        if canonical_json_hash(result_object) != REGISTERED_FULL_SCAN_RESULTS_SHA256:
            raise FullBasisAllRingRegularIntegrandMapError(
                "registered full-scan result commitment changed"
            )
        _exact_keys(
            result_object,
            {"channels", "global_union"},
            "registered full-scan results",
        )
        result_rows = list(
            _sequence(result_object["channels"], "registered channel results")
        )
        if [row.get("ring_id") for row in result_rows] != expected_ids:
            raise FullBasisAllRingRegularIntegrandMapError(
                "registered full-scan channel order changed"
            )
        for row in result_rows:
            for key in (
                "descriptor_hashes_sha256",
                "category_source_union_sha256",
                "denominator_source_union_sha256",
                "covered_by_frozen_dictionary_sha256",
                "missing_from_frozen_dictionary_sha256",
                "frozen_dictionary_not_in_channel_sha256",
                "scan_commitment_sha256",
            ):
                _require_hash(row.get(key), f"{row.get('ring_id')} {key}")
            if row.get("missing_from_frozen_dictionary_count", 0):
                _require_hash(
                    row.get("first_missing_descriptor_sha256"),
                    f"{row.get('ring_id')} first missing descriptor",
                )
            if (
                row.get("raw_structural_atom_count") != 3_672_513
                or row.get("descriptor_count", 0) <= 0
                or row.get("category_source_union_count", 0) <= 0
                or row.get("denominator_source_union_count", 0) <= 0
                or row.get("covered_by_frozen_dictionary_count", 0)
                + row.get("missing_from_frozen_dictionary_count", 0)
                != row.get("descriptor_count")
                or row.get("coverage_complete")
                != (row.get("missing_from_frozen_dictionary_count") == 0)
            ):
                raise FullBasisAllRingRegularIntegrandMapError(
                    f"registered scan result changed for {row.get('ring_id')}"
                )
        global_union = _mapping(
            result_object["global_union"], "registered global union"
        )
        for key in (
            "global_descriptor_union_sha256",
            "global_new_vs_frozen_dictionary_sha256",
            "global_covered_by_frozen_dictionary_sha256",
            "frozen_dictionary_not_in_global_union_sha256",
            "channel_exclusive_descriptor_sha256s_sha256",
            "global_union_commitment_sha256",
        ):
            _require_hash(global_union.get(key), f"global union {key}")
        if (
            global_union.get("channel_count") != 12
            or global_union.get("sum_channel_descriptor_counts")
            != sum(row["descriptor_count"] for row in result_rows)
            or global_union.get("global_descriptor_union_count", 0) <= 0
            or global_union.get("global_covered_by_frozen_dictionary_count", 0)
            + global_union.get("global_new_vs_frozen_dictionary_count", 0)
            != global_union.get("global_descriptor_union_count")
            or sum(
                int(value)
                for value in global_union.get(
                    "channel_occurrence_multiplicity_histogram", {}
                ).values()
            )
            != global_union.get("global_descriptor_union_count")
        ):
            raise FullBasisAllRingRegularIntegrandMapError(
                "registered global-union result changed"
            )

    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if plan != {
        "channel_map_type": CHANNEL_MAP_TYPE,
        "channel_union_type": CHANNEL_UNION_TYPE,
        "crossing_type": CROSSING_TYPE,
        "coverage_blocker_type": COVERAGE_BLOCKER_TYPE,
        "coverage_success_type": COVERAGE_SUCCESS_TYPE,
        "certificate_type": CERTIFICATE_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "channel_map_count": 12,
        "channel_union_count": 12,
        "full_descriptor_records_serialized": False,
        "unions_are_full_scan_commitments_rebuilt_by_clean_replay": True,
        "content_addressed_create_once": True,
        "formal_CAS_requires_registered_full_scan_results": True,
    }:
        raise FullBasisAllRingRegularIntegrandMapError("artifact plan changed")

    claim = _mapping(spec["claim_boundary"], "claim boundary")
    expected_status = STATUS_PENDING if results is None else STATUS_READY
    if (
        claim["status"] != expected_status
        or claim["all_12_ring_route_source_maps_constructed"]
        is not (results is not None)
        or claim["per_channel_descriptor_source_unions_constructed"]
        is not (results is not None)
        or any(
            claim[key] is not False
            for key in (
                "Q_lift_particular_consumed",
                "kernel_coefficients_consumed",
                "integration_reduction_complete",
                "integration_zero_claim_made",
                "full_color_amplitude_computed",
                "H6_final_hard_gate_complete",
                "scientific_full_numerator_certificate",
            )
        )
    ):
        raise FullBasisAllRingRegularIntegrandMapError("claim boundary changed")


def load_stage_spec(
    path: str | Path = DEFAULT_SPEC_PATH, *, allow_pending_results: bool = False
) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAllRingRegularIntegrandMapError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec, allow_pending_results=allow_pending_results)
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
        raise FullBasisAllRingRegularIntegrandMapError(
            f"foreign {artifact_type} artifact"
        )
    return artifact


@dataclass(frozen=True, slots=True)
class FrozenInputs:
    base_graph_payload: Mapping[str, Any]
    orbit_payload: Mapping[str, Any]
    registry: Mapping[str, Any]
    ring_basis: tuple[Mapping[str, Any], ...]
    ring_rows: Mapping[str, Mapping[str, int]]
    upstream_hashes: tuple[str, ...]


def _load_frozen_inputs(
    spec: Mapping[str, Any], map_artifact_root: Path
) -> FrozenInputs:
    upstream = spec["upstream_regular_map"]
    map_spec_hash = upstream["stage_spec_sha256"]
    graph = _strict_artifact(
        map_artifact_root,
        upstream["graph_inventory_type"],
        upstream["graph_inventory_sha256"],
        map_spec_hash,
    )
    orbit = _strict_artifact(
        map_artifact_root,
        upstream["orbit_inventory_type"],
        upstream["orbit_inventory_sha256"],
        map_spec_hash,
    )
    support = _strict_artifact(
        map_artifact_root,
        upstream["support_inventory_type"],
        upstream["support_inventory_sha256"],
        map_spec_hash,
    )
    certificate = _strict_artifact(
        map_artifact_root,
        upstream["certificate_type"],
        upstream["certificate_sha256"],
        map_spec_hash,
    )
    clean = _strict_artifact(
        map_artifact_root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        map_spec_hash,
    )
    if (
        certificate["upstream_hashes"]
        != sorted(
            {
                upstream["graph_inventory_sha256"],
                upstream["orbit_inventory_sha256"],
                upstream["support_inventory_sha256"],
            }
        )
        or certificate["payload"].get("status")
        != "STRUCTURAL_INTEGRAND_MAP_ONLY_AWAITING_Q_LIFT_AND_BLIND_REDUCTION"
        or clean["payload"].get("certificate_sha256")
        != upstream["certificate_sha256"]
        or clean["payload"].get("integration_reduction_or_zero_claim_verified")
        is not False
        or support["payload"].get("integration_zero_claim") is not False
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "frozen regular-map dependency closure changed"
        )

    graph_upstream = spec["upstream_graph_color"]
    registry = build_graph_color_registry(ROOT / graph_upstream["graph_registry_spec_path"])
    verification = verify_graph_color_registry(
        registry, ROOT / graph_upstream["graph_registry_spec_path"]
    )
    if verification.registry_hash != graph_upstream["graph_registry_sha256"]:
        raise FullBasisAllRingRegularIntegrandMapError("graph registry hash changed")
    color = read_artifact(
        ROOT / graph_upstream["color_projection_certificate_path"],
        expected_content_hash=graph_upstream["color_projection_certificate_sha256"],
    )
    if (
        color["spec_hash"] != graph_upstream["color_projection_spec_sha256"]
        or color["payload"]["upstream"]["graph_registry_hash"]
        != graph_upstream["graph_registry_sha256"]
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "color projection binding changed"
        )
    projection = color["payload"]["ring_projection"]
    basis = tuple(dict(row) for row in projection["basis"])
    if list(basis) != [
        {"ring_id": row["ring_id"], "word": row["word"]}
        for row in _ordered_channel_entries(spec)
    ]:
        raise FullBasisAllRingRegularIntegrandMapError("live ring basis changed")
    rows: dict[str, dict[str, int]] = {}
    for row in projection["sparse_matrix"]:
        graph_id = row["graph_id"]
        if graph_id in rows:
            raise FullBasisAllRingRegularIntegrandMapError(
                "color projection repeats a graph row"
            )
        rows[graph_id] = {
            term["ring_id"]: int(term["coefficient"])
            for term in row["terms"]
        }
    if len(rows) != 297:
        raise FullBasisAllRingRegularIntegrandMapError(
            "color projection graph-row count changed"
        )
    return FrozenInputs(
        base_graph_payload=graph["payload"],
        orbit_payload=orbit["payload"],
        registry=registry,
        ring_basis=basis,
        ring_rows=rows,
        upstream_hashes=(
            upstream["graph_inventory_sha256"],
            upstream["orbit_inventory_sha256"],
            upstream["support_inventory_sha256"],
            upstream["certificate_sha256"],
            upstream["clean_replay_sha256"],
            graph_upstream["graph_registry_sha256"],
            graph_upstream["color_projection_certificate_sha256"],
        ),
    )


def _channel_relative_shift(
    values: Sequence[int], channel_word: Sequence[int]
) -> tuple[int, ...]:
    reordered = [int(values[label - 1]) for label in channel_word]
    return regular_map._normalise_shift(reordered)


def _channel_canonical_Y_index(
    values: Sequence[int], channel_word: Sequence[int]
) -> int | None:
    normalized = _channel_relative_shift(values, channel_word)
    return next(
        (
            index
            for index, prefix in enumerate(regular_map.LAYOUT_PREFIXES)
            if regular_map._normalise_shift(prefix) == normalized
        ),
        None,
    )


def _channel_loop_denominator_map(
    cycle: Sequence[Any],
    route: tuple[int, Sequence[int]],
    channel_word: Sequence[int],
) -> list[dict[str, Any]]:
    orientation, shifts = route
    running = list(shifts)
    positions = [tuple(running)]
    for tree in cycle[:-1]:
        for label in regular_map._tree_leaves(tree):
            running[label - 1] += 1
        positions.append(tuple(running))
    core_length = len(cycle)
    result = []
    for route_position, actual in enumerate(positions):
        effective = tuple(orientation * value for value in actual)
        target_index = _channel_canonical_Y_index(effective, channel_word)
        if target_index is None:
            raise FullBasisAllRingRegularIntegrandMapError(
                "selected graph loop edge left its natural channel Y family"
            )
        edge_index = core_length - 1 if route_position == 0 else route_position - 1
        result.append(
            {
                "edge_id": f"eL{edge_index}",
                "target_denominator": f"Y{target_index + 1}",
                "target_index": target_index,
                "actual_loop_orientation": orientation,
                "actual_shift_coefficients": list(actual),
            }
        )
    result.sort(key=lambda record: record["edge_id"])
    if len({record["target_index"] for record in result}) != core_length:
        raise FullBasisAllRingRegularIntegrandMapError(
            "natural channel loop-denominator map is not injective"
        )
    return result


def _channel_master_route_positions(
    word: Sequence[int],
    route: tuple[int, Sequence[int]],
    channel_word: Sequence[int],
) -> list[dict[str, Any]]:
    orientation, shifts = route
    running = list(shifts)
    result = []
    for position, label in enumerate(word):
        effective = tuple(orientation * value for value in running)
        canonical_index = _channel_canonical_Y_index(effective, channel_word)
        result.append(
            {
                "master_position": position,
                "physical_leg": label,
                "loop_orientation": orientation,
                "actual_shift_coefficients": list(running),
                "effective_square_shift_mod_momentum_conservation": list(
                    regular_map._normalise_shift(effective)
                ),
                "canonical_Y_index": canonical_index,
                "canonical_Y_id": (
                    f"Y{canonical_index + 1}" if canonical_index is not None else None
                ),
            }
        )
        running[label - 1] += 1
    return result


def _natural_denominator_records(channel_word: Sequence[int]) -> list[dict[str, Any]]:
    result = []
    running = [0] * 5
    for index, label in enumerate(channel_word):
        result.append(
            {
                "denominator_id": f"Y{index + 1}",
                "channel_position": index,
                "physical_shift_coefficients": list(running),
            }
        )
        running[label - 1] += 1
    return result


def _propagator_records(graph: Mapping[str, Any]) -> list[dict[str, Any]]:
    result = []
    for edge in graph["edges"]:
        if edge["edge_id"] not in graph["propagator_edge_ids"]:
            continue
        factor_class = (
            None
            if edge["kind"] == "loop"
            else regular_map._tree_factor_class(edge["leaf_set"])
        )
        result.append(
            {
                "edge_id": edge["edge_id"],
                "kind": edge["kind"],
                "leaf_set": edge["leaf_set"],
                "momentum": edge["momentum"],
                "denominator": edge["propagator"],
                "formal_factor_class": factor_class,
                "formal_inverse_retained": (
                    edge["kind"] == "tree"
                    and factor_class == "GENERIC_EXTERNAL_INVARIANT_RETAINED"
                ),
                "inverse_forbidden_due_to_zero_factor": (
                    edge["kind"] == "tree"
                    and factor_class
                    in {"MOMENTUM_CONSERVATION_ZERO", "MASSLESS_EXTERNAL_ZERO"}
                ),
            }
        )
    return result


def _build_channel_map(
    spec: Mapping[str, Any], inputs: FrozenInputs, channel: Mapping[str, Any]
) -> dict[str, Any]:
    ring_id = channel["ring_id"]
    channel_word = tuple(channel["word"])
    records = []
    class_counts: Counter[str] = Counter()
    family_counts: Counter[str] = Counter()
    descendant_counts: Counter[str] = Counter()
    selected_route_count_histogram: Counter[int] = Counter()
    for graph in inputs.registry["graphs"]:
        descendants = regular_map._descendants(graph["canonical_cycle"])
        coefficient, representation_count = regular_map._ring_projection(
            descendants, channel_word
        )
        expected_coefficient = inputs.ring_rows[graph["graph_id"]].get(ring_id, 0)
        if coefficient != expected_coefficient:
            raise FullBasisAllRingRegularIntegrandMapError(
                f"independent descendant projection disagrees in {ring_id}"
            )
        channel_class = regular_map._channel_class(graph, coefficient)
        routes = regular_map._route_candidates(graph["canonical_cycle"], channel_word)
        route_records = []
        for route in routes:
            route_record = regular_map._route_payload(route)
            route_record["loop_denominator_map"] = (
                _channel_loop_denominator_map(
                    graph["canonical_cycle"], route, channel_word
                )
                if coefficient
                else []
            )
            route_record["loop_denominator_support"] = sorted(
                row["target_index"]
                for row in route_record["loop_denominator_map"]
            )
            route_record["route_record_sha256"] = canonical_json_hash(route_record)
            route_records.append(route_record)
        primary = routes[0] if coefficient else None
        loop_map = (
            _channel_loop_denominator_map(
                graph["canonical_cycle"], primary, channel_word
            )
            if primary
            else []
        )
        enriched_descendants = []
        for descendant_index, descendant in enumerate(descendants):
            record = dict(descendant)
            record["descendant_index"] = descendant_index
            positions = (
                _channel_master_route_positions(
                    descendant["word"], primary, channel_word
                )
                if primary
                else []
            )
            record["master_route_positions"] = positions
            record["master_route_positions_sha256"] = canonical_json_hash(positions)
            record["descendant_sha256"] = canonical_json_hash(record)
            enriched_descendants.append(record)
        propagators = _propagator_records(graph)
        graph_record = {
            "graph_id": graph["graph_id"],
            "canonical_cycle": graph["canonical_cycle"],
            "loop_core_length": graph["loop_core_length"],
            "topology_family": graph["topology_family"],
            "channel_class": channel_class,
            "ring_channel_coefficient": coefficient,
            "dihedral_descendant_representation_count": representation_count,
            "symmetry_factor": graph["symmetry_factor"],
            "automorphism_order": graph["automorphism_order"],
            "color_factor_zero_by_antisymmetry": graph["color_factor"][
                "zero_by_antisymmetry"
            ],
            "descendant_master_terms": enriched_descendants,
            "descendant_master_terms_sha256": canonical_json_hash(
                enriched_descendants
            ),
            "target_route_candidates": route_records,
            "primary_target_route": (
                regular_map._route_payload(primary) if primary else None
            ),
            "loop_denominator_map": loop_map,
            "propagators": propagators,
            "zero_tree_factors_retained_without_inverse": sum(
                row["formal_factor_class"]
                in {"MOMENTUM_CONSERVATION_ZERO", "MASSLESS_EXTERNAL_ZERO"}
                for row in propagators
            ),
            "alternate_route_loop_denominator_supports_equal": (
                len(
                    {
                        tuple(row["loop_denominator_support"])
                        for row in route_records
                    }
                )
                <= 1
            ),
            "integration_zero_claim": False,
        }
        graph_record["graph_route_sha256"] = canonical_json_hash(graph_record)
        records.append(graph_record)
        class_counts[channel_class] += 1
        family_counts[graph["topology_family"]] += 1
        descendant_counts[channel_class] += len(descendants)
        if coefficient:
            selected_route_count_histogram[len(routes)] += 1
    records.sort(key=lambda record: record["graph_id"])
    selected = [
        record
        for record in records
        if record["channel_class"]
        in {"REGULAR_RETAINED", "FORMAL_EXTERNAL_BUBBLE_RETAINED"}
    ]
    selected_ids = sorted(record["graph_id"] for record in selected)
    if (
        len(records) != 297
        or len(selected) != channel["selected_graph_count"]
        or class_counts["REGULAR_RETAINED"] != channel["regular_graph_count"]
        or class_counts["FORMAL_EXTERNAL_BUBBLE_RETAINED"]
        != channel["formal_external_graph_count"]
        or class_counts["COLOR_ZERO_TADPOLE_STRUCTURAL_RETAINED"] != 105
        or class_counts["RING_CHANNEL_ZERO_NON_TADPOLE_RETAINED"] != 136
        or descendant_counts["REGULAR_RETAINED"]
        != channel["regular_descendant_pair_count"]
        or descendant_counts["FORMAL_EXTERNAL_BUBBLE_RETAINED"]
        != channel["formal_external_descendant_pair_count"]
        or canonical_json_hash(selected_ids)
        != channel["selected_graph_ids_sha256"]
        or selected_route_count_histogram != Counter({1: 21, 2: 35})
        or any(
            not record["alternate_route_loop_denominator_supports_equal"]
            for record in selected
        )
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            f"registered graph/route inventory changed for {ring_id}"
        )
    projection_commitment = canonical_json_hash(
        [
            [record["graph_id"], record["ring_channel_coefficient"]]
            for record in records
        ]
    )
    if projection_commitment != channel["channel_projection_sha256"]:
        raise FullBasisAllRingRegularIntegrandMapError(
            f"registered color-row commitment changed for {ring_id}"
        )
    selected_pair_count = (
        descendant_counts["REGULAR_RETAINED"]
        + descendant_counts["FORMAL_EXTERNAL_BUBBLE_RETAINED"]
    )
    source_atom_count = (
        selected_pair_count
        * spec["coefficient_free_scan"]["active_standard_column_count"]
    )
    if source_atom_count != channel["selected_source_atom_count"]:
        raise FullBasisAllRingRegularIntegrandMapError(
            f"source-atom count changed for {ring_id}"
        )
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "ring_id": ring_id,
        "channel_word": list(channel_word),
        "base_to_channel_permutation": list(channel_word),
        "natural_denominator_basis": _natural_denominator_records(channel_word),
        "natural_denominator_basis_sha256": canonical_json_hash(
            _natural_denominator_records(channel_word)
        ),
        "graph_count": len(records),
        "family_counts": dict(sorted(family_counts.items())),
        "channel_class_counts": dict(sorted(class_counts.items())),
        "graph_descendant_pair_counts": dict(sorted(descendant_counts.items())),
        "selected_graph_ids": selected_ids,
        "selected_graph_ids_sha256": canonical_json_hash(selected_ids),
        "selected_route_count_histogram": {
            str(key): value
            for key, value in sorted(selected_route_count_histogram.items())
        },
        "selected_source_atom_count": source_atom_count,
        "channel_projection_sha256": projection_commitment,
        "graphs": records,
        "graphs_sha256": canonical_json_hash(records),
        "shared_orbit_inventory_sha256": spec["upstream_regular_map"][
            "orbit_inventory_sha256"
        ],
        "factorized_source_map": (
            "orbit_member * ring_channel_coefficient * descendant_coefficient * symmetry_factor"
        ),
        "Q_lift_particular_or_kernel_coefficients_consumed": False,
        "Kira_known_numerator_or_benchmark_consumed": False,
        "integration_zero_claim": False,
    }


def _canonical_D5_word(word: Sequence[int]) -> tuple[tuple[int, ...], int]:
    values = tuple(int(value) for value in word)
    forward = [values[index:] + values[:index] for index in range(5)]
    reversed_values = tuple(reversed(values))
    reverse = [
        reversed_values[index:] + reversed_values[:index] for index in range(5)
    ]
    forward_min = min(forward)
    reverse_min = min(reverse)
    if forward_min < reverse_min:
        return forward_min, 1
    if reverse_min < forward_min:
        return reverse_min, -1
    raise FullBasisAllRingRegularIntegrandMapError(
        "five distinct labels cannot be D5 reflection invariant"
    )


def _canonical_descendant_counter(
    descendants: Sequence[Mapping[str, Any]],
    *,
    permutation: Sequence[int] | None = None,
    graph_sign: int = 1,
) -> Counter[tuple[int, ...]]:
    result: Counter[tuple[int, ...]] = Counter()
    for row in descendants:
        word = tuple(int(value) for value in row["word"])
        if permutation is not None:
            word = tuple(permutation[value - 1] for value in word)
        canonical, sign = _canonical_D5_word(word)
        result[canonical] += graph_sign * sign * int(row["coefficient"])
    return Counter({key: value for key, value in result.items() if value})


def _build_crossing_commitment(
    spec: Mapping[str, Any],
    inputs: FrozenInputs,
    channel_maps: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    base_map = channel_maps[0]
    base_graphs = {row["graph_id"]: row for row in base_map["graphs"]}
    registry_by_id = {
        row["graph_id"]: row for row in inputs.registry["graphs"]
    }
    channel_records = []
    total_graph_checks = 0
    total_descendant_checks = 0
    for channel, channel_map in zip(_ordered_channel_entries(spec), channel_maps):
        ring_id = channel["ring_id"]
        permutation = tuple(channel["base_to_channel_permutation"])
        target_graphs = {row["graph_id"]: row for row in channel_map["graphs"]}
        graph_rows = []
        selected_rows = []
        for base_graph_id in sorted(base_graphs):
            target_graph_id, graph_sign = graph_crossing_action(
                inputs.registry, base_graph_id, permutation
            )
            base = base_graphs[base_graph_id]
            target = target_graphs[target_graph_id]
            if (
                target["ring_channel_coefficient"]
                != graph_sign * base["ring_channel_coefficient"]
                or target["topology_family"] != base["topology_family"]
                or target["symmetry_factor"] != base["symmetry_factor"]
                or target["automorphism_order"] != base["automorphism_order"]
            ):
                raise FullBasisAllRingRegularIntegrandMapError(
                    f"graph crossing relation failed in {ring_id}"
                )
            transformed = _canonical_descendant_counter(
                base["descendant_master_terms"],
                permutation=permutation,
                graph_sign=graph_sign,
            )
            actual = _canonical_descendant_counter(
                target["descendant_master_terms"]
            )
            if transformed != actual:
                raise FullBasisAllRingRegularIntegrandMapError(
                    f"D5-canonical descendant crossing failed in {ring_id}"
                )
            record = [
                base_graph_id,
                target_graph_id,
                graph_sign,
                base["ring_channel_coefficient"],
                target["ring_channel_coefficient"],
            ]
            graph_rows.append(record)
            if base["ring_channel_coefficient"]:
                selected_rows.append(record)
            total_graph_checks += 1
            total_descendant_checks += 1
        if len(selected_rows) != 56 or len({row[1] for row in selected_rows}) != 56:
            raise FullBasisAllRingRegularIntegrandMapError(
                f"selected-graph crossing is not bijective in {ring_id}"
            )
        record = {
            "ring_id": ring_id,
            "base_to_channel_permutation": list(permutation),
            "all_graph_crossing_record_count": len(graph_rows),
            "all_graph_crossing_records_sha256": canonical_json_hash(graph_rows),
            "selected_graph_crossing_record_count": len(selected_rows),
            "selected_graph_crossing_records_sha256": canonical_json_hash(
                selected_rows
            ),
            "D5_canonical_descendant_crossing_count": len(graph_rows),
            "all_color_route_and_descendant_crossing_checks_passed": True,
        }
        record["channel_crossing_sha256"] = canonical_json_hash(record)
        channel_records.append(record)
    base_anchor_equal = (
        canonical_json_bytes(base_map["graphs"])
        == canonical_json_bytes(inputs.base_graph_payload["graphs"])
    )
    if not base_anchor_equal:
        raise FullBasisAllRingRegularIntegrandMapError(
            "live R_12345 channel map differs from frozen graph/route anchor"
        )
    negative = spec["natural_channel_routing"][
        "legacy_hardcoded_prefix_negative_control"
    ]
    negative_channel = next(
        row for row in channel_maps if row["ring_id"] == negative["ring_id"]
    )
    negative_graph = next(
        row
        for row in negative_channel["graphs"]
        if row["graph_id"] == negative["graph_id"]
    )
    negative_route = (int(negative["route"][0]), tuple(negative["route"][1]))
    natural_map = _channel_loop_denominator_map(
        negative_graph["canonical_cycle"],
        negative_route,
        negative_channel["channel_word"],
    )
    legacy_error = None
    try:
        regular_map._loop_denominator_map(
            negative_graph["canonical_cycle"], negative_route
        )
    except regular_map.FullBasisRegularIntegrandMapError as exc:
        legacy_error = str(exc)
    if (
        legacy_error != negative["required_error"]
        or not natural_map
        or any(row["target_index"] is None for row in natural_map)
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "legacy hard-coded-prefix negative control changed"
        )
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "base_ring_id": "R_12345",
        "channel_count": len(channel_records),
        "all_graph_crossing_check_count": total_graph_checks,
        "D5_canonical_descendant_crossing_check_count": total_descendant_checks,
        "channel_records": channel_records,
        "channel_records_sha256": canonical_json_hash(channel_records),
        "base_R_route_source_map_matches_frozen_anchor_byte_for_byte": True,
        "legacy_hardcoded_prefix_negative_control": {
            **negative,
            "legacy_error_observed": legacy_error,
            "natural_channel_map_sha256": canonical_json_hash(natural_map),
            "natural_channel_routing_passed": True,
        },
        "Q_lift_particular_kernel_Kira_known_answer_consumed": False,
        "integration_or_amplitude_claim": False,
    }


def build_route_source_maps(
    spec: Mapping[str, Any], inputs: FrozenInputs
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    maps = [
        _build_channel_map(spec, inputs, channel)
        for channel in _ordered_channel_entries(spec)
    ]
    crossing = _build_crossing_commitment(spec, inputs, maps)
    return maps, crossing


def _hash_ordered_digest_values(values: Iterable[bytes]) -> str:
    hasher = sha256()
    hasher.update(b"[")
    first = True
    for value in values:
        if not first:
            hasher.update(b",")
        hasher.update(b'"' + value.hex().encode("ascii") + b'"')
        first = False
    hasher.update(b"]")
    return hasher.hexdigest()


def _hash_category_source_union(
    ordered_hashes: Sequence[bytes], records: Mapping[bytes, bytes]
) -> tuple[int, str]:
    hasher = sha256()
    hasher.update(b"[")
    first = True
    count = 0
    for category_index, category in enumerate(residual.CATEGORIES):
        mask = 1 << category_index
        category_bytes = json.dumps(category, separators=(",", ":")).encode("ascii")
        for digest in ordered_hashes:
            if not records[digest][-1] & mask:
                continue
            if not first:
                hasher.update(b",")
            hasher.update(b"[" + category_bytes + b',"' + digest.hex().encode("ascii") + b'"]')
            first = False
            count += 1
    hasher.update(b"]")
    return count, hasher.hexdigest()


_WORKER_CHANNEL_MAPS: tuple[Mapping[str, Any], ...] = ()
_WORKER_ORBIT_PAYLOAD: Mapping[str, Any] | None = None
_WORKER_BASE_DICTIONARY_HASHES: frozenset[bytes] = frozenset()
_WORKER_HASH_DIR: Path | None = None


def _scan_channel_descriptor_source_union(channel_index: int) -> dict[str, Any]:
    if _WORKER_ORBIT_PAYLOAD is None or not _WORKER_CHANNEL_MAPS:
        raise FullBasisAllRingRegularIntegrandMapError(
            "channel scan worker was not initialized"
        )
    channel_map = _WORKER_CHANNEL_MAPS[channel_index]
    orbit_payload = _WORKER_ORBIT_PAYLOAD
    graphs = [
        graph
        for graph in channel_map["graphs"]
        if graph["channel_class"]
        in {"REGULAR_RETAINED", "FORMAL_EXTERNAL_BUBBLE_RETAINED"}
    ]
    descriptors = {
        row["standard_column_id"]: row
        for row in orbit_payload["standard_descriptors"]
    }
    coordinates = sorted(
        orbit_payload["orbit_coordinates"], key=lambda row: row["coordinate_index"]
    )
    records: dict[bytes, bytes] = {}
    denominator_sources: set[tuple[int, ...]] = set()
    raw_category_counts = [0] * len(residual.CATEGORIES)
    raw_atom_count = 0
    for coordinate in coordinates:
        for member in coordinate["members"]:
            standard = descriptors[member["standard_column_id"]]
            for graph in graphs:
                for descendant in graph["descendant_master_terms"]:
                    components, _normalization_sign, category = residual._physical_descriptor(
                        graph, descendant, standard
                    )
                    component_bytes = canonical_json_bytes(components)
                    digest = sha256(
                        _DESCRIPTOR_HASH_PREFIX
                        + component_bytes
                        + _DESCRIPTOR_HASH_SUFFIX
                    ).digest()
                    category_index = residual.CATEGORY_INDEX[category]
                    category_mask = 1 << category_index
                    existing = records.get(digest)
                    if existing is None:
                        residual._validate_physical_descriptor_components(components)
                        records[digest] = component_bytes + bytes([category_mask])
                    else:
                        if existing[:-1] != component_bytes:
                            raise FullBasisAllRingRegularIntegrandMapError(
                                "physical descriptor SHA-256 collision detected"
                            )
                        combined_mask = existing[-1] | category_mask
                        if combined_mask != existing[-1]:
                            records[digest] = component_bytes + bytes([combined_mask])
                    denominator_sources.add(tuple(int(value) for value in components[0]))
                    raw_category_counts[category_index] += 1
                    raw_atom_count += 1
    ordered = sorted(records)
    hash_file_name = None
    if _WORKER_HASH_DIR is not None:
        hash_path = _WORKER_HASH_DIR / f"channel-{channel_index:02d}.sha256-bin"
        with hash_path.open("wb") as handle:
            for digest in ordered:
                handle.write(digest)
            handle.flush()
            os.fsync(handle.fileno())
        hash_file_name = hash_path.name
    base_hashes = _WORKER_BASE_DICTIONARY_HASHES
    covered = [digest for digest in ordered if digest in base_hashes]
    missing = [digest for digest in ordered if digest not in base_hashes]
    base_not_in_channel = sorted(digest for digest in base_hashes if digest not in records)
    category_source_count, category_source_hash = _hash_category_source_union(
        ordered, records
    )
    denominator_rows = [list(values) for values in sorted(denominator_sources)]
    first_missing = None
    if missing:
        packed = records[missing[0]]
        first_missing = {
            "physical_source_descriptor_sha256": missing[0].hex(),
            "canonical_descriptor_components": json.loads(packed[:-1]),
        }
    result = {
        "ring_id": channel_map["ring_id"],
        "channel_word": channel_map["channel_word"],
        "raw_structural_atom_count": raw_atom_count,
        "raw_structural_atom_category_counts": [
            [category, count]
            for category, count in zip(residual.CATEGORIES, raw_category_counts)
        ],
        "descriptor_count": len(records),
        "descriptor_hashes_sha256": _hash_ordered_digest_values(ordered),
        "repeated_raw_atom_descriptor_count": raw_atom_count - len(records),
        "category_source_union_count": category_source_count,
        "category_source_union_sha256": category_source_hash,
        "denominator_source_union_count": len(denominator_rows),
        "denominator_source_union_sha256": canonical_json_hash(denominator_rows),
        "covered_by_frozen_dictionary_count": len(covered),
        "covered_by_frozen_dictionary_sha256": _hash_ordered_digest_values(covered),
        "missing_from_frozen_dictionary_count": len(missing),
        "missing_from_frozen_dictionary_sha256": _hash_ordered_digest_values(missing),
        "frozen_dictionary_not_in_channel_count": len(base_not_in_channel),
        "frozen_dictionary_not_in_channel_sha256": _hash_ordered_digest_values(
            base_not_in_channel
        ),
        "coverage_complete": not missing,
        "first_missing_descriptor_witness": first_missing,
        "scratch_sorted_descriptor_hash_file": hash_file_name,
        "orbit_member_graph_descendant_or_solution_coefficients_used_to_select_descriptor": False,
        "formal_zero_tree_descriptors_retained": True,
        "integration_or_scaleless_filter_applied": False,
    }
    result["scan_commitment_sha256"] = canonical_json_hash(result)
    return result


def _read_binary_digest(handle: Any) -> bytes | None:
    value = handle.read(32)
    if not value:
        return None
    if len(value) != 32:
        raise FullBasisAllRingRegularIntegrandMapError(
            "scratch descriptor-hash file is truncated"
        )
    return value


def _global_union_from_channel_hash_files(
    results: Sequence[Mapping[str, Any]],
    *,
    hash_dir: Path,
    base_hashes: frozenset[bytes],
) -> dict[str, Any]:
    handles = []
    heap: list[tuple[bytes, int]] = []
    try:
        for channel_index, result in enumerate(results):
            file_name = result.get("scratch_sorted_descriptor_hash_file")
            if not isinstance(file_name, str):
                raise FullBasisAllRingRegularIntegrandMapError(
                    "channel scan omitted its scratch hash file"
                )
            handle = (hash_dir / file_name).open("rb")
            handles.append(handle)
            first = _read_binary_digest(handle)
            if first is not None:
                heapq.heappush(heap, (first, channel_index))

        union_hasher = sha256()
        union_hasher.update(b"[")
        new_hasher = sha256()
        new_hasher.update(b"[")
        covered_hasher = sha256()
        covered_hasher.update(b"[")
        first_union = first_new = first_covered = True
        union_count = new_count = covered_count = 0
        occurrence_histogram: Counter[int] = Counter()
        exclusive_counts = [0] * len(results)
        exclusive_hashers = [sha256() for _ in results]
        exclusive_first = [True] * len(results)
        for hasher in exclusive_hashers:
            hasher.update(b"[")
        base_seen: set[bytes] = set()

        while heap:
            digest, channel_index = heapq.heappop(heap)
            channels = {channel_index}
            next_value = _read_binary_digest(handles[channel_index])
            if next_value is not None:
                heapq.heappush(heap, (next_value, channel_index))
            while heap and heap[0][0] == digest:
                _same_digest, other_index = heapq.heappop(heap)
                channels.add(other_index)
                next_value = _read_binary_digest(handles[other_index])
                if next_value is not None:
                    heapq.heappush(heap, (next_value, other_index))

            encoded = b'"' + digest.hex().encode("ascii") + b'"'
            if not first_union:
                union_hasher.update(b",")
            union_hasher.update(encoded)
            first_union = False
            union_count += 1
            occurrence_histogram[len(channels)] += 1
            if digest in base_hashes:
                if not first_covered:
                    covered_hasher.update(b",")
                covered_hasher.update(encoded)
                first_covered = False
                covered_count += 1
                base_seen.add(digest)
            else:
                if not first_new:
                    new_hasher.update(b",")
                new_hasher.update(encoded)
                first_new = False
                new_count += 1
            if len(channels) == 1:
                only = next(iter(channels))
                if not exclusive_first[only]:
                    exclusive_hashers[only].update(b",")
                exclusive_hashers[only].update(encoded)
                exclusive_first[only] = False
                exclusive_counts[only] += 1

        union_hasher.update(b"]")
        new_hasher.update(b"]")
        covered_hasher.update(b"]")
        for hasher in exclusive_hashers:
            hasher.update(b"]")
        base_not = sorted(base_hashes - base_seen)
        exclusive_records = [
            {
                "ring_id": result["ring_id"],
                "exclusive_descriptor_count": exclusive_counts[index],
                "exclusive_descriptor_sha256": exclusive_hashers[index].hexdigest(),
            }
            for index, result in enumerate(results)
        ]
        payload = {
            "channel_count": len(results),
            "sum_channel_descriptor_counts": sum(
                int(result["descriptor_count"]) for result in results
            ),
            "global_descriptor_union_count": union_count,
            "global_descriptor_union_sha256": union_hasher.hexdigest(),
            "cross_channel_repeated_descriptor_count": sum(
                int(result["descriptor_count"]) for result in results
            )
            - union_count,
            "channel_occurrence_multiplicity_histogram": {
                str(key): value for key, value in sorted(occurrence_histogram.items())
            },
            "global_covered_by_frozen_dictionary_count": covered_count,
            "global_covered_by_frozen_dictionary_sha256": covered_hasher.hexdigest(),
            "global_new_vs_frozen_dictionary_count": new_count,
            "global_new_vs_frozen_dictionary_sha256": new_hasher.hexdigest(),
            "frozen_dictionary_not_in_global_union_count": len(base_not),
            "frozen_dictionary_not_in_global_union_sha256": _hash_ordered_digest_values(
                base_not
            ),
            "channel_exclusive_descriptor_records": exclusive_records,
            "channel_exclusive_descriptor_sha256s_sha256": canonical_json_hash(
                exclusive_records
            ),
            "global_union_derived_by_exact_ordered_multiway_merge": True,
            "full_descriptor_records_serialized": False,
        }
        payload["global_union_commitment_sha256"] = canonical_json_hash(payload)
        return payload
    finally:
        for handle in handles:
            handle.close()


def _registered_channel_projection(row: Mapping[str, Any]) -> dict[str, Any]:
    witness = row.get("first_missing_descriptor_witness")
    return {
        "ring_id": row["ring_id"],
        "raw_structural_atom_count": row["raw_structural_atom_count"],
        "raw_structural_atom_category_counts": row[
            "raw_structural_atom_category_counts"
        ],
        "descriptor_count": row["descriptor_count"],
        "descriptor_hashes_sha256": row["descriptor_hashes_sha256"],
        "repeated_raw_atom_descriptor_count": row[
            "repeated_raw_atom_descriptor_count"
        ],
        "category_source_union_count": row["category_source_union_count"],
        "category_source_union_sha256": row["category_source_union_sha256"],
        "denominator_source_union_count": row["denominator_source_union_count"],
        "denominator_source_union_sha256": row[
            "denominator_source_union_sha256"
        ],
        "covered_by_frozen_dictionary_count": row[
            "covered_by_frozen_dictionary_count"
        ],
        "covered_by_frozen_dictionary_sha256": row[
            "covered_by_frozen_dictionary_sha256"
        ],
        "missing_from_frozen_dictionary_count": row[
            "missing_from_frozen_dictionary_count"
        ],
        "missing_from_frozen_dictionary_sha256": row[
            "missing_from_frozen_dictionary_sha256"
        ],
        "frozen_dictionary_not_in_channel_count": row[
            "frozen_dictionary_not_in_channel_count"
        ],
        "frozen_dictionary_not_in_channel_sha256": row[
            "frozen_dictionary_not_in_channel_sha256"
        ],
        "coverage_complete": row["coverage_complete"],
        "first_missing_descriptor_sha256": (
            witness["physical_source_descriptor_sha256"] if witness else None
        ),
        "scan_commitment_sha256": row["scan_commitment_sha256"],
    }


def _load_base_dictionary_hashes(
    spec: Mapping[str, Any], dictionary_root: Path
) -> frozenset[bytes]:
    upstream = spec["coverage_dictionary"]
    dictionary = _strict_artifact(
        dictionary_root,
        upstream["dictionary_type"],
        upstream["dictionary_sha256"],
        upstream["stage_spec_sha256"],
    )
    payload = dictionary["payload"]
    commitments = payload["ordered_chunk_commitments"]
    if (
        payload.get("descriptor_schema_id") != residual.DESCRIPTOR_SCHEMA_ID
        or payload.get("physical_source_descriptor_count")
        != upstream["descriptor_count"]
        or payload.get("ordered_chunk_count") != upstream["ordered_chunk_count"]
        or canonical_json_hash(commitments)
        != upstream["ordered_chunk_commitments_sha256"]
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "coverage dictionary root changed"
        )
    hashes: list[bytes] = []
    previous: str | None = None
    offset = 0
    for chunk_index, commitment in enumerate(commitments):
        chunk_hash = commitment["chunk_sha256"]
        chunk = _strict_artifact(
            dictionary_root,
            upstream["chunk_type"],
            chunk_hash,
            upstream["stage_spec_sha256"],
        )
        rows = chunk["payload"]["records"]
        if (
            commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != offset
            or commitment["record_count"] != len(rows)
            or commitment["records_sha256"] != canonical_json_hash(rows)
        ):
            raise FullBasisAllRingRegularIntegrandMapError(
                "coverage dictionary chunk partition changed"
            )
        for row in rows:
            digest = _require_hash(row[0], "coverage descriptor")
            if previous is not None and digest <= previous:
                raise FullBasisAllRingRegularIntegrandMapError(
                    "coverage dictionary ordering changed"
                )
            previous = digest
            hashes.append(bytes.fromhex(digest))
        offset += len(rows)
    if (
        len(hashes) != upstream["descriptor_count"]
        or _hash_ordered_digest_values(hashes)
        != upstream["ordered_descriptor_hashes_sha256"]
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "coverage dictionary complete hash changed"
        )
    return frozenset(hashes)


def run_pilot(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path, allow_pending_results=True)
    inputs = _load_frozen_inputs(spec, Path(map_artifact_root))
    channel_maps, crossing = build_route_source_maps(spec, inputs)
    pilot_indices = set(spec["coefficient_free_scan"]["pilot_coordinate_indices"])
    pilot_orbit = dict(inputs.orbit_payload)
    pilot_orbit["orbit_coordinates"] = [
        row
        for row in inputs.orbit_payload["orbit_coordinates"]
        if row["coordinate_index"] in pilot_indices
    ]
    global _WORKER_CHANNEL_MAPS, _WORKER_ORBIT_PAYLOAD, _WORKER_BASE_DICTIONARY_HASHES, _WORKER_HASH_DIR
    _WORKER_CHANNEL_MAPS = tuple(channel_maps)
    _WORKER_ORBIT_PAYLOAD = pilot_orbit
    _WORKER_BASE_DICTIONARY_HASHES = frozenset()
    _WORKER_HASH_DIR = None
    summaries = [_scan_channel_descriptor_source_union(index) for index in range(12)]
    for row in summaries:
        # An empty coverage dictionary is intentional in pilot mode.
        row.pop("covered_by_frozen_dictionary_count")
        row.pop("covered_by_frozen_dictionary_sha256")
        row.pop("missing_from_frozen_dictionary_count")
        row.pop("missing_from_frozen_dictionary_sha256")
        row.pop("frozen_dictionary_not_in_channel_count")
        row.pop("frozen_dictionary_not_in_channel_sha256")
        row.pop("coverage_complete")
        row.pop("first_missing_descriptor_witness")
        row.pop("scratch_sorted_descriptor_hash_file")
        row["pilot_commitment_sha256"] = canonical_json_hash(row)
    payload = {
        "stage_id": STAGE_ID,
        "pilot_coordinate_indices": sorted(pilot_indices),
        "channel_count": len(channel_maps),
        "crossing_commitment_sha256": canonical_json_hash(crossing),
        "base_anchor_byte_identical": crossing[
            "base_R_route_source_map_matches_frozen_anchor_byte_for_byte"
        ],
        "channel_summaries": summaries,
        "channel_summaries_sha256": canonical_json_hash(summaries),
        "full_scan_or_CAS_written": False,
    }
    payload["pilot_sha256"] = canonical_json_hash(payload)
    registered = spec["registered_pilot"]
    if (
        payload["pilot_coordinate_indices"] != registered["coordinate_indices"]
        or payload["channel_count"] != registered["channel_count"]
        or any(
            row["raw_structural_atom_count"]
            != registered["per_channel_raw_structural_atom_count"]
            or row["descriptor_count"]
            != registered["per_channel_descriptor_count"]
            or row["category_source_union_count"]
            != registered["per_channel_category_source_union_count"]
            or row["denominator_source_union_count"]
            != registered["per_channel_denominator_source_union_count"]
            for row in summaries
        )
        or payload["crossing_commitment_sha256"]
        != registered["crossing_commitment_sha256"]
        or payload["channel_summaries_sha256"]
        != registered["channel_summaries_sha256"]
        or payload["pilot_sha256"] != registered["pilot_sha256"]
        or payload["base_anchor_byte_identical"]
        is not registered["base_R_anchor_byte_identical"]
    ):
        raise FullBasisAllRingRegularIntegrandMapError(
            "live pilot differs from pre-registered commitment"
        )
    return payload


def run_scratch_full_scan(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    dictionary_artifact_root: str | Path = DEFAULT_DICTIONARY_ARTIFACT_ROOT,
    workers: int | None = None,
    channel_count: int = 12,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path, allow_pending_results=True)
    inputs = _load_frozen_inputs(spec, Path(map_artifact_root))
    channel_maps, crossing = build_route_source_maps(spec, inputs)
    base_hashes = _load_base_dictionary_hashes(
        spec, Path(dictionary_artifact_root)
    )
    global _WORKER_CHANNEL_MAPS, _WORKER_ORBIT_PAYLOAD, _WORKER_BASE_DICTIONARY_HASHES, _WORKER_HASH_DIR
    _WORKER_CHANNEL_MAPS = tuple(channel_maps)
    _WORKER_ORBIT_PAYLOAD = inputs.orbit_payload
    _WORKER_BASE_DICTIONARY_HASHES = base_hashes
    if not 1 <= channel_count <= 12:
        raise FullBasisAllRingRegularIntegrandMapError(
            "scratch channel_count must be in 1..12"
        )
    selected_indices = list(range(channel_count))
    worker_count = min(
        workers or 12,
        spec["coefficient_free_scan"]["maximum_parallel_channel_workers"],
        channel_count,
        os.cpu_count() or 1,
    )
    with tempfile.TemporaryDirectory(prefix="full-basis-all-ring-hashes-") as tmp:
        hash_dir = Path(tmp)
        _WORKER_HASH_DIR = hash_dir
        if worker_count == 1:
            results = [
                _scan_channel_descriptor_source_union(index)
                for index in selected_indices
            ]
        else:
            context = mp.get_context("fork")
            with context.Pool(processes=worker_count) as pool:
                results = pool.map(
                    _scan_channel_descriptor_source_union, selected_indices
                )
        global_union = _global_union_from_channel_hash_files(
            results, hash_dir=hash_dir, base_hashes=base_hashes
        )
    for result in results:
        result.pop("scratch_sorted_descriptor_hash_file")
        result["scan_commitment_sha256"] = canonical_json_hash(
            {key: value for key, value in result.items() if key != "scan_commitment_sha256"}
        )
    registered = spec["registered_full_scan_results"]
    live_channels = [_registered_channel_projection(row) for row in results]
    live_registered = {
        "channels": live_channels,
        "global_union": global_union,
    }
    if registered is not None:
        registered_channels = registered["channels"][:channel_count]
        if canonical_json_bytes(live_channels) != canonical_json_bytes(
            registered_channels
        ):
            raise FullBasisAllRingRegularIntegrandMapError(
                "scratch channel scan differs from registered results"
            )
        if channel_count == 12 and canonical_json_bytes(
            live_registered
        ) != canonical_json_bytes(registered):
            raise FullBasisAllRingRegularIntegrandMapError(
                "scratch full scan differs from registered results"
            )
    payload = {
        "stage_id": STAGE_ID,
        "worker_count": worker_count,
        "channel_count": len(results),
        "requested_channel_count": channel_count,
        "crossing_commitment_sha256": canonical_json_hash(crossing),
        "registered_results_present": registered is not None,
        "results": results,
        "results_sha256": canonical_json_hash(results),
        "global_union": global_union,
        "global_union_sha256": canonical_json_hash(global_union),
        "formal_CAS_written": False,
    }
    payload["scratch_full_scan_sha256"] = canonical_json_hash(payload)
    return payload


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
            existing = read_artifact(path)
            if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
                raise FullBasisAllRingRegularIntegrandMapError(
                    f"immutable artifact conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


@dataclass(frozen=True, slots=True)
class AllRingMapBundle:
    spec_sha256: str
    channel_map_sha256s: tuple[str, ...]
    channel_union_sha256s: tuple[str, ...]
    crossing_sha256: str
    coverage_sha256: str
    certificate_sha256: str
    clean_replay_sha256: str | None


def _compute_artifacts(
    spec: Mapping[str, Any],
    *,
    spec_path: Path,
    map_artifact_root: Path,
    dictionary_artifact_root: Path,
    workers: int | None,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
]:
    spec_hash = stage_spec_hash(spec)
    inputs = _load_frozen_inputs(spec, map_artifact_root)
    channel_maps, crossing_payload = build_route_source_maps(spec, inputs)
    scratch = run_scratch_full_scan(
        spec_path=spec_path,
        map_artifact_root=map_artifact_root,
        dictionary_artifact_root=dictionary_artifact_root,
        workers=workers,
    )
    results = scratch["results"]
    map_artifacts = [
        make_artifact(
            artifact_type=CHANNEL_MAP_TYPE,
            spec_hash=spec_hash,
            payload=payload,
            upstream_hashes=list(inputs.upstream_hashes),
        )
        for payload in channel_maps
    ]
    union_artifacts = []
    for result, map_artifact in zip(results, map_artifacts):
        union_artifacts.append(
            make_artifact(
                artifact_type=CHANNEL_UNION_TYPE,
                spec_hash=spec_hash,
                payload={
                    **result,
                    "channel_map_sha256": map_artifact["content_hash"],
                    "full_descriptor_records_serialized": False,
                    "full_union_rebuilt_by_clean_replay": True,
                },
                upstream_hashes=[
                    map_artifact["content_hash"],
                    spec["coverage_dictionary"]["dictionary_sha256"],
                ],
            )
        )
    crossing_artifact = make_artifact(
        artifact_type=CROSSING_TYPE,
        spec_hash=spec_hash,
        payload=crossing_payload,
        upstream_hashes=[artifact["content_hash"] for artifact in map_artifacts],
    )
    coverage_complete = all(row["coverage_complete"] for row in results)
    coverage_type = COVERAGE_SUCCESS_TYPE if coverage_complete else COVERAGE_BLOCKER_TYPE
    coverage_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": (
            "ALL_RING_DESCRIPTOR_COVERAGE_COMPLETE"
            if coverage_complete
            else "ALL_RING_DESCRIPTOR_COVERAGE_BLOCKED"
        ),
        "coverage_dictionary_sha256": spec["coverage_dictionary"][
            "dictionary_sha256"
        ],
        "channel_count": len(results),
        "channel_coverage_records": [
            {
                "ring_id": row["ring_id"],
                "descriptor_count": row["descriptor_count"],
                "covered_count": row["covered_by_frozen_dictionary_count"],
                "missing_count": row["missing_from_frozen_dictionary_count"],
                "missing_sha256": row["missing_from_frozen_dictionary_sha256"],
                "coverage_complete": row["coverage_complete"],
                "first_missing_descriptor_witness": row[
                    "first_missing_descriptor_witness"
                ],
            }
            for row in results
        ],
        "global_descriptor_union": scratch["global_union"],
        "global_descriptor_union_sha256": canonical_json_hash(
            scratch["global_union"]
        ),
        "every_channel_coverage_complete": coverage_complete,
        "R_12345_coverage_assumed_for_other_channels": False,
        "no_descriptor_was_silently_filtered": True,
        "success_artifact_emitted": coverage_complete,
    }
    coverage_payload["channel_coverage_records_sha256"] = canonical_json_hash(
        coverage_payload["channel_coverage_records"]
    )
    coverage_artifact = make_artifact(
        artifact_type=coverage_type,
        spec_hash=spec_hash,
        payload=coverage_payload,
        upstream_hashes=[artifact["content_hash"] for artifact in union_artifacts],
    )
    certificate_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": spec["claim_boundary"]["status"],
        "channel_map_sha256s": [artifact["content_hash"] for artifact in map_artifacts],
        "channel_union_sha256s": [
            artifact["content_hash"] for artifact in union_artifacts
        ],
        "crossing_sha256": crossing_artifact["content_hash"],
        "coverage_artifact_type": coverage_type,
        "coverage_sha256": coverage_artifact["content_hash"],
        "coverage_complete": coverage_complete,
        "all_channel_maps_and_unions_replayable": True,
        "claim_boundary": spec["claim_boundary"],
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            *[artifact["content_hash"] for artifact in map_artifacts],
            *[artifact["content_hash"] for artifact in union_artifacts],
            crossing_artifact["content_hash"],
            coverage_artifact["content_hash"],
        ],
    )
    return (
        map_artifacts,
        union_artifacts,
        crossing_artifact,
        coverage_artifact,
        certificate,
    )


def build_all_ring_regular_integrand_map(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    dictionary_artifact_root: str | Path = DEFAULT_DICTIONARY_ARTIFACT_ROOT,
    workers: int | None = None,
    clean_replay: bool = True,
) -> AllRingMapBundle:
    spec = load_stage_spec(spec_path)
    computed = _compute_artifacts(
        spec,
        spec_path=Path(spec_path),
        map_artifact_root=Path(map_artifact_root),
        dictionary_artifact_root=Path(dictionary_artifact_root),
        workers=workers,
    )
    root = Path(artifact_root)
    for artifact in [*computed[0], *computed[1], *computed[2:]]:
        _atomic_store(root, artifact)
    certificate = computed[-1]
    replay_hash = None
    if clean_replay:
        replay = replay_all_ring_regular_integrand_map(
            certificate["content_hash"],
            spec_path=spec_path,
            artifact_root=root,
            map_artifact_root=map_artifact_root,
            dictionary_artifact_root=dictionary_artifact_root,
            workers=workers,
        )
        replay_hash = replay["clean_replay_sha256"]
    return AllRingMapBundle(
        spec_sha256=stage_spec_hash(spec),
        channel_map_sha256s=tuple(
            artifact["content_hash"] for artifact in computed[0]
        ),
        channel_union_sha256s=tuple(
            artifact["content_hash"] for artifact in computed[1]
        ),
        crossing_sha256=computed[2]["content_hash"],
        coverage_sha256=computed[3]["content_hash"],
        certificate_sha256=certificate["content_hash"],
        clean_replay_sha256=replay_hash,
    )


def replay_all_ring_regular_integrand_map(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    dictionary_artifact_root: str | Path = DEFAULT_DICTIONARY_ARTIFACT_ROOT,
    workers: int | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    root = Path(artifact_root)
    stored = _strict_artifact(root, CERTIFICATE_TYPE, certificate_sha256, spec_hash)
    computed = _compute_artifacts(
        spec,
        spec_path=Path(spec_path),
        map_artifact_root=Path(map_artifact_root),
        dictionary_artifact_root=Path(dictionary_artifact_root),
        workers=workers,
    )
    expected = computed[-1]
    if canonical_json_bytes(stored) != canonical_json_bytes(expected):
        raise FullBasisAllRingRegularIntegrandMapError(
            "clean replay certificate differs from stored certificate"
        )
    for artifact in [*computed[0], *computed[1], *computed[2:4]]:
        on_disk = _strict_artifact(
            root, artifact["artifact_type"], artifact["content_hash"], spec_hash
        )
        if canonical_json_bytes(on_disk) != canonical_json_bytes(artifact):
            raise FullBasisAllRingRegularIntegrandMapError(
                f"clean replay component differs: {artifact['artifact_type']}"
            )
    replay_payload = {
        "schema_version": 1,
        "certificate_sha256": certificate_sha256,
        "channel_map_replay_count": 12,
        "channel_union_full_scan_replay_count": 12,
        "crossing_rebuilt_byte_identical": True,
        "coverage_rebuilt_byte_identical": True,
        "all_full_descriptor_source_unions_recomputed": True,
        "integration_reduction_or_amplitude_verified": False,
        "status": spec["claim_boundary"]["status"],
    }
    replay = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=replay_payload,
        upstream_hashes=[certificate_sha256],
    )
    _atomic_store(root, replay)
    return {
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": replay["content_hash"],
        "status": replay_payload["status"],
    }


__all__ = [
    "AllRingMapBundle",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FullBasisAllRingRegularIntegrandMapError",
    "build_all_ring_regular_integrand_map",
    "build_route_source_maps",
    "load_stage_spec",
    "replay_all_ring_regular_integrand_map",
    "run_pilot",
    "run_scratch_full_scan",
    "stage_spec_hash",
    "validate_stage_spec",
]
