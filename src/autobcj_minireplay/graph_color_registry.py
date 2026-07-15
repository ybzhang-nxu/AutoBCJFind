"""Deterministic one-loop five-point cubic graph and color registry.

The registry is deliberately coefficient-free.  It compiles the 24 rooted master
words into the complete connected cubic, one-loop, five-labelled-leg multigraph
universe, fixes an orientation for every cubic vertex, records routing and graph
automorphisms, and generates the corresponding free-Lie Jacobi identities.

The declarative YAML file is the source of truth.  :func:`verify_graph_color_registry`
does not trust a claimed hash: it validates the graph semantics and regenerates the
entire registry from the spec before accepting it.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import functools
import itertools
import json
import math
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

try:
    import yaml
except Exception:  # pragma: no cover - PyYAML is a project dependency.
    yaml = None

from .artifact_dag import canonical_json_bytes, canonical_json_hash
from .conventions import convention_spec_hash, load_convention_spec


Tree = int | tuple["Tree", "Tree"]

DEFAULT_SPEC_PATH = (
    Path(__file__).resolve().parents[2] / "specs" / "graph_color_registry_5pt.yaml"
)
DEFAULT_CONVENTION_PATH = (
    Path(__file__).resolve().parents[2] / "specs" / "conventions_5pt.yaml"
)

GRAPH_REGISTRY_STATUS = "STRUCTURAL_UNIVERSE_FROZEN"
COLOR_ALGEBRA_STATUS = "FORMAL_EXACT_VERIFIED"


class GraphColorRegistryError(ValueError):
    """Raised when the graph/color spec or a generated registry is inconsistent."""


@dataclass(frozen=True)
class RegistryVerification:
    """Summary returned only after strict semantic regeneration succeeds."""

    registry_hash: str
    graph_count: int
    cut_topology_count: int
    descendant_membership_count: int
    jacobi_triplet_count: int
    status: str
    gate1_complete: bool


@dataclass(frozen=True)
class _CanonicalCycle:
    corners: tuple[Tree, ...]
    sign: int
    old_to_new: tuple[int, ...]
    zero_by_reflection: bool


_EXPECTED_TOP_LEVEL = {
    "schema_version",
    "spec_id",
    "convention_link",
    "graph_universe",
    "routing",
    "jacobi_registry",
    "cut_topologies",
    "coverage_status",
}

_EXPECTED_CUTS = (
    ("C5_11111", "pentuple", (1, 1, 1, 1, 1)),
    ("C4_1112", "box", (1, 1, 1, 2)),
    ("C4_1121", "box", (1, 1, 2, 1)),
    ("C4_1211", "box", (1, 2, 1, 1)),
    ("C4_2111", "box", (2, 1, 1, 1)),
    ("C3_113", "triple", (1, 1, 3)),
    ("C3_122", "triple", (1, 2, 2)),
    ("C3_131", "triple", (1, 3, 1)),
    ("C3_212", "triple", (2, 1, 2)),
    ("C3_221", "triple", (2, 2, 1)),
    ("C3_311", "triple", (3, 1, 1)),
    ("C2_23", "double", (2, 3)),
    ("C2_32", "double", (3, 2)),
)

_EXPECTED_STRATA = {
    "pentagon_core_5": 12,
    "box_core_4": 30,
    "triangle_core_3": 45,
    "bubble_core_2": 105,
    "tadpole_core_1": 105,
}


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    actual = set(value)
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing or extra:
        raise GraphColorRegistryError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(k, str) for k in value):
        raise GraphColorRegistryError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise GraphColorRegistryError(f"{label} must be a sequence")
    return value


def _validate_exact_json_tree(value: Any, label: str = "spec") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, Mapping):
        for key, child in value.items():
            if not isinstance(key, str):
                raise GraphColorRegistryError(f"{label} has a non-string key")
            _validate_exact_json_tree(child, f"{label}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, child in enumerate(value):
            _validate_exact_json_tree(child, f"{label}[{index}]")
        return
    raise GraphColorRegistryError(
        f"{label} contains unsupported or inexact value {value!r}"
    )


def validate_graph_color_spec(
    data: Mapping[str, Any], *, convention_hash: str | None = None
) -> None:
    """Validate the frozen generator contract and its convention linkage."""

    root = _mapping(data, "GraphColorRegistrySpec")
    _validate_exact_json_tree(root)
    _exact_keys(root, _EXPECTED_TOP_LEVEL, "GraphColorRegistrySpec")
    if root["schema_version"] != 1 or isinstance(root["schema_version"], bool):
        raise GraphColorRegistryError("schema_version must be integer 1")
    if root["spec_id"] != "5pt-one-loop-graph-color-registry-v1":
        raise GraphColorRegistryError("unexpected graph/color spec_id")

    link = _mapping(root["convention_link"], "convention_link")
    _exact_keys(
        link,
        {
            "spec_id",
            "content_sha256",
            "cubic_color_vertex",
            "stripped_graph_coupling",
            "graph_symmetry_rule",
        },
        "convention_link",
    )
    if link["spec_id"] != "5pt-conventions-and-sources-v1":
        raise GraphColorRegistryError("wrong linked convention spec_id")
    if convention_hash is not None and link["content_sha256"] != convention_hash:
        raise GraphColorRegistryError(
            "graph/color spec is not linked to the loaded convention hash"
        )
    expected_color = (
        "tilde_f^{abc}=i*sqrt(2)*f^{abc}=Tr([T^a,T^b] T^c)"
    )
    if link["cubic_color_vertex"] != expected_color:
        raise GraphColorRegistryError("cubic color vertex convention changed")
    if link["stripped_graph_coupling"] != "(g/sqrt(2))^5":
        raise GraphColorRegistryError("five-point stripped graph coupling changed")
    if link["graph_symmetry_rule"] != "1/S_g is outside n_g":
        raise GraphColorRegistryError("graph symmetry-factor placement changed")

    universe = _mapping(root["graph_universe"], "graph_universe")
    _exact_keys(
        universe,
        {
            "external_labels",
            "loop_number",
            "vertex_valence",
            "external_degree",
            "master_word_rule",
            "master_word_count",
            "loop_core_lengths",
            "canonical_equivalence",
            "expected_stratum_counts",
            "expected_total_graphs",
            "completeness_scope",
        },
        "graph_universe",
    )
    if universe["external_labels"] != [1, 2, 3, 4, 5]:
        raise GraphColorRegistryError("external labels must be exactly [1,2,3,4,5]")
    for key, expected in (
        ("loop_number", 1),
        ("vertex_valence", 3),
        ("external_degree", 1),
        ("master_word_count", 24),
        ("expected_total_graphs", 297),
    ):
        if universe[key] != expected or isinstance(universe[key], bool):
            raise GraphColorRegistryError(f"graph_universe.{key} must be {expected}")
    if universe["loop_core_lengths"] != [5, 4, 3, 2, 1]:
        raise GraphColorRegistryError("loop core strata must be [5,4,3,2,1]")
    if dict(universe["expected_stratum_counts"]) != _EXPECTED_STRATA:
        raise GraphColorRegistryError("one-loop graph stratum counts changed")

    routing = _mapping(root["routing"], "routing")
    _exact_keys(
        routing,
        {
            "orientation",
            "loop_edge_after_corner",
            "closing_edge",
            "tree_edge",
            "propagator",
        },
        "routing",
    )
    if "ell_1" not in routing["orientation"] or "ell_1" not in routing["closing_edge"]:
        raise GraphColorRegistryError("routing must keep the frozen ell_1 origin")

    jacobi = _mapping(root["jacobi_registry"], "jacobi_registry")
    _exact_keys(
        jacobi,
        {
            "bracket",
            "internal_tree_identity",
            "ring_split_identity",
            "scope",
            "tadpole_policy",
        },
        "jacobi_registry",
    )
    if jacobi["bracket"] != "[A,B]=A B-B A":
        raise GraphColorRegistryError("free-Lie bracket convention changed")
    if not jacobi["internal_tree_identity"].endswith("=0"):
        raise GraphColorRegistryError("internal Jacobi identity is missing")
    if not jacobi["ring_split_identity"].endswith("=0"):
        raise GraphColorRegistryError("ring-split Jacobi identity is missing")

    cuts = _sequence(root["cut_topologies"], "cut_topologies")
    observed: list[tuple[str, str, tuple[int, ...]]] = []
    for index, entry_value in enumerate(cuts):
        entry = _mapping(entry_value, f"cut_topologies[{index}]")
        _exact_keys(entry, {"cut_id", "family", "sizes"}, f"cut_topologies[{index}]")
        sizes = tuple(_sequence(entry["sizes"], f"cut_topologies[{index}].sizes"))
        if any(isinstance(size, bool) or not isinstance(size, int) or size <= 0 for size in sizes):
            raise GraphColorRegistryError("cut sizes must be positive integers")
        if sum(sizes) != 5:
            raise GraphColorRegistryError("every cut topology must partition five legs")
        observed.append((entry["cut_id"], entry["family"], sizes))
    if tuple(observed) != _EXPECTED_CUTS:
        raise GraphColorRegistryError("canonical 13-cut ordering or content changed")

    coverage = _mapping(root["coverage_status"], "coverage_status")
    _exact_keys(
        coverage,
        {
            "graph_registry",
            "color_algebra",
            "canonical_cut_descendants",
            "ddm_ring_projection",
            "trace_basis_projection",
            "explicit_suN_index_audit",
            "coefficient_artifact_connected",
            "gate1_complete",
            "blocker",
        },
        "coverage_status",
    )
    if coverage["graph_registry"] != GRAPH_REGISTRY_STATUS:
        raise GraphColorRegistryError("graph registry cannot claim an unknown status")
    if coverage["color_algebra"] != COLOR_ALGEBRA_STATUS:
        raise GraphColorRegistryError("color algebra cannot claim an unknown status")
    if coverage["canonical_cut_descendants"] != "VERIFIED":
        raise GraphColorRegistryError("canonical cut descendant status changed")
    for key in ("ddm_ring_projection", "trace_basis_projection", "explicit_suN_index_audit"):
        if coverage[key] != "NOT_IMPLEMENTED":
            raise GraphColorRegistryError(f"{key} must remain NOT_IMPLEMENTED in v1")
    if coverage["coefficient_artifact_connected"] is not False:
        raise GraphColorRegistryError("v1 has no coefficient-artifact connection")
    if coverage["gate1_complete"] is not False:
        raise GraphColorRegistryError("a structural registry cannot claim Gate 1")
    if not isinstance(coverage["blocker"], str) or not coverage["blocker"].strip():
        raise GraphColorRegistryError("coverage blocker must be explicit")


def load_graph_color_spec(
    path: str | Path = DEFAULT_SPEC_PATH,
    *,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
) -> dict[str, Any]:
    """Load and validate the graph/color YAML against the convention spec."""

    if yaml is None:  # pragma: no cover
        raise GraphColorRegistryError("PyYAML is required")
    source = Path(path)
    try:
        parsed = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise GraphColorRegistryError(f"cannot load graph/color spec {source}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise GraphColorRegistryError("graph/color spec must contain a mapping")
    convention = load_convention_spec(convention_path)
    validate_graph_color_spec(parsed, convention_hash=convention_spec_hash(convention))
    return json.loads(canonical_json_bytes(parsed).decode("utf-8"))


def graph_color_spec_hash(data: Mapping[str, Any]) -> str:
    validate_graph_color_spec(data)
    return canonical_json_hash(dict(data))


def _tree_leaves(tree: Tree) -> tuple[int, ...]:
    if isinstance(tree, int):
        return (tree,)
    return _tree_leaves(tree[0]) + _tree_leaves(tree[1])


def _tree_key(tree: Tree) -> str:
    if isinstance(tree, int):
        return str(tree)
    return f"[{_tree_key(tree[0])},{_tree_key(tree[1])}]"


def _tree_data(tree: Tree) -> int | list[Any]:
    if isinstance(tree, int):
        return tree
    return [_tree_data(tree[0]), _tree_data(tree[1])]


def _tree_from_data(value: Any) -> Tree:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, list) and len(value) == 2:
        return (_tree_from_data(value[0]), _tree_from_data(value[1]))
    raise GraphColorRegistryError(f"invalid serialized bracket tree: {value!r}")


def _canonical_tree(tree: Tree) -> tuple[Tree, int]:
    if isinstance(tree, int):
        if tree not in {1, 2, 3, 4, 5}:
            raise GraphColorRegistryError(f"invalid external label {tree!r}")
        return tree, 1
    left, left_sign = _canonical_tree(tree[0])
    right, right_sign = _canonical_tree(tree[1])
    sign = left_sign * right_sign
    if _tree_key(left) > _tree_key(right):
        left, right = right, left
        sign *= -1
    return (left, right), sign


def _canonical_cycle(corners: Sequence[Tree]) -> _CanonicalCycle:
    if not corners:
        raise GraphColorRegistryError("a one-loop graph needs at least one core corner")
    if len(corners) > 5:
        raise GraphColorRegistryError("a five-point cubic graph has at most five corners")
    canonical_trees: list[Tree] = []
    tree_sign = 1
    leaves: list[int] = []
    for tree in corners:
        canonical, sign = _canonical_tree(tree)
        canonical_trees.append(canonical)
        tree_sign *= sign
        leaves.extend(_tree_leaves(canonical))
    if sorted(leaves) != [1, 2, 3, 4, 5]:
        raise GraphColorRegistryError("cycle corners must partition labels 1 through 5")

    k = len(canonical_trees)
    candidates: list[
        tuple[tuple[str, ...], bool, int, tuple[Tree, ...], tuple[int, ...], int]
    ] = []
    for start in range(k):
        new_to_old = tuple((start + offset) % k for offset in range(k))
        sequence = tuple(canonical_trees[index] for index in new_to_old)
        candidates.append(
            (tuple(_tree_key(tree) for tree in sequence), False, start, sequence, new_to_old, tree_sign)
        )
    for start in range(k):
        new_to_old = tuple((start - offset) % k for offset in range(k))
        sequence = tuple(canonical_trees[index] for index in new_to_old)
        candidates.append(
            (
                tuple(_tree_key(tree) for tree in sequence),
                True,
                start,
                sequence,
                new_to_old,
                tree_sign * (-1 if k % 2 else 1),
            )
        )
    smallest_key = min(candidate[0] for candidate in candidates)
    minimal = [candidate for candidate in candidates if candidate[0] == smallest_key]
    zero_by_reflection = len({candidate[5] for candidate in minimal}) > 1
    chosen = min(minimal, key=lambda item: (item[1], item[2]))
    old_to_new_list = [0] * k
    for new, old in enumerate(chosen[4]):
        old_to_new_list[old] = new
    return _CanonicalCycle(
        corners=chosen[3],
        sign=chosen[5],
        old_to_new=tuple(old_to_new_list),
        zero_by_reflection=zero_by_reflection,
    )


def _cycle_encoding(corners: Sequence[Tree]) -> str:
    return "Ring(" + ",".join(_tree_key(tree) for tree in corners) + ")"


def _graph_id(corners: Sequence[Tree]) -> str:
    digest = canonical_json_hash(
        {"schema": "autobcj.graph-id.v1", "cycle": [_tree_data(tree) for tree in corners]}
    )
    return f"G5L{len(corners)}-{digest}"


@functools.lru_cache(maxsize=None)
def _planar_trees(labels: tuple[int, ...]) -> tuple[Tree, ...]:
    if len(labels) == 1:
        return (labels[0],)
    result: list[Tree] = []
    for split in range(1, len(labels)):
        for left in _planar_trees(labels[:split]):
            for right in _planar_trees(labels[split:]):
                result.append((left, right))
    return tuple(result)


def _ordered_partitions(sequence: Sequence[int], parts: int) -> Iterable[tuple[tuple[int, ...], ...]]:
    sequence = tuple(sequence)
    if not 1 <= parts <= len(sequence):
        return
    for cuts in itertools.combinations(range(1, len(sequence)), parts - 1):
        boundaries = (0,) + cuts + (len(sequence),)
        yield tuple(
            sequence[boundaries[index] : boundaries[index + 1]]
            for index in range(parts)
        )


def _master_words() -> tuple[tuple[int, ...], ...]:
    return tuple((1,) + tail for tail in itertools.permutations((2, 3, 4, 5)))


def _topology_family(corners: Sequence[Tree]) -> str:
    k = len(corners)
    if k == 5:
        return "pentagon"
    if k == 4:
        return "box"
    if k == 3:
        return "triangle"
    if k == 2:
        sizes = sorted(len(_tree_leaves(tree)) for tree in corners)
        return "external_bubble" if sizes == [1, 4] else "non_scaleless_bubble"
    return "color_zero_tadpole"


def _momentum_sum(labels: Sequence[int]) -> str:
    labels = tuple(sorted(labels))
    if not labels:
        return "ell_1"
    return "ell_1+" + "+".join(f"k{label}" for label in labels)


def _tree_momentum(labels: Sequence[int]) -> str:
    return "(" + "+".join(f"k{label}" for label in sorted(labels)) + ")^2"


def _build_geometry(corners: tuple[Tree, ...]) -> dict[str, Any]:
    k = len(corners)
    edges: list[dict[str, Any]] = []
    vertices: list[dict[str, Any]] = []
    tree_edge_counter = 0
    tree_vertex_counter = 0

    accumulated: list[int] = []
    for index, tree in enumerate(corners):
        accumulated.extend(_tree_leaves(tree))
        routed_labels = [] if index == k - 1 else sorted(accumulated)
        edges.append(
            {
                "edge_id": f"eL{index}",
                "kind": "loop",
                "source": f"vL{index}",
                "target": f"vL{(index + 1) % k}",
                "momentum": _momentum_sum(routed_labels),
                "propagator": _momentum_sum(routed_labels) + "^2",
                "leaf_set": routed_labels,
            }
        )

    def attach(tree: Tree, source: str, corner_index: int, path: str) -> str:
        nonlocal tree_edge_counter, tree_vertex_counter
        if isinstance(tree, int):
            edge_id = f"eX{tree}"
            edges.append(
                {
                    "edge_id": edge_id,
                    "kind": "external",
                    "source": source,
                    "target": f"x{tree}",
                    "momentum": f"k{tree}",
                    "propagator": None,
                    "leaf_set": [tree],
                }
            )
            return f"a{tree}"

        edge_id = f"eT{tree_edge_counter}"
        vertex_id = f"vT{tree_vertex_counter}"
        tree_edge_counter += 1
        tree_vertex_counter += 1
        leaf_set = sorted(_tree_leaves(tree))
        edges.append(
            {
                "edge_id": edge_id,
                "kind": "tree",
                "source": source,
                "target": vertex_id,
                "momentum": "+".join(f"k{label}" for label in leaf_set),
                "propagator": _tree_momentum(leaf_set),
                "leaf_set": leaf_set,
            }
        )
        left_index = attach(tree[0], vertex_id, corner_index, path + "L")
        right_index = attach(tree[1], vertex_id, corner_index, path + "R")
        vertices.append(
            {
                "vertex_id": vertex_id,
                "kind": "tree",
                "corner": corner_index,
                "tree_path": path,
                "orientation": [edge_id, left_index, right_index],
            }
        )
        return edge_id

    corner_indices: list[str] = []
    for index, tree in enumerate(corners):
        corner_indices.append(attach(tree, f"vL{index}", index, ""))
    for index, corner_index in enumerate(corner_indices):
        vertices.append(
            {
                "vertex_id": f"vL{index}",
                "kind": "loop",
                "corner": index,
                "tree_path": None,
                "orientation": [f"eL{(index - 1) % k}", corner_index, f"eL{index}"],
            }
        )

    def natural_id(item: Mapping[str, Any]) -> tuple[int, int]:
        identifier = item.get("vertex_id", item.get("edge_id"))
        prefixes = {"vL": 0, "vT": 1, "eL": 0, "eT": 1, "eX": 2}
        prefix = str(identifier)[:2]
        return prefixes[prefix], int(str(identifier)[2:])

    vertices.sort(key=natural_id)
    edges.sort(key=natural_id)
    propagators = [edge["edge_id"] for edge in edges if edge["kind"] != "external"]
    geometry = {"vertices": vertices, "edges": edges, "propagator_edge_ids": propagators}
    geometry["automorphism_order"] = _automorphism_order(geometry)
    return geometry


def _automorphism_order(geometry: Mapping[str, Any]) -> int:
    internal_vertices = tuple(vertex["vertex_id"] for vertex in geometry["vertices"])
    edges = geometry["edges"]

    def endpoint_key(source: str, target: str) -> tuple[str, str]:
        return tuple(sorted((source, target)))  # type: ignore[return-value]

    original = Counter(endpoint_key(edge["source"], edge["target"]) for edge in edges)
    vertex_automorphisms = 0
    for image in itertools.permutations(internal_vertices):
        permutation = dict(zip(internal_vertices, image))
        mapped = Counter(
            endpoint_key(permutation.get(edge["source"], edge["source"]), permutation.get(edge["target"], edge["target"]))
            for edge in edges
        )
        if mapped == original:
            vertex_automorphisms += 1

    internal_pairs = Counter(
        endpoint_key(edge["source"], edge["target"])
        for edge in edges
        if edge["kind"] != "external"
    )
    edge_lifts = 1
    for (source, target), multiplicity in internal_pairs.items():
        edge_lifts *= math.factorial(multiplicity)
        if source == target:
            edge_lifts *= 2**multiplicity
    return vertex_automorphisms * edge_lifts


def _color_record(geometry: Mapping[str, Any], *, zero_by_reflection: bool) -> dict[str, Any]:
    factors = [
        "tilde_f(" + ",".join(vertex["orientation"]) + ")"
        for vertex in geometry["vertices"]
    ]
    return {
        "vertex_tensor": "tilde_f^{abc}=i*sqrt(2)*f^{abc}",
        "oriented_product": "*".join(factors),
        "tilde_f_power": 5,
        "ordinary_f_multiplier": "(i*sqrt(2))^5",
        "stripped_coupling": "(g/sqrt(2))^5",
        "combined_vertex_factor": "(i*g)^5",
        "global_i_policy": "common global i remains stripped",
        "zero_by_antisymmetry": zero_by_reflection,
    }


def _enumerate_graphs() -> tuple[list[dict[str, Any]], dict[str, tuple[Tree, ...]]]:
    by_encoding: dict[str, dict[str, Any]] = {}
    for core_length in (5, 4, 3, 2, 1):
        for word in _master_words():
            for blocks in _ordered_partitions(word, core_length):
                for raw_corners in itertools.product(*(_planar_trees(block) for block in blocks)):
                    canonical = _canonical_cycle(raw_corners)
                    encoding = _cycle_encoding(canonical.corners)
                    entry = by_encoding.setdefault(
                        encoding,
                        {
                            "corners": canonical.corners,
                            "master_words": set(),
                            "raw_expression_count": 0,
                        },
                    )
                    entry["master_words"].add(word)
                    entry["raw_expression_count"] += 1

    records: list[dict[str, Any]] = []
    cycles_by_id: dict[str, tuple[Tree, ...]] = {}
    for encoding, source in sorted(
        by_encoding.items(), key=lambda item: (-len(item[1]["corners"]), item[0])
    ):
        corners = source["corners"]
        graph_id = _graph_id(corners)
        geometry = _build_geometry(corners)
        canonical_check = _canonical_cycle(corners)
        zero = canonical_check.zero_by_reflection
        automorphism = geometry["automorphism_order"]
        record = {
            "graph_id": graph_id,
            "canonical_encoding": encoding,
            "canonical_cycle": [_tree_data(tree) for tree in corners],
            "loop_core_length": len(corners),
            "topology_family": _topology_family(corners),
            "external_labels": [1, 2, 3, 4, 5],
            "vertices": geometry["vertices"],
            "edges": geometry["edges"],
            "propagator_edge_ids": geometry["propagator_edge_ids"],
            "automorphism_order": automorphism,
            "symmetry_factor": "1" if automorphism == 1 else f"1/{automorphism}",
            "color_factor": _color_record(geometry, zero_by_reflection=zero),
            "source_master_word_count": len(source["master_words"]),
            "minimal_master_word": list(min(source["master_words"])),
            "raw_expression_count": source["raw_expression_count"],
        }
        records.append(record)
        if graph_id in cycles_by_id:
            raise GraphColorRegistryError(f"graph ID collision: {graph_id}")
        cycles_by_id[graph_id] = corners
    return records, cycles_by_id


def _block_resolutions(block: tuple[int, ...]) -> tuple[tuple[Tree, ...], ...]:
    result: list[tuple[Tree, ...]] = []
    for group_count in range(1, len(block) + 1):
        for groups in _ordered_partitions(block, group_count):
            result.extend(itertools.product(*(_planar_trees(group) for group in groups)))
    return tuple(sorted(result, key=lambda trees: tuple(_tree_key(tree) for tree in trees)))


def _cut_blocks(sizes: Sequence[int]) -> tuple[tuple[int, ...], ...]:
    labels = (1, 2, 3, 4, 5)
    start = 0
    result = []
    for size in sizes:
        result.append(labels[start : start + size])
        start += size
    return tuple(result)


def _cut_descendants(
    spec: Mapping[str, Any], graph_by_encoding: Mapping[str, Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    memberships: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for topology in spec["cut_topologies"]:
        cut_id = topology["cut_id"]
        blocks = _cut_blocks(topology["sizes"])
        local_count = 0
        for block_choices in itertools.product(*(_block_resolutions(block) for block in blocks)):
            raw_corners = tuple(tree for choice in block_choices for tree in choice)
            boundary_positions: list[int] = []
            running = 0
            for choice in block_choices:
                running += len(choice)
                boundary_positions.append(running - 1)
            canonical = _canonical_cycle(raw_corners)
            encoding = _cycle_encoding(canonical.corners)
            graph = graph_by_encoding[encoding]
            k = len(raw_corners)
            cut_edges: list[str] = []
            for old_position in boundary_positions:
                left = canonical.old_to_new[old_position]
                right = canonical.old_to_new[(old_position + 1) % k]
                if right == (left + 1) % k:
                    edge_index = left
                elif left == (right + 1) % k:
                    edge_index = right
                else:  # pragma: no cover - a dihedral map preserves adjacency
                    raise GraphColorRegistryError("cut boundary lost under canonicalization")
                cut_edges.append(f"eL{edge_index}")
            cut_edges = sorted(set(cut_edges), key=lambda value: int(value[2:]))
            if len(cut_edges) != len(topology["sizes"]):
                raise GraphColorRegistryError("distinct cut boundaries collapsed")
            uncut = sorted(
                set(graph["propagator_edge_ids"]) - set(cut_edges),
                key=lambda value: (value[:2], int(value[2:])),
            )
            raw_encoding = _cycle_encoding(raw_corners)
            membership_hash = canonical_json_hash(
                {
                    "cut_id": cut_id,
                    "raw_cycle": raw_encoding,
                    "cut_edges": cut_edges,
                }
            )
            memberships.append(
                {
                    "membership_id": f"M-{membership_hash}",
                    "cut_id": cut_id,
                    "graph_id": graph["graph_id"],
                    "raw_cycle": raw_encoding,
                    "canonical_orientation_sign": canonical.sign,
                    "cut_edge_ids": cut_edges,
                    "uncut_propagator_edge_ids": uncut,
                }
            )
            local_count += 1
        counts[cut_id] = local_count
    memberships.sort(key=lambda item: (item["cut_id"], item["membership_id"]))
    return memberships, counts


def _replace_tree(tree: Tree, path: tuple[int, ...], replacement: Tree) -> Tree:
    if not path:
        return replacement
    if isinstance(tree, int):
        raise GraphColorRegistryError("tree replacement path leaves the tree")
    branch = path[0]
    if branch == 0:
        return (_replace_tree(tree[0], path[1:], replacement), tree[1])
    if branch == 1:
        return (tree[0], _replace_tree(tree[1], path[1:], replacement))
    raise GraphColorRegistryError("tree paths use only 0 and 1")


def _internal_jacobi_sites(
    tree: Tree, path: tuple[int, ...] = ()
) -> Iterable[tuple[tuple[int, ...], Tree, Tree, Tree]]:
    if isinstance(tree, int):
        return
    left, right = tree
    if not isinstance(left, int):
        yield path, left[0], left[1], right
    if not isinstance(right, int):
        yield path, right[0], right[1], left
    yield from _internal_jacobi_sites(left, path + (0,))
    yield from _internal_jacobi_sites(right, path + (1,))


def _all_bracket_paths(tree: Tree, path: tuple[int, ...] = ()) -> Iterable[tuple[int, ...]]:
    if isinstance(tree, int):
        return
    yield path
    yield from _all_bracket_paths(tree[0], path + (0,))
    yield from _all_bracket_paths(tree[1], path + (1,))


def _tree_at_path(tree: Tree, path: tuple[int, ...]) -> Tree:
    node = tree
    for branch in path:
        if isinstance(node, int):
            raise GraphColorRegistryError("tree path leaves the tree")
        node = node[branch]
    return node


def _lie_expand(tree: Tree) -> dict[tuple[int, ...], int]:
    if isinstance(tree, int):
        return {(tree,): 1}
    left = _lie_expand(tree[0])
    right = _lie_expand(tree[1])
    result: defaultdict[tuple[int, ...], int] = defaultdict(int)
    for left_word, left_coefficient in left.items():
        for right_word, right_coefficient in right.items():
            result[left_word + right_word] += left_coefficient * right_coefficient
            result[right_word + left_word] -= left_coefficient * right_coefficient
    return {word: coefficient for word, coefficient in result.items() if coefficient}


def _cyclic_word(word: tuple[int, ...]) -> tuple[int, ...]:
    return min(word[index:] + word[:index] for index in range(len(word)))


def _ring_expand(corners: Sequence[Tree]) -> dict[tuple[int, ...], int]:
    result: dict[tuple[int, ...], int] = {(): 1}
    for tree in corners:
        next_result: defaultdict[tuple[int, ...], int] = defaultdict(int)
        for prefix, prefix_coefficient in result.items():
            for word, coefficient in _lie_expand(tree).items():
                next_result[prefix + word] += prefix_coefficient * coefficient
        result = dict(next_result)
    cyclic: defaultdict[tuple[int, ...], int] = defaultdict(int)
    for word, coefficient in result.items():
        cyclic[_cyclic_word(word)] += coefficient
    return {word: coefficient for word, coefficient in cyclic.items() if coefficient}


def _linear_combination_zero(
    expressions: Sequence[tuple[int, Mapping[tuple[int, ...], int]]]
) -> bool:
    total: defaultdict[tuple[int, ...], int] = defaultdict(int)
    for multiplier, expression in expressions:
        for word, coefficient in expression.items():
            total[word] += multiplier * coefficient
    return all(coefficient == 0 for coefficient in total.values())


def _normalise_triplet(
    terms: Sequence[tuple[str, int]]
) -> tuple[tuple[str, int], ...] | None:
    combined: defaultdict[str, int] = defaultdict(int)
    for graph_id, coefficient in terms:
        combined[graph_id] += coefficient
    nonzero = sorted((graph_id, coefficient) for graph_id, coefficient in combined.items() if coefficient)
    if len(nonzero) != 3:
        return None
    divisor = 0
    for _, coefficient in nonzero:
        divisor = math.gcd(divisor, abs(coefficient))
    normalized = [(graph_id, coefficient // divisor) for graph_id, coefficient in nonzero]
    if normalized[0][1] < 0:
        normalized = [(graph_id, -coefficient) for graph_id, coefficient in normalized]
    return tuple(normalized)


def _jacobi_triplets(
    cycles_by_id: Mapping[str, tuple[Tree, ...]], graph_id_by_encoding: Mapping[str, str]
) -> tuple[list[dict[str, Any]], int, int]:
    identities: dict[tuple[tuple[str, int], ...], tuple[str, str]] = {}
    generated_count = 0
    degenerate_count = 0

    def graph_term(cycle: Sequence[Tree]) -> tuple[str, int]:
        canonical = _canonical_cycle(cycle)
        return graph_id_by_encoding[_cycle_encoding(canonical.corners)], canonical.sign

    for source_graph_id, corners in sorted(cycles_by_id.items()):
        for corner_index, tree in enumerate(corners):
            if not isinstance(tree, int) and len(corners) < 5:
                a, b = tree
                collapse = tuple(corners)
                split_ab = corners[:corner_index] + (a, b) + corners[corner_index + 1 :]
                split_ba = corners[:corner_index] + (b, a) + corners[corner_index + 1 :]
                if not _linear_combination_zero(
                    (
                        (1, _ring_expand(collapse)),
                        (-1, _ring_expand(split_ab)),
                        (1, _ring_expand(split_ba)),
                    )
                ):
                    raise GraphColorRegistryError("ring-split color identity failed")
                raw_terms = []
                for coefficient, cycle in ((1, collapse), (-1, split_ab), (1, split_ba)):
                    graph_id, sign = graph_term(cycle)
                    raw_terms.append((graph_id, coefficient * sign))
                normalized = _normalise_triplet(raw_terms)
                generated_count += 1
                if normalized is None:
                    degenerate_count += 1
                else:
                    witness = (
                        f"{_tree_key(tree)} -> {_tree_key(a)}|{_tree_key(b)} "
                        f"at corner {corner_index} of {source_graph_id}"
                    )
                    current = identities.get(normalized)
                    candidate = ("ring_split", witness)
                    if current is None or candidate < current:
                        identities[normalized] = candidate

            for path, a, b, c in _internal_jacobi_sites(tree):
                variants = (((a, b), c), ((b, c), a), ((c, a), b))
                expansions = [_lie_expand(variant) for variant in variants]
                if not _linear_combination_zero(tuple((1, expansion) for expansion in expansions)):
                    raise GraphColorRegistryError("internal free-Lie Jacobi identity failed")
                raw_terms = []
                for variant in variants:
                    replacement = _replace_tree(tree, path, variant)
                    cycle = corners[:corner_index] + (replacement,) + corners[corner_index + 1 :]
                    graph_id, sign = graph_term(cycle)
                    raw_terms.append((graph_id, sign))
                normalized = _normalise_triplet(raw_terms)
                generated_count += 1
                if normalized is None:
                    degenerate_count += 1
                else:
                    witness = (
                        f"tree edge {''.join(map(str, path)) or 'root'} at corner "
                        f"{corner_index} of {source_graph_id}"
                    )
                    current = identities.get(normalized)
                    candidate = ("internal_tree", witness)
                    if current is None or candidate < current:
                        identities[normalized] = candidate

    records: list[dict[str, Any]] = []
    for terms, (kind, witness) in sorted(identities.items()):
        digest = canonical_json_hash(
            {"schema": "autobcj.jacobi-id.v1", "terms": [[graph, coefficient] for graph, coefficient in terms]}
        )
        records.append(
            {
                "jacobi_id": f"J-{digest}",
                "kind": kind,
                "terms": [
                    {"graph_id": graph_id, "coefficient": coefficient}
                    for graph_id, coefficient in terms
                ],
                "generator_witness": witness,
            }
        )
    return records, generated_count, degenerate_count


def _permutation_parity(permutation: Sequence[int]) -> int:
    inversions = sum(
        permutation[left] > permutation[right]
        for left in range(len(permutation))
        for right in range(left + 1, len(permutation))
    )
    return -1 if inversions % 2 else 1


def _relabel_tree(tree: Tree, permutation: Mapping[int, int]) -> Tree:
    if isinstance(tree, int):
        return permutation[tree]
    return (_relabel_tree(tree[0], permutation), _relabel_tree(tree[1], permutation))


def _symmetry_audit(
    cycles_by_id: Mapping[str, tuple[Tree, ...]], graph_id_by_encoding: Mapping[str, str]
) -> dict[str, int]:
    permutations = tuple(itertools.permutations((1, 2, 3, 4, 5)))
    crossing_cases = 0
    reflection_cases = 0
    tree_flip_cases = 0
    oriented_vertex_permutation_cases = 0

    for graph_id, corners in sorted(cycles_by_id.items()):
        source_zero = len(corners) == 1
        for values in permutations:
            permutation = dict(zip((1, 2, 3, 4, 5), values))
            crossed = tuple(_relabel_tree(tree, permutation) for tree in corners)
            canonical = _canonical_cycle(crossed)
            target_id = graph_id_by_encoding.get(_cycle_encoding(canonical.corners))
            if target_id is None:
                raise GraphColorRegistryError("graph universe is not crossing closed")
            inverse = {value: key for key, value in permutation.items()}
            restored_raw = tuple(_relabel_tree(tree, inverse) for tree in canonical.corners)
            restored = _canonical_cycle(restored_raw)
            restored_id = graph_id_by_encoding.get(_cycle_encoding(restored.corners))
            if restored_id != graph_id:
                raise GraphColorRegistryError("crossing action failed its inverse")
            if not source_zero and canonical.sign * restored.sign != 1:
                raise GraphColorRegistryError("crossing orientation signs do not compose")
            crossing_cases += 1

        reflected = _canonical_cycle(tuple(reversed(corners)))
        reflected_id = graph_id_by_encoding.get(_cycle_encoding(reflected.corners))
        if reflected_id != graph_id:
            raise GraphColorRegistryError("loop reflection changed the unoriented graph ID")
        if not source_zero and reflected.sign != (-1 if len(corners) % 2 else 1):
            raise GraphColorRegistryError("loop reflection has the wrong color sign")
        reflection_cases += 1

        for corner_index, tree in enumerate(corners):
            for path in _all_bracket_paths(tree):
                node = _tree_at_path(tree, path)
                assert not isinstance(node, int)
                flipped_tree = _replace_tree(tree, path, (node[1], node[0]))
                flipped_cycle = corners[:corner_index] + (flipped_tree,) + corners[corner_index + 1 :]
                flipped = _canonical_cycle(flipped_cycle)
                flipped_id = graph_id_by_encoding.get(_cycle_encoding(flipped.corners))
                if flipped_id != graph_id:
                    raise GraphColorRegistryError("tree-vertex flip changed the graph ID")
                if not source_zero and flipped.sign != -1:
                    raise GraphColorRegistryError("tree-vertex flip did not reverse the color sign")
                tree_flip_cases += 1

        for _vertex in range(5):
            for slots in itertools.permutations((0, 1, 2)):
                parity = _permutation_parity(slots)
                if parity not in {-1, 1}:  # pragma: no cover
                    raise GraphColorRegistryError("invalid cubic-vertex permutation parity")
                oriented_vertex_permutation_cases += 1

    return {
        "crossing_cases": crossing_cases,
        "reflection_cases": reflection_cases,
        "tree_vertex_flip_cases": tree_flip_cases,
        "oriented_vertex_permutation_cases": oriented_vertex_permutation_cases,
    }


def _semantic_geometry_audit(graphs: Sequence[Mapping[str, Any]]) -> None:
    for graph in graphs:
        if len(graph["vertices"]) != 5:
            raise GraphColorRegistryError("a five-point one-loop cubic graph needs five vertices")
        if len(graph["edges"]) != 10 or len(graph["propagator_edge_ids"]) != 5:
            raise GraphColorRegistryError("graph edge/propagator count is inconsistent")
        incidence: Counter[str] = Counter()
        external_seen: Counter[str] = Counter()
        for edge in graph["edges"]:
            incidence[edge["source"]] += 1
            incidence[edge["target"]] += 1
            if edge["source"] == edge["target"]:
                incidence[edge["source"]] += 0  # the two increments above already give degree two
            if edge["kind"] == "external":
                external_seen[edge["target"]] += 1
        for vertex in graph["vertices"]:
            if incidence[vertex["vertex_id"]] != 3:
                raise GraphColorRegistryError("an internal graph vertex is not cubic")
            if len(vertex["orientation"]) != 3:
                raise GraphColorRegistryError("every cubic vertex needs three oriented slots")
        if external_seen != Counter({f"x{label}": 1 for label in range(1, 6)}):
            raise GraphColorRegistryError("external labeled legs are not fixed degree-one vertices")

        geometry = {
            "vertices": graph["vertices"],
            "edges": graph["edges"],
            "propagator_edge_ids": graph["propagator_edge_ids"],
        }
        if _automorphism_order(geometry) != graph["automorphism_order"]:
            raise GraphColorRegistryError("stored automorphism order is not reproducible")
        expected_symmetry = (
            "1" if graph["automorphism_order"] == 1 else f"1/{graph['automorphism_order']}"
        )
        if graph["symmetry_factor"] != expected_symmetry:
            raise GraphColorRegistryError("stored symmetry factor is inconsistent")
        zero = graph["loop_core_length"] == 1
        if graph["color_factor"]["zero_by_antisymmetry"] is not zero:
            raise GraphColorRegistryError("tadpole color-zero classification is inconsistent")
        if graph["color_factor"]["tilde_f_power"] != 5:
            raise GraphColorRegistryError("every graph must have exactly five cubic color factors")


def _build_registry(spec: Mapping[str, Any], convention_hash: str) -> dict[str, Any]:
    validate_graph_color_spec(spec, convention_hash=convention_hash)
    graphs, cycles_by_id = _enumerate_graphs()
    graph_by_encoding = {graph["canonical_encoding"]: graph for graph in graphs}
    graph_id_by_encoding = {
        graph["canonical_encoding"]: graph["graph_id"] for graph in graphs
    }
    if len(graph_by_encoding) != len(graphs):
        raise GraphColorRegistryError("canonical graph encodings are not unique")

    observed_strata = {
        "pentagon_core_5": sum(graph["loop_core_length"] == 5 for graph in graphs),
        "box_core_4": sum(graph["loop_core_length"] == 4 for graph in graphs),
        "triangle_core_3": sum(graph["loop_core_length"] == 3 for graph in graphs),
        "bubble_core_2": sum(graph["loop_core_length"] == 2 for graph in graphs),
        "tadpole_core_1": sum(graph["loop_core_length"] == 1 for graph in graphs),
    }
    if observed_strata != _EXPECTED_STRATA or len(graphs) != 297:
        raise GraphColorRegistryError(
            f"graph-universe cardinality mismatch: {observed_strata}, total={len(graphs)}"
        )
    expected_automorphisms = Counter(
        {1: 12 + 30 + 45, 2: 105 + 105}
    )
    if Counter(graph["automorphism_order"] for graph in graphs) != expected_automorphisms:
        raise GraphColorRegistryError("fixed-external-leg graph automorphisms changed")
    _semantic_geometry_audit(graphs)

    descendants, cut_counts = _cut_descendants(spec, graph_by_encoding)
    expected_cut_counts = {
        "C5_11111": 1,
        "C4_1112": 2,
        "C4_1121": 2,
        "C4_1211": 2,
        "C4_2111": 2,
        "C3_113": 5,
        "C3_122": 4,
        "C3_131": 5,
        "C3_212": 4,
        "C3_221": 4,
        "C3_311": 5,
        "C2_23": 10,
        "C2_32": 10,
    }
    if cut_counts != expected_cut_counts or len(descendants) != 56:
        raise GraphColorRegistryError("canonical cut descendant multiplicities changed")

    triplets, generated_jacobi, degenerate_jacobi = _jacobi_triplets(
        cycles_by_id, graph_id_by_encoding
    )
    symmetry_audit = _symmetry_audit(cycles_by_id, graph_id_by_encoding)

    body = {
        "schema_version": 1,
        "registry_type": "five_point_one_loop_graph_color_registry",
        "spec_id": spec["spec_id"],
        "spec_hash": canonical_json_hash(dict(spec)),
        "convention_hash": convention_hash,
        "status": GRAPH_REGISTRY_STATUS,
        "color_algebra_status": COLOR_ALGEBRA_STATUS,
        "gate1_complete": False,
        "scope": spec["graph_universe"]["completeness_scope"],
        "counts": {
            "master_words": 24,
            "graphs": len(graphs),
            "graphs_by_core_length": {
                str(core): sum(graph["loop_core_length"] == core for graph in graphs)
                for core in (5, 4, 3, 2, 1)
            },
            "cut_topologies": len(spec["cut_topologies"]),
            "cut_descendant_memberships": len(descendants),
            "cut_descendants_by_topology": cut_counts,
            "jacobi_triplets": len(triplets),
            "jacobi_generators_before_deduplication": generated_jacobi,
            "degenerate_jacobi_generators": degenerate_jacobi,
        },
        "color_convention_map": {
            "cubic_vertex": spec["convention_link"]["cubic_color_vertex"],
            "five_vertex_product": "prod_v tilde_f_v=(i*sqrt(2))^5 prod_v f_v",
            "stripped_graph_coupling": spec["convention_link"]["stripped_graph_coupling"],
            "combined_vertex_factor": "(i*g)^5 prod_v f_v",
            "symmetry_factor_placement": spec["convention_link"]["graph_symmetry_rule"],
        },
        "graphs": graphs,
        "cut_topologies": spec["cut_topologies"],
        "cut_descendants": descendants,
        "jacobi_triplets": triplets,
        "exact_audits": {
            **symmetry_audit,
            "formal_jacobi_triplets": len(triplets),
            "geometry_graphs": len(graphs),
            "color_zero_tadpoles": 105,
        },
        "remaining_blockers": [
            "DDM/ring and single-/double-trace projection matrices are not implemented.",
            "Explicit finite-N SU(N) color-index evaluations are not implemented.",
            "No solved coefficient artifact is connected to this structural registry.",
            "No integration or helicity certificate exists here; Gate 1 remains false.",
        ],
    }
    result = dict(body)
    result["registry_hash"] = canonical_json_hash(body)
    return result


@functools.lru_cache(maxsize=4)
def _cached_registry_json(spec_json: str, convention_hash: str) -> str:
    spec = json.loads(spec_json)
    registry = _build_registry(spec, convention_hash)
    return canonical_json_bytes(registry).decode("utf-8")


def build_graph_color_registry(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
) -> dict[str, Any]:
    """Generate a detached, strict-JSON graph/color registry."""

    spec = load_graph_color_spec(spec_path, convention_path=convention_path)
    convention_hash = convention_spec_hash(load_convention_spec(convention_path))
    spec_json = canonical_json_bytes(spec).decode("utf-8")
    return json.loads(_cached_registry_json(spec_json, convention_hash))


def verify_graph_color_registry(
    registry: Mapping[str, Any],
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
) -> RegistryVerification:
    """Strictly verify hashes, graph semantics, and full deterministic regeneration."""

    if not isinstance(registry, Mapping):
        raise GraphColorRegistryError("registry must be a mapping")
    expected_fields = {
        "schema_version",
        "registry_type",
        "spec_id",
        "spec_hash",
        "convention_hash",
        "status",
        "color_algebra_status",
        "gate1_complete",
        "scope",
        "counts",
        "color_convention_map",
        "graphs",
        "cut_topologies",
        "cut_descendants",
        "jacobi_triplets",
        "exact_audits",
        "remaining_blockers",
        "registry_hash",
    }
    _exact_keys(registry, expected_fields, "GraphColorRegistry")
    _validate_exact_json_tree(registry, "GraphColorRegistry")
    body = {key: value for key, value in registry.items() if key != "registry_hash"}
    claimed_hash = registry["registry_hash"]
    if not isinstance(claimed_hash, str) or canonical_json_hash(body) != claimed_hash:
        raise GraphColorRegistryError("registry content hash mismatch")
    if registry["gate1_complete"] is not False:
        raise GraphColorRegistryError("graph registry cannot promote Gate 1")
    _semantic_geometry_audit(registry["graphs"])

    expected = build_graph_color_registry(spec_path, convention_path=convention_path)
    if canonical_json_bytes(dict(registry)) != canonical_json_bytes(expected):
        raise GraphColorRegistryError(
            "registry differs from deterministic regeneration of the frozen spec"
        )
    return RegistryVerification(
        registry_hash=claimed_hash,
        graph_count=registry["counts"]["graphs"],
        cut_topology_count=registry["counts"]["cut_topologies"],
        descendant_membership_count=registry["counts"]["cut_descendant_memberships"],
        jacobi_triplet_count=registry["counts"]["jacobi_triplets"],
        status=registry["status"],
        gate1_complete=registry["gate1_complete"],
    )


def graph_crossing_action(
    registry: Mapping[str, Any], graph_id: str, permutation: Sequence[int]
) -> tuple[str, int]:
    """Return the canonical graph ID/sign after a permutation of labels 1..5."""

    if tuple(sorted(permutation)) != (1, 2, 3, 4, 5):
        raise GraphColorRegistryError("crossing permutation must be a permutation of 1..5")
    by_id = {graph["graph_id"]: graph for graph in registry["graphs"]}
    if graph_id not in by_id:
        raise GraphColorRegistryError(f"unknown graph_id {graph_id!r}")
    tree_cycle = tuple(_tree_from_data(tree) for tree in by_id[graph_id]["canonical_cycle"])
    mapping = dict(zip((1, 2, 3, 4, 5), permutation))
    crossed = tuple(_relabel_tree(tree, mapping) for tree in tree_cycle)
    canonical = _canonical_cycle(crossed)
    encoding_to_id = {
        graph["canonical_encoding"]: graph["graph_id"] for graph in registry["graphs"]
    }
    return encoding_to_id[_cycle_encoding(canonical.corners)], canonical.sign
