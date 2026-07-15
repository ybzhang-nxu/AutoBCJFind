"""Answer-blind factorized map from the full orbit basis to raw integral sources.

The map is structural.  It regenerates the 297-graph registry, projects one
free-Lie ring word directly from descendant master terms, and combines that
with the frozen 1127-coordinate symmetry expansion.  No solved numerator,
formula coefficient, amplitude target, IBP rule, or integration-zero claim is
an input.

The direct matrix would have 3,672,513 selected source atoms before any
graph/source aggregation.  It is therefore stored as an exact factorization:
orbit-to-standard expansion, graph-to-master descendants, affine routes,
propagators, and standard-column contact/tensor descriptors.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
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
from .full_basis_evaluator import (
    descendant_master_terms,
    evaluate_descendant_basis_columns,
)
from .graph_color_registry import (
    build_graph_color_registry,
    graph_color_spec_hash,
    load_graph_color_spec,
    verify_graph_color_registry,
)
from . import layered_full_numerator_solver as frozen


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/full_basis_regular_integrand_map_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/full-basis-regular-integrand-map"

STAGE_ID = "5pt-full-basis-regular-integrand-map-v1"
GRAPH_INVENTORY_TYPE = "FullBasisRegularGraphRouteInventory"
ORBIT_INVENTORY_TYPE = "FullBasisOrbitDescriptorInventory"
SUPPORT_INVENTORY_TYPE = "FullBasisContactSupportInventory"
CERTIFICATE_TYPE = "FullBasisRegularIntegrandMap"
CLEAN_REPLAY_TYPE = "FullBasisRegularIntegrandMapCleanReplay"

TARGET_WORD = (1, 2, 3, 4, 5)
LAYOUT_PREFIXES = (
    (0, 0, 0, 0, 0),
    (1, 0, 0, 0, 0),
    (1, 1, 0, 0, 0),
    (1, 1, 1, 0, 0),
    (1, 1, 1, 1, 0),
)
STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}


class FullBasisRegularIntegrandMapError(ValueError):
    """The structural map, source inventory, or replay binding changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FullBasisRegularIntegrandMapError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FullBasisRegularIntegrandMapError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FullBasisRegularIntegrandMapError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise FullBasisRegularIntegrandMapError(f"{label} is not a SHA-256")
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise FullBasisRegularIntegrandMapError(
            f"cannot read source pin {relative_path}: {exc}"
        ) from exc


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(spec)


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream",
            "channel_projection",
            "expected_inventory",
            "factorized_map",
            "artifact_plan",
            "future_Q_Dspin_interface",
            "claim_boundary",
        },
        "FullBasisRegularIntegrandMap StageSpec",
    )
    pins = _mapping(spec["source_pins"], "source pins")
    upstream = _mapping(spec["upstream"], "upstream")
    projection = _mapping(spec["channel_projection"], "channel projection")
    expected = _mapping(spec["expected_inventory"], "expected inventory")
    factorized = _mapping(spec["factorized_map"], "factorized map")
    artifacts = _mapping(spec["artifact_plan"], "artifact plan")
    q_interface = _mapping(spec["future_Q_Dspin_interface"], "future Q[Dspin] interface")
    claim = _mapping(spec["claim_boundary"], "claim boundary")
    _exact_keys(
        pins,
        {
            "module_path",
            "module_sha256",
            "script_path",
            "script_sha256",
            "artifact_dag_path",
            "artifact_dag_sha256",
            "frozen_solver_path",
            "frozen_solver_sha256",
            "graph_registry_path",
            "graph_registry_source_sha256",
            "full_basis_evaluator_path",
            "full_basis_evaluator_source_sha256",
        },
        "source pins",
    )
    _exact_keys(
        upstream,
        {
            "frozen_solver_stage_spec_path",
            "frozen_solver_stage_spec_raw_sha256",
            "frozen_solver_stage_spec_sha256",
            "full_basis_certificate_path",
            "full_basis_certificate_sha256",
            "basis_interface_path",
            "basis_interface_sha256",
            "basis_columns_sha256",
            "orbit_coordinates_sha256",
            "full_basis_evaluator_audit_path",
            "full_basis_evaluator_audit_sha256",
            "graph_registry_spec_path",
            "graph_registry_spec_raw_sha256",
            "graph_registry_spec_sha256",
            "graph_registry_sha256",
            "color_projection_certificate_path",
            "color_projection_certificate_sha256",
            "color_projection_spec_sha256",
        },
        "upstream",
    )
    _exact_keys(
        projection,
        {
            "projection_kind",
            "target_word",
            "forward_cyclic_rotations_sign",
            "reverse_cyclic_rotations_sign",
            "coefficient_source",
            "solved_formula_or_known_numerator_coefficients_consumed",
            "graph_color_assembly_module_or_certificate_consumed",
            "structural_lift_is_independently_regenerated_from_registry_and_full_basis_evaluator",
        },
        "channel projection",
    )
    _exact_keys(
        expected,
        {
            "graph_count",
            "graph_families",
            "selected_ring_graph_count",
            "regular_graph_count",
            "regular_graph_ids_sha256",
            "formal_external_bubble_graph_count",
            "external_bubble_graph_ids_sha256",
            "selected_graph_ids_sha256",
            "color_zero_tadpole_graph_count",
            "channel_zero_non_tadpole_graph_count",
            "active_orbit_coordinate_count",
            "active_standard_column_count",
            "symmetry_forced_zero_standard_column_count",
            "orbit_member_count_histogram",
            "active_unique_residual_descriptor_count",
            "active_unique_polarization_descriptor_count",
            "active_unique_s_descriptor_count",
            "active_unique_contact_tag_count",
            "regular_graph_descendant_pair_count",
            "external_bubble_graph_descendant_pair_count",
            "regular_source_atom_count",
            "external_bubble_source_atom_count",
            "selected_source_atom_count",
            "tadpole_unprojected_structural_atom_count",
            "regular_contact_generated_sector_atom_counts",
            "formal_external_bubble_contact_generated_sector_atom_counts",
            "aggregate_support_record_count",
            "alternate_route_graph_count",
        },
        "expected inventory",
    )
    _exact_keys(
        _mapping(expected["graph_families"], "expected graph families"),
        {
            "pentagon",
            "box",
            "triangle",
            "non_scaleless_bubble",
            "external_bubble",
            "color_zero_tadpole",
        },
        "expected graph families",
    )
    _exact_keys(
        _mapping(
            expected["regular_contact_generated_sector_atom_counts"],
            "regular contact-generated sectors",
        ),
        {
            "PENTAGON",
            "BOX",
            "TRIANGLE",
            "REGULAR_BUBBLE",
            "EXTERNAL_BUBBLE_SCALAR_SOURCE",
            "TADPOLE_SCALAR_SOURCE",
            "NO_DENOMINATOR_SCALAR_SOURCE",
        },
        "regular contact-generated sectors",
    )
    _exact_keys(
        _mapping(
            expected[
                "formal_external_bubble_contact_generated_sector_atom_counts"
            ],
            "formal external-bubble contact-generated sectors",
        ),
        {
            "EXTERNAL_BUBBLE_SCALAR_SOURCE",
            "TADPOLE_SCALAR_SOURCE",
            "NO_DENOMINATOR_SCALAR_SOURCE",
        },
        "formal external-bubble contact-generated sectors",
    )
    _exact_keys(
        factorized,
        {
            "factors",
            "source_atom_coefficient",
            "loop_denominator_basis",
            "noncanonical_route_squares_are_retained_as_tensor_ISP_factors",
            "L_polarization_factors_are_retained_with_affine_loop_routes",
            "tree_propagators_are_formal_external_prefactors",
            "nonzero_tree_propagators_are_formally_inverted",
            "zero_tree_propagators_are_never_inverted",
            "contact_cancellation_is_multiplicity_exact",
            "all_contact_generated_denominator_sectors_are_retained",
            "direct_dense_3672513_by_1127_matrix_serialized",
            "deterministic_streaming_source_atom_synthesis",
        },
        "factorized map",
    )
    _exact_keys(
        artifacts,
        {
            "graph_inventory_type",
            "orbit_inventory_type",
            "contact_support_inventory_type",
            "certificate_type",
            "clean_replay_type",
            "content_addressed_create_once",
        },
        "artifact plan",
    )
    _exact_keys(
        q_interface,
        {
            "status",
            "expected_manifest_type",
            "reserved_manifest_content_sha256",
            "reserved_manifest_verified",
            "required_coordinate_order_sha256_field",
            "required_polynomial_domain",
            "modular_single_group_kernel_is_development_structure_only",
            "current_207_dimensional_kernel_eliminated",
        },
        "future Q[Dspin] interface",
    )
    _exact_keys(
        claim,
        {
            "status",
            "scientific_full_numerator_certificate",
            "integration_reduction_complete",
            "integration_zero_claim_made",
            "external_bubbles_dropped_or_called_zero",
            "tadpoles_dropped_or_called_integration_zero",
            "scaleless_or_IBP_witness_produced",
            "naive_41_row_S_system_consumed",
            "current_207_dimensional_kernel_eliminated",
            "known_numerator_formula_benchmark_or_pre_solved_weights_consumed",
        },
        "claim boundary",
    )
    base_spec_path = ROOT / upstream["frozen_solver_stage_spec_path"]
    graph_spec_path = ROOT / upstream["graph_registry_spec_path"]
    base_spec = frozen.load_stage_spec(base_spec_path)
    graph_spec = load_graph_color_spec(graph_spec_path)
    for label, value in (
        *((key, value) for key, value in pins.items() if key.endswith("sha256")),
        *((key, value) for key, value in upstream.items() if key.endswith("sha256")),
    ):
        _require_hash(value, label)
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "answer_blind_factorized_orbit_to_raw_integral_source_inventory"
        or _source_sha256(pins["module_path"]) != pins["module_sha256"]
        or _source_sha256(pins["script_path"]) != pins["script_sha256"]
        or _source_sha256(pins["artifact_dag_path"])
        != pins["artifact_dag_sha256"]
        or _source_sha256(pins["frozen_solver_path"])
        != pins["frozen_solver_sha256"]
        or _source_sha256(pins["graph_registry_path"])
        != pins["graph_registry_source_sha256"]
        or _source_sha256(pins["full_basis_evaluator_path"])
        != pins["full_basis_evaluator_source_sha256"]
        or sha256(base_spec_path.read_bytes()).hexdigest()
        != upstream["frozen_solver_stage_spec_raw_sha256"]
        or frozen.stage_spec_hash(base_spec)
        != upstream["frozen_solver_stage_spec_sha256"]
        or sha256(graph_spec_path.read_bytes()).hexdigest()
        != upstream["graph_registry_spec_raw_sha256"]
        or graph_color_spec_hash(graph_spec)
        != upstream["graph_registry_spec_sha256"]
        or projection["projection_kind"]
        != "free_lie_ring_word_structural_projection"
        or projection["target_word"] != list(TARGET_WORD)
        or projection["forward_cyclic_rotations_sign"] != 1
        or projection["reverse_cyclic_rotations_sign"] != -1
        or projection["coefficient_source"] != "descendant_master_terms_only"
        or projection["solved_formula_or_known_numerator_coefficients_consumed"]
        is not False
        or projection["graph_color_assembly_module_or_certificate_consumed"]
        is not False
        or projection[
            "structural_lift_is_independently_regenerated_from_registry_and_full_basis_evaluator"
        ]
        is not True
        or factorized["factors"]
        != [
            "exact_orbit_to_standard_member_expansion",
            "graph_to_signed_descendant_master_words",
            "canonical_channel_affine_loop_route",
            "standard_column_contact_and_tensor_descriptor",
            "graph_loop_and_tree_propagator_inventory",
        ]
        or factorized["source_atom_coefficient"]
        != "orbit_member_times_ring_channel_times_descendant_weight_times_one_over_Sg"
        or factorized["loop_denominator_basis"] != ["Y1", "Y2", "Y3", "Y4", "Y5"]
        or factorized["noncanonical_route_squares_are_retained_as_tensor_ISP_factors"]
        is not True
        or factorized["L_polarization_factors_are_retained_with_affine_loop_routes"]
        is not True
        or factorized["zero_tree_propagators_are_never_inverted"] is not True
        or factorized["tree_propagators_are_formal_external_prefactors"]
        is not True
        or factorized["nonzero_tree_propagators_are_formally_inverted"] is not True
        or factorized["contact_cancellation_is_multiplicity_exact"] is not True
        or factorized["all_contact_generated_denominator_sectors_are_retained"]
        is not True
        or factorized["direct_dense_3672513_by_1127_matrix_serialized"] is not False
        or factorized["deterministic_streaming_source_atom_synthesis"] is not True
        or artifacts["graph_inventory_type"] != GRAPH_INVENTORY_TYPE
        or artifacts["orbit_inventory_type"] != ORBIT_INVENTORY_TYPE
        or artifacts["contact_support_inventory_type"] != SUPPORT_INVENTORY_TYPE
        or artifacts["certificate_type"] != CERTIFICATE_TYPE
        or artifacts["clean_replay_type"] != CLEAN_REPLAY_TYPE
        or artifacts["content_addressed_create_once"] is not True
        or q_interface["status"]
        != "RESERVED_AWAITING_VERIFIED_Q_LIFT_MANIFEST"
        or q_interface["expected_manifest_type"]
        != "LayeredQDsAffineLiftManifest"
        or q_interface["reserved_manifest_content_sha256"] is not None
        or q_interface["reserved_manifest_verified"] is not False
        or q_interface["required_coordinate_order_sha256_field"]
        != "orbit_coordinates_sha256"
        or q_interface["required_polynomial_domain"] != "Q[D_spin]"
        or q_interface["modular_single_group_kernel_is_development_structure_only"]
        is not True
        or q_interface["current_207_dimensional_kernel_eliminated"] is not False
        or claim["status"]
        != "STRUCTURAL_INTEGRAND_MAP_ONLY_AWAITING_Q_LIFT_AND_BLIND_REDUCTION"
        or claim["scientific_full_numerator_certificate"] is not False
        or claim["integration_reduction_complete"] is not False
        or claim["integration_zero_claim_made"] is not False
        or claim["external_bubbles_dropped_or_called_zero"] is not False
        or claim["tadpoles_dropped_or_called_integration_zero"] is not False
        or claim["scaleless_or_IBP_witness_produced"] is not False
        or claim["naive_41_row_S_system_consumed"] is not False
        or claim["current_207_dimensional_kernel_eliminated"] is not False
        or claim["known_numerator_formula_benchmark_or_pre_solved_weights_consumed"]
        is not False
    ):
        raise FullBasisRegularIntegrandMapError("StageSpec contract changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FullBasisRegularIntegrandMapError(f"cannot load StageSpec: {exc}") from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _tree_from_registry(value: Any) -> int | tuple[Any, Any]:
    if isinstance(value, int):
        if not 1 <= value <= 5:
            raise FullBasisRegularIntegrandMapError("registry leaf is outside 1..5")
        return value
    if not isinstance(value, list) or len(value) != 2:
        raise FullBasisRegularIntegrandMapError("malformed registry tree")
    return (_tree_from_registry(value[0]), _tree_from_registry(value[1]))


def _tree_zero_based(value: Any) -> int | tuple[Any, Any]:
    tree = _tree_from_registry(value)
    if isinstance(tree, int):
        return tree - 1
    return (_tree_zero_based_value(tree[0]), _tree_zero_based_value(tree[1]))


def _tree_zero_based_value(value: Any) -> int | tuple[Any, Any]:
    if isinstance(value, int):
        return value - 1
    return (_tree_zero_based_value(value[0]), _tree_zero_based_value(value[1]))


def _tree_leaves(value: Any) -> tuple[int, ...]:
    tree = _tree_from_registry(value) if isinstance(value, list) else value
    if isinstance(tree, int):
        return (tree,)
    return _tree_leaves(tree[0]) + _tree_leaves(tree[1])


def _cyclic_rotations(word: tuple[int, ...]) -> set[tuple[int, ...]]:
    return {word[index:] + word[:index] for index in range(len(word))}


def _ring_projection(
    terms: Sequence[Mapping[str, Any]], target_word: tuple[int, ...] = TARGET_WORD
) -> tuple[int, int]:
    forward = _cyclic_rotations(target_word)
    reverse = _cyclic_rotations(tuple(reversed(target_word)))
    coefficient = 0
    representations = 0
    for term in terms:
        word = tuple(term["word"])
        if word in forward:
            coefficient += term["coefficient"]
            representations += 1
        elif word in reverse:
            coefficient -= term["coefficient"]
            representations += 1
    return coefficient, representations


def _route_candidates(
    cycle: Sequence[Any], target_word: tuple[int, ...] = TARGET_WORD
) -> list[tuple[int, tuple[int, int, int, int, int]]]:
    corner_sets = [set(_tree_leaves(tree)) for tree in cycle]
    sizes = [len(labels) for labels in corner_sets]
    candidates: set[tuple[int, tuple[int, int, int, int, int]]] = set()
    for orientation in (1, -1):
        traversal = target_word if orientation == 1 else tuple(reversed(target_word))
        for rotation in range(5):
            sequence = traversal[rotation:] + traversal[:rotation]
            offset = 0
            chunks = []
            for size in sizes:
                chunks.append(set(sequence[offset : offset + size]))
                offset += size
            if chunks != corner_sets:
                continue
            start_position = target_word.index(sequence[0])
            shifts = [0] * 5
            prefix = (
                target_word[:start_position]
                if orientation == 1
                else target_word[: start_position + 1]
            )
            for label in prefix:
                shifts[label - 1] += orientation
            candidates.add((orientation, tuple(shifts)))
    return sorted(candidates, key=lambda item: (item[0] != 1, item[1]))


def _route_payload(route: tuple[int, Sequence[int]]) -> dict[str, Any]:
    orientation, shifts = route
    return {
        "loop_orientation": orientation,
        "external_shift_coefficients": list(shifts),
        "route_sha256": canonical_json_hash(
            {
                "loop_orientation": orientation,
                "external_shift_coefficients": list(shifts),
            }
        ),
    }


def _normalise_shift(values: Sequence[int]) -> tuple[int, ...]:
    baseline = values[-1]
    return tuple(int(value) - int(baseline) for value in values)


def _canonical_Y_index(values: Sequence[int]) -> int | None:
    normalized = _normalise_shift(values)
    return next(
        (
            index
            for index, prefix in enumerate(LAYOUT_PREFIXES)
            if _normalise_shift(prefix) == normalized
        ),
        None,
    )


def _effective_square_shift(
    orientation: int, actual_shift: Sequence[int]
) -> tuple[int, ...]:
    return tuple(orientation * int(value) for value in actual_shift)


def _loop_denominator_map(
    cycle: Sequence[Any], route: tuple[int, Sequence[int]]
) -> list[dict[str, Any]]:
    orientation, shifts = route
    running = list(shifts)
    positions = [tuple(running)]
    for tree in cycle[:-1]:
        for label in _tree_leaves(tree):
            running[label - 1] += 1
        positions.append(tuple(running))
    core_length = len(cycle)
    mapped = []
    for route_position, actual in enumerate(positions):
        effective = _effective_square_shift(orientation, actual)
        target_index = _canonical_Y_index(effective)
        if target_index is None:
            raise FullBasisRegularIntegrandMapError(
                "selected graph loop edge left the canonical Y family"
            )
        edge_index = core_length - 1 if route_position == 0 else route_position - 1
        mapped.append(
            {
                "edge_id": f"eL{edge_index}",
                "target_denominator": f"Y{target_index + 1}",
                "target_index": target_index,
                "actual_loop_orientation": orientation,
                "actual_shift_coefficients": list(actual),
            }
        )
    mapped.sort(key=lambda record: record["edge_id"])
    if len({record["target_index"] for record in mapped}) != core_length:
        raise FullBasisRegularIntegrandMapError("loop denominator route is not injective")
    return mapped


def _master_route_positions(
    word: Sequence[int], route: tuple[int, Sequence[int]]
) -> list[dict[str, Any]]:
    orientation, shifts = route
    running = list(shifts)
    positions = []
    for position, label in enumerate(word):
        effective = _effective_square_shift(orientation, running)
        canonical_index = _canonical_Y_index(effective)
        positions.append(
            {
                "master_position": position,
                "physical_leg": label,
                "loop_orientation": orientation,
                "actual_shift_coefficients": list(running),
                "effective_square_shift_mod_momentum_conservation": list(
                    _normalise_shift(effective)
                ),
                "canonical_Y_index": canonical_index,
                "canonical_Y_id": (
                    f"Y{canonical_index + 1}" if canonical_index is not None else None
                ),
            }
        )
        running[label - 1] += 1
    return positions


def _tree_factor_class(leaf_set: Sequence[int]) -> str:
    size = len(leaf_set)
    if size in (0, 5):
        return "MOMENTUM_CONSERVATION_ZERO"
    if size in (1, 4):
        return "MASSLESS_EXTERNAL_ZERO"
    return "GENERIC_EXTERNAL_INVARIANT_RETAINED"


def _descendants(cycle: Sequence[Any]) -> list[dict[str, Any]]:
    zero_based = [_tree_zero_based(tree) for tree in cycle]
    raw = descendant_master_terms(zero_based)
    return [
        {"word": [value + 1 for value in term["word"]], "coefficient": term["weight"]}
        for term in raw
    ]


def _load_ring_projection_coefficients(
    spec: Mapping[str, Any],
) -> tuple[dict[str, int], str]:
    upstream = spec["upstream"]
    certificate = read_artifact(
        ROOT / upstream["color_projection_certificate_path"],
        expected_content_hash=upstream["color_projection_certificate_sha256"],
    )
    if (
        certificate["spec_hash"] != upstream["color_projection_spec_sha256"]
        or certificate["payload"]["upstream"]["graph_registry_hash"]
        != upstream["graph_registry_sha256"]
        or certificate["payload"]["upstream"]["graph_registry_spec_hash"]
        != upstream["graph_registry_spec_sha256"]
    ):
        raise FullBasisRegularIntegrandMapError(
            "color projection certificate binding changed"
        )
    ring = certificate["payload"]["ring_projection"]
    target_ids = [
        record["ring_id"]
        for record in ring["basis"]
        if record["word"] == list(TARGET_WORD)
    ]
    if target_ids != ["R_12345"]:
        raise FullBasisRegularIntegrandMapError("target color-ring basis row changed")
    coefficients: dict[str, int] = {}
    for row in ring["sparse_matrix"]:
        graph_id = row["graph_id"]
        if graph_id in coefficients:
            raise FullBasisRegularIntegrandMapError(
                "color projection matrix repeats a graph row"
            )
        coefficients[graph_id] = sum(
            int(term["coefficient"])
            for term in row["terms"]
            if term["ring_id"] == "R_12345"
        )
    if len(coefficients) != spec["expected_inventory"]["graph_count"]:
        raise FullBasisRegularIntegrandMapError(
            "color projection matrix graph count changed"
        )
    return coefficients, certificate["content_hash"]


def _channel_class(graph: Mapping[str, Any], coefficient: int) -> str:
    if coefficient:
        return (
            "FORMAL_EXTERNAL_BUBBLE_RETAINED"
            if graph["topology_family"] == "external_bubble"
            else "REGULAR_RETAINED"
        )
    if graph["topology_family"] == "color_zero_tadpole":
        return "COLOR_ZERO_TADPOLE_STRUCTURAL_RETAINED"
    return "RING_CHANNEL_ZERO_NON_TADPOLE_RETAINED"


def build_graph_route_inventory(
    spec: Mapping[str, Any], registry: Mapping[str, Any]
) -> dict[str, Any]:
    verification = verify_graph_color_registry(
        registry, ROOT / spec["upstream"]["graph_registry_spec_path"]
    )
    if verification.registry_hash != spec["upstream"]["graph_registry_sha256"]:
        raise FullBasisRegularIntegrandMapError("graph registry hash changed")
    projected_coefficients, color_projection_hash = _load_ring_projection_coefficients(
        spec
    )
    records = []
    class_counts: Counter[str] = Counter()
    family_counts: Counter[str] = Counter()
    descendant_pair_counts: Counter[str] = Counter()
    for graph in registry["graphs"]:
        cycle = graph["canonical_cycle"]
        descendants = _descendants(cycle)
        coefficient, representation_count = _ring_projection(descendants)
        if projected_coefficients.get(graph["graph_id"]) != coefficient:
            raise FullBasisRegularIntegrandMapError(
                "independent descendant projection disagrees with color certificate"
            )
        channel_class = _channel_class(graph, coefficient)
        routes = _route_candidates(cycle)
        route_records = []
        for route in routes:
            route_record = _route_payload(route)
            route_record["loop_denominator_map"] = (
                _loop_denominator_map(cycle, route) if coefficient else []
            )
            route_record["loop_denominator_support"] = sorted(
                item["target_index"]
                for item in route_record["loop_denominator_map"]
            )
            route_record["route_record_sha256"] = canonical_json_hash(route_record)
            route_records.append(route_record)
        primary = routes[0] if coefficient else None
        loop_map = _loop_denominator_map(cycle, primary) if primary else []
        enriched_descendants = []
        for index, descendant in enumerate(descendants):
            record = dict(descendant)
            record["descendant_index"] = index
            if primary:
                record["master_route_positions"] = _master_route_positions(
                    descendant["word"], primary
                )
                record["master_route_positions_sha256"] = canonical_json_hash(
                    record["master_route_positions"]
                )
            else:
                record["master_route_positions"] = []
                record["master_route_positions_sha256"] = canonical_json_hash([])
            record["descendant_sha256"] = canonical_json_hash(record)
            enriched_descendants.append(record)
        propagators = [
            {
                "edge_id": edge["edge_id"],
                "kind": edge["kind"],
                "leaf_set": edge["leaf_set"],
                "momentum": edge["momentum"],
                "denominator": edge["propagator"],
                "formal_factor_class": (
                    None
                    if edge["kind"] == "loop"
                    else _tree_factor_class(edge["leaf_set"])
                ),
                "formal_inverse_retained": (
                    edge["kind"] == "tree"
                    and _tree_factor_class(edge["leaf_set"])
                    == "GENERIC_EXTERNAL_INVARIANT_RETAINED"
                ),
                "inverse_forbidden_due_to_zero_factor": (
                    edge["kind"] == "tree"
                    and _tree_factor_class(edge["leaf_set"])
                    in {"MOMENTUM_CONSERVATION_ZERO", "MASSLESS_EXTERNAL_ZERO"}
                ),
            }
            for edge in graph["edges"]
            if edge["edge_id"] in graph["propagator_edge_ids"]
        ]
        graph_record = {
            "graph_id": graph["graph_id"],
            "canonical_cycle": cycle,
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
            "primary_target_route": _route_payload(primary) if primary else None,
            "loop_denominator_map": loop_map,
            "propagators": propagators,
            "zero_tree_factors_retained_without_inverse": sum(
                item["formal_factor_class"]
                in {"MOMENTUM_CONSERVATION_ZERO", "MASSLESS_EXTERNAL_ZERO"}
                for item in propagators
            ),
            "alternate_route_loop_denominator_supports_equal": (
                len(
                    {
                        tuple(record["loop_denominator_support"])
                        for record in route_records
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
        descendant_pair_counts[channel_class] += len(descendants)
    records.sort(key=lambda record: record["graph_id"])
    expected = spec["expected_inventory"]
    regular_ids = sorted(
        record["graph_id"]
        for record in records
        if record["channel_class"] == "REGULAR_RETAINED"
    )
    external_ids = sorted(
        record["graph_id"]
        for record in records
        if record["channel_class"] == "FORMAL_EXTERNAL_BUBBLE_RETAINED"
    )
    selected_ids = sorted(regular_ids + external_ids)
    if (
        len(records) != expected["graph_count"]
        or dict(sorted(family_counts.items()))
        != dict(sorted(expected["graph_families"].items()))
        or class_counts["REGULAR_RETAINED"] != expected["regular_graph_count"]
        or class_counts["FORMAL_EXTERNAL_BUBBLE_RETAINED"]
        != expected["formal_external_bubble_graph_count"]
        or class_counts["COLOR_ZERO_TADPOLE_STRUCTURAL_RETAINED"]
        != expected["color_zero_tadpole_graph_count"]
        or class_counts["RING_CHANNEL_ZERO_NON_TADPOLE_RETAINED"]
        != expected["channel_zero_non_tadpole_graph_count"]
        or descendant_pair_counts["REGULAR_RETAINED"]
        != expected["regular_graph_descendant_pair_count"]
        or descendant_pair_counts["FORMAL_EXTERNAL_BUBBLE_RETAINED"]
        != expected["external_bubble_graph_descendant_pair_count"]
        or descendant_pair_counts["COLOR_ZERO_TADPOLE_STRUCTURAL_RETAINED"]
        * expected["active_standard_column_count"]
        != expected["tadpole_unprojected_structural_atom_count"]
        or len(selected_ids) != expected["selected_ring_graph_count"]
        or canonical_json_hash(regular_ids)
        != expected["regular_graph_ids_sha256"]
        or canonical_json_hash(external_ids)
        != expected["external_bubble_graph_ids_sha256"]
        or canonical_json_hash(selected_ids)
        != expected["selected_graph_ids_sha256"]
        or any(
            not record["alternate_route_loop_denominator_supports_equal"]
            for record in records
            if record["ring_channel_coefficient"]
        )
    ):
        raise FullBasisRegularIntegrandMapError("graph route inventory counts changed")
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "registry_sha256": registry["registry_hash"],
        "color_projection_certificate_sha256": color_projection_hash,
        "target_ring_word": list(TARGET_WORD),
        "graph_count": len(records),
        "family_counts": dict(sorted(family_counts.items())),
        "channel_class_counts": dict(sorted(class_counts.items())),
        "graph_descendant_pair_counts": dict(sorted(descendant_pair_counts.items())),
        "regular_graph_ids": regular_ids,
        "regular_graph_ids_sha256": canonical_json_hash(regular_ids),
        "formal_external_bubble_graph_ids": external_ids,
        "formal_external_bubble_graph_ids_sha256": canonical_json_hash(external_ids),
        "selected_graph_ids_sha256": canonical_json_hash(selected_ids),
        "graphs": records,
        "graphs_sha256": canonical_json_hash(records),
        "graph_color_assembly_module_or_certificate_consumed": False,
        "solved_formula_coefficients_consumed": False,
        "tadpoles_retained_as_color_zero_structural_graphs_not_called_integration_zero": True,
    }
    return payload


def _load_sanitized_basis(spec: Mapping[str, Any]) -> dict[str, Any]:
    base_spec = frozen.load_stage_spec(
        ROOT / spec["upstream"]["frozen_solver_stage_spec_path"]
    )
    certificate = read_artifact(
        ROOT / spec["upstream"]["full_basis_certificate_path"],
        expected_content_hash=spec["upstream"]["full_basis_certificate_sha256"],
    )
    interface = read_artifact(
        ROOT / spec["upstream"]["basis_interface_path"],
        expected_content_hash=spec["upstream"]["basis_interface_sha256"],
    )
    evaluator_audit = read_artifact(
        ROOT / spec["upstream"]["full_basis_evaluator_audit_path"],
        expected_content_hash=spec["upstream"]["full_basis_evaluator_audit_sha256"],
    )
    basis = frozen.sanitize_full_basis_quotient_artifact(
        certificate,
        base_spec,
        basis_interface_artifact=interface,
        evaluator_audit_artifact=evaluator_audit,
    )
    if (
        basis["source_binding"]["interface_content_sha256"]
        != spec["upstream"]["basis_interface_sha256"]
        or basis["source_binding"]["evaluator_audit_content_sha256"]
        != spec["upstream"]["full_basis_evaluator_audit_sha256"]
        or base_spec["upstream"]["full_basis_quotient"]["basis_columns_sha256"]
        != spec["upstream"]["basis_columns_sha256"]
        or basis["orbit_coordinates_sha256"]
        != spec["upstream"]["orbit_coordinates_sha256"]
    ):
        raise FullBasisRegularIntegrandMapError("sanitized basis binding changed")
    return basis


def build_orbit_descriptor_inventory(
    spec: Mapping[str, Any], basis: Mapping[str, Any]
) -> dict[str, Any]:
    by_id = {column["standard_column_id"]: column for column in basis["standard_columns"]}
    active_ids = {
        member["standard_column_id"]
        for coordinate in basis["orbit_coordinates"]
        for member in coordinate["member_expansion"]
    }
    descriptors = []
    for column_id in sorted(active_ids, key=lambda value: by_id[value]["standard_index"]):
        column = by_id[column_id]
        descriptor = {
            "standard_index": column["standard_index"],
            "standard_column_id": column_id,
            "module": column["module"],
            "contact_tag": column["contact_tag"],
            "contact_degree": len(column["contact_tag"]),
            "residual_factors": column["residual_factors"],
            "canonical_image_monomial": column["canonical_image_monomial"],
            "frozen_definition_sha256": column["definition_sha256"],
        }
        descriptor["descriptor_sha256"] = canonical_json_hash(descriptor)
        descriptors.append(descriptor)
    descriptor_hash = {
        descriptor["standard_column_id"]: descriptor["descriptor_sha256"]
        for descriptor in descriptors
    }
    coordinates = []
    for coordinate in basis["orbit_coordinates"]:
        members = [
            {
                "standard_column_id": member["standard_column_id"],
                "coefficient": member["coefficient"],
                "standard_descriptor_sha256": descriptor_hash[
                    member["standard_column_id"]
                ],
            }
            for member in coordinate["member_expansion"]
        ]
        record = {
            "coordinate_index": coordinate["coordinate_index"],
            "coordinate_id": coordinate["coordinate_id"],
            "module": coordinate["module"],
            "contact_labels": coordinate["contact_labels"],
            "members": members,
            "members_sha256": canonical_json_hash(members),
            "S_classification": "UNCLASSIFIED_PENDING_Q_LIFT_AND_REDUCTION",
        }
        record["coordinate_descriptor_sha256"] = canonical_json_hash(record)
        coordinates.append(record)
    forced_ids = [
        column_id
        for orbit in basis["symmetry_forced_zero_orbits"]
        for column_id in orbit["member_standard_column_ids"]
    ]
    expected = spec["expected_inventory"]
    member_count_histogram = Counter(len(record["members"]) for record in coordinates)
    residual_descriptor_count = len(
        {
            canonical_json_bytes(record["residual_factors"])
            for record in descriptors
        }
    )
    polarization_descriptor_count = len(
        {
            tuple(record["residual_factors"]["polarization"])
            for record in descriptors
        }
    )
    s_descriptor_count = len(
        {
            tuple(record["residual_factors"]["s_exponents"])
            for record in descriptors
        }
    )
    contact_tag_count = len(
        {tuple(record["contact_tag"]) for record in descriptors}
    )
    if (
        len(coordinates) != expected["active_orbit_coordinate_count"]
        or len(descriptors) != expected["active_standard_column_count"]
        or len(forced_ids) != expected["symmetry_forced_zero_standard_column_count"]
        or len(descriptors) + len(forced_ids) != basis["standard_column_count"]
        or {str(key): value for key, value in sorted(member_count_histogram.items())}
        != expected["orbit_member_count_histogram"]
        or residual_descriptor_count
        != expected["active_unique_residual_descriptor_count"]
        or polarization_descriptor_count
        != expected["active_unique_polarization_descriptor_count"]
        or s_descriptor_count != expected["active_unique_s_descriptor_count"]
        or contact_tag_count != expected["active_unique_contact_tag_count"]
    ):
        raise FullBasisRegularIntegrandMapError("orbit descriptor inventory counts changed")
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "basis_interface_sha256": spec["upstream"]["basis_interface_sha256"],
        "basis_columns_sha256": spec["upstream"]["basis_columns_sha256"],
        "full_basis_evaluator_audit_sha256": spec["upstream"][
            "full_basis_evaluator_audit_sha256"
        ],
        "orbit_coordinates_sha256": basis["orbit_coordinates_sha256"],
        "orbit_coordinate_count": len(coordinates),
        "active_standard_column_count": len(descriptors),
        "forced_zero_standard_column_count": len(forced_ids),
        "orbit_member_count_histogram": {
            str(key): value for key, value in sorted(member_count_histogram.items())
        },
        "active_descriptor_compression_counts": {
            "residual_factors": residual_descriptor_count,
            "polarization_factors": polarization_descriptor_count,
            "s_exponents": s_descriptor_count,
            "contact_tags": contact_tag_count,
        },
        "standard_descriptors": descriptors,
        "standard_descriptors_sha256": canonical_json_hash(descriptors),
        "orbit_coordinates": coordinates,
        "orbit_coordinates_factorized_sha256": canonical_json_hash(coordinates),
        "forced_zero_standard_column_ids": forced_ids,
        "forced_zero_standard_column_ids_sha256": canonical_json_hash(forced_ids),
        "dense_orbit_to_source_matrix_serialized": False,
        "known_numerator_or_solved_weights_consumed": False,
    }


def _contact_transcription(
    contact_tag: Sequence[int],
    master_positions: Sequence[Mapping[str, Any]],
    graph_denominator_indices: set[int],
) -> dict[str, Any]:
    canonical_counts: Counter[int] = Counter()
    noncanonical = []
    factors = []
    for occurrence, contact_index in enumerate(contact_tag):
        position = master_positions[contact_index]
        canonical_index = position["canonical_Y_index"]
        if canonical_index is None:
            status = "RETAINED_NONCANONICAL_ROUTE_SQUARE_TENSOR_ISP"
            noncanonical.append(
                {
                    "contact_occurrence": occurrence,
                    "master_position": contact_index,
                    "loop_orientation": position["loop_orientation"],
                    "actual_shift_coefficients": position[
                        "actual_shift_coefficients"
                    ],
                    "effective_square_shift_mod_momentum_conservation": position[
                        "effective_square_shift_mod_momentum_conservation"
                    ],
                }
            )
        else:
            canonical_counts[canonical_index] += 1
            status = (
                "CANONICAL_Y_FACTOR_DENOMINATOR_CANCELLATION_OR_NUMERATOR_POWER"
            )
        factors.append(
            {
                "contact_occurrence": occurrence,
                "master_position": contact_index,
                "canonical_Y_index": canonical_index,
                "canonical_Y_id": position["canonical_Y_id"],
                "status": status,
            }
        )
    powers = [1 if index in graph_denominator_indices else 0 for index in range(5)]
    cancellations = 0
    for index, count in canonical_counts.items():
        cancellations += min(powers[index], count)
        powers[index] -= count
    return {
        "contact_factors": factors,
        "canonical_contact_multiplicities": {
            str(index): canonical_counts[index] for index in sorted(canonical_counts)
        },
        "noncanonical_route_square_factors": noncanonical,
        "denominator_powers_a1_to_a5_after_contact": powers,
        "exact_denominator_cancellation_count": cancellations,
        "retained_canonical_numerator_power": sum(max(-power, 0) for power in powers),
        "retained_noncanonical_quadratic_tensor_ISP_count": len(noncanonical),
        "positive_loop_denominator_count": sum(power > 0 for power in powers),
    }


def _loop_polarization_support(
    descriptor: Mapping[str, Any],
    master_positions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    result = []
    for factor in descriptor["residual_factors"]["polarization"]:
        if not (isinstance(factor, str) and factor.startswith("L") and factor[1:].isdigit()):
            continue
        position = int(factor[1:]) - 1
        route = master_positions[position]
        result.append(
            {
                "factor": factor,
                "physical_polarization_leg": route["physical_leg"],
                "loop_orientation": route["loop_orientation"],
                "actual_shift_coefficients": route["actual_shift_coefficients"],
            }
        )
    return result


def _external_tensor_support(
    descriptor: Mapping[str, Any],
    master_positions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    word = [position["physical_leg"] for position in master_positions]
    result = []
    for factor in descriptor["residual_factors"]["polarization"]:
        if not isinstance(factor, str):
            raise FullBasisRegularIntegrandMapError(
                "frozen polarization factor is not a string"
            )
        if factor.startswith("L"):
            continue
        if len(factor) == 2 and factor[0] in "ABC" and factor[1] in "12345":
            position = int(factor[1]) - 1
            if factor[0] == "A":
                offsets_and_signs = ((1, 1), (4, -1))
            elif factor[0] == "B":
                offsets_and_signs = ((2, 1), (3, -1))
            else:
                offsets_and_signs = ((1, 1), (4, 1))
            result.append(
                {
                    "factor": factor,
                    "tensor_kind": "EXTERNAL_MOMENTUM_DOT_POLARIZATION_LINEAR_FORM",
                    "physical_polarization_leg": word[position],
                    "terms": [
                        {
                            "coefficient": sign,
                            "physical_momentum_leg": word[(position + offset) % 5],
                        }
                        for offset, sign in offsets_and_signs
                    ],
                }
            )
            continue
        if (
            len(factor) == 3
            and factor[0] == "E"
            and factor[1] in "12345"
            and factor[2] in "12345"
        ):
            left = int(factor[1]) - 1
            right = int(factor[2]) - 1
            result.append(
                {
                    "factor": factor,
                    "tensor_kind": "EXTERNAL_POLARIZATION_DOT_POLARIZATION",
                    "physical_polarization_legs": [word[left], word[right]],
                }
            )
            continue
        raise FullBasisRegularIntegrandMapError(
            f"unknown frozen polarization factor {factor!r}"
        )
    return result


def _external_s_support(
    descriptor: Mapping[str, Any],
    master_positions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    word = [position["physical_leg"] for position in master_positions]
    return [
        {
            "master_position": position,
            "physical_momentum_legs": [word[position], word[(position + 1) % 5]],
            "exponent": exponent,
        }
        for position, exponent in enumerate(
            descriptor["residual_factors"]["s_exponents"]
        )
        if exponent
    ]


def _support_key(
    graph: Mapping[str, Any],
    descriptor: Mapping[str, Any],
    transcription: Mapping[str, Any],
    loop_polarization_factor_count: int,
) -> tuple[Any, ...]:
    powers = tuple(transcription["denominator_powers_a1_to_a5_after_contact"])
    return (
        graph["channel_class"],
        graph["topology_family"],
        descriptor["module"],
        descriptor["contact_degree"],
        powers,
        _raw_denominator_sector(powers),
        transcription["exact_denominator_cancellation_count"],
        transcription["retained_noncanonical_quadratic_tensor_ISP_count"],
        loop_polarization_factor_count,
    )


def _raw_denominator_sector(powers: Sequence[int]) -> str:
    positive = tuple(index for index, power in enumerate(powers) if power > 0)
    count = len(positive)
    if count == 5:
        return "PENTAGON"
    if count == 4:
        return "BOX"
    if count == 3:
        return "TRIANGLE"
    if count == 2:
        adjacent = (positive[1] - positive[0]) % 5 in {1, 4} or positive == (0, 4)
        return "EXTERNAL_BUBBLE_SCALAR_SOURCE" if adjacent else "REGULAR_BUBBLE"
    if count == 1:
        return "TADPOLE_SCALAR_SOURCE"
    return "NO_DENOMINATOR_SCALAR_SOURCE"


def _support_key_payload(key: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "channel_class": key[0],
        "topology_family": key[1],
        "module": key[2],
        "contact_degree": key[3],
        "denominator_powers_a1_to_a5_after_contact": list(key[4]),
        "raw_denominator_sector": key[5],
        "exact_denominator_cancellation_count": key[6],
        "retained_noncanonical_quadratic_tensor_ISP_count": key[7],
        "loop_polarization_factor_count": key[8],
    }


def _alternate_route_covariance_audit(
    spec: Mapping[str, Any],
    graph_payload: Mapping[str, Any],
    orbit_payload: Mapping[str, Any],
) -> dict[str, Any]:
    evaluator_audit = read_artifact(
        ROOT / spec["upstream"]["full_basis_evaluator_audit_path"],
        expected_content_hash=spec["upstream"]["full_basis_evaluator_audit_sha256"],
    )
    audit_payload = evaluator_audit["payload"]
    if (
        audit_payload["status"]
        != "FULL_BASIS_EXACT_EVALUATOR_ROUTING_DESCENDANT_VERIFIED"
        or audit_payload[
            "all_kernel_routing_symmetry_and_descendant_holdouts_passed"
        ]
        is not True
        or audit_payload["known_numerator_support_coefficients_or_targets_consumed"]
        is not False
    ):
        raise FullBasisRegularIntegrandMapError(
            "frozen evaluator audit claim boundary changed"
        )
    profile = audit_payload["profiles"][0]
    vectors = profile["vector_arguments"]
    common = {
        "prime": profile["prime"],
        "D_mom_ext": profile["D_mom_ext"],
        "D_pol_ext": profile["D_pol_ext"],
        "D_loop": profile["D_loop"],
        "D_spin": profile["D_spin"],
        "momenta": tuple(tuple(vector) for vector in vectors["momenta"]),
        "polarizations": tuple(
            tuple(vector) for vector in vectors["polarizations"]
        ),
        "loop_momentum": tuple(vectors["loop_momentum"]),
    }
    descriptors = list(orbit_payload["standard_descriptors"])
    descriptor_position = {
        descriptor["standard_column_id"]: index
        for index, descriptor in enumerate(descriptors)
    }
    records = []
    for graph in graph_payload["graphs"]:
        routes = graph["target_route_candidates"]
        if graph["channel_class"] not in {
            "REGULAR_RETAINED",
            "FORMAL_EXTERNAL_BUBBLE_RETAINED",
        } or len(routes) <= 1:
            continue
        corner_trees = [_tree_zero_based(tree) for tree in graph["canonical_cycle"]]
        route_hashes = []
        primary_orbit_values: tuple[int, ...] | None = None
        for route in routes:
            standard_values = evaluate_descendant_basis_columns(
                descriptors,
                corner_trees,
                **common,
                loop_orientation=route["loop_orientation"],
                loop_shift_coefficients=route["external_shift_coefficients"],
            )
            orbit_values = tuple(
                sum(
                    member["coefficient"]
                    * standard_values[
                        descriptor_position[member["standard_column_id"]]
                    ]
                    for member in coordinate["members"]
                )
                % profile["prime"]
                for coordinate in orbit_payload["orbit_coordinates"]
            )
            route_hashes.append(
                {
                    "route_sha256": route["route_sha256"],
                    "orbit_values_sha256": canonical_json_hash(list(orbit_values)),
                }
            )
            if primary_orbit_values is None:
                primary_orbit_values = orbit_values
            elif orbit_values != primary_orbit_values:
                raise FullBasisRegularIntegrandMapError(
                    "alternate affine route changed an invariant orbit numerator"
                )
        record = {
            "graph_id": graph["graph_id"],
            "channel_class": graph["channel_class"],
            "route_count": len(routes),
            "route_value_hashes": route_hashes,
            "all_1127_orbit_values_equal": True,
        }
        record["alternate_route_record_sha256"] = canonical_json_hash(record)
        records.append(record)
    class_counts = Counter(record["channel_class"] for record in records)
    if (
        class_counts["REGULAR_RETAINED"] != 10
        or class_counts["FORMAL_EXTERNAL_BUBBLE_RETAINED"] != 25
        or len(records) != spec["expected_inventory"]["alternate_route_graph_count"]
        or any(record["route_count"] != 2 for record in records)
    ):
        raise FullBasisRegularIntegrandMapError(
            "alternate-route covariance audit coverage changed"
        )
    return {
        "audit_kind": "ANSWER_BLIND_FROZEN_ORBIT_ROUTE_COVARIANCE_GF_P",
        "evaluator_audit_sha256": evaluator_audit["content_hash"],
        "profile_id": profile["profile_id"],
        "prime": profile["prime"],
        "active_orbit_coordinate_count": len(orbit_payload["orbit_coordinates"]),
        "alternate_route_graph_count": len(records),
        "channel_class_counts": dict(sorted(class_counts.items())),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "all_alternate_routes_equal_on_frozen_invariant_orbits": True,
        "known_numerator_coefficients_consumed": False,
        "not_an_integration_or_scaleless_claim": True,
    }


def build_contact_support_inventory(
    spec: Mapping[str, Any],
    graph_payload: Mapping[str, Any],
    orbit_payload: Mapping[str, Any],
) -> dict[str, Any]:
    alternate_route_audit = _alternate_route_covariance_audit(
        spec, graph_payload, orbit_payload
    )
    descriptors = {
        record["standard_column_id"]: record
        for record in orbit_payload["standard_descriptors"]
    }
    standard_to_coordinate = {
        member["standard_column_id"]: coordinate["coordinate_index"]
        for coordinate in orbit_payload["orbit_coordinates"]
        for member in coordinate["members"]
    }
    coordinate_counters = [Counter() for _ in orbit_payload["orbit_coordinates"]]
    aggregate: Counter[tuple[Any, ...]] = Counter()
    class_atom_counts: Counter[str] = Counter()
    class_sector_atom_counts: Counter[tuple[str, str]] = Counter()
    graph_term_counts: Counter[str] = Counter()
    selected_graphs = [
        graph
        for graph in graph_payload["graphs"]
        if graph["channel_class"]
        in {"REGULAR_RETAINED", "FORMAL_EXTERNAL_BUBBLE_RETAINED"}
    ]
    transcription_cache: dict[
        tuple[str, tuple[int, ...], tuple[int, ...]], dict[str, Any]
    ] = {}
    loop_support_cache: dict[tuple[str, ...], int] = {}
    for graph in selected_graphs:
        denominator_indices = {
            record["target_index"] for record in graph["loop_denominator_map"]
        }
        for descendant in graph["descendant_master_terms"]:
            graph_term_counts[graph["channel_class"]] += 1
            master_positions = descendant["master_route_positions"]
            route_hash = descendant["master_route_positions_sha256"]
            for column_id, descriptor in descriptors.items():
                contact_key = (route_hash, tuple(descriptor["contact_tag"]), tuple(sorted(denominator_indices)))
                transcription = transcription_cache.get(contact_key)
                if transcription is None:
                    transcription = _contact_transcription(
                        descriptor["contact_tag"], master_positions, denominator_indices
                    )
                    transcription_cache[contact_key] = transcription
                polarization_signature = tuple(
                    descriptor["residual_factors"]["polarization"]
                )
                loop_key = polarization_signature
                loop_support_count = loop_support_cache.get(loop_key)
                if loop_support_count is None:
                    loop_support_count = sum(
                        isinstance(factor, str)
                        and factor.startswith("L")
                        and factor[1:].isdigit()
                        for factor in polarization_signature
                    )
                    loop_support_cache[loop_key] = loop_support_count
                key = _support_key(
                    graph, descriptor, transcription, loop_support_count
                )
                aggregate[key] += 1
                coordinate_counters[standard_to_coordinate[column_id]][key] += 1
                class_atom_counts[graph["channel_class"]] += 1
                class_sector_atom_counts[(graph["channel_class"], key[5])] += 1
    aggregate_keys = sorted(aggregate)
    support_index = {key: index for index, key in enumerate(aggregate_keys)}
    aggregate_records = [
        {
            "support_signature_index": support_index[key],
            "support_signature": _support_key_payload(key),
            "support_signature_sha256": canonical_json_hash(
                _support_key_payload(key)
            ),
            "source_atom_count": aggregate[key],
        }
        for key in aggregate_keys
    ]
    coordinate_records = []
    for coordinate, counter in zip(
        orbit_payload["orbit_coordinates"], coordinate_counters
    ):
        supports = [
            {
                "support_signature_index": support_index[key],
                "source_atom_count": counter[key],
            }
            for key in sorted(counter)
        ]
        record = {
            "coordinate_index": coordinate["coordinate_index"],
            "coordinate_id": coordinate["coordinate_id"],
            "module": coordinate["module"],
            "factorized_source_atom_count": sum(counter.values()),
            "support_records": supports,
            "support_records_sha256": canonical_json_hash(supports),
        }
        record["coordinate_support_sha256"] = canonical_json_hash(record)
        coordinate_records.append(record)
    expected = spec["expected_inventory"]
    regular = class_atom_counts["REGULAR_RETAINED"]
    external = class_atom_counts["FORMAL_EXTERNAL_BUBBLE_RETAINED"]
    regular_sector_counts = {
        sector: count
        for (channel_class, sector), count in sorted(
            class_sector_atom_counts.items()
        )
        if channel_class == "REGULAR_RETAINED"
    }
    external_sector_counts = {
        sector: count
        for (channel_class, sector), count in sorted(
            class_sector_atom_counts.items()
        )
        if channel_class == "FORMAL_EXTERNAL_BUBBLE_RETAINED"
    }
    if (
        graph_term_counts["REGULAR_RETAINED"]
        != expected["regular_graph_descendant_pair_count"]
        or graph_term_counts["FORMAL_EXTERNAL_BUBBLE_RETAINED"]
        != expected["external_bubble_graph_descendant_pair_count"]
        or regular != expected["regular_source_atom_count"]
        or external != expected["external_bubble_source_atom_count"]
        or regular + external != expected["selected_source_atom_count"]
        or sum(record["source_atom_count"] for record in aggregate_records)
        != expected["selected_source_atom_count"]
        or sum(record["factorized_source_atom_count"] for record in coordinate_records)
        != expected["selected_source_atom_count"]
        or any(
            class_sector_atom_counts[("REGULAR_RETAINED", sector)] == 0
            for sector in (
                "EXTERNAL_BUBBLE_SCALAR_SOURCE",
                "TADPOLE_SCALAR_SOURCE",
                "NO_DENOMINATOR_SCALAR_SOURCE",
            )
        )
        or regular_sector_counts
        != expected["regular_contact_generated_sector_atom_counts"]
        or external_sector_counts
        != expected[
            "formal_external_bubble_contact_generated_sector_atom_counts"
        ]
        or len(aggregate_records) != expected["aggregate_support_record_count"]
    ):
        raise FullBasisRegularIntegrandMapError("contact/support atom counts changed")
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "graph_inventory_sha256": graph_payload["graphs_sha256"],
        "orbit_inventory_sha256": orbit_payload[
            "orbit_coordinates_factorized_sha256"
        ],
        "selected_graph_count": len(selected_graphs),
        "selected_graph_descendant_pair_counts": dict(sorted(graph_term_counts.items())),
        "selected_source_atom_counts": dict(sorted(class_atom_counts.items())),
        "channel_class_and_raw_denominator_sector_atom_counts": [
            {
                "channel_class": channel_class,
                "raw_denominator_sector": sector,
                "source_atom_count": count,
            }
            for (channel_class, sector), count in sorted(
                class_sector_atom_counts.items()
            )
        ],
        "regular_contact_generated_sector_atom_counts": regular_sector_counts,
        "formal_external_bubble_contact_generated_sector_atom_counts": (
            external_sector_counts
        ),
        "selected_source_atom_count": regular + external,
        "aggregate_support_records": aggregate_records,
        "aggregate_support_records_sha256": canonical_json_hash(aggregate_records),
        "coordinate_support_records": coordinate_records,
        "coordinate_support_records_sha256": canonical_json_hash(coordinate_records),
        "contact_transcription_cache_entry_count": len(transcription_cache),
        "loop_tensor_support_cache_entry_count": len(loop_support_cache),
        "alternate_route_covariance_audit": alternate_route_audit,
        "alternate_route_covariance_audit_sha256": canonical_json_hash(
            alternate_route_audit
        ),
        "noncanonical_route_squares_retained": True,
        "loop_polarization_routes_retained": True,
        "integration_zero_claim": False,
        "all_contact_generated_denominator_sectors_retained": True,
        "dense_source_matrix_serialized": False,
    }


def _atomic_write(path: Path, artifact: Mapping[str, Any]) -> Path:
    verify_artifact(artifact)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (
        json.dumps(artifact, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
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
                raise FullBasisRegularIntegrandMapError(
                    f"immutable artifact conflict at {path}"
                )
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _store(root: Path, artifact: Mapping[str, Any]) -> Path:
    return _atomic_write(
        root / artifact["artifact_type"] / f"{artifact['content_hash']}.json",
        artifact,
    )


@dataclass(frozen=True, slots=True)
class RegularIntegrandMapBundle:
    stage_spec_sha256: str
    graph_inventory_sha256: str
    orbit_inventory_sha256: str
    support_inventory_sha256: str
    certificate_sha256: str
    clean_replay_sha256: str | None


def _certificate_payload(
    spec: Mapping[str, Any],
    graph_payload: Mapping[str, Any],
    orbit_payload: Mapping[str, Any],
    support_payload: Mapping[str, Any],
    *,
    graph_inventory_sha256: str,
    orbit_inventory_sha256: str,
    support_inventory_sha256: str,
) -> dict[str, Any]:
    claim = spec["claim_boundary"]
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": claim["status"],
        "graph_inventory_sha256": graph_inventory_sha256,
        "orbit_inventory_sha256": orbit_inventory_sha256,
        "support_inventory_sha256": support_inventory_sha256,
        "selected_ring_graph_count": graph_payload["channel_class_counts"][
            "REGULAR_RETAINED"
        ]
        + graph_payload["channel_class_counts"][
            "FORMAL_EXTERNAL_BUBBLE_RETAINED"
        ],
        "regular_graph_count": graph_payload["channel_class_counts"][
            "REGULAR_RETAINED"
        ],
        "formal_external_bubble_graph_count": graph_payload[
            "channel_class_counts"
        ]["FORMAL_EXTERNAL_BUBBLE_RETAINED"],
        "color_zero_tadpole_graph_count": graph_payload["channel_class_counts"][
            "COLOR_ZERO_TADPOLE_STRUCTURAL_RETAINED"
        ],
        "orbit_coordinate_count": orbit_payload["orbit_coordinate_count"],
        "selected_source_atom_count": support_payload["selected_source_atom_count"],
        "future_Q_Dspin_interface": spec["future_Q_Dspin_interface"],
        "factorized_map_contract": spec["factorized_map"],
        "claim_boundary": claim,
        "known_numerator_or_solved_formula_consumed": False,
        "graph_color_assembly_artifact_consumed": False,
        "naive_41_row_S_system_consumed": False,
        "current_207_dimensional_kernel_eliminated": False,
    }


def build_regular_integrand_map_bundle(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    clean_replay: bool = True,
) -> RegularIntegrandMapBundle:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    registry = build_graph_color_registry(
        ROOT / spec["upstream"]["graph_registry_spec_path"]
    )
    basis = _load_sanitized_basis(spec)
    graph_payload = build_graph_route_inventory(spec, registry)
    orbit_payload = build_orbit_descriptor_inventory(spec, basis)
    support_payload = build_contact_support_inventory(
        spec, graph_payload, orbit_payload
    )
    root = Path(artifact_root)
    graph_artifact = make_artifact(
        artifact_type=GRAPH_INVENTORY_TYPE,
        spec_hash=spec_hash,
        payload=graph_payload,
        upstream_hashes=[
            spec["upstream"]["graph_registry_sha256"],
            spec["upstream"]["color_projection_certificate_sha256"],
        ],
    )
    orbit_artifact = make_artifact(
        artifact_type=ORBIT_INVENTORY_TYPE,
        spec_hash=spec_hash,
        payload=orbit_payload,
        upstream_hashes=[
            spec["upstream"]["full_basis_certificate_sha256"],
            spec["upstream"]["basis_interface_sha256"],
            spec["upstream"]["full_basis_evaluator_audit_sha256"],
        ],
    )
    _store(root, graph_artifact)
    _store(root, orbit_artifact)
    support_artifact = make_artifact(
        artifact_type=SUPPORT_INVENTORY_TYPE,
        spec_hash=spec_hash,
        payload=support_payload,
        upstream_hashes=[
            graph_artifact["content_hash"],
            orbit_artifact["content_hash"],
            spec["upstream"]["full_basis_evaluator_audit_sha256"],
        ],
    )
    _store(root, support_artifact)
    certificate_payload = _certificate_payload(
        spec,
        graph_payload,
        orbit_payload,
        support_payload,
        graph_inventory_sha256=graph_artifact["content_hash"],
        orbit_inventory_sha256=orbit_artifact["content_hash"],
        support_inventory_sha256=support_artifact["content_hash"],
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            graph_artifact["content_hash"],
            orbit_artifact["content_hash"],
            support_artifact["content_hash"],
        ],
    )
    _store(root, certificate)
    replay_hash = None
    if clean_replay:
        replay = replay_regular_integrand_map(
            certificate["content_hash"],
            spec_path=spec_path,
            artifact_root=root,
        )
        replay_hash = replay["clean_replay_sha256"]
    return RegularIntegrandMapBundle(
        stage_spec_sha256=spec_hash,
        graph_inventory_sha256=graph_artifact["content_hash"],
        orbit_inventory_sha256=orbit_artifact["content_hash"],
        support_inventory_sha256=support_artifact["content_hash"],
        certificate_sha256=certificate["content_hash"],
        clean_replay_sha256=replay_hash,
    )


def _read_typed(root: Path, artifact_type: str, content_hash: str, spec_hash: str) -> dict[str, Any]:
    artifact = read_artifact(
        root / artifact_type / f"{content_hash}.json",
        expected_content_hash=content_hash,
    )
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
    if artifact["artifact_type"] != artifact_type or artifact["spec_hash"] != spec_hash:
        raise FullBasisRegularIntegrandMapError(f"foreign {artifact_type} artifact")
    return artifact


def replay_regular_integrand_map(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    root = Path(artifact_root)
    certificate = _read_typed(root, CERTIFICATE_TYPE, certificate_sha256, spec_hash)
    payload = _mapping(certificate["payload"], "map certificate payload")
    _exact_keys(
        payload,
        {
            "schema_version",
            "stage_id",
            "status",
            "graph_inventory_sha256",
            "orbit_inventory_sha256",
            "support_inventory_sha256",
            "selected_ring_graph_count",
            "regular_graph_count",
            "formal_external_bubble_graph_count",
            "color_zero_tadpole_graph_count",
            "orbit_coordinate_count",
            "selected_source_atom_count",
            "future_Q_Dspin_interface",
            "factorized_map_contract",
            "claim_boundary",
            "known_numerator_or_solved_formula_consumed",
            "graph_color_assembly_artifact_consumed",
            "naive_41_row_S_system_consumed",
            "current_207_dimensional_kernel_eliminated",
        },
        "map certificate payload",
    )
    graph_hash = payload["graph_inventory_sha256"]
    orbit_hash = payload["orbit_inventory_sha256"]
    support_hash = payload["support_inventory_sha256"]
    if certificate["upstream_hashes"] != sorted({graph_hash, orbit_hash, support_hash}):
        raise FullBasisRegularIntegrandMapError("certificate dependency closure changed")
    graph_artifact = _read_typed(root, GRAPH_INVENTORY_TYPE, graph_hash, spec_hash)
    orbit_artifact = _read_typed(root, ORBIT_INVENTORY_TYPE, orbit_hash, spec_hash)
    support_artifact = _read_typed(root, SUPPORT_INVENTORY_TYPE, support_hash, spec_hash)
    if graph_artifact["upstream_hashes"] != sorted(
        {
            spec["upstream"]["graph_registry_sha256"],
            spec["upstream"]["color_projection_certificate_sha256"],
        }
    ):
        raise FullBasisRegularIntegrandMapError(
            "graph inventory dependency closure changed"
        )
    if orbit_artifact["upstream_hashes"] != sorted(
        {
            spec["upstream"]["full_basis_certificate_sha256"],
            spec["upstream"]["basis_interface_sha256"],
            spec["upstream"]["full_basis_evaluator_audit_sha256"],
        }
    ):
        raise FullBasisRegularIntegrandMapError(
            "orbit inventory dependency closure changed"
        )
    if support_artifact["upstream_hashes"] != sorted(
        {
            graph_hash,
            orbit_hash,
            spec["upstream"]["full_basis_evaluator_audit_sha256"],
        }
    ):
        raise FullBasisRegularIntegrandMapError(
            "support inventory dependency closure changed"
        )
    registry = build_graph_color_registry(
        ROOT / spec["upstream"]["graph_registry_spec_path"]
    )
    basis = _load_sanitized_basis(spec)
    expected_graph = build_graph_route_inventory(spec, registry)
    expected_orbit = build_orbit_descriptor_inventory(spec, basis)
    expected_support = build_contact_support_inventory(
        spec, expected_graph, expected_orbit
    )
    if (
        canonical_json_bytes(graph_artifact["payload"])
        != canonical_json_bytes(expected_graph)
        or canonical_json_bytes(orbit_artifact["payload"])
        != canonical_json_bytes(expected_orbit)
        or canonical_json_bytes(support_artifact["payload"])
        != canonical_json_bytes(expected_support)
    ):
        raise FullBasisRegularIntegrandMapError("clean replay component changed")
    expected_certificate_payload = _certificate_payload(
        spec,
        expected_graph,
        expected_orbit,
        expected_support,
        graph_inventory_sha256=graph_hash,
        orbit_inventory_sha256=orbit_hash,
        support_inventory_sha256=support_hash,
    )
    if canonical_json_bytes(payload) != canonical_json_bytes(
        expected_certificate_payload
    ):
        raise FullBasisRegularIntegrandMapError("certificate claim boundary changed")
    replay_payload = {
        "schema_version": 1,
        "certificate_sha256": certificate_sha256,
        "graph_inventory_rebuilt_byte_identical": True,
        "orbit_inventory_rebuilt_byte_identical": True,
        "contact_support_inventory_rebuilt_byte_identical": True,
        "selected_source_atom_count": expected_support["selected_source_atom_count"],
        "integration_reduction_or_zero_claim_verified": False,
        "status": spec["claim_boundary"]["status"],
    }
    replay = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=replay_payload,
        upstream_hashes=[certificate_sha256],
    )
    _store(root, replay)
    return {
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": replay["content_hash"],
        "selected_source_atom_count": expected_support["selected_source_atom_count"],
        "status": replay_payload["status"],
    }


def _transcribe_source_atom(
    graph: Mapping[str, Any],
    descendant: Mapping[str, Any],
    descriptor: Mapping[str, Any],
    *,
    coordinate: Mapping[str, Any],
    member_coefficient: int,
    input_coefficient: Any,
) -> dict[str, Any]:
    denominator_indices = {
        record["target_index"] for record in graph["loop_denominator_map"]
    }
    contact = _contact_transcription(
        descriptor["contact_tag"],
        descendant["master_route_positions"],
        denominator_indices,
    )
    loop_support = _loop_polarization_support(
        descriptor, descendant["master_route_positions"]
    )
    external_tensor_support = _external_tensor_support(
        descriptor, descendant["master_route_positions"]
    )
    external_s_support = _external_s_support(
        descriptor, descendant["master_route_positions"]
    )
    tree_propagators = [
        record for record in graph["propagators"] if record["kind"] == "tree"
    ]
    source_id_payload = {
        "coordinate_id": coordinate["coordinate_id"],
        "standard_column_id": descriptor["standard_column_id"],
        "graph_id": graph["graph_id"],
        "descendant_index": descendant["descendant_index"],
    }
    return {
        "source_atom_id": "FB-RIMAP:" + canonical_json_hash(source_id_payload),
        **source_id_payload,
        "input_coordinate_coefficient": input_coefficient,
        "orbit_member_coefficient": member_coefficient,
        "ring_channel_coefficient": graph["ring_channel_coefficient"],
        "descendant_coefficient": descendant["coefficient"],
        "symmetry_factor": graph["symmetry_factor"],
        "coefficient_factorization": (
            "input_coordinate_coefficient * orbit_member_coefficient * "
            "ring_channel_coefficient * descendant_coefficient * symmetry_factor"
        ),
        "channel_class": graph["channel_class"],
        "topology_family": graph["topology_family"],
        "tree_propagators": tree_propagators,
        "formal_nonzero_tree_inverse_edge_ids": [
            record["edge_id"]
            for record in tree_propagators
            if record["formal_inverse_retained"]
        ],
        "unresolved_zero_tree_factor_edge_ids": [
            record["edge_id"]
            for record in tree_propagators
            if record["inverse_forbidden_due_to_zero_factor"]
        ],
        "contact_transcription": contact,
        "raw_denominator_sector": _raw_denominator_sector(
            contact["denominator_powers_a1_to_a5_after_contact"]
        ),
        "loop_polarization_support": loop_support,
        "external_tensor_support": external_tensor_support,
        "external_s_support": external_s_support,
        "master_word": descendant["word"],
        "primary_target_route": graph["primary_target_route"],
        "integration_zero_claim": False,
        "retained_without_IBP_or_scaleless_filter": True,
    }


def iter_factorized_source_atoms(
    graph_payload: Mapping[str, Any],
    orbit_payload: Mapping[str, Any],
    sparse_orbit_coefficients: Mapping[int, Any],
    *,
    graph_ids: set[str] | None = None,
) -> Iterator[dict[str, Any]]:
    """Stream exact raw source atoms for a sparse orbit vector.

    Coefficients may be modular integers or symbolic caller-owned values.  This
    function does not combine atoms, reduce integrals, or decide that any
    direction integrates to zero.
    """

    descriptors = {
        record["standard_column_id"]: record
        for record in orbit_payload["standard_descriptors"]
    }
    coordinates = {
        record["coordinate_index"]: record
        for record in orbit_payload["orbit_coordinates"]
    }
    graphs = [
        graph
        for graph in graph_payload["graphs"]
        if graph["channel_class"]
        in {"REGULAR_RETAINED", "FORMAL_EXTERNAL_BUBBLE_RETAINED"}
        and (graph_ids is None or graph["graph_id"] in graph_ids)
    ]
    for coordinate_index in sorted(sparse_orbit_coefficients):
        if coordinate_index not in coordinates:
            raise FullBasisRegularIntegrandMapError("sparse orbit index is outside 0..1126")
        input_coefficient = sparse_orbit_coefficients[coordinate_index]
        coordinate = coordinates[coordinate_index]
        for member in coordinate["members"]:
            descriptor = descriptors[member["standard_column_id"]]
            for graph in graphs:
                for descendant in graph["descendant_master_terms"]:
                    yield _transcribe_source_atom(
                        graph,
                        descendant,
                        descriptor,
                        coordinate=coordinate,
                        member_coefficient=member["coefficient"],
                        input_coefficient=input_coefficient,
                    )


def development_map_modular_kernel_direction(
    graph_payload: Mapping[str, Any],
    orbit_payload: Mapping[str, Any],
    sparse_direction: Mapping[int, int],
    *,
    graph_ids: set[str] | None = None,
) -> dict[str, Any]:
    atoms = list(
        iter_factorized_source_atoms(
            graph_payload, orbit_payload, sparse_direction, graph_ids=graph_ids
        )
    )
    return {
        "status": "DEVELOPMENT_STRUCTURE_ONLY_NOT_A_Q_LIFT_OR_S_WITNESS",
        "sparse_direction_sha256": canonical_json_hash(
            [
                {
                    "coordinate_index": index,
                    "coefficient_mod_prime": sparse_direction[index],
                }
                for index in sorted(sparse_direction)
            ]
        ),
        "source_atom_count": len(atoms),
        "source_atoms": atoms,
        "source_atoms_sha256": canonical_json_hash(atoms),
        "direction_integrates_to_zero": False,
        "current_207_dimensional_kernel_eliminated": False,
    }


__all__ = [
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FullBasisRegularIntegrandMapError",
    "RegularIntegrandMapBundle",
    "build_contact_support_inventory",
    "build_graph_route_inventory",
    "build_orbit_descriptor_inventory",
    "build_regular_integrand_map_bundle",
    "development_map_modular_kernel_direction",
    "iter_factorized_source_atoms",
    "load_stage_spec",
    "replay_regular_integrand_map",
    "stage_spec_hash",
    "validate_stage_spec",
]
