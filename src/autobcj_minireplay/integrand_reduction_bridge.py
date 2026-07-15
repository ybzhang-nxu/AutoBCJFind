"""Coefficient-linked graph sum to an unreduced five-index integral target.

The bridge consumes the strict graph/color assembly and one certified exact
spinor-helicity point.  It expands each nonzero ring-channel graph through the
stored free-Lie descendant words, transcribes its solved numerator into the
adjacent ``Y1,...,Y5`` family, and divides only by propagators that are
nonzero at the selected point.

External-leg bubbles are intentionally *not* treated as ordinary zero-valued
scaleless integrals.  Their tree factor is ``1/k_i^2`` on shell.  The module
keeps their five formal residues separate and reports a prescription blocker
when any residue is nonzero.  No IBP reduction or loop integration occurs.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import functools
import itertools
import json
from pathlib import Path
import re
from typing import Any, Iterable, Mapping, Sequence

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
    write_artifact,
)
from .current_formula import FormulaPrimitiveEvaluator
from .graph_color_assembly import (
    DEFAULT_COLOR_CERTIFICATE_PATH,
    DEFAULT_CONVENTION_PATH,
    DEFAULT_FORMULA_MANIFEST_PATH,
    DEFAULT_GRAPH_SPEC_PATH,
    apply_affine_loop_map,
    evaluate_assembled_graph_numerator,
    verify_graph_color_assembly_certificate,
)
from .graph_color_registry import build_graph_color_registry, verify_graph_color_registry
from .helicity_kinematics import (
    SpinorPoint,
    helicity_polarization,
    verify_helicity_kinematics_bundle,
)
from .integrand_polynomial import (
    CanonicalDenominatorCoordinates,
    FFPolynomial,
    IntegralExponent,
    contract_formula_polynomials,
    current_formula_master_polynomials,
    divide_by_squarefree_denominators,
    evaluate_scalar_integral_terms,
)
from .stage04i.finite_field import FFOps, KinematicsFactory, Vector


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs" / "integrand_reduction_bridge_5pt.yaml"
DEFAULT_ASSEMBLY_CERTIFICATE_PATH = (
    ROOT / "artifacts/graph-color-assembly/graph_color_assembly_certificate.json"
)
DEFAULT_HELICITY_BUNDLE_PATH = ROOT / "artifacts/helicity-kinematics/bundle.json"
DEFAULT_HELICITY_POINT_PATH = (
    ROOT
    / "artifacts/helicity-kinematics/artifacts/kinematics_point_manifest.json"
)

BRIDGE_ARTIFACT_TYPE = "five_point_graph_summed_unreduced_integral_target"
REGULAR_STATUS = "REGULAR_SCALAR_TARGET_VERIFIED"
BLOCKED_STATUS = "REGULAR_SCALAR_TARGET_VERIFIED_EXTERNAL_BUBBLE_SAFETY_AUDIT_REQUIRED"

TreeData = int | list["TreeData"]
LoopMap = tuple[int, tuple[int, int, int, int, int]]


class IntegrandReductionBridgeError(ValueError):
    """Raised when lineage, routing, or an exact bridge identity fails."""


@dataclass(frozen=True)
class IntegrandReductionBridgeVerification:
    certificate_hash: str
    spec_hash: str
    assembly_certificate_hash: str
    coefficient_hash: str
    ring_id: str
    graph_count: int
    nonzero_color_graphs: int
    regular_graphs: int
    external_bubble_graphs: int
    integral_term_count: int
    nonzero_external_bubble_residues: int
    status: str
    ibp_complete: bool
    gate1_complete: bool


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise IntegrandReductionBridgeError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise IntegrandReductionBridgeError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise IntegrandReductionBridgeError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def validate_integrand_reduction_bridge_spec(
    data: Mapping[str, Any], *, actual_hashes: Mapping[str, str] | None = None
) -> None:
    root = _mapping(data, "IntegrandReductionBridgeSpec")
    _exact_keys(
        root,
        {
            "schema_version",
            "stage_id",
            "upstream",
            "target",
            "dimension_profile",
            "exact_audit",
            "external_bubble_policy",
            "claim_boundary",
        },
        "IntegrandReductionBridgeSpec",
    )
    if root["schema_version"] != 1 or isinstance(root["schema_version"], bool):
        raise IntegrandReductionBridgeError("schema_version must be integer 1")
    if root["stage_id"] != "5pt-coefficient-linked-integrand-reduction-bridge-v1":
        raise IntegrandReductionBridgeError("unexpected bridge stage_id")

    upstream = _mapping(root["upstream"], "upstream")
    _exact_keys(
        upstream,
        {
            "graph_color_assembly_certificate_sha256",
            "graph_color_assembly_spec_sha256",
            "formula_coefficient_sha256",
            "helicity_bundle_sha256",
            "helicity_point_manifest_sha256",
        },
        "upstream",
    )
    if actual_hashes is not None:
        for key, expected in actual_hashes.items():
            if upstream.get(key) != expected:
                raise IntegrandReductionBridgeError(f"stale upstream hash: {key}")

    target = _mapping(root["target"], "target")
    _exact_keys(
        target,
        {
            "emitted_ring_id",
            "canonical_word",
            "supported_ring_architecture",
            "helicity_id",
            "helicities",
            "point_id",
            "reference_offset",
            "integral_notation",
            "scheme_scope",
        },
        "target",
    )
    if target["emitted_ring_id"] != "R_12345" or target["canonical_word"] != [1, 2, 3, 4, 5]:
        raise IntegrandReductionBridgeError("v1 must emit the R_12345 canonical family")
    if target["supported_ring_architecture"] != "all_12_ring_channels_from_assembly":
        raise IntegrandReductionBridgeError("12-ring architecture declaration changed")
    if target["helicity_id"] != "all_plus" or target["helicities"] != [1, 1, 1, 1, 1]:
        raise IntegrandReductionBridgeError("v1 must use the exact all-plus point")
    if target["reference_offset"] != 1:
        raise IntegrandReductionBridgeError("reference_offset must remain 1")
    if target["integral_notation"] != "I(a1,...,a5)=int d^Dloop ell/prod_i Y_i^ai":
        raise IntegrandReductionBridgeError("integral notation changed")
    if target["scheme_scope"] != "fixed_integer_Dloop6_Dspin8_state_count6_not_FDH_or_HV":
        raise IntegrandReductionBridgeError("v1 is a fixed integer-dimension probe, not a scheme interpolation")

    profile = _mapping(root["dimension_profile"], "dimension_profile")
    _exact_keys(profile, {"D_mom_ext", "D_pol_ext", "D_loop", "D_spin"}, "dimension_profile")
    if dict(profile) != {"D_mom_ext": 4, "D_pol_ext": 4, "D_loop": 6, "D_spin": 8}:
        raise IntegrandReductionBridgeError("v1 dimension profile must be (4,4,6,8)")

    audit = _mapping(root["exact_audit"], "exact_audit")
    _exact_keys(
        audit,
        {
            "loop_seeds",
            "require_direct_graph_numerator_match",
            "require_regular_graph_sum_match",
            "require_multi_representative_match",
            "retain_negative_integral_exponents",
        },
        "exact_audit",
    )
    seeds = list(_sequence(audit["loop_seeds"], "exact_audit.loop_seeds"))
    if len(seeds) < 2 or len(set(seeds)) != len(seeds) or any(
        isinstance(seed, bool) or not isinstance(seed, int) for seed in seeds
    ):
        raise IntegrandReductionBridgeError("at least two distinct integer loop seeds are required")
    if any(audit[key] is not True for key in set(audit) - {"loop_seeds"}):
        raise IntegrandReductionBridgeError("every exact bridge audit must remain enabled")

    policy = _mapping(root["external_bubble_policy"], "external_bubble_policy")
    _exact_keys(
        policy,
        {
            "zero_tree_factor",
            "action",
            "residue_grouping",
            "status_if_any_residue_nonzero",
            "required_future_certificate",
        },
        "external_bubble_policy",
    )
    if policy["zero_tree_factor"] != "1/k_i^2 at k_i^2=0":
        raise IntegrandReductionBridgeError("external-bubble singular factor changed")
    if policy["action"] != "retain_formally_never_invert_or_silently_drop":
        raise IntegrandReductionBridgeError("external-bubble retention policy weakened")
    if policy["residue_grouping"] != "ring_channel_and_external_leg":
        raise IntegrandReductionBridgeError("external-bubble residue grouping changed")
    if policy["status_if_any_residue_nonzero"] != BLOCKED_STATUS:
        raise IntegrandReductionBridgeError("external-bubble blocker status changed")

    boundary = _mapping(root["claim_boundary"], "claim_boundary")
    _exact_keys(
        boundary,
        {
            "general_ansatz_complete",
            "external_bubble_prescription_complete",
            "ibp_complete",
            "integration_complete",
            "gate1_complete",
            "scheme_interpolation_complete",
        },
        "claim_boundary",
    )
    if any(boundary.values()):
        raise IntegrandReductionBridgeError("bridge spec cannot promote ansatz, prescription, IBP, integration, or Gate 1")


def _strict_inputs(
    *,
    assembly_certificate_path: str | Path,
    helicity_bundle_path: str | Path,
    helicity_point_path: str | Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    assembly = read_artifact(assembly_certificate_path)
    assembly_verification = verify_graph_color_assembly_certificate(assembly)
    helicity = verify_helicity_kinematics_bundle(helicity_bundle_path)
    point_manifest = read_artifact(helicity_point_path)
    verify_artifact(point_manifest)
    registry = build_graph_color_registry(DEFAULT_GRAPH_SPEC_PATH, convention_path=DEFAULT_CONVENTION_PATH)
    verify_graph_color_registry(registry, DEFAULT_GRAPH_SPEC_PATH, convention_path=DEFAULT_CONVENTION_PATH)
    hashes = {
        "graph_color_assembly_certificate_sha256": assembly["content_hash"],
        "graph_color_assembly_spec_sha256": assembly["spec_hash"],
        "formula_coefficient_sha256": assembly_verification.coefficient_hash,
        "helicity_bundle_sha256": helicity["manifest_hash"],
        "helicity_point_manifest_sha256": point_manifest["content_hash"],
    }
    return assembly, point_manifest, registry, hashes


def load_integrand_reduction_bridge_spec(
    path: str | Path = DEFAULT_SPEC_PATH,
    *,
    assembly_certificate_path: str | Path = DEFAULT_ASSEMBLY_CERTIFICATE_PATH,
    helicity_bundle_path: str | Path = DEFAULT_HELICITY_BUNDLE_PATH,
    helicity_point_path: str | Path = DEFAULT_HELICITY_POINT_PATH,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    if yaml is None:  # pragma: no cover
        raise IntegrandReductionBridgeError("PyYAML is required")
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise IntegrandReductionBridgeError(f"cannot load bridge spec: {exc}") from exc
    if not isinstance(parsed, dict):
        raise IntegrandReductionBridgeError("bridge spec must contain a mapping")
    assembly, point_manifest, registry, hashes = _strict_inputs(
        assembly_certificate_path=assembly_certificate_path,
        helicity_bundle_path=helicity_bundle_path,
        helicity_point_path=helicity_point_path,
    )
    validate_integrand_reduction_bridge_spec(parsed, actual_hashes=hashes)
    return (
        json.loads(canonical_json_bytes(parsed)),
        assembly,
        point_manifest,
        registry,
    )


def integrand_reduction_bridge_spec_hash(data: Mapping[str, Any]) -> str:
    validate_integrand_reduction_bridge_spec(data)
    return canonical_json_hash(dict(data))


def _point_from_payload(payload: Mapping[str, Any]) -> SpinorPoint:
    return SpinorPoint(
        prime=payload["prime"],
        square_root_two=payload["square_root_two"],
        imaginary_unit=payload["imaginary_unit"],
        seed=payload["seed"],
        attempt=payload["attempt"],
        parity_sheet=payload["parity_sheet"],
        lambdas=tuple(tuple(value) for value in payload["lambdas"]),
        tilde_lambdas=tuple(tuple(value) for value in payload["tilde_lambdas"]),
    )


def _tree_leaves(tree: TreeData) -> tuple[int, ...]:
    if isinstance(tree, int):
        return (tree,)
    if not isinstance(tree, list) or len(tree) != 2:
        raise IntegrandReductionBridgeError("malformed canonical tree")
    return _tree_leaves(tree[0]) + _tree_leaves(tree[1])


def _cyclic_rotations(word: tuple[int, ...]) -> set[tuple[int, ...]]:
    return {word[index:] + word[:index] for index in range(len(word))}


def _rebuild_ring_coefficient(
    descendant_terms: Sequence[Mapping[str, Any]], target_word: tuple[int, ...]
) -> tuple[int, int]:
    forward = _cyclic_rotations(target_word)
    reverse = _cyclic_rotations(tuple(reversed(target_word)))
    coefficient = 0
    representations = 0
    for term in descendant_terms:
        word = tuple(term["word"])
        if word in forward:
            coefficient += term["coefficient"]
            representations += 1
        elif word in reverse:
            coefficient -= term["coefficient"]  # (-1)^5 ring reversal
            representations += 1
    return coefficient, representations


def _route_candidates(cycle: Sequence[TreeData], target_word: tuple[int, ...]) -> tuple[LoopMap, ...]:
    corner_sets = [set(_tree_leaves(tree)) for tree in cycle]
    sizes = [len(labels) for labels in corner_sets]
    candidates: set[LoopMap] = set()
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
            candidates.add((orientation, tuple(shifts)))  # type: ignore[arg-type]
    return tuple(sorted(candidates, key=lambda item: (item[0] != 1, item[1])))


def _loop_map_payload(loop_map: LoopMap) -> dict[str, Any]:
    orientation, shifts = loop_map
    terms = ["ell_shared" if orientation == 1 else "-ell_shared"]
    terms.extend(
        f"{coefficient:+d}*k{label}"
        for label, coefficient in enumerate(shifts, start=1)
        if coefficient
    )
    return {
        "loop_orientation": orientation,
        "external_shift_coefficients": list(shifts),
        "expression": "".join(terms),
    }


def _loop_denominator_map(
    cycle: Sequence[TreeData],
    loop_map: LoopMap,
    coordinates: CanonicalDenominatorCoordinates,
    momenta: Sequence[Vector],
) -> tuple[dict[str, Any], ...]:
    orientation, shifts = loop_map
    running = coordinates.ops.lincomb(
        (coefficient, momentum)
        for coefficient, momentum in zip(shifts, momenta)
        if coefficient
    )
    route_shifts = [running]
    for tree in cycle[:-1]:
        corner = coordinates.ops.add(*(momenta[label - 1] for label in _tree_leaves(tree)))
        running = coordinates.ops.add(running, corner)
        route_shifts.append(running)
    variables = coordinates.variables
    mapped = []
    core_length = len(cycle)
    for route_position, shift in enumerate(route_shifts):
        polynomial = coordinates.route_square(shift, orientation=orientation)
        matches = [index for index, variable in enumerate(variables) if polynomial == variable]
        if len(matches) != 1:
            raise IntegrandReductionBridgeError("a channel graph loop edge left the canonical Y family")
        edge_index = core_length - 1 if route_position == 0 else route_position - 1
        mapped.append(
            {
                "edge_id": f"eL{edge_index}",
                "target_denominator": f"Y{matches[0] + 1}",
                "target_index": matches[0],
            }
        )
    if len({record["target_index"] for record in mapped}) != core_length:
        raise IntegrandReductionBridgeError("loop propagators did not map injectively to Y1,...,Y5")
    return tuple(sorted(mapped, key=lambda record: record["edge_id"]))


_MOMENTUM_LABEL = re.compile(r"k([1-5])")


def _tree_propagators(
    graph: Mapping[str, Any], momenta: Sequence[Vector], ops: FFOps
) -> tuple[dict[str, Any], ...]:
    records = []
    for propagator in graph["propagators"]:
        if propagator["kind"] != "tree":
            continue
        labels = tuple(int(value) for value in _MOMENTUM_LABEL.findall(propagator["momentum"]))
        if not labels or len(set(labels)) != len(labels):
            raise IntegrandReductionBridgeError("cannot parse a tree-propagator momentum")
        momentum = ops.add(*(momenta[label - 1] for label in labels))
        value = ops.dot(momentum, momentum)
        records.append(
            {
                "edge_id": propagator["edge_id"],
                "momentum": propagator["momentum"],
                "denominator": propagator["denominator"],
                "leaf_set": list(labels),
                "value_mod_prime": value,
                "on_shell_zero": value == 0,
            }
        )
    return tuple(records)


def _fraction_mod(text: str, prime: int) -> int:
    if "/" not in text:
        return int(text) % prime
    numerator, denominator = text.split("/", 1)
    return int(numerator) * pow(int(denominator), -1, prime) % prime


def _add_terms(
    target: dict[IntegralExponent, int], source: Mapping[IntegralExponent, int], prime: int
) -> None:
    for exponent, coefficient in source.items():
        value = (target.get(exponent, 0) + coefficient) % prime
        if value:
            target[exponent] = value
        else:
            target.pop(exponent, None)


def _serialize_raw_terms(terms: Mapping[IntegralExponent, int]) -> list[dict[str, Any]]:
    return [
        {"powers_a1_to_a5": list(exponent), "coefficient_mod_prime": coefficient}
        for exponent, coefficient in sorted(terms.items())
    ]


def _classify_integral_exponent(
    exponent: IntegralExponent,
    coordinates: CanonicalDenominatorCoordinates,
) -> tuple[str, bool]:
    positive = [index for index, power in enumerate(exponent) if power > 0]
    count = len(positive)
    if count == 5:
        return "pentagon", False
    if count == 4:
        return "box", False
    if count == 3:
        return "triangle", False
    if count == 2:
        difference = coordinates.ops.sub(
            coordinates.prefixes[positive[1]], coordinates.prefixes[positive[0]]
        )
        if coordinates.ops.dot(difference, difference) == 0:
            return "external_bubble", True
        return "massive_bubble", False
    if count == 1:
        return "tadpole", True
    return "polynomial_no_loop_denominator", True


def _serialize_classified_terms(
    terms: Mapping[IntegralExponent, int],
    coordinates: CanonicalDenominatorCoordinates,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    payload = []
    counts: Counter[str] = Counter()
    for exponent, coefficient in sorted(terms.items()):
        topology, scaleless = _classify_integral_exponent(exponent, coordinates)
        counts[topology] += 1
        payload.append(
            {
                "powers_a1_to_a5": list(exponent),
                "coefficient_mod_prime": coefficient,
                "topology": topology,
                "scaleless_by_power_counting": scaleless,
                "retained_without_ibp_or_integration": True,
            }
        )
    return payload, dict(sorted(counts.items()))


def _linear_form_data(polynomial: FFPolynomial) -> tuple[int, tuple[int, ...]]:
    constant = 0
    coefficients = [0] * 5
    for exponent, coefficient in polynomial.terms:
        degree = sum(exponent)
        if degree == 0:
            constant = coefficient
        elif degree == 1:
            index = exponent.index(1)
            coefficients[index] = coefficient
        else:
            raise IntegrandReductionBridgeError("safety-ideal generators must be affine linear")
    return constant, tuple(coefficients)


def _solve_dense_mod(matrix: Sequence[Sequence[int]], target: Sequence[int], prime: int) -> tuple[int, ...]:
    size = len(matrix)
    if size == 0 or len(target) != size or any(len(row) != size for row in matrix):
        raise IntegrandReductionBridgeError("safety-ideal solve requires a square matrix")
    work = [[value % prime for value in row] + [rhs % prime] for row, rhs in zip(matrix, target)]
    for column in range(size):
        pivot = next((row for row in range(column, size) if work[row][column]), None)
        if pivot is None:
            raise IntegrandReductionBridgeError("singular safety-ideal pivot")
        work[column], work[pivot] = work[pivot], work[column]
        inverse = pow(work[column][column], -1, prime)
        work[column] = [value * inverse % prime for value in work[column]]
        for row in range(size):
            if row == column:
                continue
            factor = work[row][column]
            work[row] = [
                (value - factor * pivot_value) % prime
                for value, pivot_value in zip(work[row], work[column])
            ]
    return tuple(row[-1] for row in work)


def _linear_ideal_remainder(
    polynomial: FFPolynomial, generators: Sequence[FFPolynomial]
) -> tuple[FFPolynomial, tuple[int, ...]]:
    """Restrict a polynomial to the common zero locus of independent linear forms."""

    if not generators:
        raise IntegrandReductionBridgeError("at least one safety-ideal generator is required")
    prime = polynomial.prime
    forms = [_linear_form_data(generator) for generator in generators]
    rank = len(forms)
    pivot_columns = next(
        (
            columns
            for columns in itertools.combinations(range(5), rank)
            if _matrix_determinant_nonzero(
                [[forms[row][1][column] for column in columns] for row in range(rank)],
                prime,
            )
        ),
        None,
    )
    if pivot_columns is None:
        raise IntegrandReductionBridgeError("safety-ideal generators are not independent")
    nonpivots = tuple(index for index in range(5) if index not in pivot_columns)
    pivot_matrix = [[forms[row][1][column] for column in pivot_columns] for row in range(rank)]
    substitutions = list(FFPolynomial.variable(prime, index) for index in range(5))
    constant_solution = _solve_dense_mod(pivot_matrix, [(-form[0]) % prime for form in forms], prime)
    pivot_polynomials = [FFPolynomial.constant(prime, value) for value in constant_solution]
    for nonpivot in nonpivots:
        solution = _solve_dense_mod(
            pivot_matrix,
            [(-form[1][nonpivot]) % prime for form in forms],
            prime,
        )
        variable = FFPolynomial.variable(prime, nonpivot)
        pivot_polynomials = [
            current + variable.scale(coefficient)
            for current, coefficient in zip(pivot_polynomials, solution)
        ]
    for column, replacement in zip(pivot_columns, pivot_polynomials):
        substitutions[column] = replacement
    remainder = FFPolynomial.zero(prime)
    for exponent, coefficient in polynomial.terms:
        term = FFPolynomial.constant(prime, coefficient)
        for replacement, power in zip(substitutions, exponent):
            term = term * replacement.power(power)
        remainder = remainder + term
    return remainder, tuple(pivot_columns)


def _matrix_determinant_nonzero(matrix: Sequence[Sequence[int]], prime: int) -> bool:
    size = len(matrix)
    work = [[value % prime for value in row] for row in matrix]
    for column in range(size):
        pivot = next((row for row in range(column, size) if work[row][column]), None)
        if pivot is None:
            return False
        work[column], work[pivot] = work[pivot], work[column]
        inverse = pow(work[column][column], -1, prime)
        for row in range(column + 1, size):
            factor = work[row][column] * inverse % prime
            for entry in range(column, size):
                work[row][entry] = (work[row][entry] - factor * work[column][entry]) % prime
    return True


def _make_loop_sample(ops8: FFOps, coordinates: CanonicalDenominatorCoordinates, seed: int) -> tuple[Vector, int]:
    for attempt in range(1, 257):
        loop6 = KinematicsFactory(FFOps(ops8.prime, 6), seed=seed + attempt - 1).random_vector()
        loop8 = tuple(loop6) + (0, 0)
        if all(coordinates.denominator_values(loop8)):
            return loop8, attempt
    raise IntegrandReductionBridgeError("could not construct a nonzero-denominator loop sample")


def _build_payload(
    spec: Mapping[str, Any],
    assembly: Mapping[str, Any],
    point_manifest: Mapping[str, Any],
    registry: Mapping[str, Any],
) -> dict[str, Any]:
    target_spec = spec["target"]
    point_payload = next(
        (
            point
            for point in point_manifest["payload"]["points"]
            if point["point_id"] == target_spec["point_id"]
        ),
        None,
    )
    if point_payload is None:
        raise IntegrandReductionBridgeError("selected exact helicity point is absent")
    point = _point_from_payload(point_payload)
    profile = spec["dimension_profile"]
    prime = point.prime
    ops = FFOps(prime, profile["D_spin"])

    def embed_external(vector: Vector) -> Vector:
        return tuple(vector) + (0,) * (profile["D_spin"] - profile["D_mom_ext"])

    momenta = tuple(embed_external(momentum) for momentum in point.momenta)
    polarizations = tuple(
        embed_external(
            helicity_polarization(
                point,
                leg,
                target_spec["helicities"][leg],
                (leg + target_spec["reference_offset"]) % 5,
            )
        )
        for leg in range(5)
    )
    coordinates = CanonicalDenominatorCoordinates(
        ops, momenta, canonical_word=tuple(label - 1 for label in target_spec["canonical_word"])
    )
    evaluator = FormulaPrimitiveEvaluator(ops, state_count=profile["D_spin"] - 2)
    static = assembly["payload"]["static_assembly"]
    graph_by_id = {graph["graph_id"]: graph for graph in static["graphs"]}
    registry_by_id = {graph["graph_id"]: graph for graph in registry["graphs"]}
    ring_channel = next(
        channel for channel in static["ring_channels"] if channel["ring_id"] == target_spec["emitted_ring_id"]
    )
    color_coefficients = {
        contribution["graph_id"]: contribution["color_coefficient"]
        for contribution in ring_channel["contributions"]
    }
    coefficient_mod = {
        record["name"]: record["numerator"] * pow(record["denominator"], -1, prime) % prime
        for record in static["coefficient_records"]
    }
    target_word = tuple(target_spec["canonical_word"])
    master_cache: dict[tuple[tuple[int, ...], LoopMap], FFPolynomial] = {}

    def master_polynomial(word: tuple[int, ...], loop_map: LoopMap) -> FFPolynomial:
        key = (word, loop_map)
        if key not in master_cache:
            shift = ops.lincomb(
                (coefficient, momentum)
                for coefficient, momentum in zip(loop_map[1], momenta)
                if coefficient
            )
            columns = current_formula_master_polynomials(
                evaluator,
                coordinates,
                tuple(momenta[label - 1] for label in word),
                tuple(polarizations[label - 1] for label in word),
                loop_shift=shift,
                loop_orientation=loop_map[0],
            )
            master_cache[key] = contract_formula_polynomials(columns, coefficient_mod)
        return master_cache[key]

    regular_total: dict[IntegralExponent, int] = {}
    external_residues: dict[int, dict[IntegralExponent, int]] = {leg: {} for leg in range(1, 6)}
    external_weighted_numerators = {
        leg: FFPolynomial.zero(prime) for leg in range(1, 6)
    }
    external_graph_ids: dict[int, list[str]] = {leg: [] for leg in range(1, 6)}
    graph_payloads = []
    nonzero_graph_polynomials: dict[str, FFPolynomial] = {}
    primary_maps: dict[str, LoopMap] = {}
    denominator_indices: dict[str, tuple[int, ...]] = {}
    regular_prefactors: dict[str, int] = {}

    for graph_id in sorted(graph_by_id):
        graph = graph_by_id[graph_id]
        registry_graph = registry_by_id[graph_id]
        cycle = registry_graph["canonical_cycle"]
        color_coefficient = color_coefficients.get(graph_id, 0)
        rebuilt_color, representation_count = _rebuild_ring_coefficient(
            graph["descendant_master_terms"], target_word
        )
        if rebuilt_color != color_coefficient:
            raise IntegrandReductionBridgeError("ring coefficient did not rebuild from free-Lie words")
        tree_propagators = _tree_propagators(graph, momenta, ops)
        loop_edges = [propagator for propagator in graph["propagators"] if propagator["kind"] == "loop"]
        core_length = len(loop_edges)
        zero_tree = [record for record in tree_propagators if record["on_shell_zero"]]
        if core_length == 1:
            scaleless_graph_class = "tadpole"
        elif core_length == 2 and zero_tree:
            scaleless_graph_class = "external_leg_bubble"
        else:
            scaleless_graph_class = "none_preclassified"
        routes = _route_candidates(cycle, target_word) if color_coefficient else ()
        if color_coefficient and not routes:
            raise IntegrandReductionBridgeError("a nonzero ring graph has no canonical channel routing")
        record: dict[str, Any] = {
            "graph_id": graph_id,
            "assembly_hash": graph["assembly_hash"],
            "color_projection_coefficient": color_coefficient,
            "color_coefficient_rebuilt_from_descendants": rebuilt_color,
            "dihedral_descendant_representation_count": representation_count,
            "one_over_S_g": graph["symmetry_factor"],
            "automorphism_order": graph["automorphism_order"],
            "loop_core_length": core_length,
            "canonical_cycle": cycle,
            "canonical_graph_loop_routing": {
                "loop_symbol": "ell_1",
                "propagators": loop_edges,
            },
            "tree_propagators": list(tree_propagators),
            "target_route_candidates": [_loop_map_payload(route) for route in routes],
            "scaleless_graph_class": scaleless_graph_class,
        }
        if not color_coefficient:
            record["target_status"] = "RETAINED_ZERO_COLOR_PROJECTION"
            record["numerator_transcription"] = "not_required_for_zero_channel_coefficient"
            graph_payloads.append(record)
            continue

        primary = routes[0]
        primary_maps[graph_id] = primary
        mapped_loop_edges = _loop_denominator_map(cycle, primary, coordinates, momenta)
        indices = tuple(sorted(item["target_index"] for item in mapped_loop_edges))
        denominator_indices[graph_id] = indices
        polynomial = FFPolynomial.zero(prime)
        for descendant in graph["descendant_master_terms"]:
            polynomial = polynomial + master_polynomial(tuple(descendant["word"]), primary).scale(
                descendant["coefficient"]
            )
        nonzero_graph_polynomials[graph_id] = polynomial
        record["primary_target_route"] = _loop_map_payload(primary)
        record["loop_denominator_map"] = list(mapped_loop_edges)
        record["numerator_polynomial"] = {
            "degree": polynomial.degree,
            "term_count": polynomial.term_count,
            "terms": polynomial.to_payload(),
            "polynomial_hash": canonical_json_hash(polynomial.to_payload()),
            "construction": "stored free-Lie descendant words contracted with solved 72-column coefficients",
        }
        symmetry = _fraction_mod(graph["symmetry_factor"], prime)
        nonzero_tree_product = 1
        for tree in tree_propagators:
            if tree["value_mod_prime"]:
                nonzero_tree_product = nonzero_tree_product * tree["value_mod_prime"] % prime
        prefactor_before_zero = (
            color_coefficient * symmetry * pow(nonzero_tree_product, -1, prime)
        ) % prime
        scalar_terms = divide_by_squarefree_denominators(
            polynomial, indices, prefactor=prefactor_before_zero
        )
        if zero_tree:
            if core_length != 2 or len(zero_tree) != 1 or len(zero_tree[0]["leaf_set"]) != 4:
                raise IntegrandReductionBridgeError("unexpected on-shell-zero tree propagator")
            external_leg = next(label for label in range(1, 6) if label not in zero_tree[0]["leaf_set"])
            external_graph_ids[external_leg].append(graph_id)
            external_weighted_numerators[external_leg] = (
                external_weighted_numerators[external_leg]
                + polynomial.scale(prefactor_before_zero)
            )
            _add_terms(external_residues[external_leg], scalar_terms, prime)
            record["target_status"] = "RETAINED_EXTERNAL_BUBBLE_REQUIRES_OFFSHELL_REGULATOR"
            record["unresolved_zero_tree_factor"] = {
                "external_leg": external_leg,
                "factor": f"1/k{external_leg}^2",
                "edge_id": zero_tree[0]["edge_id"],
                "no_modular_inverse_was_taken": True,
            }
            record["formal_residue_scalar_terms"] = _serialize_raw_terms(scalar_terms)
        else:
            regular_prefactors[graph_id] = prefactor_before_zero
            _add_terms(regular_total, scalar_terms, prime)
            record["target_status"] = "INCLUDED_REGULAR_SCALAR_TARGET"
            record["scalar_integral_terms"] = _serialize_raw_terms(scalar_terms)
        graph_payloads.append(record)

    if len(graph_payloads) != 297 or len(nonzero_graph_polynomials) != 56:
        raise IntegrandReductionBridgeError("graph accounting changed")
    if sum(len(graphs) for graphs in external_graph_ids.values()) != 25:
        raise IntegrandReductionBridgeError("external-leg bubble graph accounting changed")
    regular_graph_count = len(regular_prefactors)
    if regular_graph_count != 31:
        raise IntegrandReductionBridgeError("regular channel graph accounting changed")

    classified_terms, topology_counts = _serialize_classified_terms(regular_total, coordinates)
    residue_payload = []
    for external_leg in range(1, 6):
        terms = external_residues[external_leg]
        before_index = external_leg - 1
        after_index = external_leg % 5
        expected_pair = tuple(sorted((before_index, after_index)))
        if any(
            denominator_indices[graph_id] != expected_pair
            for graph_id in external_graph_ids[external_leg]
        ):
            raise IntegrandReductionBridgeError(
                "external-bubble loop family did not map to adjacent Y denominators"
            )
        rebuilt_terms = divide_by_squarefree_denominators(
            external_weighted_numerators[external_leg], expected_pair
        )
        if rebuilt_terms != terms:
            raise IntegrandReductionBridgeError(
                "external-bubble residue did not aggregate at numerator level"
            )
        prefix = coordinates.prefixes[before_index]
        safety_generators = (
            coordinates.route_square(prefix),
            coordinates.route_dot(momenta[external_leg - 1], prefix),
            coordinates.route_dot(polarizations[external_leg - 1], prefix),
        )
        aggregate_remainder, pivot_columns = _linear_ideal_remainder(
            external_weighted_numerators[external_leg], safety_generators
        )
        individual_membership = []
        for graph_id in external_graph_ids[external_leg]:
            graph_remainder, _ = _linear_ideal_remainder(
                nonzero_graph_polynomials[graph_id], safety_generators
            )
            individual_membership.append(
                {
                    "graph_id": graph_id,
                    "in_safety_ideal": not graph_remainder.terms,
                    "remainder_hash": canonical_json_hash(graph_remainder.to_payload()),
                }
            )
        residue_payload.append(
            {
                "ring_id": target_spec["emitted_ring_id"],
                "external_leg": external_leg,
                "unresolved_factor": f"1/k{external_leg}^2",
                "graph_ids": external_graph_ids[external_leg],
                "graph_count": len(external_graph_ids[external_leg]),
                "residue_is_exact_zero": not terms,
                "formal_scalar_terms": _serialize_raw_terms(terms),
                "residue_hash": canonical_json_hash(_serialize_raw_terms(terms)),
                "common_loop_denominator_indices": list(expected_pair),
                "common_loop_routing": _loop_map_payload(
                    (
                        1,
                        tuple(
                            1 if label < external_leg else 0
                            for label in range(1, 6)
                        ),
                    )
                ),
                "weighted_numerator_polynomial": {
                    "degree": external_weighted_numerators[external_leg].degree,
                    "term_count": external_weighted_numerators[external_leg].term_count,
                    "terms": external_weighted_numerators[external_leg].to_payload(),
                    "polynomial_hash": canonical_json_hash(
                        external_weighted_numerators[external_leg].to_payload()
                    ),
                },
                "safety_ideal_diagnostic": {
                    "generators": {
                        "loop_square": safety_generators[0].to_payload(),
                        "loop_dot_external_momentum": safety_generators[1].to_payload(),
                        "loop_dot_external_polarization": safety_generators[2].to_payload(),
                    },
                    "elimination_pivot_Y_indices": list(pivot_columns),
                    "summed_numerator_in_linear_safety_ideal": not aggregate_remainder.terms,
                    "summed_remainder": aggregate_remainder.to_payload(),
                    "summed_remainder_hash": canonical_json_hash(
                        aggregate_remainder.to_payload()
                    ),
                    "individual_graph_membership": individual_membership,
                    "individual_graphs_in_ideal": sum(
                        record["in_safety_ideal"] for record in individual_membership
                    ),
                    "claim_boundary": (
                        "membership in this linear ideal is diagnostic only; tensor integration/current "
                        "conservation or an off-shell/LSZ certificate is still required"
                    ),
                },
            }
        )
    nonzero_residues = [record for record in residue_payload if not record["residue_is_exact_zero"]]

    sample_payloads = []
    for seed in spec["exact_audit"]["loop_seeds"]:
        loop, attempt = _make_loop_sample(ops, coordinates, seed)
        y_values = coordinates.denominator_values(loop)
        numerator_checks = 0
        multi_representative_checks = 0
        direct_regular_sum = 0
        signatures = []
        for graph_id, polynomial in sorted(nonzero_graph_polynomials.items()):
            loop_map = primary_maps[graph_id]
            direct_numerator = evaluate_assembled_graph_numerator(
                assembly,
                graph_id,
                prime=prime,
                momenta=momenta,
                polarizations=polarizations,
                shared_loop=loop,
                loop_map=loop_map,
            )
            polynomial_value = polynomial.evaluate(y_values)
            if direct_numerator != polynomial_value:
                raise IntegrandReductionBridgeError("direct graph numerator disagrees with Y polynomial")
            numerator_checks += 1
            graph_record = graph_by_id[graph_id]
            routes = _route_candidates(registry_by_id[graph_id]["canonical_cycle"], target_word)
            for alternative in routes[1:]:
                alternative_value = evaluate_assembled_graph_numerator(
                    assembly,
                    graph_id,
                    prime=prime,
                    momenta=momenta,
                    polarizations=polarizations,
                    shared_loop=loop,
                    loop_map=alternative,
                )
                if alternative_value != direct_numerator:
                    raise IntegrandReductionBridgeError("multi-representative bubble routing mismatch")
                multi_representative_checks += 1
            if graph_id in regular_prefactors:
                loop_product = 1
                for index in denominator_indices[graph_id]:
                    loop_product = loop_product * y_values[index] % prime
                direct_regular_sum = (
                    direct_regular_sum
                    + regular_prefactors[graph_id] * direct_numerator * pow(loop_product, -1, prime)
                ) % prime
            signatures.append([graph_id, direct_numerator])
        polynomial_regular_sum = evaluate_scalar_integral_terms(prime, regular_total, y_values)
        if direct_regular_sum != polynomial_regular_sum:
            raise IntegrandReductionBridgeError("direct regular graph sum disagrees with scalar-integral target")
        residue_values = [
            evaluate_scalar_integral_terms(prime, external_residues[leg], y_values)
            for leg in range(1, 6)
        ]
        sample_payloads.append(
            {
                "seed": seed,
                "attempt": attempt,
                "loop": list(loop),
                "Y1_to_Y5": list(y_values),
                "direct_graph_numerator_checks": numerator_checks,
                "multi_representative_checks": multi_representative_checks,
                "direct_regular_graph_sum": direct_regular_sum,
                "scalar_target_evaluation": polynomial_regular_sum,
                "external_bubble_residue_evaluations_by_leg": residue_values,
                "signature_hash": canonical_json_hash(signatures),
                "passed": True,
            }
        )

    status = BLOCKED_STATUS if nonzero_residues else REGULAR_STATUS
    witness = None
    if nonzero_residues:
        first = nonzero_residues[0]
        witness = {
            "ring_id": first["ring_id"],
            "external_leg": first["external_leg"],
            "unresolved_factor": first["unresolved_factor"],
            "graph_id": first["graph_ids"][0],
            "first_nonzero_scalar_term": first["formal_scalar_terms"][0],
            "first_nonzero_safety_remainder_term": first["safety_ideal_diagnostic"][
                "summed_remainder"
            ][0],
            "reason": (
                "the exact summed on-shell residue is pointwise nonzero; this only rules out "
                "pointwise cancellation and requires a separate safety-ideal/tensor-reduction "
                "or off-shell/LSZ prescription certificate before 1/k_i^2 is removed"
            ),
        }

    return {
        "schema_version": 1,
        "status": status,
        "stage_id": spec["stage_id"],
        "spec_hash": canonical_json_hash(dict(spec)),
        "lineage": {
            "graph_color_assembly_certificate_sha256": assembly["content_hash"],
            "graph_color_assembly_spec_sha256": assembly["spec_hash"],
            "formula_coefficient_sha256": static["coefficient_hash"],
            "formula_basis_sha256": static["formula_basis_hash"],
            "helicity_point_manifest_sha256": point_manifest["content_hash"],
            "assembly_graph_manifest_sha256": static["graph_assembly_manifest_hash"],
            "ring_channel_sha256": ring_channel["channel_hash"],
        },
        "target": {
            "ring_id": target_spec["emitted_ring_id"],
            "canonical_word": target_spec["canonical_word"],
            "helicity_id": target_spec["helicity_id"],
            "helicities": target_spec["helicities"],
            "point_id": point.point_id,
            "prime": prime,
            "dimension_profile": dict(profile),
            "state_count_Dspin_minus_2": profile["D_spin"] - 2,
            "scheme_scope": target_spec["scheme_scope"],
            "kinematic_substitution": {
                "field": f"GF({prime})",
                "D_loop": profile["D_loop"],
                "adjacent_invariants": {
                    f"s{left}{right}": ops.dot(
                        ops.add(momenta[left - 1], momenta[right - 1]),
                        ops.add(momenta[left - 1], momenta[right - 1]),
                    )
                    for left, right in ((1, 2), (2, 3), (3, 4), (4, 5), (5, 1))
                },
                "coefficient_domain": "canonical residues modulo prime",
            },
            "reference_offset": target_spec["reference_offset"],
            "integral_notation": target_spec["integral_notation"],
        },
        "graph_accounting": {
            "all_registry_graphs": 297,
            "nonzero_color_projection_graphs": len(nonzero_graph_polynomials),
            "regular_numeric_graphs": regular_graph_count,
            "external_leg_bubble_graphs": sum(len(value) for value in external_graph_ids.values()),
            "zero_color_projection_graphs": 297 - len(nonzero_graph_polynomials),
            "tadpole_graphs_retained": sum(record["scaleless_graph_class"] == "tadpole" for record in graph_payloads),
            "graphs": graph_payloads,
            "graph_manifest_hash": canonical_json_hash(graph_payloads),
        },
        "regular_unreduced_scalar_target": {
            "terms": classified_terms,
            "term_count": len(classified_terms),
            "topology_counts": topology_counts,
            "negative_exponent_term_count": sum(
                any(power < 0 for power in term["powers_a1_to_a5"]) for term in classified_terms
            ),
            "scaleless_terms_retained": sum(term["scaleless_by_power_counting"] for term in classified_terms),
            "target_hash": canonical_json_hash(classified_terms),
            "ibp_applied": False,
            "integration_applied": False,
        },
        "external_leg_bubble_residues": {
            "families": residue_payload,
            "nonzero_family_count": len(nonzero_residues),
            "all_residues_exact_zero": not nonzero_residues,
            "summed_numerators_in_linear_safety_ideal": sum(
                family["safety_ideal_diagnostic"][
                    "summed_numerator_in_linear_safety_ideal"
                ]
                for family in residue_payload
            ),
            "summed_numerators_outside_linear_safety_ideal": sum(
                not family["safety_ideal_diagnostic"][
                    "summed_numerator_in_linear_safety_ideal"
                ]
                for family in residue_payload
            ),
            "minimal_blocking_witness": witness,
            "prescription_status": (
                "REQUIRES_SAFETY_IDEAL_AND_TENSOR_REDUCTION_OR_OFFSHELL_LSZ_CERTIFICATE"
                if nonzero_residues
                else "SUMMED_ONSHELL_RESIDUES_CANCELLED"
            ),
        },
        "exact_cross_checks": {
            "samples": sample_payloads,
            "sample_count": len(sample_payloads),
            "all_passed": True,
            "direct_graph_numerator_checks": sum(sample["direct_graph_numerator_checks"] for sample in sample_payloads),
            "direct_regular_graph_sum_checks": len(sample_payloads),
            "multi_representative_checks": sum(sample["multi_representative_checks"] for sample in sample_payloads),
            "master_polynomial_cache_entries": len(master_cache),
        },
        "claim_boundary": {
            "formula_shaped_ansatz_only": True,
            "general_ansatz_complete": False,
            "external_bubble_prescription_complete": False,
            "ibp_complete": False,
            "integration_complete": False,
            "helicity_amplitude_benchmark_complete": False,
            "gate1_complete": False,
            "scheme_interpolation_complete": False,
        },
    }


@functools.lru_cache(maxsize=2)
def _cached_payload(
    spec_json: str, assembly_json: str, point_json: str, registry_json: str
) -> str:
    payload = _build_payload(
        json.loads(spec_json),
        json.loads(assembly_json),
        json.loads(point_json),
        json.loads(registry_json),
    )
    return canonical_json_bytes(payload).decode("utf-8")


def build_integrand_reduction_bridge_certificate(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> dict[str, Any]:
    spec, assembly, point_manifest, registry = load_integrand_reduction_bridge_spec(
        spec_path, **kwargs
    )
    payload = json.loads(
        _cached_payload(
            canonical_json_bytes(spec).decode("utf-8"),
            canonical_json_bytes(assembly).decode("utf-8"),
            canonical_json_bytes(point_manifest).decode("utf-8"),
            canonical_json_bytes(registry).decode("utf-8"),
        )
    )
    helicity_bundle = read_artifact(kwargs.get("helicity_bundle_path", DEFAULT_HELICITY_BUNDLE_PATH))
    return make_artifact(
        artifact_type=BRIDGE_ARTIFACT_TYPE,
        spec_hash=canonical_json_hash(spec),
        payload=payload,
        upstream_hashes=[assembly["content_hash"], helicity_bundle["content_hash"]],
    )


def write_integrand_reduction_bridge_certificate(
    path: str | Path, spec_path: str | Path = DEFAULT_SPEC_PATH, **kwargs: Any
) -> Path:
    return write_artifact(path, build_integrand_reduction_bridge_certificate(spec_path, **kwargs))


def verify_integrand_reduction_bridge_certificate(
    certificate: Mapping[str, Any],
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> IntegrandReductionBridgeVerification:
    verify_artifact(certificate)
    if certificate["artifact_type"] != BRIDGE_ARTIFACT_TYPE:
        raise IntegrandReductionBridgeError("wrong bridge artifact type")
    boundary = certificate["payload"]["claim_boundary"]
    if any(
        boundary[key]
        for key in (
            "general_ansatz_complete",
            "external_bubble_prescription_complete",
            "ibp_complete",
            "integration_complete",
            "helicity_amplitude_benchmark_complete",
            "gate1_complete",
            "scheme_interpolation_complete",
        )
    ):
        raise IntegrandReductionBridgeError("bridge certificate crossed its claim boundary")
    expected = build_integrand_reduction_bridge_certificate(spec_path, **kwargs)
    if canonical_json_bytes(dict(certificate)) != canonical_json_bytes(expected):
        raise IntegrandReductionBridgeError("bridge certificate differs from strict regeneration")
    payload = certificate["payload"]
    accounting = payload["graph_accounting"]
    target = payload["regular_unreduced_scalar_target"]
    residues = payload["external_leg_bubble_residues"]
    return IntegrandReductionBridgeVerification(
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        assembly_certificate_hash=payload["lineage"]["graph_color_assembly_certificate_sha256"],
        coefficient_hash=payload["lineage"]["formula_coefficient_sha256"],
        ring_id=payload["target"]["ring_id"],
        graph_count=accounting["all_registry_graphs"],
        nonzero_color_graphs=accounting["nonzero_color_projection_graphs"],
        regular_graphs=accounting["regular_numeric_graphs"],
        external_bubble_graphs=accounting["external_leg_bubble_graphs"],
        integral_term_count=target["term_count"],
        nonzero_external_bubble_residues=residues["nonzero_family_count"],
        status=payload["status"],
        ibp_complete=payload["claim_boundary"]["ibp_complete"],
        gate1_complete=payload["claim_boundary"]["gate1_complete"],
    )


__all__ = [
    "BLOCKED_STATUS",
    "BRIDGE_ARTIFACT_TYPE",
    "DEFAULT_ASSEMBLY_CERTIFICATE_PATH",
    "DEFAULT_HELICITY_BUNDLE_PATH",
    "DEFAULT_HELICITY_POINT_PATH",
    "DEFAULT_SPEC_PATH",
    "IntegrandReductionBridgeError",
    "IntegrandReductionBridgeVerification",
    "build_integrand_reduction_bridge_certificate",
    "integrand_reduction_bridge_spec_hash",
    "load_integrand_reduction_bridge_spec",
    "validate_integrand_reduction_bridge_spec",
    "verify_integrand_reduction_bridge_certificate",
    "write_integrand_reduction_bridge_certificate",
]
