"""Coefficient-free all-orbit physical-descriptor dictionary extension.

The complete descriptor union is constructed from every frozen orbit
coordinate and every selected R_12345 structural atom before the base
dictionary, affine-particular blocker, or any rational vector is opened.  The
stored extension contains exactly ``complete - base``; the frozen base is
never copied or modified.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
import json
import multiprocessing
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
from . import full_basis_regular_integrand_map as regular_map
from . import full_basis_residual_support_classification as residual


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/full_basis_all_orbit_physical_descriptor_dictionary_extension_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/full-basis-all-orbit-physical-descriptor-dictionary-extension"
)
DEFAULT_MAP_ARTIFACT_ROOT = regular_map.DEFAULT_ARTIFACT_ROOT
DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT = residual.DEFAULT_ARTIFACT_ROOT
DEFAULT_PARTICULAR_ARTIFACT_ROOT = (
    ROOT / "artifacts/full-basis-affine-particular-support"
)
DEFAULT_QDS_ARTIFACT_ROOT = (
    ROOT
    / "artifacts/layered-full-numerator/reconstruction-production-v1/qds-affine-cas"
)

STAGE_ID = (
    "5pt-full-basis-all-orbit-physical-descriptor-dictionary-extension-v1"
)
STATUS = "FULL_BASIS_ALL_ORBIT_PHYSICAL_DESCRIPTOR_DICTIONARY_EXTENSION_READY"
CHUNK_TYPE = "FullBasisAllOrbitPhysicalDescriptorExtensionChunk"
EXTENSION_TYPE = "FullBasisAllOrbitPhysicalDescriptorDictionaryExtension"
CLEAN_REPLAY_TYPE = (
    "FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionCleanReplay"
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


class FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(ValueError):
    """A map atom, base record, difference chunk, or coverage proof changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            f"{label} must be an object"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            f"{label} must be an array"
        )
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if not isinstance(value, str) or _HASH_RE.fullmatch(value) is None:
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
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
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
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
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific["execution"].pop("process_start_method")
    scientific["execution"].pop("all_orbit_worker_count")
    return canonical_json_hash(scientific)


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_regular_map",
            "upstream_base_dictionary",
            "particular_requirement_evidence",
            "coefficient_free_all_orbit_scan",
            "physical_descriptor_contract",
            "registered_set_result",
            "set_and_coverage_proofs",
            "artifact_plan",
            "execution",
            "claim_boundary",
        },
        "all-orbit dictionary-extension StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "coefficient_free_all_orbit_complete_physical_descriptor_union_create_once_difference_extension"
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "StageSpec identity changed"
        )
    pins = _mapping(spec["source_pins"], "source pins")
    for prefix in (
        "module",
        "script",
        "artifact_dag",
        "regular_map",
        "residual_classifier",
        "particular_support",
    ):
        if _source_sha256(pins[f"{prefix}_path"]) != pins[f"{prefix}_sha256"]:
            raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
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
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            f"forbidden production import opened: {sorted(opened)}"
        )

    map_upstream = _mapping(spec["upstream_regular_map"], "regular map upstream")
    map_spec_path = ROOT / map_upstream["stage_spec_path"]
    map_spec = regular_map.load_stage_spec(map_spec_path)
    if (
        _sha256_file(map_spec_path) != map_upstream["stage_spec_raw_sha256"]
        or regular_map.stage_spec_hash(map_spec)
        != map_upstream["stage_spec_sha256"]
        or map_upstream["target_color_channel"] != "R_12345"
        or map_upstream["target_word"] != [1, 2, 3, 4, 5]
        or map_upstream["graph_count"] != 297
        or map_upstream["selected_graph_count"] != 56
        or map_upstream["selected_graph_descendant_pair_count"] != 351
        or map_upstream["orbit_coordinate_count"] != 1127
        or map_upstream["active_standard_column_count"] != 10_463
        or map_upstream["selected_source_atom_count"] != 3_672_513
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "regular map all-orbit contract changed"
        )

    base = _mapping(spec["upstream_base_dictionary"], "base dictionary upstream")
    base_spec_path = ROOT / base["stage_spec_path"]
    base_spec = residual.load_stage_spec(base_spec_path)
    if (
        _sha256_file(base_spec_path) != base["stage_spec_raw_sha256"]
        or residual.stage_spec_hash(base_spec) != base["stage_spec_sha256"]
        or base["dictionary_sha256"]
        != "d1bec8584a866250309ce031cdaa7cc6363ea12ad026dc95f346df0d8e6c1c8e"
        or base["descriptor_count"] != 1_591_610
        or base["ordered_chunk_count"] != 389
        or base["base_dictionary_must_not_be_copied_modified_or_rewritten"]
        is not True
        or base["residual_certificate_and_direction_artifacts_not_opened"]
        is not True
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "base dictionary contract changed"
        )

    requirement = _mapping(
        spec["particular_requirement_evidence"], "particular requirement"
    )
    particular_spec_path = ROOT / requirement["stage_spec_path"]
    try:
        particular_spec = yaml.safe_load(
            particular_spec_path.read_text(encoding="utf-8")
        )
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            f"cannot load particular StageSpec: {exc}"
        ) from exc
    if (
        _sha256_file(particular_spec_path)
        != requirement["stage_spec_raw_sha256"]
        or canonical_json_hash(
            dict(_mapping(particular_spec, "particular StageSpec"))
        )
        != requirement["stage_spec_sha256"]
        or requirement["blocker_sha256"]
        != "1961eb645e024d41a23f318e83cb2f958e873d939b6488616ebfd672193c4a3c"
        or requirement["particular_output_union_count"] != 909_517
        or requirement["particular_base_missing_count"] != 323_637
        or requirement[
            "blocker_and_particular_vectors_may_be_opened_only_after_complete_and_new_sets_are_frozen"
        ]
        is not True
        or requirement["canonical_kernel_vector_artifact_open_count"] != 0
        or requirement[
            "particular_or_kernel_data_cannot_select_complete_or_new_descriptors"
        ]
        is not True
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "particular blocker requirement changed"
        )

    scan = _mapping(spec["coefficient_free_all_orbit_scan"], "all-orbit scan")
    expected_category_counts = [
        ["REGULAR", 1_268_263],
        ["FORMAL_EXTERNAL_GRAPH", 2_092_600],
        ["CONTACT_GENERATED_EXTERNAL_BUBBLE", 111_710],
        ["CONTACT_GENERATED_TADPOLE", 195_380],
        ["CONTACT_GENERATED_ZERO_DENOMINATOR", 4_560],
    ]
    if (
        scan["coordinate_selection_rule"]
        != "all_frozen_orbit_coordinates_in_order"
        or scan["orbit_coordinate_count"] != 1127
        or scan["active_standard_column_count"] != 10_463
        or scan["selected_graph_descendant_pair_count"] != 351
        or scan["raw_structural_atom_count"] != 3_672_513
        or scan["raw_structural_atom_category_counts"] != expected_category_counts
        or canonical_json_hash([record[1] for record in expected_category_counts])
        != scan["raw_structural_atom_category_counts_sha256"]
        or any(
            scan[key] is not False
            for key in (
                "orbit_or_particular_coefficients_used_to_select_descriptor",
                "canonical_kernel_vectors_opened_during_complete_scan",
                "affine_particular_vectors_opened_during_complete_scan",
                "integration_or_scaleless_filter_applied",
            )
        )
        or scan["complete_scan_finished_before_base_dictionary_is_opened"]
        is not True
        or scan["all_formal_zero_tree_descriptors_retained"] is not True
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "coefficient-free all-orbit scan contract changed"
        )

    descriptor = _mapping(
        spec["physical_descriptor_contract"], "physical descriptor contract"
    )
    if (
        descriptor["schema_id"] != residual.DESCRIPTOR_SCHEMA_ID
        or descriptor["component_format"]
        != list(residual.DESCRIPTOR_COMPONENT_FORMAT)
        or descriptor["integration_or_scaleless_quotient_applied"] is not False
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "physical descriptor contract changed"
        )

    result = _mapping(spec["registered_set_result"], "registered set result")
    if result != {
        "complete_descriptor_count": 2_977_878,
        "complete_ordered_descriptor_hashes_sha256": "d8962a60c4c99c72c222c961a96f50cd0d88c376b33847dc877a9c12947f7e5a",
        "repeated_raw_atom_descriptor_count": 694_635,
        "base_descriptor_count": 1_591_610,
        "base_ordered_descriptor_hashes_sha256": "72827ef3fa9b4f76089c26b661bedf07de68e4bbe205d01fe72e8e5ba67eb325",
        "new_descriptor_count": 1_386_268,
        "new_ordered_descriptor_hashes_sha256": "1ade5607e3c4a07659aeb2e6e79919ed7c7f3a22706a8ea9d8d8b21da024b46e",
        "new_ordered_chunk_count": 339,
        "first_new_descriptor_sha256": "000014544ee56a0dd667d86e84f4e344adbcc23c57debe8267f6cf72f45cebea",
        "last_new_descriptor_sha256": "fffffe9f4006b9aa8c293badb10d573b6d5db6ad4efc0a3b5c26e594ceea5037",
        "base_is_strict_subset_of_complete": True,
        "new_is_exact_complete_minus_base": True,
        "base_union_new_equals_complete": True,
    }:
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "registered complete/base/new set result changed"
        )
    proofs = _mapping(spec["set_and_coverage_proofs"], "set proofs")
    if not proofs or any(value is not True for value in proofs.values()):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "set/coverage proof obligations changed"
        )
    plan = _mapping(spec["artifact_plan"], "artifact plan")
    if plan != {
        "chunk_type": CHUNK_TYPE,
        "extension_type": EXTENSION_TYPE,
        "clean_replay_type": CLEAN_REPLAY_TYPE,
        "chunk_record_limit": 4096,
        "expected_chunk_count": 339,
        "chunks_store_only_new_descriptor_records": True,
        "base_dictionary_records_are_not_duplicated": True,
        "content_addressed_create_once": True,
        "strict_build_runs_full_clean_replay": True,
    }:
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "artifact plan changed"
        )
    execution = _mapping(spec["execution"], "execution")
    if (
        execution.get("process_start_method") != "fork"
        or type(execution.get("all_orbit_worker_count")) is not int
        or execution["all_orbit_worker_count"] < 1
        or execution.get("deterministic_contiguous_coordinate_ranges") is not True
        or execution.get("parent_merges_range_results_in_range_order") is not True
        or execution.get("execution_tuning_has_no_effect_on_scientific_payload")
        is not True
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "execution contract changed"
        )
    claim = _mapping(spec["claim_boundary"], "claim boundary")
    true_claims = {
        "coefficient_free_complete_all_orbit_dictionary_constructed",
        "base_dictionary_strict_subset_proved",
        "create_once_difference_extension_complete",
        "current_particular_union_covered_by_base_plus_extension",
    }
    false_claims = set(claim) - {"status"} - true_claims
    if (
        claim["status"] != STATUS
        or any(claim[key] is not True for key in true_claims)
        or any(claim[key] is not False for key in false_claims)
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "claim boundary changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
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
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            f"foreign {artifact_type} artifact"
        )
    return artifact


@dataclass(frozen=True, slots=True)
class _MapInputs:
    graph_payload: Mapping[str, Any]
    orbit_payload: Mapping[str, Any]
    upstream_hashes: tuple[str, ...]


def _load_map_inputs(spec: Mapping[str, Any], root: Path) -> _MapInputs:
    upstream = spec["upstream_regular_map"]
    spec_hash = upstream["stage_spec_sha256"]
    graph = _strict_artifact(
        root,
        upstream["graph_inventory_type"],
        upstream["graph_inventory_sha256"],
        spec_hash,
    )
    orbit = _strict_artifact(
        root,
        upstream["orbit_inventory_type"],
        upstream["orbit_inventory_sha256"],
        spec_hash,
    )
    support = _strict_artifact(
        root,
        upstream["support_inventory_type"],
        upstream["support_inventory_sha256"],
        spec_hash,
    )
    certificate = _strict_artifact(
        root,
        upstream["certificate_type"],
        upstream["certificate_sha256"],
        spec_hash,
    )
    clean = _strict_artifact(
        root,
        upstream["clean_replay_type"],
        upstream["clean_replay_sha256"],
        spec_hash,
    )
    certificate_payload = _mapping(certificate["payload"], "map certificate")
    graph_payload = _mapping(graph["payload"], "graph inventory")
    orbit_payload = _mapping(orbit["payload"], "orbit inventory")
    if (
        certificate["upstream_hashes"]
        != sorted(
            {
                upstream["graph_inventory_sha256"],
                upstream["orbit_inventory_sha256"],
                upstream["support_inventory_sha256"],
            }
        )
        or certificate_payload.get("graph_inventory_sha256")
        != upstream["graph_inventory_sha256"]
        or certificate_payload.get("orbit_inventory_sha256")
        != upstream["orbit_inventory_sha256"]
        or certificate_payload.get("support_inventory_sha256")
        != upstream["support_inventory_sha256"]
        or certificate_payload.get("status")
        != "STRUCTURAL_INTEGRAND_MAP_ONLY_AWAITING_Q_LIFT_AND_BLIND_REDUCTION"
        or clean["payload"].get("certificate_sha256")
        != upstream["certificate_sha256"]
        or clean["payload"].get("integration_reduction_or_zero_claim_verified")
        is not False
        or support["payload"].get("integration_zero_claim") is not False
        or graph_payload.get("graph_count") != upstream["graph_count"]
        or orbit_payload.get("orbit_coordinates_sha256")
        != upstream["orbit_coordinates_sha256"]
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "frozen regular-map closure changed"
        )
    return _MapInputs(
        graph_payload=graph_payload,
        orbit_payload=orbit_payload,
        upstream_hashes=(
            upstream["graph_inventory_sha256"],
            upstream["orbit_inventory_sha256"],
            upstream["support_inventory_sha256"],
            upstream["certificate_sha256"],
            upstream["clean_replay_sha256"],
        ),
    )


def _ordered_hashes_hash(values: Sequence[bytes] | set[bytes] | Mapping[bytes, Any]) -> str:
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


@dataclass(slots=True)
class _CompleteScan:
    records: dict[bytes, bytes]
    payload: dict[str, Any]


_WORKER_GRAPHS: tuple[Mapping[str, Any], ...] = ()
_WORKER_COORDINATES: tuple[Mapping[str, Any], ...] = ()
_WORKER_DESCRIPTORS: Mapping[str, Mapping[str, Any]] = {}


def _scan_coordinate_range(
    bounds: tuple[int, int],
) -> tuple[dict[bytes, bytes], list[int], int]:
    start, stop = bounds
    records: dict[bytes, bytes] = {}
    category_counts = [0] * len(residual.CATEGORIES)
    raw_atom_count = 0
    for coordinate in _WORKER_COORDINATES[start:stop]:
        for member in coordinate["members"]:
            standard = _WORKER_DESCRIPTORS[member["standard_column_id"]]
            for graph in _WORKER_GRAPHS:
                for descendant in graph["descendant_master_terms"]:
                    components, _normalization_sign, category = (
                        residual._physical_descriptor(graph, descendant, standard)
                    )
                    component_bytes = canonical_json_bytes(components)
                    digest = sha256(
                        _DESCRIPTOR_HASH_PREFIX
                        + component_bytes
                        + _DESCRIPTOR_HASH_SUFFIX
                    ).digest()
                    existing = records.get(digest)
                    if existing is None:
                        residual._validate_physical_descriptor_components(components)
                        records[digest] = component_bytes
                    elif existing != component_bytes:
                        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
                            "physical descriptor SHA-256 collision in worker"
                        )
                    category_counts[residual.CATEGORY_INDEX[category]] += 1
                    raw_atom_count += 1
    return records, category_counts, raw_atom_count


def _scan_complete_all_orbit_union(
    spec: Mapping[str, Any], map_inputs: _MapInputs
) -> _CompleteScan:
    graph_payload = map_inputs.graph_payload
    orbit_payload = map_inputs.orbit_payload
    graphs = [
        graph
        for graph in graph_payload["graphs"]
        if graph["channel_class"]
        in {"REGULAR_RETAINED", "FORMAL_EXTERNAL_BUBBLE_RETAINED"}
    ]
    pair_count = sum(len(graph["descendant_master_terms"]) for graph in graphs)
    coordinates = sorted(
        orbit_payload["orbit_coordinates"], key=lambda record: record["coordinate_index"]
    )
    descriptors = {
        record["standard_column_id"]: record
        for record in orbit_payload["standard_descriptors"]
    }
    coordinate_indices = [record["coordinate_index"] for record in coordinates]
    scan_spec = spec["coefficient_free_all_orbit_scan"]
    if (
        len(graphs) != spec["upstream_regular_map"]["selected_graph_count"]
        or pair_count != scan_spec["selected_graph_descendant_pair_count"]
        or coordinate_indices != list(range(1127))
        or canonical_json_hash(coordinate_indices)
        != scan_spec["ordered_coordinate_indices_sha256"]
        or len(descriptors) != scan_spec["active_standard_column_count"]
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "all-orbit traversal inventory changed"
        )

    # The immutable map tables are inherited copy-on-write.  Each worker owns
    # one contiguous coordinate range and returns a local coefficient-free
    # union.  The parent merges results in range order and repeats collision
    # equality checks, so worker count cannot alter the scientific payload.
    global _WORKER_GRAPHS
    global _WORKER_COORDINATES
    global _WORKER_DESCRIPTORS
    _WORKER_GRAPHS = tuple(graphs)
    _WORKER_COORDINATES = tuple(coordinates)
    _WORKER_DESCRIPTORS = descriptors
    worker_count = min(
        spec["execution"]["all_orbit_worker_count"],
        len(coordinates),
        os.cpu_count() or 1,
    )
    range_size = (len(coordinates) + worker_count - 1) // worker_count
    ranges = [
        (start, min(start + range_size, len(coordinates)))
        for start in range(0, len(coordinates), range_size)
    ]
    records: dict[bytes, bytes] = {}
    category_counts = [0] * len(residual.CATEGORIES)
    raw_atom_count = 0
    if worker_count == 1:
        result_iterator = map(_scan_coordinate_range, ranges)
        executor = None
    else:
        context = multiprocessing.get_context(
            spec["execution"]["process_start_method"]
        )
        executor = ProcessPoolExecutor(max_workers=worker_count, mp_context=context)
        result_iterator = executor.map(_scan_coordinate_range, ranges, chunksize=1)
    try:
        for local_records, local_categories, local_raw_count in result_iterator:
            for digest, component_bytes in local_records.items():
                existing = records.get(digest)
                if existing is None:
                    records[digest] = component_bytes
                elif existing != component_bytes:
                    raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
                        "physical descriptor SHA-256 collision during parent merge"
                    )
            category_counts = [
                left + right
                for left, right in zip(category_counts, local_categories)
            ]
            raw_atom_count += local_raw_count
    finally:
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)
        _WORKER_GRAPHS = ()
        _WORKER_COORDINATES = ()
        _WORKER_DESCRIPTORS = {}
    expected_category_counts = [
        record[1] for record in scan_spec["raw_structural_atom_category_counts"]
    ]
    result = spec["registered_set_result"]
    complete_hash = _ordered_hashes_hash(records)
    if (
        raw_atom_count != scan_spec["raw_structural_atom_count"]
        or category_counts != expected_category_counts
        or canonical_json_hash(category_counts)
        != scan_spec["raw_structural_atom_category_counts_sha256"]
        or len(records) != result["complete_descriptor_count"]
        or complete_hash != result["complete_ordered_descriptor_hashes_sha256"]
        or raw_atom_count - len(records)
        != result["repeated_raw_atom_descriptor_count"]
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "coefficient-free complete descriptor union changed"
        )
    payload = {
        "coefficient_free_scan_order": "ALL_1127_ORBITS_BEFORE_BASE_OR_PARTICULAR_OPEN",
        "orbit_coordinate_count": len(coordinates),
        "active_standard_column_count": len(descriptors),
        "selected_graph_count": len(graphs),
        "selected_graph_descendant_pair_count": pair_count,
        "raw_structural_atom_count": raw_atom_count,
        "raw_structural_atom_category_counts": [
            [category, count]
            for category, count in zip(residual.CATEGORIES, category_counts)
        ],
        "complete_descriptor_count": len(records),
        "complete_ordered_descriptor_hashes_sha256": complete_hash,
        "repeated_raw_atom_descriptor_count": raw_atom_count - len(records),
        "orbit_or_particular_coefficients_used_to_select_descriptor": False,
        "canonical_kernel_vector_artifact_open_count_during_complete_scan": 0,
        "affine_particular_vector_artifact_open_count_during_complete_scan": 0,
        "base_dictionary_opened_during_complete_scan": False,
        "particular_blocker_opened_during_complete_scan": False,
        "all_formal_zero_tree_descriptors_retained": True,
        "integration_or_scaleless_filter_applied": False,
        "deterministic_contiguous_coordinate_range_merge": True,
        "execution_tuning_has_no_effect_on_scientific_payload": True,
    }
    return _CompleteScan(records=records, payload=payload)


@dataclass(slots=True)
class _Difference:
    new_records: dict[bytes, bytes]
    base_hashes: set[bytes]
    base_chunk_hashes: tuple[str, ...]
    payload: dict[str, Any]


def _scan_base_and_compute_difference(
    spec: Mapping[str, Any], root: Path, complete: _CompleteScan
) -> _Difference:
    upstream = spec["upstream_base_dictionary"]
    dictionary = _strict_artifact(
        root,
        upstream["dictionary_type"],
        upstream["dictionary_sha256"],
        upstream["stage_spec_sha256"],
    )
    payload = _mapping(dictionary["payload"], "base dictionary")
    commitments = list(
        _sequence(payload["ordered_chunk_commitments"], "base commitments")
    )
    if (
        payload.get("descriptor_schema_id") != residual.DESCRIPTOR_SCHEMA_ID
        or payload.get("physical_source_descriptor_count")
        != upstream["descriptor_count"]
        or payload.get("ordered_chunk_count") != upstream["ordered_chunk_count"]
        or len(commitments) != upstream["ordered_chunk_count"]
        or canonical_json_hash(commitments)
        != upstream["ordered_chunk_commitments_sha256"]
        or payload.get("integration_or_scaleless_quotient_applied") is not False
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "base dictionary root changed"
        )
    base_hasher = sha256()
    base_hasher.update(b"[")
    base_first = True
    base_hashes: set[bytes] = set()
    chunk_hashes: list[str] = []
    offset = 0
    previous: str | None = None
    for chunk_index, raw_commitment in enumerate(commitments):
        commitment = _mapping(raw_commitment, "base chunk commitment")
        chunk_hash = _require_hash(commitment["chunk_sha256"], "base chunk")
        chunk = _strict_artifact(
            root,
            upstream["chunk_type"],
            chunk_hash,
            upstream["stage_spec_sha256"],
        )
        chunk_payload = _mapping(chunk["payload"], "base chunk payload")
        records = list(_sequence(chunk_payload["records"], "base records"))
        for raw_record in records:
            if not isinstance(raw_record, list) or len(raw_record) != 2:
                raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
                    "base descriptor record width changed"
                )
            digest_hex = _require_hash(raw_record[0], "base descriptor")
            if previous is not None and digest_hex <= previous:
                raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
                    "base descriptor ordering changed"
                )
            previous = digest_hex
            digest = bytes.fromhex(digest_hex)
            component_bytes = canonical_json_bytes(raw_record[1])
            complete_components = complete.records.get(digest)
            if complete_components is None:
                raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
                    "base is not a subset of the coefficient-free complete union"
                )
            if complete_components != component_bytes:
                raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
                    "base/complete descriptor components differ"
                )
            del complete.records[digest]
            base_hashes.add(digest)
            if not base_first:
                base_hasher.update(b",")
            base_hasher.update(b'"' + digest_hex.encode("ascii") + b'"')
            base_first = False
        if (
            chunk["upstream_hashes"]
            != [spec["upstream_regular_map"]["certificate_sha256"]]
            or commitment["chunk_index"] != chunk_index
            or commitment["record_offset"] != offset
            or commitment["record_count"] != len(records)
            or commitment["records_sha256"] != canonical_json_hash(records)
            or chunk_payload.get("chunk_index") != chunk_index
            or chunk_payload.get("record_offset") != offset
            or chunk_payload.get("record_count") != len(records)
            or chunk_payload.get("records_sha256") != canonical_json_hash(records)
        ):
            raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
                "base chunk partition or lineage changed"
            )
        offset += len(records)
        chunk_hashes.append(chunk_hash)
    base_hasher.update(b"]")
    result = spec["registered_set_result"]
    new_hash = _ordered_hashes_hash(complete.records)
    new_keys = sorted(complete.records)
    if (
        offset != result["base_descriptor_count"]
        or len(base_hashes) != offset
        or base_hasher.hexdigest()
        != result["base_ordered_descriptor_hashes_sha256"]
        or len(complete.records) != result["new_descriptor_count"]
        or new_hash != result["new_ordered_descriptor_hashes_sha256"]
        or new_keys[0].hex() != result["first_new_descriptor_sha256"]
        or new_keys[-1].hex() != result["last_new_descriptor_sha256"]
        or len(base_hashes) + len(complete.records)
        != result["complete_descriptor_count"]
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "live base/complete/new set difference changed"
        )
    difference_payload = {
        "base_dictionary_sha256": upstream["dictionary_sha256"],
        "base_descriptor_count": len(base_hashes),
        "base_ordered_descriptor_hashes_sha256": base_hasher.hexdigest(),
        "base_ordered_chunk_count": len(chunk_hashes),
        "base_ordered_chunk_sha256s_sha256": canonical_json_hash(chunk_hashes),
        "complete_descriptor_count": result["complete_descriptor_count"],
        "complete_ordered_descriptor_hashes_sha256": result[
            "complete_ordered_descriptor_hashes_sha256"
        ],
        "new_descriptor_count": len(complete.records),
        "new_ordered_descriptor_hashes_sha256": new_hash,
        "first_new_descriptor_sha256": new_keys[0].hex(),
        "last_new_descriptor_sha256": new_keys[-1].hex(),
        "base_is_strict_subset_of_complete": True,
        "new_is_exact_complete_minus_base": True,
        "base_union_new_equals_complete": True,
        "base_descriptor_records_copied_or_modified": False,
        "residual_certificate_or_direction_artifact_open_count": 0,
    }
    return _Difference(
        new_records=complete.records,
        base_hashes=base_hashes,
        base_chunk_hashes=tuple(chunk_hashes),
        payload=difference_payload,
    )


def _verify_particular_after_complete_freeze(
    spec: Mapping[str, Any],
    *,
    map_inputs: _MapInputs,
    difference: _Difference,
    particular_artifact_root: Path,
    qds_artifact_root: Path,
) -> dict[str, Any]:
    # Delayed import is intentional: neither the blocker module nor affine
    # vectors exist in the complete/new construction dependency cone.
    from . import full_basis_affine_particular_support as particular

    requirement = spec["particular_requirement_evidence"]
    blocker = _strict_artifact(
        particular_artifact_root,
        requirement["blocker_type"],
        requirement["blocker_sha256"],
        requirement["stage_spec_sha256"],
    )
    blocker_payload = _mapping(blocker["payload"], "particular blocker")
    blocker_coverage = _mapping(
        blocker_payload["frozen_dictionary_coverage"], "blocker coverage"
    )
    if (
        blocker_payload.get("status") != requirement["blocker_status"]
        or blocker_payload.get("reason_code") != requirement["blocker_reason_code"]
        or blocker_coverage.get("output_descriptor_union_count")
        != requirement["particular_output_union_count"]
        or blocker_coverage.get("output_descriptor_union_sha256")
        != requirement["particular_output_union_sha256"]
        or blocker_coverage.get("covered_output_descriptor_count")
        != requirement["particular_base_covered_count"]
        or blocker_coverage.get("covered_output_descriptor_sha256")
        != requirement["particular_base_covered_sha256"]
        or blocker_coverage.get("missing_output_descriptor_count")
        != requirement["particular_base_missing_count"]
        or blocker_coverage.get("ordered_missing_output_descriptor_sha256")
        != requirement["particular_base_missing_sha256"]
        or blocker_payload.get("reserved_success_artifacts_promoted") is not False
        or blocker_payload.get("canonical_kernel_vector_artifact_open_count") != 0
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "particular coverage blocker binding changed"
        )
    particular_spec = particular.load_stage_spec(ROOT / requirement["stage_spec_path"])
    q_inputs = particular._load_q_inputs(particular_spec, qds_artifact_root)
    transcription = particular._transcribe_affine_vectors(
        particular_spec, map_inputs, q_inputs
    )
    particular_union = (
        transcription.descriptor_sets[0] | transcription.descriptor_sets[1]
    )
    covered = particular_union & difference.base_hashes
    base_missing = particular_union - difference.base_hashes
    not_in_complete = {
        digest
        for digest in particular_union
        if digest not in difference.base_hashes
        and digest not in difference.new_records
    }
    proof = {
        "particular_blocker_sha256": requirement["blocker_sha256"],
        "particular_output_union_count": len(particular_union),
        "particular_output_union_sha256": _ordered_hashes_hash(particular_union),
        "particular_base_covered_count": len(covered),
        "particular_base_covered_sha256": _ordered_hashes_hash(covered),
        "particular_base_missing_count": len(base_missing),
        "particular_base_missing_sha256": _ordered_hashes_hash(base_missing),
        "particular_not_in_base_or_extension_count": len(not_in_complete),
        "particular_union_is_subset_of_base_union_extension": not not_in_complete,
        "particular_base_missing_set_is_subset_of_extension": all(
            digest in difference.new_records for digest in base_missing
        ),
        "complete_and_new_sets_frozen_before_blocker_or_vectors_opened": True,
        "affine_vector_artifact_open_count_after_complete_new_freeze": 2,
        "canonical_kernel_vector_artifact_open_count": q_inputs.closure_payload[
            "canonical_kernel_vector_artifact_open_count"
        ],
        "particular_or_kernel_data_used_to_select_complete_or_new": False,
    }
    if (
        proof["particular_output_union_count"]
        != requirement["particular_output_union_count"]
        or proof["particular_output_union_sha256"]
        != requirement["particular_output_union_sha256"]
        or proof["particular_base_covered_count"]
        != requirement["particular_base_covered_count"]
        or proof["particular_base_covered_sha256"]
        != requirement["particular_base_covered_sha256"]
        or proof["particular_base_missing_count"]
        != requirement["particular_base_missing_count"]
        or proof["particular_base_missing_sha256"]
        != requirement["particular_base_missing_sha256"]
        or not proof["particular_union_is_subset_of_base_union_extension"]
        or not proof["particular_base_missing_set_is_subset_of_extension"]
        or proof["canonical_kernel_vector_artifact_open_count"] != 0
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "live particular subset proof failed"
        )
    del transcription
    return proof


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
                raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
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
            raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
                f"stored {artifact['artifact_type']} differs from live rebuild"
            )


@dataclass(frozen=True, slots=True)
class _ComputedExtension:
    extension: dict[str, Any]
    chunk_hashes: tuple[str, ...]


def _build_new_chunks_and_extension(
    spec: Mapping[str, Any],
    *,
    artifact_root: Path,
    map_inputs: _MapInputs,
    complete_payload: Mapping[str, Any],
    difference: _Difference,
    particular_proof: Mapping[str, Any],
    store: bool,
    verify_existing: bool,
) -> _ComputedExtension:
    spec_hash = stage_spec_hash(spec)
    plan = spec["artifact_plan"]
    chunk_limit = plan["chunk_record_limit"]
    ordered_keys = sorted(difference.new_records)
    commitments: list[dict[str, Any]] = []
    chunk_hashes: list[str] = []
    all_records_hasher = sha256()
    all_records_hasher.update(b"[")
    all_records_first = True
    common_upstreams = [
        spec["upstream_regular_map"]["certificate_sha256"],
        spec["upstream_base_dictionary"]["dictionary_sha256"],
    ]
    for chunk_index, offset in enumerate(range(0, len(ordered_keys), chunk_limit)):
        chunk_keys = ordered_keys[offset : offset + chunk_limit]
        records: list[list[Any]] = []
        for digest in chunk_keys:
            component_bytes = difference.new_records[digest]
            if sha256(
                _DESCRIPTOR_HASH_PREFIX + component_bytes + _DESCRIPTOR_HASH_SUFFIX
            ).digest() != digest:
                raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
                    "new descriptor component preimage changed"
                )
            record = [digest.hex(), json.loads(component_bytes)]
            records.append(record)
            if not all_records_first:
                all_records_hasher.update(b",")
            all_records_hasher.update(canonical_json_bytes(record))
            all_records_first = False
        records_hash = canonical_json_hash(records)
        payload = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "extension_kind": "EXACT_COMPLETE_MINUS_FROZEN_BASE",
            "base_dictionary_sha256": spec["upstream_base_dictionary"][
                "dictionary_sha256"
            ],
            "descriptor_schema_id": residual.DESCRIPTOR_SCHEMA_ID,
            "descriptor_record_format": [
                "physical_source_descriptor_sha256",
                "canonical_descriptor_components",
            ],
            "canonical_descriptor_component_format": list(
                residual.DESCRIPTOR_COMPONENT_FORMAT
            ),
            "descriptor_hash_preimage_format": [
                "descriptor_schema_id",
                "canonical_descriptor_components",
            ],
            "chunk_index": chunk_index,
            "record_offset": offset,
            "record_count": len(records),
            "first_new_descriptor_sha256": records[0][0],
            "last_new_descriptor_sha256": records[-1][0],
            "records": records,
            "records_sha256": records_hash,
            "base_descriptor_record_duplicated": False,
        }
        artifact = make_artifact(
            artifact_type=CHUNK_TYPE,
            spec_hash=spec_hash,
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
                "record_offset": offset,
                "record_count": len(records),
                "first_new_descriptor_sha256": records[0][0],
                "last_new_descriptor_sha256": records[-1][0],
                "records_sha256": records_hash,
                "chunk_sha256": artifact["content_hash"],
            }
        )
        chunk_hashes.append(artifact["content_hash"])
        for digest in chunk_keys:
            del difference.new_records[digest]
    all_records_hasher.update(b"]")
    if difference.new_records:
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "new descriptor chunk partition did not consume the exact difference"
        )
    result = spec["registered_set_result"]
    if (
        len(commitments) != plan["expected_chunk_count"]
        or sum(record["record_count"] for record in commitments)
        != result["new_descriptor_count"]
        or commitments[0]["first_new_descriptor_sha256"]
        != result["first_new_descriptor_sha256"]
        or commitments[-1]["last_new_descriptor_sha256"]
        != result["last_new_descriptor_sha256"]
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "new descriptor chunk coverage changed"
        )
    extension_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "descriptor_schema_id": residual.DESCRIPTOR_SCHEMA_ID,
        "descriptor_record_format": [
            "physical_source_descriptor_sha256",
            "canonical_descriptor_components",
        ],
        "canonical_descriptor_component_format": list(
            residual.DESCRIPTOR_COMPONENT_FORMAT
        ),
        "coefficient_free_complete_scan": dict(complete_payload),
        "base_complete_new_set_proof": difference.payload,
        "new_descriptor_record_count": result["new_descriptor_count"],
        "new_ordered_descriptor_hashes_sha256": result[
            "new_ordered_descriptor_hashes_sha256"
        ],
        "new_ordered_descriptor_records_sha256": all_records_hasher.hexdigest(),
        "new_ordered_chunk_record_limit": chunk_limit,
        "new_ordered_chunk_count": len(commitments),
        "new_ordered_chunk_commitments": commitments,
        "new_ordered_chunk_commitments_sha256": canonical_json_hash(commitments),
        "new_ordered_chunk_sha256s_sha256": canonical_json_hash(chunk_hashes),
        "base_dictionary_records_copied_modified_or_rewritten": False,
        "chunks_contain_only_exact_complete_minus_base_records": True,
        "particular_coverage_proof_after_complete_new_freeze": dict(
            particular_proof
        ),
        "complete_dictionary_selected_by_particular_or_kernel_coefficients": False,
        "canonical_kernel_vector_artifact_open_count": 0,
        "S_layer_opened": False,
        "integration_or_scaleless_rule_consumed": False,
        "claim_boundary": dict(spec["claim_boundary"]),
    }
    requirement = spec["particular_requirement_evidence"]
    extension = make_artifact(
        artifact_type=EXTENSION_TYPE,
        spec_hash=spec_hash,
        payload=extension_payload,
        upstream_hashes=[
            *map_inputs.upstream_hashes,
            spec["upstream_base_dictionary"]["dictionary_sha256"],
            *difference.base_chunk_hashes,
            requirement["blocker_sha256"],
            *chunk_hashes,
        ],
    )
    _store_or_verify(
        artifact_root,
        extension,
        store=store,
        verify_existing=verify_existing,
    )
    return _ComputedExtension(
        extension=extension, chunk_hashes=tuple(chunk_hashes)
    )


def _compute_extension(
    spec: Mapping[str, Any],
    *,
    artifact_root: Path,
    map_artifact_root: Path,
    base_dictionary_artifact_root: Path,
    particular_artifact_root: Path,
    qds_artifact_root: Path,
    store: bool,
    verify_existing: bool,
) -> _ComputedExtension:
    map_inputs = _load_map_inputs(spec, map_artifact_root)
    complete = _scan_complete_all_orbit_union(spec, map_inputs)

    # This call is below the completed coefficient-free union by construction.
    difference = _scan_base_and_compute_difference(
        spec, base_dictionary_artifact_root, complete
    )

    # Complete and new are now fixed in memory.  The answer-specific blocker
    # can only verify coverage and cannot add, remove, or select descriptors.
    particular_proof = _verify_particular_after_complete_freeze(
        spec,
        map_inputs=map_inputs,
        difference=difference,
        particular_artifact_root=particular_artifact_root,
        qds_artifact_root=qds_artifact_root,
    )
    return _build_new_chunks_and_extension(
        spec,
        artifact_root=artifact_root,
        map_inputs=map_inputs,
        complete_payload=complete.payload,
        difference=difference,
        particular_proof=particular_proof,
        store=store,
        verify_existing=verify_existing,
    )


def _resolve_public_paths(
    spec_path: str | Path,
    artifact_root: str | Path,
    map_artifact_root: str | Path,
    base_dictionary_artifact_root: str | Path,
    particular_artifact_root: str | Path,
    qds_artifact_root: str | Path,
) -> tuple[Path, Path, Path, Path, Path, Path, Path]:
    return (
        Path.cwd().resolve(strict=False),
        Path(spec_path).resolve(strict=True),
        Path(artifact_root).resolve(strict=False),
        Path(map_artifact_root).resolve(strict=True),
        Path(base_dictionary_artifact_root).resolve(strict=True),
        Path(particular_artifact_root).resolve(strict=True),
        Path(qds_artifact_root).resolve(strict=True),
    )


def build_full_basis_all_orbit_physical_descriptor_dictionary_extension(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    particular_artifact_root: str | Path = DEFAULT_PARTICULAR_ARTIFACT_ROOT,
    qds_artifact_root: str | Path = DEFAULT_QDS_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Build the exact difference extension and immediately full-replay it."""

    paths = _resolve_public_paths(
        spec_path,
        artifact_root,
        map_artifact_root,
        base_dictionary_artifact_root,
        particular_artifact_root,
        qds_artifact_root,
    )
    (
        frozen_cwd,
        resolved_spec,
        resolved_output,
        resolved_map,
        resolved_base,
        resolved_particular,
        resolved_qds,
    ) = paths
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    computed = _compute_extension(
        spec,
        artifact_root=resolved_output,
        map_artifact_root=resolved_map,
        base_dictionary_artifact_root=resolved_base,
        particular_artifact_root=resolved_particular,
        qds_artifact_root=resolved_qds,
        store=True,
        verify_existing=False,
    )
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "CWD or StageSpec changed during extension build"
        )
    replay = replay_full_basis_all_orbit_physical_descriptor_dictionary_extension(
        computed.extension["content_hash"],
        spec_path=resolved_spec,
        artifact_root=resolved_output,
        map_artifact_root=resolved_map,
        base_dictionary_artifact_root=resolved_base,
        particular_artifact_root=resolved_particular,
        qds_artifact_root=resolved_qds,
    )
    return {
        "ok": True,
        "status": STATUS,
        "extension_sha256": computed.extension["content_hash"],
        "clean_replay_sha256": replay["clean_replay_sha256"],
        "complete_descriptor_count": 2_977_878,
        "base_descriptor_count": 1_591_610,
        "new_descriptor_count": 1_386_268,
        "new_chunk_count": len(computed.chunk_hashes),
        "particular_union_covered": True,
        "scientific_full_numerator_certificate": False,
    }


def replay_full_basis_all_orbit_physical_descriptor_dictionary_extension(
    extension_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    map_artifact_root: str | Path = DEFAULT_MAP_ARTIFACT_ROOT,
    base_dictionary_artifact_root: str | Path = DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT,
    particular_artifact_root: str | Path = DEFAULT_PARTICULAR_ARTIFACT_ROOT,
    qds_artifact_root: str | Path = DEFAULT_QDS_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Rebuild all 3.67M atoms, base difference, chunks, and coverage proof."""

    extension_sha256 = _require_hash(extension_sha256, "dictionary extension")
    paths = _resolve_public_paths(
        spec_path,
        artifact_root,
        map_artifact_root,
        base_dictionary_artifact_root,
        particular_artifact_root,
        qds_artifact_root,
    )
    (
        frozen_cwd,
        resolved_spec,
        resolved_output,
        resolved_map,
        resolved_base,
        resolved_particular,
        resolved_qds,
    ) = paths
    frozen_spec_bytes = resolved_spec.read_bytes()
    spec = load_stage_spec(resolved_spec)
    computed = _compute_extension(
        spec,
        artifact_root=resolved_output,
        map_artifact_root=resolved_map,
        base_dictionary_artifact_root=resolved_base,
        particular_artifact_root=resolved_particular,
        qds_artifact_root=resolved_qds,
        store=False,
        verify_existing=True,
    )
    if extension_sha256 != computed.extension["content_hash"]:
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "requested extension differs from live scientific rebuild"
        )
    if (
        Path.cwd().resolve(strict=False) != frozen_cwd
        or resolved_spec.read_bytes() != frozen_spec_bytes
    ):
        raise FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError(
            "CWD or StageSpec changed during extension replay"
        )
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "extension_sha256": extension_sha256,
        "all_1127_orbit_coordinates_rebuilt": True,
        "all_3672513_structural_atoms_retranscribed": True,
        "complete_descriptor_union_rebuilt": True,
        "all_389_base_dictionary_chunks_replayed": True,
        "base_strict_subset_and_exact_difference_reproved": True,
        "all_339_new_descriptor_chunks_rebuilt_byte_identical": True,
        "particular_909517_union_live_rederived_after_complete_freeze": True,
        "particular_union_subset_of_base_plus_extension_reproved": True,
        "base_dictionary_record_copy_or_rewrite_count": 0,
        "canonical_kernel_vector_artifact_open_count": 0,
        "integration_or_scaleless_rule_consumed": False,
        "scientific_full_numerator_certificate": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=stage_spec_hash(spec),
        payload=clean_payload,
        upstream_hashes=[
            extension_sha256,
            spec["upstream_regular_map"]["certificate_sha256"],
            spec["upstream_base_dictionary"]["dictionary_sha256"],
            spec["particular_requirement_evidence"]["blocker_sha256"],
            *computed.chunk_hashes,
        ],
    )
    _atomic_store(resolved_output, clean)
    return {
        "ok": True,
        "status": STATUS,
        "extension_sha256": extension_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "new_descriptor_count": 1_386_268,
        "new_chunk_count": len(computed.chunk_hashes),
        "particular_union_covered": True,
        "scientific_full_numerator_certificate": False,
    }


__all__ = [
    "CHUNK_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_BASE_DICTIONARY_ARTIFACT_ROOT",
    "DEFAULT_MAP_ARTIFACT_ROOT",
    "DEFAULT_PARTICULAR_ARTIFACT_ROOT",
    "DEFAULT_QDS_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EXTENSION_TYPE",
    "FullBasisAllOrbitPhysicalDescriptorDictionaryExtensionError",
    "STAGE_ID",
    "STATUS",
    "build_full_basis_all_orbit_physical_descriptor_dictionary_extension",
    "load_stage_spec",
    "replay_full_basis_all_orbit_physical_descriptor_dictionary_extension",
    "stage_spec_hash",
    "validate_stage_spec",
]
