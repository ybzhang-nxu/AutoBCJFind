"""Coefficient-linked graph/color assembly for the solved formula-shaped numerator.

The certificate produced here consumes two independently strict upstreams:

* the raw-target -> unique 72-column solve -> sealed holdout bundle; and
* the graph registry -> exact ring/trace ColorProjectionCertificate.

No known-answer numerator table is imported.  Jacobi identities are first
checked on raw free-Lie representatives column by column.  Canonical graph IDs
then require affine loop-routing maps; because reflection mixes the 72 formula
columns, canonical comparisons are made only after contraction with the solved
coefficient vector read from the solve artifact.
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

from . import graph_color_registry as _graph_tools
from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
    write_artifact,
)
from .color_projection import verify_color_projection_certificate
from .conventions import convention_spec_hash, load_convention_spec
from .current_formula import (
    CURRENT_FORMULA_COLUMN_NAMES,
    FormulaPrimitiveEvaluator,
    current_formula_master_columns,
)
from .formula_reconstruction import (
    SOLVE_ARTIFACT_PATH,
    verify_formula_reconstruction_bundle,
)
from .graph_color_registry import (
    build_graph_color_registry,
    verify_graph_color_registry,
)
from .linear_algebra import rank_mod_prime
from .stage04i.finite_field import FFOps, KinematicsFactory, Vector


Tree = int | tuple["Tree", "Tree"]
LoopMap = tuple[int, tuple[int, int, int, int, int]]

DEFAULT_SPEC_PATH = (
    Path(__file__).resolve().parents[2] / "specs" / "graph_color_assembly_5pt.yaml"
)
DEFAULT_GRAPH_SPEC_PATH = (
    Path(__file__).resolve().parents[2] / "specs" / "graph_color_registry_5pt.yaml"
)
DEFAULT_CONVENTION_PATH = (
    Path(__file__).resolve().parents[2] / "specs" / "conventions_5pt.yaml"
)
DEFAULT_FORMULA_MANIFEST_PATH = (
    Path(__file__).resolve().parents[2]
    / "artifacts"
    / "current-formula"
    / "bundle_manifest.json"
)
DEFAULT_COLOR_CERTIFICATE_PATH = (
    Path(__file__).resolve().parents[2]
    / "artifacts"
    / "color-projection"
    / "color_projection_certificate.json"
)

ASSEMBLY_STATUS = "GRAPH_COLOR_ASSEMBLY_FORMULA_SHAPED_VERIFIED"
ASSEMBLY_ARTIFACT_TYPE = "five_point_formula_shaped_graph_color_assembly_certificate"


class GraphColorAssemblyError(ValueError):
    """Raised when assembly lineage, routing, or exact identities fail."""


@dataclass(frozen=True)
class GraphColorAssemblyVerification:
    certificate_hash: str
    assembly_spec_hash: str
    coefficient_hash: str
    graph_count: int
    descendant_lift_shape: tuple[int, int]
    descendant_lift_rank: int
    graph_to_ring_shape: tuple[int, int]
    graph_to_trace_shape: tuple[int, int]
    graph_to_trace_rank: int
    routed_jacobi_witnesses: int
    fresh_samples: int
    gate1_complete: bool


_TOP_LEVEL_KEYS = {
    "schema_version",
    "spec_id",
    "upstream",
    "assembly_contract",
    "routing_contract",
    "fresh_exact_audit",
    "certificate_status",
}


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise GraphColorAssemblyError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise GraphColorAssemblyError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise GraphColorAssemblyError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _validate_json_tree(value: Any, label: str = "spec") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, Mapping):
        for key, child in value.items():
            if not isinstance(key, str):
                raise GraphColorAssemblyError(f"{label} contains a non-string key")
            _validate_json_tree(child, f"{label}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, child in enumerate(value):
            _validate_json_tree(child, f"{label}[{index}]")
        return
    raise GraphColorAssemblyError(f"{label} contains unsupported value {value!r}")


def validate_graph_color_assembly_spec(
    data: Mapping[str, Any],
    *,
    actual_hashes: Mapping[str, str] | None = None,
) -> None:
    root = _mapping(data, "GraphAndColorAssemblySpec")
    _validate_json_tree(root)
    _exact_keys(root, _TOP_LEVEL_KEYS, "GraphAndColorAssemblySpec")
    if root["schema_version"] != 1 or isinstance(root["schema_version"], bool):
        raise GraphColorAssemblyError("schema_version must be integer 1")
    if root["spec_id"] != "5pt-formula-shaped-graph-color-assembly-v1":
        raise GraphColorAssemblyError("unexpected assembly spec ID")

    upstream = _mapping(root["upstream"], "upstream")
    upstream_keys = {
        "convention_sha256",
        "graph_registry_sha256",
        "color_projection_spec_sha256",
        "color_projection_certificate_sha256",
        "formula_bundle_manifest_sha256",
        "formula_stage_spec_artifact_sha256",
        "formula_raw_system_artifact_sha256",
        "formula_solve_artifact_sha256",
        "formula_holdout_artifact_sha256",
        "coefficient_sha256",
    }
    _exact_keys(upstream, upstream_keys, "upstream")
    if actual_hashes is not None:
        for key in upstream_keys:
            if upstream[key] != actual_hashes[key]:
                raise GraphColorAssemblyError(f"assembly spec has stale {key}")

    assembly = _mapping(root["assembly_contract"], "assembly_contract")
    _exact_keys(
        assembly,
        {
            "graph_count",
            "formula_basis_columns",
            "master_word_count",
            "descendant_lift_shape",
            "expected_descendant_lift_rank",
            "ring_channel_count",
            "trace_channel_count",
            "graph_to_trace_shape",
            "expected_graph_to_trace_rank",
            "graph_weight",
            "coefficient_source",
            "numerator_scope",
        },
        "assembly_contract",
    )
    expected_assembly = {
        "graph_count": 297,
        "formula_basis_columns": 72,
        "master_word_count": 120,
        "descendant_lift_shape": [297, 120],
        "expected_descendant_lift_rank": 120,
        "ring_channel_count": 12,
        "trace_channel_count": 22,
        "graph_to_trace_shape": [297, 22],
        "expected_graph_to_trace_rank": 12,
        "coefficient_source": "only solve/current_formula_coefficients.json after strict bundle verification",
        "numerator_scope": "the solved current B1--B6 formula-shaped 72-column ansatz",
    }
    for key, expected in expected_assembly.items():
        if assembly[key] != expected:
            raise GraphColorAssemblyError(f"assembly_contract.{key} changed")
    if "1/S_g" not in assembly["graph_weight"] or "propagators(g)" not in assembly["graph_weight"]:
        raise GraphColorAssemblyError("graph weight must retain symmetry and propagators")

    routing = _mapping(root["routing_contract"], "routing_contract")
    _exact_keys(
        routing,
        {
            "shared_loop_symbol",
            "rotation",
            "reflection",
            "momentum_conservation_quotient",
            "jacobi_witness_count",
            "require_machine_readable_affine_map",
            "raw_jacobi_basis_policy",
            "canonical_jacobi_policy",
        },
        "routing_contract",
    )
    if routing["shared_loop_symbol"] != "ell_shared":
        raise GraphColorAssemblyError("shared loop symbol changed")
    if not routing["reflection"].startswith("ell_can=-(ell_shared+"):
        raise GraphColorAssemblyError("inclusive reflected loop shift changed")
    if routing["jacobi_witness_count"] != 265:
        raise GraphColorAssemblyError("all 265 routed Jacobi witnesses are required")
    if routing["require_machine_readable_affine_map"] is not True:
        raise GraphColorAssemblyError("routing maps must be machine readable")
    if "all 72 columns" not in routing["raw_jacobi_basis_policy"]:
        raise GraphColorAssemblyError("raw Jacobi must be columnwise")
    if "reflection mixes" not in routing["canonical_jacobi_policy"]:
        raise GraphColorAssemblyError("canonical policy must acknowledge basis mixing")

    audit = _mapping(root["fresh_exact_audit"], "fresh_exact_audit")
    _exact_keys(
        audit,
        {
            "dimension",
            "samples",
            "forbidden_upstream_primes",
            "jacobi_triplets_per_sample",
            "tree_vertex_antisymmetry_cases_per_sample",
            "loop_reflection_cases_per_sample",
            "crossing_generators",
            "crossing_cases_per_sample",
            "backend",
        },
        "fresh_exact_audit",
    )
    if audit["dimension"] != 6 or audit["backend"] != "exact_finite_field":
        raise GraphColorAssemblyError("fresh audit profile changed")
    samples = _sequence(audit["samples"], "fresh_exact_audit.samples")
    expected_samples = [
        {"prime": 1_000_081, "seed": 930_001},
        {"prime": 1_000_081, "seed": 930_002},
        {"prime": 1_000_099, "seed": 940_001},
        {"prime": 1_000_099, "seed": 940_002},
    ]
    if list(samples) != expected_samples:
        raise GraphColorAssemblyError("fresh finite-field sample schedule changed")
    if set(audit["forbidden_upstream_primes"]) & {sample["prime"] for sample in samples}:
        raise GraphColorAssemblyError("fresh audit reuses an upstream prime")
    if (
        audit["jacobi_triplets_per_sample"] != 265
        or audit["tree_vertex_antisymmetry_cases_per_sample"] != 855
        or audit["loop_reflection_cases_per_sample"] != 297
        or audit["crossing_cases_per_sample"] != 1188
    ):
        raise GraphColorAssemblyError("fresh exact coverage changed")
    crossings = [tuple(item) for item in audit["crossing_generators"]]
    if crossings != [
        (2, 1, 3, 4, 5),
        (1, 3, 2, 4, 5),
        (1, 2, 4, 3, 5),
        (1, 2, 3, 5, 4),
    ]:
        raise GraphColorAssemblyError("crossing generators must be adjacent transpositions")

    status = _mapping(root["certificate_status"], "certificate_status")
    _exact_keys(
        status,
        {
            "status",
            "general_ansatz_complete",
            "gate1_complete",
            "integration_complete",
            "remaining_blocker",
        },
        "certificate_status",
    )
    if status["status"] != ASSEMBLY_STATUS:
        raise GraphColorAssemblyError("assembly status changed")
    for key in ("general_ansatz_complete", "gate1_complete", "integration_complete"):
        if status[key] is not False:
            raise GraphColorAssemblyError(f"assembly cannot promote {key}")
    if not isinstance(status["remaining_blocker"], str) or not status["remaining_blocker"].strip():
        raise GraphColorAssemblyError("remaining blocker must be explicit")


def _strict_upstreams(
    *,
    graph_spec_path: str | Path,
    convention_path: str | Path,
    formula_manifest_path: str | Path,
    color_certificate_path: str | Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, str]]:
    registry = build_graph_color_registry(graph_spec_path, convention_path=convention_path)
    verify_graph_color_registry(registry, graph_spec_path, convention_path=convention_path)
    color_certificate = read_artifact(color_certificate_path)
    color_verification = verify_color_projection_certificate(
        color_certificate,
        graph_spec_path=graph_spec_path,
        convention_path=convention_path,
    )
    formula_result = verify_formula_reconstruction_bundle(
        formula_manifest_path,
        recompute_raw=True,
    )
    formula_root = Path(formula_manifest_path).parent
    manifest = read_artifact(formula_manifest_path)
    solve = read_artifact(formula_root / SOLVE_ARTIFACT_PATH)
    members = {member["path"]: member["content_hash"] for member in manifest["payload"]["members"]}
    convention_hash = convention_spec_hash(load_convention_spec(convention_path))
    hashes = {
        "convention_sha256": convention_hash,
        "graph_registry_sha256": registry["registry_hash"],
        "color_projection_spec_sha256": color_verification.projection_spec_hash,
        "color_projection_certificate_sha256": color_verification.certificate_hash,
        "formula_bundle_manifest_sha256": formula_result["manifest_hash"],
        "formula_stage_spec_artifact_sha256": members["spec/current_formula_reconstruction.json"],
        "formula_raw_system_artifact_sha256": members["raw/current_formula_training_rows.json"],
        "formula_solve_artifact_sha256": members[SOLVE_ARTIFACT_PATH],
        "formula_holdout_artifact_sha256": members["certificates/current_formula_holdout.json"],
        "coefficient_sha256": formula_result["coefficient_hash"],
    }
    return registry, color_certificate, solve, hashes


def load_graph_color_assembly_spec(
    path: str | Path = DEFAULT_SPEC_PATH,
    *,
    graph_spec_path: str | Path = DEFAULT_GRAPH_SPEC_PATH,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
    formula_manifest_path: str | Path = DEFAULT_FORMULA_MANIFEST_PATH,
    color_certificate_path: str | Path = DEFAULT_COLOR_CERTIFICATE_PATH,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    if yaml is None:  # pragma: no cover
        raise GraphColorAssemblyError("PyYAML is required")
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise GraphColorAssemblyError(f"cannot load assembly spec: {exc}") from exc
    if not isinstance(parsed, dict):
        raise GraphColorAssemblyError("assembly spec must contain a mapping")
    registry, color_certificate, solve, hashes = _strict_upstreams(
        graph_spec_path=graph_spec_path,
        convention_path=convention_path,
        formula_manifest_path=formula_manifest_path,
        color_certificate_path=color_certificate_path,
    )
    validate_graph_color_assembly_spec(parsed, actual_hashes=hashes)
    spec = json.loads(canonical_json_bytes(parsed).decode("utf-8"))
    return spec, registry, color_certificate, solve


def graph_color_assembly_spec_hash(data: Mapping[str, Any]) -> str:
    validate_graph_color_assembly_spec(data)
    return canonical_json_hash(dict(data))


def _tree_data(tree: Tree) -> int | list[Any]:
    if isinstance(tree, int):
        return tree
    return [_tree_data(tree[0]), _tree_data(tree[1])]


def _cycle_lift(cycle: Sequence[Tree]) -> dict[tuple[int, ...], int]:
    expansion: dict[tuple[int, ...], int] = {(): 1}
    for tree in cycle:
        next_expansion: defaultdict[tuple[int, ...], int] = defaultdict(int)
        for prefix, prefix_coefficient in expansion.items():
            for word, coefficient in _graph_tools._lie_expand(tree).items():
                next_expansion[prefix + word] += prefix_coefficient * coefficient
        expansion = dict(next_expansion)
    return {word: coefficient for word, coefficient in expansion.items() if coefficient}


def _canonical_graph_term(
    cycle: Sequence[Tree], graph_id_by_encoding: Mapping[str, str]
) -> tuple[str, int, Any]:
    canonical = _graph_tools._canonical_cycle(cycle)
    graph_id = graph_id_by_encoding[_graph_tools._cycle_encoding(canonical.corners)]
    return graph_id, canonical.sign, canonical


def _normalization_sign(terms: Sequence[tuple[str, int]]) -> int:
    combined: defaultdict[str, int] = defaultdict(int)
    for graph_id, coefficient in terms:
        combined[graph_id] += coefficient
    nonzero = sorted((graph_id, coefficient) for graph_id, coefficient in combined.items() if coefficient)
    divisor = 0
    for _, coefficient in nonzero:
        divisor = math.gcd(divisor, abs(coefficient))
    if divisor != 1 or len(nonzero) != 3:
        raise GraphColorAssemblyError("unexpected non-primitive Jacobi generator")
    return -1 if nonzero[0][1] < 0 else 1


def _route_map(raw_cycle: Sequence[Tree]) -> tuple[Any, LoopMap, int]:
    canonical = _graph_tools._canonical_cycle(raw_cycle)
    k = len(raw_cycle)
    start = canonical.old_to_new.index(0)
    reflected = k > 1 and canonical.old_to_new[(start + 1) % k] == k - 1
    shifts = [0, 0, 0, 0, 0]
    if reflected:
        for corner_index in range(start + 1):
            for label in _graph_tools._tree_leaves(raw_cycle[corner_index]):
                shifts[label - 1] -= 1
        orientation = -1
    else:
        for corner_index in range(start):
            for label in _graph_tools._tree_leaves(raw_cycle[corner_index]):
                shifts[label - 1] += 1
        orientation = 1
    return canonical, (orientation, tuple(shifts)), start


def _loop_map_payload(loop_map: LoopMap) -> dict[str, Any]:
    orientation, shifts = loop_map
    terms = []
    if orientation == -1:
        terms.append("-ell_shared")
    else:
        terms.append("ell_shared")
    for label, coefficient in enumerate(shifts, start=1):
        if coefficient:
            terms.append(f"{coefficient:+d}*k{label}")
    return {
        "loop_orientation": orientation,
        "external_shift_coefficients": list(shifts),
        "expression": "".join(terms),
    }


def _build_routed_jacobi_witnesses(
    registry: Mapping[str, Any], cycles_by_id: Mapping[str, tuple[Tree, ...]]
) -> list[dict[str, Any]]:
    graph_id_by_encoding = {
        graph["canonical_encoding"]: graph["graph_id"] for graph in registry["graphs"]
    }
    targets = {
        tuple((term["graph_id"], term["coefficient"]) for term in triplet["terms"]): triplet
        for triplet in registry["jacobi_triplets"]
    }
    candidates: dict[tuple[tuple[str, int], ...], dict[str, Any]] = {}

    def add_candidate(
        raw_cycles: Sequence[tuple[Tree, ...]],
        raw_coefficients: Sequence[int],
        kind: str,
        source: str,
    ) -> None:
        canonical_terms = []
        for cycle, coefficient in zip(raw_cycles, raw_coefficients):
            graph_id, sign, _ = _canonical_graph_term(cycle, graph_id_by_encoding)
            canonical_terms.append((graph_id, coefficient * sign))
        normalized = _graph_tools._normalise_triplet(canonical_terms)
        if normalized not in targets:
            return
        global_sign = _normalization_sign(canonical_terms)
        term_payloads = []
        target_coefficients = dict(normalized)
        for cycle, raw_coefficient in zip(raw_cycles, raw_coefficients):
            canonical, loop_map, start = _route_map(cycle)
            graph_id = graph_id_by_encoding[_graph_tools._cycle_encoding(canonical.corners)]
            normalized_raw = global_sign * raw_coefficient
            if normalized_raw * canonical.sign != target_coefficients[graph_id]:
                raise GraphColorAssemblyError("routed witness sign disagrees with registry")
            term_payloads.append(
                {
                    "graph_id": graph_id,
                    "jacobi_coefficient": target_coefficients[graph_id],
                    "raw_coefficient": normalized_raw,
                    "canonicalization_sign": canonical.sign,
                    "raw_cycle": [_tree_data(tree) for tree in cycle],
                    "canonical_start_in_raw_cycle": start,
                    "loop_map": _loop_map_payload(loop_map),
                }
            )
        term_payloads.sort(key=lambda item: item["graph_id"])
        candidate = {
            "jacobi_id": targets[normalized]["jacobi_id"],
            "kind": kind,
            "source": source,
            "terms": term_payloads,
        }
        candidate_key = canonical_json_bytes(candidate)
        previous = candidates.get(normalized)
        if previous is None or candidate_key < canonical_json_bytes(previous):
            candidates[normalized] = candidate

    for source_graph_id, corners in sorted(cycles_by_id.items()):
        for corner_index, tree in enumerate(corners):
            if not isinstance(tree, int) and len(corners) < 5:
                a, b = tree
                add_candidate(
                    (
                        corners,
                        corners[:corner_index] + (a, b) + corners[corner_index + 1 :],
                        corners[:corner_index] + (b, a) + corners[corner_index + 1 :],
                    ),
                    (1, -1, 1),
                    "ring_split",
                    f"{source_graph_id}:corner={corner_index}",
                )
            for path, a, b, c in _graph_tools._internal_jacobi_sites(tree):
                raw_cycles = []
                for variant in (((a, b), c), ((b, c), a), ((c, a), b)):
                    replacement = _graph_tools._replace_tree(tree, path, variant)
                    raw_cycles.append(
                        corners[:corner_index] + (replacement,) + corners[corner_index + 1 :]
                    )
                add_candidate(
                    raw_cycles,
                    (1, 1, 1),
                    "internal_tree",
                    f"{source_graph_id}:corner={corner_index}:path={list(path)}",
                )
    if len(candidates) != 265:
        raise GraphColorAssemblyError(
            f"only reconstructed {len(candidates)} of 265 routed Jacobi witnesses"
        )
    result = sorted(candidates.values(), key=lambda item: item["jacobi_id"])
    for witness in result:
        scientific = {key: value for key, value in witness.items() if key != "witness_hash"}
        witness["witness_hash"] = canonical_json_hash(scientific)
    return result


def _tree_antisymmetry_cases(
    cycles_by_id: Mapping[str, tuple[Tree, ...]]
) -> list[dict[str, Any]]:
    cases = []
    for graph_id, corners in sorted(cycles_by_id.items()):
        for corner_index, tree in enumerate(corners):
            for path in _graph_tools._all_bracket_paths(tree):
                node = _graph_tools._tree_at_path(tree, path)
                if isinstance(node, int):  # pragma: no cover
                    raise GraphColorAssemblyError("bracket path reached a leaf")
                flipped = _graph_tools._replace_tree(tree, path, (node[1], node[0]))
                raw_cycle = corners[:corner_index] + (flipped,) + corners[corner_index + 1 :]
                cases.append(
                    {
                        "graph_id": graph_id,
                        "corner": corner_index,
                        "tree_path": list(path),
                        "flipped_cycle": [_tree_data(item) for item in raw_cycle],
                    }
                )
    if len(cases) != 855:
        raise GraphColorAssemblyError("tree antisymmetry case count changed")
    return cases


def _relabel_tree(tree: Tree, permutation: Mapping[int, int]) -> Tree:
    if isinstance(tree, int):
        return permutation[tree]
    return (_relabel_tree(tree[0], permutation), _relabel_tree(tree[1], permutation))


def _coefficient_fractions(solve: Mapping[str, Any]) -> list[Fraction]:
    records = solve["payload"]["coefficients"]
    if [record["name"] for record in records] != list(CURRENT_FORMULA_COLUMN_NAMES):
        raise GraphColorAssemblyError("solve coefficient ordering differs from production basis")
    return [Fraction(record["numerator"], record["denominator"]) for record in records]


class _FormulaCache:
    def __init__(
        self,
        ops: FFOps,
        momenta: Sequence[Vector],
        polarizations: Sequence[Vector],
        shared_loop: Vector,
        coefficients: Sequence[int],
    ) -> None:
        self.ops = ops
        self.momenta = tuple(momenta)
        self.polarizations = tuple(polarizations)
        self.shared_loop = tuple(shared_loop)
        self.coefficients = tuple(coefficients)
        self.evaluator = FormulaPrimitiveEvaluator(ops)
        self.master_cache: dict[tuple[tuple[int, ...], LoopMap], tuple[int, ...]] = {}
        self.graph_cache: dict[tuple[str, LoopMap], tuple[int, ...]] = {}

    def _loop(self, loop_map: LoopMap) -> Vector:
        orientation, shifts = loop_map
        terms = [(orientation, self.shared_loop)]
        terms.extend(
            (coefficient, momentum)
            for coefficient, momentum in zip(shifts, self.momenta)
            if coefficient
        )
        return self.ops.lincomb(terms)

    def master_columns(self, word: tuple[int, ...], loop_map: LoopMap) -> tuple[int, ...]:
        key = (word, loop_map)
        if key not in self.master_cache:
            values = current_formula_master_columns(
                self.evaluator,
                tuple(self.momenta[label - 1] for label in word),
                tuple(self.polarizations[label - 1] for label in word),
                self._loop(loop_map),
            )
            self.master_cache[key] = tuple(values[name] for name in CURRENT_FORMULA_COLUMN_NAMES)
        return self.master_cache[key]

    def graph_columns(self, cycle: Sequence[Tree], loop_map: LoopMap) -> tuple[int, ...]:
        encoding = _graph_tools._cycle_encoding(cycle)
        key = (encoding, loop_map)
        if key not in self.graph_cache:
            total = [0] * len(CURRENT_FORMULA_COLUMN_NAMES)
            for word, word_coefficient in _cycle_lift(cycle).items():
                columns = self.master_columns(word, loop_map)
                total = [
                    (value + word_coefficient * column) % self.ops.prime
                    for value, column in zip(total, columns)
                ]
            self.graph_cache[key] = tuple(total)
        return self.graph_cache[key]

    def graph_scalar(self, cycle: Sequence[Tree], loop_map: LoopMap) -> int:
        return sum(
            coefficient * value
            for coefficient, value in zip(self.coefficients, self.graph_columns(cycle, loop_map))
        ) % self.ops.prime


_IDENTITY_LOOP_MAP: LoopMap = (1, (0, 0, 0, 0, 0))


def _loop_map_from_payload(payload: Mapping[str, Any]) -> LoopMap:
    return (
        payload["loop_orientation"],
        tuple(payload["external_shift_coefficients"]),  # type: ignore[return-value]
    )


def _fresh_sample_audit(
    sample_spec: Mapping[str, Any],
    coefficients: Sequence[Fraction],
    cycles_by_id: Mapping[str, tuple[Tree, ...]],
    routed_witnesses: Sequence[Mapping[str, Any]],
    antisymmetry_cases: Sequence[Mapping[str, Any]],
    crossing_generators: Sequence[Sequence[int]],
) -> dict[str, Any]:
    prime = sample_spec["prime"]
    seed = sample_spec["seed"]
    ops = FFOps(prime, 6)
    factory = KinematicsFactory(ops, seed=seed)
    momenta = factory.massless(5)
    polarizations = tuple(factory.transverse(momentum) for momentum in momenta)
    loop = factory.random_vector()
    coefficients_mod = [
        coefficient.numerator * ops.inv(coefficient.denominator % prime) % prime
        for coefficient in coefficients
    ]
    cache = _FormulaCache(ops, momenta, polarizations, loop, coefficients_mod)
    jacobi_signatures = []
    routed_representative_checks = 0
    for witness in routed_witnesses:
        raw_residual = [0] * 72
        canonical_residual = 0
        signature_terms = []
        for term in witness["terms"]:
            raw_cycle = tuple(_graph_tools._tree_from_data(tree) for tree in term["raw_cycle"])
            raw_columns = cache.graph_columns(raw_cycle, _IDENTITY_LOOP_MAP)
            raw_residual = [
                (value + term["raw_coefficient"] * column) % prime
                for value, column in zip(raw_residual, raw_columns)
            ]
            canonical_cycle = cycles_by_id[term["graph_id"]]
            loop_map = _loop_map_from_payload(term["loop_map"])
            canonical_scalar = cache.graph_scalar(canonical_cycle, loop_map)
            raw_scalar = sum(
                coefficient * value
                for coefficient, value in zip(coefficients_mod, raw_columns)
            ) % prime
            if raw_scalar != term["canonicalization_sign"] * canonical_scalar % prime:
                raise GraphColorAssemblyError(
                    f"routed representative mismatch in {witness['jacobi_id']}"
                )
            routed_representative_checks += 1
            canonical_residual = (
                canonical_residual + term["jacobi_coefficient"] * canonical_scalar
            ) % prime
            signature_terms.append([raw_scalar, canonical_scalar])
        if any(raw_residual):
            raise GraphColorAssemblyError(
                f"raw columnwise Jacobi failed: {witness['jacobi_id']}"
            )
        if canonical_residual:
            raise GraphColorAssemblyError(
                f"canonical routed solved Jacobi failed: {witness['jacobi_id']}"
            )
        jacobi_signatures.append(signature_terms)

    antisymmetry_signatures = []
    for case in antisymmetry_cases:
        source = cache.graph_columns(cycles_by_id[case["graph_id"]], _IDENTITY_LOOP_MAP)
        flipped_cycle = tuple(
            _graph_tools._tree_from_data(tree) for tree in case["flipped_cycle"]
        )
        flipped = cache.graph_columns(flipped_cycle, _IDENTITY_LOOP_MAP)
        if any((left + right) % prime for left, right in zip(source, flipped)):
            raise GraphColorAssemblyError("tree-vertex numerator antisymmetry failed")
        antisymmetry_signatures.append(
            [
                sum(coefficients_mod[index] * source[index] for index in range(72)) % prime,
                sum(coefficients_mod[index] * flipped[index] for index in range(72)) % prime,
            ]
        )

    reflection_signatures = []
    for graph_id, cycle in sorted(cycles_by_id.items()):
        reflected_cycle = tuple(reversed(cycle))
        if len(cycle) == 1:
            loop_map: LoopMap = (-1, (-1, -1, -1, -1, -1))
            sign = -1
        else:
            canonical, loop_map, _ = _route_map(reflected_cycle)
            if _graph_tools._cycle_encoding(canonical.corners) != _graph_tools._cycle_encoding(cycle):
                raise GraphColorAssemblyError("reflection changed canonical graph")
            sign = -1 if len(cycle) % 2 else 1
        raw_scalar = cache.graph_scalar(reflected_cycle, _IDENTITY_LOOP_MAP)
        canonical_scalar = cache.graph_scalar(cycle, loop_map)
        if raw_scalar != sign * canonical_scalar % prime:
            raise GraphColorAssemblyError(f"solved loop reflection failed for {graph_id}")
        reflection_signatures.append([raw_scalar, canonical_scalar])

    crossing_signatures = []
    crossing_checks = 0
    for permutation_values in crossing_generators:
        permutation = dict(zip((1, 2, 3, 4, 5), permutation_values))
        permuted_momenta = tuple(momenta[permutation[label] - 1] for label in range(1, 6))
        permuted_polarizations = tuple(
            polarizations[permutation[label] - 1] for label in range(1, 6)
        )
        permuted_cache = _FormulaCache(
            ops,
            permuted_momenta,
            permuted_polarizations,
            loop,
            coefficients_mod,
        )
        local_signature = []
        for graph_id, cycle in sorted(cycles_by_id.items()):
            crossed_cycle = tuple(_relabel_tree(tree, permutation) for tree in cycle)
            raw_crossed = cache.graph_scalar(crossed_cycle, _IDENTITY_LOOP_MAP)
            source_permuted = permuted_cache.graph_scalar(cycle, _IDENTITY_LOOP_MAP)
            if raw_crossed != source_permuted:
                raise GraphColorAssemblyError("external crossing covariance failed")
            canonical, loop_map, _ = _route_map(crossed_cycle)
            target_graph_id = _graph_tools._cycle_encoding(canonical.corners)
            target_cycle = canonical.corners
            target_scalar = cache.graph_scalar(target_cycle, loop_map)
            if raw_crossed != canonical.sign * target_scalar % prime:
                raise GraphColorAssemblyError("crossed canonical routing failed")
            crossing_checks += 1
            local_signature.append([raw_crossed, target_scalar])
        crossing_signatures.append(canonical_json_hash(local_signature))

    kinematics = {
        "momenta": [list(vector) for vector in momenta],
        "polarizations": [list(vector) for vector in polarizations],
        "loop": list(loop),
    }
    return {
        "prime": prime,
        "seed": seed,
        "dimension": 6,
        "kinematics_hash": canonical_json_hash(kinematics),
        "jacobi_triplets_checked": len(routed_witnesses),
        "raw_jacobi_columns_checked": len(routed_witnesses) * 72,
        "canonical_routed_jacobi_checked": len(routed_witnesses),
        "routed_representative_checks": routed_representative_checks,
        "tree_vertex_antisymmetry_checked": len(antisymmetry_cases),
        "loop_reflection_checked": len(cycles_by_id),
        "crossing_checked": crossing_checks,
        "jacobi_signature_hash": canonical_json_hash(jacobi_signatures),
        "antisymmetry_signature_hash": canonical_json_hash(antisymmetry_signatures),
        "reflection_signature_hash": canonical_json_hash(reflection_signatures),
        "crossing_signature_hash": canonical_json_hash(crossing_signatures),
        "master_evaluation_count": len(cache.master_cache),
        "graph_evaluation_count": len(cache.graph_cache),
    }


def _dense_ring_matrix(
    color_payload: Mapping[str, Any], graph_ids: Sequence[str]
) -> tuple[list[str], list[list[int]]]:
    basis = color_payload["ring_projection"]["basis"]
    ring_ids = [entry["ring_id"] for entry in basis]
    index = {ring_id: position for position, ring_id in enumerate(ring_ids)}
    rows_by_graph = {}
    for sparse in color_payload["ring_projection"]["sparse_matrix"]:
        row = [0] * len(ring_ids)
        for term in sparse["terms"]:
            row[index[term["ring_id"]]] = term["coefficient"]
        rows_by_graph[sparse["graph_id"]] = row
    return ring_ids, [rows_by_graph[graph_id] for graph_id in graph_ids]


def _dense_ring_trace_matrix(
    color_payload: Mapping[str, Any], ring_ids: Sequence[str]
) -> tuple[list[str], list[list[int]]]:
    basis = color_payload["trace_projection"]["reduced_basis"]
    trace_ids = [entry["trace_structure_id"] for entry in basis]
    trace_index = {trace_id: position for position, trace_id in enumerate(trace_ids)}
    rows_by_ring = {}
    for sparse in color_payload["trace_projection"]["reduced_sparse_matrix"]:
        row = [0] * len(trace_ids)
        for term in sparse["terms"]:
            row[trace_index[term["trace_structure_id"]]] = term["coefficient"]
        rows_by_ring[sparse["ring_id"]] = row
    return trace_ids, [rows_by_ring[ring_id] for ring_id in ring_ids]


def _matrix_product_integer(left: Sequence[Sequence[int]], right: Sequence[Sequence[int]]) -> list[list[int]]:
    return [
        [
            sum(left[row][inner] * right[inner][column] for inner in range(len(right)))
            for column in range(len(right[0]))
        ]
        for row in range(len(left))
    ]


def apply_affine_loop_map(
    ops: FFOps,
    shared_loop: Vector,
    momenta: Sequence[Vector],
    loop_map: Mapping[str, Any] | LoopMap | None = None,
) -> Vector:
    """Apply a certificate loop map to ``ell_shared`` exactly.

    This small public adapter is intended for downstream reduction code.  A
    caller should strictly verify the assembly certificate once before using
    its stored maps repeatedly.
    """

    if loop_map is None:
        normalized = _IDENTITY_LOOP_MAP
    elif isinstance(loop_map, Mapping):
        normalized = _loop_map_from_payload(loop_map)
    else:
        normalized = loop_map
    orientation, shifts = normalized
    if orientation not in {-1, 1} or len(shifts) != 5:
        raise GraphColorAssemblyError("invalid affine loop map")
    if len(momenta) != 5:
        raise GraphColorAssemblyError("five external momenta are required")
    terms = [(orientation, shared_loop)]
    terms.extend(
        (coefficient, momentum)
        for coefficient, momentum in zip(shifts, momenta)
        if coefficient
    )
    return ops.lincomb(terms)


def evaluate_assembled_graph_columns(
    certificate: Mapping[str, Any],
    graph_id: str,
    *,
    prime: int,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    shared_loop: Vector,
    loop_map: Mapping[str, Any] | LoopMap | None = None,
) -> tuple[int, ...]:
    """Evaluate the 72 descendant columns stored for one assembled graph."""

    verify_artifact(certificate)
    if certificate["artifact_type"] != ASSEMBLY_ARTIFACT_TYPE:
        raise GraphColorAssemblyError("wrong assembly artifact type")
    graph = next(
        (
            record
            for record in certificate["payload"]["static_assembly"]["graphs"]
            if record["graph_id"] == graph_id
        ),
        None,
    )
    if graph is None:
        raise GraphColorAssemblyError(f"unknown assembled graph ID {graph_id!r}")
    if len(momenta) != 5 or len(polarizations) != 5:
        raise GraphColorAssemblyError("five momenta and polarizations are required")
    dimension = len(shared_loop)
    if any(len(vector) != dimension for vector in (*momenta, *polarizations)):
        raise GraphColorAssemblyError("finite-field vector dimension mismatch")
    ops = FFOps(prime, dimension)
    evaluator = FormulaPrimitiveEvaluator(ops)
    routed_loop = apply_affine_loop_map(ops, shared_loop, momenta, loop_map)
    total = [0] * len(CURRENT_FORMULA_COLUMN_NAMES)
    for term in graph["descendant_master_terms"]:
        word = term["word"]
        values = current_formula_master_columns(
            evaluator,
            tuple(momenta[label - 1] for label in word),
            tuple(polarizations[label - 1] for label in word),
            routed_loop,
        )
        total = [
            (value + term["coefficient"] * values[name]) % prime
            for value, name in zip(total, CURRENT_FORMULA_COLUMN_NAMES)
        ]
    return tuple(total)


def evaluate_assembled_graph_numerator(
    certificate: Mapping[str, Any],
    graph_id: str,
    *,
    prime: int,
    momenta: Sequence[Vector],
    polarizations: Sequence[Vector],
    shared_loop: Vector,
    loop_map: Mapping[str, Any] | LoopMap | None = None,
) -> int:
    """Evaluate the coefficient-linked formula-shaped descendant numerator."""

    columns = evaluate_assembled_graph_columns(
        certificate,
        graph_id,
        prime=prime,
        momenta=momenta,
        polarizations=polarizations,
        shared_loop=shared_loop,
        loop_map=loop_map,
    )
    records = certificate["payload"]["static_assembly"]["coefficient_records"]
    coefficients = [
        record["numerator"] * pow(record["denominator"], -1, prime) % prime
        for record in records
    ]
    return sum(coefficient * value for coefficient, value in zip(coefficients, columns)) % prime


def _build_static_assembly(
    registry: Mapping[str, Any],
    color_certificate: Mapping[str, Any],
    solve: Mapping[str, Any],
) -> dict[str, Any]:
    graphs = registry["graphs"]
    graph_ids = [graph["graph_id"] for graph in graphs]
    master_words = list(itertools.permutations((1, 2, 3, 4, 5)))
    master_index = {word: index for index, word in enumerate(master_words)}
    lift_dense = []
    lifts = []
    cycles_by_id = {}
    for graph in graphs:
        cycle = tuple(_graph_tools._tree_from_data(tree) for tree in graph["canonical_cycle"])
        cycles_by_id[graph["graph_id"]] = cycle
        expansion = _cycle_lift(cycle)
        row = [0] * len(master_words)
        for word, coefficient in expansion.items():
            row[master_index[word]] = coefficient
        lift_dense.append(row)
        lifts.append(
            {
                "graph_id": graph["graph_id"],
                "master_terms": [
                    {"word": list(word), "coefficient": coefficient}
                    for word, coefficient in sorted(expansion.items())
                ],
            }
        )
    lift_rank = rank_mod_prime(lift_dense, 1_000_003)

    color_payload = color_certificate["payload"]
    ring_ids, graph_ring = _dense_ring_matrix(color_payload, graph_ids)
    trace_ids, ring_trace = _dense_ring_trace_matrix(color_payload, ring_ids)
    graph_trace = _matrix_product_integer(graph_ring, ring_trace)
    trace_rank = rank_mod_prime(graph_trace, 1_000_003)
    coefficients = solve["payload"]["coefficients"]
    coefficient_hash = solve["payload"]["coefficient_hash"]

    graph_records = []
    for graph, lift, ring_row, trace_row in zip(graphs, lifts, graph_ring, graph_trace):
        internal_edges = [
            edge for edge in graph["edges"] if edge["edge_id"] in graph["propagator_edge_ids"]
        ]
        record = {
            "graph_id": graph["graph_id"],
            "coefficient_hash": coefficient_hash,
            "formula_basis_hash": solve["payload"]["basis_hash"],
            "descendant_master_terms": lift["master_terms"],
            "symmetry_factor": graph["symmetry_factor"],
            "automorphism_order": graph["automorphism_order"],
            "propagators": [
                {
                    "edge_id": edge["edge_id"],
                    "kind": edge["kind"],
                    "momentum": edge["momentum"],
                    "denominator": edge["propagator"],
                }
                for edge in internal_edges
            ],
            "ring_terms": [
                {"ring_id": ring_ids[index], "coefficient": coefficient}
                for index, coefficient in enumerate(ring_row)
                if coefficient
            ],
            "trace_terms": [
                {"trace_structure_id": trace_ids[index], "coefficient": coefficient}
                for index, coefficient in enumerate(trace_row)
                if coefficient
            ],
            "weight_contract": "color*(1/S_g)*solved_descendant_numerator/product(propagators)",
        }
        record["assembly_hash"] = canonical_json_hash(record)
        graph_records.append(record)

    by_graph = {record["graph_id"]: record for record in graph_records}
    ring_channels = []
    for column, ring_id in enumerate(ring_ids):
        contributions = [
            {
                "graph_id": graph_id,
                "graph_assembly_hash": by_graph[graph_id]["assembly_hash"],
                "color_coefficient": graph_ring[row][column],
            }
            for row, graph_id in enumerate(graph_ids)
            if graph_ring[row][column]
        ]
        channel = {"ring_id": ring_id, "contributions": contributions}
        channel["channel_hash"] = canonical_json_hash(channel)
        ring_channels.append(channel)
    trace_channels = []
    for column, trace_id in enumerate(trace_ids):
        contributions = [
            {
                "graph_id": graph_id,
                "graph_assembly_hash": by_graph[graph_id]["assembly_hash"],
                "color_coefficient": graph_trace[row][column],
            }
            for row, graph_id in enumerate(graph_ids)
            if graph_trace[row][column]
        ]
        channel = {"trace_structure_id": trace_id, "contributions": contributions}
        channel["channel_hash"] = canonical_json_hash(channel)
        trace_channels.append(channel)

    return {
        "coefficient_records": coefficients,
        "coefficient_hash": coefficient_hash,
        "formula_basis_hash": solve["payload"]["basis_hash"],
        "formula_column_names": list(CURRENT_FORMULA_COLUMN_NAMES),
        "master_words": [list(word) for word in master_words],
        "descendant_lift": {
            "shape": [297, 120],
            "rank": lift_rank,
            "nonzero_entries": sum(value != 0 for row in lift_dense for value in row),
            "rows": lifts,
        },
        "graph_to_ring": {
            "shape": [297, 12],
            "rank": rank_mod_prime(graph_ring, 1_000_003),
        },
        "graph_to_trace": {
            "shape": [297, 22],
            "rank": trace_rank,
            "nonzero_entries": sum(value != 0 for row in graph_trace for value in row),
        },
        "graphs": graph_records,
        "graph_assembly_manifest_hash": canonical_json_hash(
            [record["assembly_hash"] for record in graph_records]
        ),
        "ring_channels": ring_channels,
        "trace_channels": trace_channels,
        "channel_hashes": {
            "ring": canonical_json_hash([channel["channel_hash"] for channel in ring_channels]),
            "trace": canonical_json_hash([channel["channel_hash"] for channel in trace_channels]),
        },
        "cycles_by_id": cycles_by_id,
    }


def _build_payload(
    spec: Mapping[str, Any],
    registry: Mapping[str, Any],
    color_certificate: Mapping[str, Any],
    solve: Mapping[str, Any],
) -> dict[str, Any]:
    static = _build_static_assembly(registry, color_certificate, solve)
    cycles_by_id = static.pop("cycles_by_id")
    routed_witnesses = _build_routed_jacobi_witnesses(registry, cycles_by_id)
    antisymmetry_cases = _tree_antisymmetry_cases(cycles_by_id)
    coefficients = _coefficient_fractions(solve)
    audit_spec = spec["fresh_exact_audit"]
    fresh_samples = [
        _fresh_sample_audit(
            sample,
            coefficients,
            cycles_by_id,
            routed_witnesses,
            antisymmetry_cases,
            audit_spec["crossing_generators"],
        )
        for sample in audit_spec["samples"]
    ]
    return {
        "schema_version": 1,
        "status": ASSEMBLY_STATUS,
        "assembly_spec_id": spec["spec_id"],
        "assembly_spec_hash": canonical_json_hash(dict(spec)),
        "upstream": dict(spec["upstream"]),
        "formula_scope": spec["assembly_contract"]["numerator_scope"],
        "static_assembly": static,
        "routing": {
            "contract": spec["routing_contract"],
            "routed_jacobi_witnesses": routed_witnesses,
            "witness_manifest_hash": canonical_json_hash(
                [witness["witness_hash"] for witness in routed_witnesses]
            ),
            "tree_antisymmetry_case_count": len(antisymmetry_cases),
            "tree_antisymmetry_case_manifest_hash": canonical_json_hash(antisymmetry_cases),
        },
        "fresh_exact_audit": {
            "samples": fresh_samples,
            "all_passed": True,
            "sample_count": len(fresh_samples),
            "primes": sorted({sample["prime"] for sample in fresh_samples}),
            "raw_jacobi_column_checks": sum(
                sample["raw_jacobi_columns_checked"] for sample in fresh_samples
            ),
            "canonical_routed_jacobi_checks": sum(
                sample["canonical_routed_jacobi_checked"] for sample in fresh_samples
            ),
            "routed_representative_checks": sum(
                sample["routed_representative_checks"] for sample in fresh_samples
            ),
            "tree_vertex_antisymmetry_checks": sum(
                sample["tree_vertex_antisymmetry_checked"] for sample in fresh_samples
            ),
            "loop_reflection_checks": sum(
                sample["loop_reflection_checked"] for sample in fresh_samples
            ),
            "crossing_checks": sum(sample["crossing_checked"] for sample in fresh_samples),
        },
        "claim_boundaries": {
            "general_ansatz_complete": False,
            "gate1_complete": False,
            "integration_complete": False,
            "remaining_blocker": spec["certificate_status"]["remaining_blocker"],
        },
    }


@functools.lru_cache(maxsize=2)
def _cached_payload_json(
    spec_json: str,
    registry_json: str,
    color_certificate_json: str,
    solve_json: str,
) -> str:
    payload = _build_payload(
        json.loads(spec_json),
        json.loads(registry_json),
        json.loads(color_certificate_json),
        json.loads(solve_json),
    )
    return canonical_json_bytes(payload).decode("utf-8")


def build_graph_color_assembly_certificate(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    graph_spec_path: str | Path = DEFAULT_GRAPH_SPEC_PATH,
    convention_path: str | Path = DEFAULT_CONVENTION_PATH,
    formula_manifest_path: str | Path = DEFAULT_FORMULA_MANIFEST_PATH,
    color_certificate_path: str | Path = DEFAULT_COLOR_CERTIFICATE_PATH,
) -> dict[str, Any]:
    spec, registry, color_certificate, solve = load_graph_color_assembly_spec(
        spec_path,
        graph_spec_path=graph_spec_path,
        convention_path=convention_path,
        formula_manifest_path=formula_manifest_path,
        color_certificate_path=color_certificate_path,
    )
    payload = json.loads(
        _cached_payload_json(
            canonical_json_bytes(spec).decode("utf-8"),
            canonical_json_bytes(registry).decode("utf-8"),
            canonical_json_bytes(color_certificate).decode("utf-8"),
            canonical_json_bytes(solve).decode("utf-8"),
        )
    )
    return make_artifact(
        artifact_type=ASSEMBLY_ARTIFACT_TYPE,
        spec_hash=canonical_json_hash(spec),
        payload=payload,
        upstream_hashes=[
            spec["upstream"]["formula_bundle_manifest_sha256"],
            spec["upstream"]["color_projection_certificate_sha256"],
        ],
    )


def write_graph_color_assembly_certificate(
    path: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> Path:
    return write_artifact(path, build_graph_color_assembly_certificate(spec_path, **kwargs))


def verify_graph_color_assembly_certificate(
    certificate: Mapping[str, Any],
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> GraphColorAssemblyVerification:
    verify_artifact(certificate)
    if certificate["artifact_type"] != ASSEMBLY_ARTIFACT_TYPE:
        raise GraphColorAssemblyError("wrong assembly artifact type")
    if certificate["payload"]["claim_boundaries"]["gate1_complete"] is not False:
        raise GraphColorAssemblyError("assembly certificate cannot claim Gate 1")
    expected = build_graph_color_assembly_certificate(spec_path, **kwargs)
    if canonical_json_bytes(dict(certificate)) != canonical_json_bytes(expected):
        raise GraphColorAssemblyError("assembly certificate differs from strict regeneration")
    payload = certificate["payload"]
    static = payload["static_assembly"]
    return GraphColorAssemblyVerification(
        certificate_hash=certificate["content_hash"],
        assembly_spec_hash=certificate["spec_hash"],
        coefficient_hash=static["coefficient_hash"],
        graph_count=len(static["graphs"]),
        descendant_lift_shape=tuple(static["descendant_lift"]["shape"]),
        descendant_lift_rank=static["descendant_lift"]["rank"],
        graph_to_ring_shape=tuple(static["graph_to_ring"]["shape"]),
        graph_to_trace_shape=tuple(static["graph_to_trace"]["shape"]),
        graph_to_trace_rank=static["graph_to_trace"]["rank"],
        routed_jacobi_witnesses=len(payload["routing"]["routed_jacobi_witnesses"]),
        fresh_samples=payload["fresh_exact_audit"]["sample_count"],
        gate1_complete=payload["claim_boundaries"]["gate1_complete"],
    )
