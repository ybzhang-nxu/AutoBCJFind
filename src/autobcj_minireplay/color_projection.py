"""Exact color projection and content-addressed certificate for five points.

This layer consumes, but never mutates, the structural graph registry.  It
projects every canonical graph into a 12-element one-loop ring basis, expands
that basis into single/double fundamental traces, and independently checks the
result with exact finite-``N`` matrix evaluations for SU(2) and SU(3).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
import functools
import itertools
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    verify_artifact,
    write_artifact,
)
from .conventions import convention_spec_hash, load_convention_spec
from .graph_color_registry import (
    build_graph_color_registry,
    graph_color_spec_hash,
    load_graph_color_spec,
    verify_graph_color_registry,
)


Tree = int | tuple["Tree", "Tree"]
Matrix = tuple[tuple[int | Fraction, ...], ...]

DEFAULT_SPEC_PATH = Path(__file__).resolve().parents[2] / "specs" / "color_projection_5pt.yaml"
DEFAULT_GRAPH_SPEC_PATH = (
    Path(__file__).resolve().parents[2] / "specs" / "graph_color_registry_5pt.yaml"
)
DEFAULT_CONVENTION_PATH = Path(__file__).resolve().parents[2] / "specs" / "conventions_5pt.yaml"

PROJECTION_STATUS = "COLOR_PROJECTION_VERIFIED"
CERTIFICATE_ARTIFACT_TYPE = "five_point_color_projection_certificate"


class ColorProjectionError(ValueError):
    """Raised when a projection spec, matrix, or certificate is inconsistent."""


@dataclass(frozen=True)
class ColorProjectionVerification:
    certificate_hash: str
    projection_spec_hash: str
    graph_registry_hash: str
    ring_matrix_shape: tuple[int, int]
    ring_rank: int
    raw_trace_matrix_shape: tuple[int, int]
    reduced_trace_matrix_shape: tuple[int, int]
    jacobi_triplets_verified: int
    explicit_index_checks: int
    gate1_complete: bool


_TOP_LEVEL_KEYS = {
    "schema_version",
    "spec_id",
    "upstream",
    "ring_projection",
    "trace_projection",
    "explicit_index_audit",
    "certificate_status",
}


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise ColorProjectionError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ColorProjectionError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise ColorProjectionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _validate_json_tree(value: Any, label: str = "spec") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, Mapping):
        for key, child in value.items():
            if not isinstance(key, str):
                raise ColorProjectionError(f"{label} contains a non-string key")
            _validate_json_tree(child, f"{label}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, child in enumerate(value):
            _validate_json_tree(child, f"{label}[{index}]")
        return
    raise ColorProjectionError(f"{label} contains an inexact/unsupported value {value!r}")


def validate_color_projection_spec(
    data: Mapping[str, Any],
    *,
    graph_spec_hash: str | None = None,
    graph_registry_hash: str | None = None,
    convention_hash: str | None = None,
) -> None:
    root = _mapping(data, "ColorProjectionSpec")
    _validate_json_tree(root)
    _exact_keys(root, _TOP_LEVEL_KEYS, "ColorProjectionSpec")
    if root["schema_version"] != 1 or isinstance(root["schema_version"], bool):
        raise ColorProjectionError("schema_version must be integer 1")
    if root["spec_id"] != "5pt-color-projection-v1":
        raise ColorProjectionError("unexpected ColorProjectionSpec ID")

    upstream = _mapping(root["upstream"], "upstream")
    _exact_keys(
        upstream,
        {
            "graph_registry_spec_id",
            "graph_registry_spec_sha256",
            "graph_registry_sha256",
            "convention_spec_id",
            "convention_sha256",
        },
        "upstream",
    )
    if upstream["graph_registry_spec_id"] != "5pt-one-loop-graph-color-registry-v1":
        raise ColorProjectionError("wrong graph registry spec ID")
    if upstream["convention_spec_id"] != "5pt-conventions-and-sources-v1":
        raise ColorProjectionError("wrong convention spec ID")
    for actual, expected, label in (
        (upstream["graph_registry_spec_sha256"], graph_spec_hash, "graph spec"),
        (upstream["graph_registry_sha256"], graph_registry_hash, "graph registry"),
        (upstream["convention_sha256"], convention_hash, "convention"),
    ):
        if expected is not None and actual != expected:
            raise ColorProjectionError(f"projection spec has stale {label} hash")

    ring = _mapping(root["ring_projection"], "ring_projection")
    _exact_keys(
        ring,
        {
            "basis_name",
            "basis_rule",
            "dimension",
            "graph_matrix_shape",
            "coefficient_domain",
            "expected_rank",
            "expected_zero_rows",
            "jacobi_triplets_to_verify",
            "bracket_expansion",
        },
        "ring_projection",
    )
    if ring["basis_name"] != "one_loop_DDM_ring_5pt":
        raise ColorProjectionError("wrong ring basis name")
    for key, expected in (
        ("dimension", 12),
        ("graph_matrix_shape", [297, 12]),
        ("coefficient_domain", "Z"),
        ("expected_rank", 12),
        ("expected_zero_rows", 105),
        ("jacobi_triplets_to_verify", 265),
        ("bracket_expansion", "[A,B]=A B-B A inside each ring corner"),
    ):
        if ring[key] != expected:
            raise ColorProjectionError(f"ring_projection.{key} must be {expected!r}")
    if "C(w)=-C(reverse(w))" not in ring["basis_rule"]:
        raise ColorProjectionError("five-point ring reflection sign is not frozen")

    trace = _mapping(root["trace_projection"], "trace_projection")
    _exact_keys(
        trace,
        {
            "derivation",
            "generator_normalization",
            "completeness",
            "raw_single_trace_count",
            "raw_double_trace_count",
            "raw_matrix_shape",
            "reduced_single_trace_count",
            "reduced_double_trace_count",
            "reduced_matrix_shape",
            "single_trace_structure",
            "double_trace_structure",
            "coefficient_domain",
            "expected_reduced_rank",
        },
        "trace_projection",
    )
    expected_trace = {
        "derivation": "C(w)=Tr_End(prod_i(L(T_ai)-R(T_ai)))",
        "generator_normalization": "Tr(T^a T^b)=delta^{ab}",
        "completeness": "sum_a (T^a)_i^j (T^a)_k^l=delta_i^l delta_k^j-(1/N_c)delta_i^j delta_k^l",
        "raw_single_trace_count": 24,
        "raw_double_trace_count": 20,
        "raw_matrix_shape": [12, 44],
        "reduced_single_trace_count": 12,
        "reduced_double_trace_count": 10,
        "reduced_matrix_shape": [12, 22],
        "single_trace_structure": "N_c*(Tr(w)-Tr(reverse(w)))",
        "double_trace_structure": "Tr(a b)*(Tr(c d e)-Tr(e d c)) with canonical cyclic orientations",
        "coefficient_domain": "Z[N_c] for raw traces; Z for reduced charge-conjugation structures",
        "expected_reduced_rank": 12,
    }
    for key, expected in expected_trace.items():
        if trace[key] != expected:
            raise ColorProjectionError(f"trace_projection.{key} changed")

    audit = _mapping(root["explicit_index_audit"], "explicit_index_audit")
    _exact_keys(
        audit,
        {
            "gauge_groups",
            "sample_counts",
            "external_assignment_policy",
            "external_assignments",
            "rational_basis",
            "completeness_must_be_exact",
            "graph_checks_per_sample",
            "ring_trace_checks_per_sample",
            "vertex_tensor_checks_per_sample",
            "wrong_global_sign_negative_control",
            "wrong_factor_two_negative_control",
        },
        "explicit_index_audit",
    )
    if audit["gauge_groups"] != [2, 3] or audit["sample_counts"] != {"2": 12, "3": 16}:
        raise ColorProjectionError("explicit SU(N) sample profile changed")
    if audit["external_assignment_policy"] != (
        "lexicographically scan five-tuples in a rational traceless generator basis, "
        "retain a maximal rank-increasing prefix, then fill with nonzero assignments"
    ):
        raise ColorProjectionError("external assignment policy changed")
    if audit["rational_basis"] != (
        "E_ij for i!=j and H_r=E_rr-E_(r+1,r+1), with exact Gram inverse"
    ):
        raise ColorProjectionError("explicit SU(N) generator basis changed")
    assignments = _mapping(audit["external_assignments"], "external_assignments")
    if set(assignments) != {"2", "3"}:
        raise ColorProjectionError("explicit assignments must cover N=2,3")
    for n_text, count in audit["sample_counts"].items():
        rows = _sequence(assignments[n_text], f"external_assignments.{n_text}")
        if len(rows) != count or len({tuple(row) for row in rows}) != count:
            raise ColorProjectionError(f"N={n_text} assignments must be unique and sealed")
        dimension = int(n_text) ** 2 - 1
        for row in rows:
            if len(row) != 5 or any(
                isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < dimension
                for value in row
            ):
                raise ColorProjectionError(f"invalid N={n_text} external assignment")
    if audit["completeness_must_be_exact"] is not True:
        raise ColorProjectionError("SU(N) completeness audit must be exact")
    if (
        audit["graph_checks_per_sample"] != 297
        or audit["ring_trace_checks_per_sample"] != 12
        or audit["vertex_tensor_checks_per_sample"] != 12
    ):
        raise ColorProjectionError("explicit audit coverage changed")
    if audit["wrong_global_sign_negative_control"] is not True:
        raise ColorProjectionError("wrong-sign negative control is mandatory")
    if audit["wrong_factor_two_negative_control"] is not True:
        raise ColorProjectionError("normalization negative control is mandatory")

    status = _mapping(root["certificate_status"], "certificate_status")
    _exact_keys(
        status,
        {
            "projection_status",
            "graph_registry_v1_status_mutated",
            "numerator_coefficient_artifact_connected",
            "gate1_complete",
            "remaining_blocker",
        },
        "certificate_status",
    )
    if status["projection_status"] != PROJECTION_STATUS:
        raise ColorProjectionError("projection status changed")
    if status["graph_registry_v1_status_mutated"] is not False:
        raise ColorProjectionError("ColorProjectionSpec must not mutate graph registry v1")
    if status["numerator_coefficient_artifact_connected"] is not False:
        raise ColorProjectionError("coefficient artifacts are outside this certificate")
    if status["gate1_complete"] is not False:
        raise ColorProjectionError("color projection alone cannot claim Gate 1")
    if not isinstance(status["remaining_blocker"], str) or not status["remaining_blocker"].strip():
        raise ColorProjectionError("remaining blocker must be explicit")


def load_color_projection_spec(
    path: str | Path = DEFAULT_SPEC_PATH,
    *,
    graph_spec_path: str | Path = DEFAULT_GRAPH_SPEC_PATH,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
) -> dict[str, Any]:
    if yaml is None:  # pragma: no cover
        raise ColorProjectionError("PyYAML is required")
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ColorProjectionError(f"cannot load ColorProjectionSpec: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ColorProjectionError("ColorProjectionSpec must contain a mapping")
    graph_spec = load_graph_color_spec(graph_spec_path, convention_path=convention_path)
    registry = build_graph_color_registry(graph_spec_path, convention_path=convention_path)
    verify_graph_color_registry(registry, graph_spec_path, convention_path=convention_path)
    convention_hash = convention_spec_hash(load_convention_spec(convention_path))
    validate_color_projection_spec(
        parsed,
        graph_spec_hash=graph_color_spec_hash(graph_spec),
        graph_registry_hash=registry["registry_hash"],
        convention_hash=convention_hash,
    )
    return json.loads(canonical_json_bytes(parsed).decode("utf-8"))


def color_projection_spec_hash(data: Mapping[str, Any]) -> str:
    validate_color_projection_spec(data)
    return canonical_json_hash(dict(data))


def _tree_from_data(value: Any) -> Tree:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, list) and len(value) == 2:
        return (_tree_from_data(value[0]), _tree_from_data(value[1]))
    raise ColorProjectionError(f"invalid graph bracket tree {value!r}")


def _bracket_expand(tree: Tree) -> dict[tuple[int, ...], int]:
    if isinstance(tree, int):
        return {(tree,): 1}
    left = _bracket_expand(tree[0])
    right = _bracket_expand(tree[1])
    result: defaultdict[tuple[int, ...], int] = defaultdict(int)
    for left_word, left_coefficient in left.items():
        for right_word, right_coefficient in right.items():
            coefficient = left_coefficient * right_coefficient
            result[left_word + right_word] += coefficient
            result[right_word + left_word] -= coefficient
    return {word: coefficient for word, coefficient in result.items() if coefficient}


def _cyclic_word(word: tuple[int, ...]) -> tuple[int, ...]:
    return min(word[index:] + word[:index] for index in range(len(word)))


def _canonical_ring_word(word: tuple[int, ...]) -> tuple[tuple[int, ...], int]:
    forward = _cyclic_word(word)
    reverse = _cyclic_word(tuple(reversed(word)))
    if forward < reverse:
        return forward, 1
    if reverse < forward:
        return reverse, -1  # five vertices: reflection contributes (-1)^5
    raise ColorProjectionError("distinct five-point labels cannot be reflection invariant")


def _ring_basis() -> list[dict[str, Any]]:
    words = sorted(
        {
            _canonical_ring_word(tuple(word))[0]
            for word in itertools.permutations((1, 2, 3, 4, 5))
        }
    )
    if len(words) != 12:
        raise ColorProjectionError("five-point DDM/ring basis must have dimension 12")
    return [
        {"ring_id": "R_" + "".join(map(str, word)), "word": list(word)}
        for word in words
    ]


def _graph_ring_row(graph: Mapping[str, Any], basis_index: Mapping[tuple[int, ...], int]) -> list[int]:
    corners = tuple(_tree_from_data(tree) for tree in graph["canonical_cycle"])
    expansion: dict[tuple[int, ...], int] = {(): 1}
    for tree in corners:
        next_expansion: defaultdict[tuple[int, ...], int] = defaultdict(int)
        for prefix, prefix_coefficient in expansion.items():
            for word, coefficient in _bracket_expand(tree).items():
                next_expansion[prefix + word] += prefix_coefficient * coefficient
        expansion = dict(next_expansion)
    row = [0] * len(basis_index)
    for word, coefficient in expansion.items():
        canonical, sign = _canonical_ring_word(word)
        row[basis_index[canonical]] += sign * coefficient
    return row


def _rank_rational(rows: Sequence[Sequence[int | Fraction]]) -> int:
    if not rows:
        return 0
    matrix = [[Fraction(value) for value in row] for row in rows]
    row_count = len(matrix)
    column_count = len(matrix[0])
    rank = 0
    for column in range(column_count):
        pivot = next((index for index in range(rank, row_count) if matrix[index][column]), None)
        if pivot is None:
            continue
        matrix[rank], matrix[pivot] = matrix[pivot], matrix[rank]
        pivot_value = matrix[rank][column]
        matrix[rank] = [value / pivot_value for value in matrix[rank]]
        for index in range(row_count):
            if index == rank or not matrix[index][column]:
                continue
            factor = matrix[index][column]
            matrix[index] = [
                value - factor * pivot_entry
                for value, pivot_entry in zip(matrix[index], matrix[rank])
            ]
        rank += 1
        if rank == row_count:
            break
    return rank


def _build_ring_projection(
    registry: Mapping[str, Any], basis: Sequence[Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], list[list[int]], dict[str, Any]]:
    words = [tuple(entry["word"]) for entry in basis]
    basis_index = {word: index for index, word in enumerate(words)}
    dense: list[list[int]] = []
    sparse: list[dict[str, Any]] = []
    for graph in registry["graphs"]:
        row = _graph_ring_row(graph, basis_index)
        dense.append(row)
        sparse.append(
            {
                "graph_id": graph["graph_id"],
                "terms": [
                    {"ring_id": basis[index]["ring_id"], "coefficient": coefficient}
                    for index, coefficient in enumerate(row)
                    if coefficient
                ],
            }
        )
    rank = _rank_rational(dense)
    zero_rows = sum(not any(row) for row in dense)

    by_graph = {graph["graph_id"]: row for graph, row in zip(registry["graphs"], dense)}
    jacobi_failures = []
    for triplet in registry["jacobi_triplets"]:
        total = [0] * len(basis)
        for term in triplet["terms"]:
            row = by_graph[term["graph_id"]]
            total = [
                value + term["coefficient"] * entry for value, entry in zip(total, row)
            ]
        if any(total):
            jacobi_failures.append(triplet["jacobi_id"])
    if jacobi_failures:
        raise ColorProjectionError(f"ring projection violates Jacobi: {jacobi_failures[:3]}")
    return sparse, dense, {
        "shape": [len(dense), len(basis)],
        "rank": rank,
        "nullity": len(dense) - rank,
        "zero_rows": zero_rows,
        "jacobi_triplets_verified": len(registry["jacobi_triplets"]),
        "maximum_absolute_coefficient": max(abs(value) for row in dense for value in row),
    }


TraceKey = tuple[int, tuple[tuple[int, ...], ...]]


def _trace_polynomial(word: tuple[int, ...]) -> dict[TraceKey, int]:
    """Expand ``Tr_End prod(L-R)`` into fundamental trace monomials."""

    n = len(word)
    result: defaultdict[TraceKey, int] = defaultdict(int)
    for mask in range(1 << n):
        left = tuple(word[index] for index in range(n) if (mask >> index) & 1)
        right = tuple(word[index] for index in reversed(range(n)) if not (mask >> index) & 1)
        if len(left) == 1 or len(right) == 1:
            continue  # every SU(N) generator is traceless
        coefficient = -1 if len(right) % 2 else 1
        nc_power = int(not left) + int(not right)
        traces = []
        if left:
            traces.append(_cyclic_word(left))
        if right:
            traces.append(_cyclic_word(right))
        key: TraceKey = (nc_power, tuple(sorted(traces)))
        result[key] += coefficient
    return {key: coefficient for key, coefficient in result.items() if coefficient}


def _raw_trace_basis() -> tuple[list[dict[str, Any]], dict[TraceKey, str]]:
    basis: list[dict[str, Any]] = []
    lookup: dict[TraceKey, str] = {}
    single_words = sorted({_cyclic_word(tuple(word)) for word in itertools.permutations((1, 2, 3, 4, 5))})
    for word in single_words:
        trace_id = "T1_" + "".join(map(str, word))
        key: TraceKey = (1, (word,))
        basis.append(
            {
                "trace_id": trace_id,
                "kind": "single",
                "nc_power_in_ring_map": 1,
                "traces": [list(word)],
            }
        )
        lookup[key] = trace_id
    for pair in itertools.combinations((1, 2, 3, 4, 5), 2):
        complement = tuple(label for label in (1, 2, 3, 4, 5) if label not in pair)
        triple_words = sorted({_cyclic_word(tuple(word)) for word in itertools.permutations(complement)})
        for triple in triple_words:
            traces = tuple(sorted((tuple(pair), triple)))
            trace_id = "T2_" + "".join(map(str, pair)) + "__" + "".join(map(str, triple))
            key = (0, traces)
            basis.append(
                {
                    "trace_id": trace_id,
                    "kind": "double",
                    "nc_power_in_ring_map": 0,
                    "traces": [list(trace) for trace in traces],
                }
            )
            lookup[key] = trace_id
    if len(basis) != 44 or len(lookup) != 44:
        raise ColorProjectionError("raw trace basis must contain 24+20 monomials")
    return basis, lookup


def _reduced_trace_basis(
    ring_basis: Sequence[Mapping[str, Any]], raw_basis: Sequence[Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], dict[TraceKey, tuple[str, int]]]:
    raw_lookup = {
        (entry["nc_power_in_ring_map"], tuple(tuple(trace) for trace in entry["traces"])): entry["trace_id"]
        for entry in raw_basis
    }
    basis: list[dict[str, Any]] = []
    support: dict[TraceKey, tuple[str, int]] = {}
    for ring in ring_basis:
        word = tuple(ring["word"])
        reverse = _cyclic_word(tuple(reversed(word)))
        reduced_id = "S_" + "".join(map(str, word))
        positive: TraceKey = (1, (word,))
        negative: TraceKey = (1, (reverse,))
        basis.append(
            {
                "trace_structure_id": reduced_id,
                "kind": "single",
                "definition": [
                    {"raw_trace_id": raw_lookup[positive], "coefficient": 1, "nc_power": 1},
                    {"raw_trace_id": raw_lookup[negative], "coefficient": -1, "nc_power": 1},
                ],
            }
        )
        support[positive] = (reduced_id, 1)
        support[negative] = (reduced_id, -1)
    for pair in itertools.combinations((1, 2, 3, 4, 5), 2):
        complement = tuple(label for label in (1, 2, 3, 4, 5) if label not in pair)
        triple_words = sorted({_cyclic_word(tuple(word)) for word in itertools.permutations(complement)})
        positive_triple, negative_triple = triple_words
        positive = (0, tuple(sorted((tuple(pair), positive_triple))))
        negative = (0, tuple(sorted((tuple(pair), negative_triple))))
        reduced_id = "D_" + "".join(map(str, pair)) + "__" + "".join(map(str, positive_triple))
        basis.append(
            {
                "trace_structure_id": reduced_id,
                "kind": "double",
                "definition": [
                    {"raw_trace_id": raw_lookup[positive], "coefficient": 1, "nc_power": 0},
                    {"raw_trace_id": raw_lookup[negative], "coefficient": -1, "nc_power": 0},
                ],
            }
        )
        support[positive] = (reduced_id, 1)
        support[negative] = (reduced_id, -1)
    if len(basis) != 22 or len(support) != 44:
        raise ColorProjectionError("reduced trace basis must contain 12+10 structures")
    return basis, support


def _build_trace_projection(
    ring_basis: Sequence[Mapping[str, Any]]
) -> tuple[dict[str, Any], list[list[int]]]:
    raw_basis, raw_lookup = _raw_trace_basis()
    reduced_basis, reduced_support = _reduced_trace_basis(ring_basis, raw_basis)
    reduced_index = {
        entry["trace_structure_id"]: index for index, entry in enumerate(reduced_basis)
    }
    raw_rows: list[dict[str, Any]] = []
    reduced_rows: list[dict[str, Any]] = []
    reduced_dense: list[list[int]] = []
    for ring in ring_basis:
        word = tuple(ring["word"])
        polynomial = _trace_polynomial(word)
        raw_terms = []
        for key, coefficient in sorted(polynomial.items()):
            if key not in raw_lookup:
                raise ColorProjectionError(f"trace expansion left the declared basis: {key}")
            raw_terms.append(
                {
                    "raw_trace_id": raw_lookup[key],
                    "coefficient": coefficient,
                    "nc_power": key[0],
                }
            )
        raw_rows.append({"ring_id": ring["ring_id"], "terms": raw_terms})

        implied: dict[str, int] = {}
        for key, coefficient in polynomial.items():
            reduced_id, support_sign = reduced_support[key]
            candidate = coefficient * support_sign
            previous = implied.setdefault(reduced_id, candidate)
            if previous != candidate:
                raise ColorProjectionError("raw traces do not pair into charge-conjugation structures")
        row = [0] * len(reduced_basis)
        for reduced_id, coefficient in implied.items():
            row[reduced_index[reduced_id]] = coefficient
        reduced_dense.append(row)
        reduced_rows.append(
            {
                "ring_id": ring["ring_id"],
                "terms": [
                    {
                        "trace_structure_id": reduced_basis[index]["trace_structure_id"],
                        "coefficient": coefficient,
                    }
                    for index, coefficient in enumerate(row)
                    if coefficient
                ],
            }
        )
    rank = _rank_rational(reduced_dense)
    return {
        "derivation": "Tr_End(prod_i(L(T_ai)-R(T_ai)))",
        "raw_basis": raw_basis,
        "raw_sparse_matrix": raw_rows,
        "raw_matrix_shape": [12, 44],
        "raw_coefficient_domain": "Z[N_c]",
        "reduced_basis": reduced_basis,
        "reduced_sparse_matrix": reduced_rows,
        "reduced_matrix_shape": [12, 22],
        "reduced_rank": rank,
        "reduced_coefficient_domain": "Z",
        "nonzero_terms_per_raw_row": sorted({len(row["terms"]) for row in raw_rows}),
        "nonzero_terms_per_reduced_row": sorted({len(row["terms"]) for row in reduced_rows}),
    }, reduced_dense


def _matrix_unit(n: int, row: int, column: int) -> Matrix:
    return tuple(
        tuple(int(i == row and j == column) for j in range(n)) for i in range(n)
    )


def _matrix_sub(left: Matrix, right: Matrix) -> Matrix:
    return tuple(tuple(a - b for a, b in zip(row_a, row_b)) for row_a, row_b in zip(left, right))


def _matrix_mul(left: Matrix, right: Matrix) -> Matrix:
    return tuple(
        tuple(
            sum(left[row][inner] * right[inner][column] for inner in range(len(right)))
            for column in range(len(right[0]))
        )
        for row in range(len(left))
    )


def _matrix_trace(matrix: Matrix) -> int | Fraction:
    return sum(matrix[index][index] for index in range(len(matrix)))


def _matrix_identity(n: int) -> Matrix:
    return _matrix_unit(n, 0, 0) if n == 1 else tuple(
        tuple(int(row == column) for column in range(n)) for row in range(n)
    )


def _matrix_product(matrices: Sequence[Matrix]) -> Matrix:
    if not matrices:
        raise ColorProjectionError("matrix product needs at least one factor")
    result = matrices[0]
    for matrix in matrices[1:]:
        result = _matrix_mul(result, matrix)
    return result


def _inverse_fraction(matrix: Sequence[Sequence[int | Fraction]]) -> tuple[tuple[Fraction, ...], ...]:
    n = len(matrix)
    augmented = [
        [Fraction(value) for value in row]
        + [Fraction(int(index == column)) for column in range(n)]
        for index, row in enumerate(matrix)
    ]
    for column in range(n):
        pivot = next((row for row in range(column, n) if augmented[row][column]), None)
        if pivot is None:
            raise ColorProjectionError("generator Gram matrix is singular")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        pivot_value = augmented[column][column]
        augmented[column] = [value / pivot_value for value in augmented[column]]
        for row in range(n):
            if row == column or not augmented[row][column]:
                continue
            factor = augmented[row][column]
            augmented[row] = [
                value - factor * pivot_entry
                for value, pivot_entry in zip(augmented[row], augmented[column])
            ]
    return tuple(tuple(row[n:]) for row in augmented)


@functools.lru_cache(maxsize=None)
def _rational_generators(n: int) -> tuple[Matrix, ...]:
    generators: list[Matrix] = [
        _matrix_unit(n, row, column)
        for row in range(n)
        for column in range(n)
        if row != column
    ]
    for row in range(n - 1):
        generators.append(
            _matrix_sub(_matrix_unit(n, row, row), _matrix_unit(n, row + 1, row + 1))
        )
    if len(generators) != n * n - 1:
        raise ColorProjectionError("wrong traceless generator count")
    return tuple(generators)


@functools.lru_cache(maxsize=None)
def _superoperator(generator: Matrix) -> Matrix:
    n = len(generator)
    end_basis = tuple(_matrix_unit(n, row, column) for row in range(n) for column in range(n))
    columns = []
    for basis_matrix in end_basis:
        image = _matrix_sub(
            _matrix_mul(generator, basis_matrix), _matrix_mul(basis_matrix, generator)
        )
        columns.append(tuple(image[row][column] for row in range(n) for column in range(n)))
    return tuple(tuple(columns[column][row] for column in range(n * n)) for row in range(n * n))


@functools.lru_cache(maxsize=None)
def _tilde_f_adjoint_operators(n: int) -> tuple[Matrix, ...]:
    """Build ``tilde_f^{p a q} G^{-1}_{q r}`` from its trace definition.

    This is intentionally separate from :func:`_superoperator`: equality of
    the two constructions is the explicit normalization/sign audit.
    """

    generators = _rational_generators(n)
    gram = tuple(
        tuple(_matrix_trace(_matrix_mul(left, right)) for right in generators)
        for left in generators
    )
    inverse = _inverse_fraction(gram)
    operators = []
    for external in range(len(generators)):
        lower_tensor = tuple(
            tuple(
                _matrix_trace(
                    _matrix_mul(
                        _commutator(generators[previous], generators[external]),
                        generators[next_index],
                    )
                )
                for next_index in range(len(generators))
            )
            for previous in range(len(generators))
        )
        operators.append(_matrix_mul(lower_tensor, inverse))
    return tuple(operators)


def _commutator(left: Matrix, right: Matrix) -> Matrix:
    return _matrix_sub(_matrix_mul(left, right), _matrix_mul(right, left))


def _corner_matrix(
    tree: Tree,
    generators: Sequence[Matrix],
    assignment: Sequence[int],
    cache: dict[Tree, Matrix],
) -> Matrix:
    if tree in cache:
        return cache[tree]
    if isinstance(tree, int):
        result = generators[assignment[tree - 1]]
    else:
        result = _commutator(
            _corner_matrix(tree[0], generators, assignment, cache),
            _corner_matrix(tree[1], generators, assignment, cache),
        )
    cache[tree] = result
    return result


def _direct_graph_value(
    cycle: Sequence[Tree], generators: Sequence[Matrix], assignment: Sequence[int]
) -> int | Fraction:
    cache: dict[Tree, Matrix] = {}
    operators = [
        _superoperator(_corner_matrix(tree, generators, assignment, cache)) for tree in cycle
    ]
    return _matrix_trace(_matrix_product(operators))


def _evaluate_trace_polynomial(
    word: tuple[int, ...], generators: Sequence[Matrix], assignment: Sequence[int]
) -> int | Fraction:
    n = len(generators[0])
    total: int | Fraction = 0
    for (nc_power, traces), coefficient in _trace_polynomial(word).items():
        value: int | Fraction = coefficient * n**nc_power
        for trace_word in traces:
            matrices = [generators[assignment[label - 1]] for label in trace_word]
            value *= _matrix_trace(_matrix_product(matrices))
        total += value
    return total


def _fraction_json(value: int | Fraction) -> int | str:
    fraction = Fraction(value)
    if fraction.denominator == 1:
        return fraction.numerator
    return f"{fraction.numerator}/{fraction.denominator}"


def _completeness_audit(n: int) -> dict[str, Any]:
    generators = _rational_generators(n)
    gram = tuple(
        tuple(_matrix_trace(_matrix_mul(left, right)) for right in generators)
        for left in generators
    )
    inverse = _inverse_fraction(gram)
    checked = 0
    values = []
    for i, j, k, l in itertools.product(range(n), repeat=4):
        left = sum(
            generators[a][i][j] * inverse[a][b] * generators[b][k][l]
            for a in range(len(generators))
            for b in range(len(generators))
        )
        right = Fraction(int(i == l and k == j)) - Fraction(
            int(i == j and k == l), n
        )
        if left != right:
            raise ColorProjectionError(f"SU({n}) completeness failed at {(i,j,k,l)}")
        values.append(_fraction_json(left))
        checked += 1
    return {
        "generator_count": len(generators),
        "gram_hash": canonical_json_hash(
            [[_fraction_json(value) for value in row] for row in gram]
        ),
        "gram_inverse_hash": canonical_json_hash(
            [[_fraction_json(value) for value in row] for row in inverse]
        ),
        "completeness_components_checked": checked,
        "completeness_value_hash": canonical_json_hash(values),
    }


def _explicit_index_audit(
    spec: Mapping[str, Any],
    registry: Mapping[str, Any],
    ring_basis: Sequence[Mapping[str, Any]],
    ring_dense: Sequence[Sequence[int]],
) -> dict[str, Any]:
    graph_cycles = [
        tuple(_tree_from_data(tree) for tree in graph["canonical_cycle"])
        for graph in registry["graphs"]
    ]
    groups = []
    total_graph_checks = 0
    total_trace_checks = 0
    total_vertex_tensor_checks = 0
    total_nonzero_checks = 0
    total_wrong_sign_rejections = 0
    total_wrong_factor_rejections = 0
    audit_spec = spec["explicit_index_audit"]
    for n in audit_spec["gauge_groups"]:
        generators = _rational_generators(n)
        tilde_f_operators = _tilde_f_adjoint_operators(n)
        assignments = [tuple(row) for row in audit_spec["external_assignments"][str(n)]]
        completeness = _completeness_audit(n)
        sample_records = []
        ring_evaluation_rows: list[list[int | Fraction]] = []
        for assignment in assignments:
            ring_values = [
                _direct_graph_value(tuple(entry["word"]), generators, assignment)
                for entry in ring_basis
            ]
            if not any(ring_values):
                raise ColorProjectionError(f"sealed SU({n}) assignment has zero ring vector")
            ring_evaluation_rows.append(ring_values)
            tilde_f_values = []
            for entry, direct in zip(ring_basis, ring_values):
                tensor_value = _matrix_trace(
                    _matrix_product(
                        [tilde_f_operators[assignment[label - 1]] for label in entry["word"]]
                    )
                )
                if direct != tensor_value:
                    raise ColorProjectionError(
                        f"SU({n}) tilde_f/ad normalization mismatch for "
                        f"{entry['ring_id']} at {assignment}"
                    )
                tilde_f_values.append(tensor_value)
                total_vertex_tensor_checks += 1
                traced = _evaluate_trace_polynomial(tuple(entry["word"]), generators, assignment)
                if direct != traced:
                    raise ColorProjectionError(
                        f"SU({n}) ring/trace mismatch for {entry['ring_id']} at {assignment}"
                    )
                total_trace_checks += 1

            graph_values = []
            nonzero = 0
            for cycle, row in zip(graph_cycles, ring_dense):
                direct = _direct_graph_value(cycle, generators, assignment)
                projected = sum(coefficient * value for coefficient, value in zip(row, ring_values))
                if direct != projected:
                    raise ColorProjectionError(f"SU({n}) graph/ring mismatch at {assignment}")
                graph_values.append(_fraction_json(direct))
                total_graph_checks += 1
                if direct:
                    nonzero += 1
                    total_nonzero_checks += 1
                    if direct != -projected:
                        total_wrong_sign_rejections += 1
                    if direct != 2 * projected:
                        total_wrong_factor_rejections += 1
            sample_records.append(
                {
                    "external_indices": list(assignment),
                    "ring_values": [_fraction_json(value) for value in ring_values],
                    "ring_value_hash": canonical_json_hash(
                        [_fraction_json(value) for value in ring_values]
                    ),
                    "tilde_f_tensor_value_hash": canonical_json_hash(
                        [_fraction_json(value) for value in tilde_f_values]
                    ),
                    "graph_value_hash": canonical_json_hash(graph_values),
                    "nonzero_graph_values": nonzero,
                }
            )
        groups.append(
            {
                "N_c": n,
                "basis": "rational traceless E_ij/H_r basis with exact Gram dual",
                "sample_count": len(assignments),
                "ring_evaluation_rank": _rank_rational(ring_evaluation_rows),
                "finite_N_degeneracy": (
                    "SU(2) trace identities reduce the 12 ring evaluations to rank 6"
                    if n == 2
                    else "none detected: the sealed SU(3) samples have ring rank 12"
                ),
                "completeness": completeness,
                "samples": sample_records,
            }
        )
    if total_nonzero_checks == 0:
        raise ColorProjectionError("explicit color audit has no nonzero normalization witness")
    if total_wrong_sign_rejections != total_nonzero_checks:
        raise ColorProjectionError("wrong-global-sign negative control was not rejected")
    if total_wrong_factor_rejections != total_nonzero_checks:
        raise ColorProjectionError("factor-two normalization negative control was not rejected")
    return {
        "groups": groups,
        "total_graph_checks": total_graph_checks,
        "total_ring_trace_checks": total_trace_checks,
        "total_vertex_tensor_checks": total_vertex_tensor_checks,
        "total_nonzero_graph_checks": total_nonzero_checks,
        "wrong_global_sign_rejections": total_wrong_sign_rejections,
        "wrong_factor_two_rejections": total_wrong_factor_rejections,
        "finite_N_scope": (
            "Finite-N evaluations are independent checks, not the generic-N proof; "
            "the formal Z[N_c] trace transform supplies that proof."
        ),
    }


def _build_projection_payload(
    spec: Mapping[str, Any], registry: Mapping[str, Any], convention_hash: str
) -> dict[str, Any]:
    ring_basis = _ring_basis()
    ring_sparse, ring_dense, ring_audit = _build_ring_projection(registry, ring_basis)
    if ring_audit != {
        **ring_audit,
        "shape": [297, 12],
        "rank": 12,
        "zero_rows": 105,
        "jacobi_triplets_verified": 265,
    }:
        raise ColorProjectionError("ring projection audit does not meet the frozen profile")
    trace_projection, _reduced_dense = _build_trace_projection(ring_basis)
    if trace_projection["reduced_rank"] != 12:
        raise ColorProjectionError("ring-to-trace transform lost generic-N rank")
    if trace_projection["nonzero_terms_per_raw_row"] != [22]:
        raise ColorProjectionError("raw trace rows must contain 2 single + 20 double terms")
    if trace_projection["nonzero_terms_per_reduced_row"] != [11]:
        raise ColorProjectionError("reduced trace rows must contain 1 single + 10 double terms")
    explicit = _explicit_index_audit(spec, registry, ring_basis, ring_dense)
    return {
        "schema_version": 1,
        "projection_status": PROJECTION_STATUS,
        "projection_spec_id": spec["spec_id"],
        "projection_spec_hash": canonical_json_hash(dict(spec)),
        "upstream": {
            "graph_registry_hash": registry["registry_hash"],
            "graph_registry_spec_hash": registry["spec_hash"],
            "convention_hash": convention_hash,
        },
        "ring_projection": {
            "basis": ring_basis,
            "sparse_matrix": ring_sparse,
            "audit": ring_audit,
        },
        "trace_projection": trace_projection,
        "explicit_suN_audit": explicit,
        "lineage": {
            "graph_registry_v1_status_mutated": False,
            "numerator_coefficient_artifact_connected": False,
            "gate1_complete": False,
        },
        "remaining_blockers": [
            spec["certificate_status"]["remaining_blocker"],
            "Finite-N SU(2) evaluations are rank 6 because of genuine trace identities; generic-N rank is certified formally and independently by SU(3) rank 12 samples.",
        ],
    }


@functools.lru_cache(maxsize=4)
def _cached_payload_json(spec_json: str, registry_json: str, convention_hash: str) -> str:
    payload = _build_projection_payload(
        json.loads(spec_json), json.loads(registry_json), convention_hash
    )
    return canonical_json_bytes(payload).decode("utf-8")


def build_color_projection_certificate(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    graph_spec_path: str | Path = DEFAULT_GRAPH_SPEC_PATH,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
) -> dict[str, Any]:
    spec = load_color_projection_spec(
        spec_path, graph_spec_path=graph_spec_path, convention_path=convention_path
    )
    registry = build_graph_color_registry(graph_spec_path, convention_path=convention_path)
    convention_hash = convention_spec_hash(load_convention_spec(convention_path))
    payload = json.loads(
        _cached_payload_json(
            canonical_json_bytes(spec).decode("utf-8"),
            canonical_json_bytes(registry).decode("utf-8"),
            convention_hash,
        )
    )
    return make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=canonical_json_hash(spec),
        payload=payload,
        upstream_hashes=[registry["registry_hash"], convention_hash],
    )


def write_color_projection_certificate(
    path: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    graph_spec_path: str | Path = DEFAULT_GRAPH_SPEC_PATH,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
) -> Path:
    certificate = build_color_projection_certificate(
        spec_path, graph_spec_path=graph_spec_path, convention_path=convention_path
    )
    return write_artifact(path, certificate)


def verify_color_projection_certificate(
    certificate: Mapping[str, Any],
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    graph_spec_path: str | Path = DEFAULT_GRAPH_SPEC_PATH,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
) -> ColorProjectionVerification:
    verify_artifact(certificate)
    if certificate["artifact_type"] != CERTIFICATE_ARTIFACT_TYPE:
        raise ColorProjectionError("wrong color projection artifact type")
    if certificate["payload"]["lineage"]["gate1_complete"] is not False:
        raise ColorProjectionError("color projection certificate cannot claim Gate 1")
    expected = build_color_projection_certificate(
        spec_path, graph_spec_path=graph_spec_path, convention_path=convention_path
    )
    if canonical_json_bytes(dict(certificate)) != canonical_json_bytes(expected):
        raise ColorProjectionError(
            "certificate differs from strict regeneration of graph/convention inputs"
        )
    payload = certificate["payload"]
    return ColorProjectionVerification(
        certificate_hash=certificate["content_hash"],
        projection_spec_hash=certificate["spec_hash"],
        graph_registry_hash=payload["upstream"]["graph_registry_hash"],
        ring_matrix_shape=tuple(payload["ring_projection"]["audit"]["shape"]),
        ring_rank=payload["ring_projection"]["audit"]["rank"],
        raw_trace_matrix_shape=tuple(payload["trace_projection"]["raw_matrix_shape"]),
        reduced_trace_matrix_shape=tuple(payload["trace_projection"]["reduced_matrix_shape"]),
        jacobi_triplets_verified=payload["ring_projection"]["audit"]["jacobi_triplets_verified"],
        explicit_index_checks=(
            payload["explicit_suN_audit"]["total_graph_checks"]
            + payload["explicit_suN_audit"]["total_ring_trace_checks"]
            + payload["explicit_suN_audit"]["total_vertex_tensor_checks"]
        ),
        gate1_complete=payload["lineage"]["gate1_complete"],
    )
