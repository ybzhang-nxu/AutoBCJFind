"""Exact affine ``u=D_spin-2`` family for the five-point integrand.

This stage keeps external momenta and helicity polarizations four-dimensional,
leaves ``D_loop`` symbolic in the adjacent inverse propagators ``Y1,...,Y5``,
and passes the trace state count explicitly to the formula primitives.  It
constructs every nonzero-color graph numerator at ``u=0,1`` and represents
each coefficient as ``c0+c1*u`` over the certified prime field.

Two unseen state counts are recomputed directly, coefficient by coefficient.
External-leg bubbles remain formal residues and no IBP or integration occurs.
The module deliberately has no dependency on any known one-loop amplitude.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import functools
import hashlib
import inspect
import json
import os
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None

from . import integrand_reduction_bridge as _fixed_bridge
from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
    write_artifact,
)
from .current_formula import (
    CURRENT_FORMULA_COLUMN_NAMES,
    FormulaPrimitiveEvaluator,
)
from .graph_color_assembly import (
    DEFAULT_COLOR_CERTIFICATE_PATH,
    DEFAULT_CONVENTION_PATH,
    DEFAULT_FORMULA_MANIFEST_PATH,
    DEFAULT_GRAPH_SPEC_PATH,
    verify_graph_color_assembly_certificate,
)
from .graph_color_registry import build_graph_color_registry, verify_graph_color_registry
from .helicity_kinematics import helicity_polarization, verify_helicity_kinematics_bundle
from .integrand_polynomial import (
    CanonicalDenominatorCoordinates,
    FFPolynomial,
    IntegralExponent,
    contract_formula_polynomials,
    current_formula_master_polynomials,
    divide_by_squarefree_denominators,
)
from .stage04i.finite_field import FFOps, Vector


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs" / "amplitude_profile_integrand_family_5pt.yaml"
DEFAULT_ASSEMBLY_CERTIFICATE_PATH = (
    ROOT / "artifacts/graph-color-assembly/graph_color_assembly_certificate.json"
)
DEFAULT_HELICITY_BUNDLE_PATH = ROOT / "artifacts/helicity-kinematics/bundle.json"
DEFAULT_HELICITY_POINT_PATH = (
    ROOT / "artifacts/helicity-kinematics/artifacts/kinematics_point_manifest.json"
)
DEFAULT_FIXED_BRIDGE_CERTIFICATE_PATH = (
    ROOT / "artifacts/integrand-reduction-bridge/integrand_reduction_bridge_certificate.json"
)
DEFAULT_OUTPUT_DIRECTORY = ROOT / "artifacts/amplitude-profile-integrand-family"
DEFAULT_DATA_PATH = DEFAULT_OUTPUT_DIRECTORY / "AmplitudeProfileIntegrandFamilyData.json"
DEFAULT_CERTIFICATE_PATH = (
    DEFAULT_OUTPUT_DIRECTORY / "AmplitudeProfileIntegrandFamilyCertificate.json"
)

DATA_ARTIFACT_TYPE = "five_point_amplitude_profile_integrand_family_data"
CERTIFICATE_ARTIFACT_TYPE = "five_point_amplitude_profile_integrand_family_certificate"
STATUS = "AFFINE_R12345_RING_BASIS_COEFFICIENT_VERIFIED_NOT_PARTIAL_AMPLITUDE_EXTERNAL_BUBBLE_AND_IBP_PENDING"
PROFILE_STAGE_ID = "5pt-amplitude-profile-integrand-family-v1"
MHV_NONADJACENT_TEN_POINT_PROFILE_STAGE_ID = (
    "5pt-amplitude-profile-integrand-family-mhv-nonadjacent-10point-v1"
)

Exponent = tuple[int, int, int, int, int]
CoefficientMap = dict[Exponent, int]
AffineMap = dict[Exponent, tuple[int, int]]

_BRIDGE_HELPERS = (
    "_point_from_payload",
    "_rebuild_ring_coefficient",
    "_route_candidates",
    "_loop_denominator_map",
    "_tree_propagators",
    "_fraction_mod",
    "_add_terms",
    "_classify_integral_exponent",
)


class AmplitudeProfileIntegrandFamilyError(ValueError):
    """Raised when a family input, affine identity, or claim is inconsistent."""


@dataclass(frozen=True)
class AmplitudeProfileIntegrandFamilyVerification:
    data_hash: str
    certificate_hash: str
    spec_hash: str
    assembly_certificate_hash: str
    coefficient_hash: str
    point_count: int
    parity_sheet_count: int
    nonzero_color_graphs_per_point: int
    regular_graphs_per_point: int
    external_bubble_graphs_per_point: int
    source_union_term_counts: tuple[int, ...]
    unseen_u_values: tuple[int, ...]
    graph_holdout_checks: int
    status: str
    ibp_complete: bool
    gate1_complete: bool


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise AmplitudeProfileIntegrandFamilyError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise AmplitudeProfileIntegrandFamilyError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise AmplitudeProfileIntegrandFamilyError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def validate_amplitude_profile_integrand_family_spec(
    data: Mapping[str, Any], *, actual_hashes: Mapping[str, str] | None = None
) -> None:
    root = _mapping(data, "AmplitudeProfileIntegrandFamilySpec")
    _exact_keys(
        root,
        {
            "schema_version",
            "stage_id",
            "upstream",
            "target",
            "dimension_family",
            "source_inventory",
            "exact_audit",
            "external_bubble_policy",
            "claim_boundary",
        },
        "AmplitudeProfileIntegrandFamilySpec",
    )
    if root["schema_version"] != 1 or isinstance(root["schema_version"], bool):
        raise AmplitudeProfileIntegrandFamilyError("schema_version must be integer 1")
    if root["stage_id"] not in {
        PROFILE_STAGE_ID,
        MHV_NONADJACENT_TEN_POINT_PROFILE_STAGE_ID,
    }:
        raise AmplitudeProfileIntegrandFamilyError("unexpected amplitude-profile stage_id")

    upstream = _mapping(root["upstream"], "upstream")
    _exact_keys(
        upstream,
        {
            "graph_color_assembly_certificate_sha256",
            "graph_color_assembly_spec_sha256",
            "formula_coefficient_sha256",
            "helicity_bundle_sha256",
            "helicity_point_manifest_sha256",
            "fixed_integrand_bridge_certificate_sha256",
            "fixed_integrand_bridge_spec_sha256",
            "fixed_integrand_bridge_module_sha256",
        },
        "upstream",
    )
    if actual_hashes is not None:
        for key, value in actual_hashes.items():
            if upstream.get(key) != value:
                raise AmplitudeProfileIntegrandFamilyError(f"stale upstream hash: {key}")

    target = _mapping(root["target"], "target")
    _exact_keys(
        target,
        {
            "emitted_ring_id",
            "canonical_word",
            "supported_ring_architecture",
            "helicity_id",
            "helicities",
            "point_ids",
            "point_selection_api",
            "reference_offset",
            "integral_notation",
        },
        "target",
    )
    if target["emitted_ring_id"] != "R_12345" or target["canonical_word"] != [1, 2, 3, 4, 5]:
        raise AmplitudeProfileIntegrandFamilyError("the v1 target must be R_12345")
    if target["supported_ring_architecture"] != "all_12_ring_channels_from_assembly":
        raise AmplitudeProfileIntegrandFamilyError("the 12-ring assembly contract changed")
    allowed_helicity_profiles = {
        "all_plus": [1, 1, 1, 1, 1],
        "mhv_adjacent": [-1, -1, 1, 1, 1],
        "mhv_nonadjacent": [-1, 1, -1, 1, 1],
    }
    if allowed_helicity_profiles.get(target["helicity_id"]) != target["helicities"]:
        raise AmplitudeProfileIntegrandFamilyError(
            "v1 must use a certified all-plus, adjacent-MHV, or nonadjacent-MHV helicity vector"
        )
    point_ids = list(_sequence(target["point_ids"], "target.point_ids"))
    if not 2 <= len(point_ids) <= 10 or len(set(point_ids)) != len(point_ids):
        raise AmplitudeProfileIntegrandFamilyError("point_ids must select 2 through 10 unique points")
    if point_ids[:2] != ["seed-3101-sheet-positive", "seed-3101-sheet-negative"]:
        raise AmplitudeProfileIntegrandFamilyError("v1 must begin with both seed-3101 parity sheets")
    if root["stage_id"] == MHV_NONADJACENT_TEN_POINT_PROFILE_STAGE_ID and (
        target["helicity_id"] != "mhv_nonadjacent" or len(point_ids) != 10
    ):
        raise AmplitudeProfileIntegrandFamilyError(
            "the nonadjacent-MHV ten-point instance requires its named helicity and ten points"
        )
    if target["point_selection_api"] != "ordered_subset_of_certified_helicity_point_manifest_up_to_10_points":
        raise AmplitudeProfileIntegrandFamilyError("point-selection API declaration changed")
    if target["reference_offset"] != 1:
        raise AmplitudeProfileIntegrandFamilyError("reference_offset must remain 1")
    if target["integral_notation"] != "I(a1,...,a5)=int d^Dloop ell/prod_i Y_i^ai":
        raise AmplitudeProfileIntegrandFamilyError("integral notation changed")

    dimensions = _mapping(root["dimension_family"], "dimension_family")
    _exact_keys(
        dimensions,
        {
            "D_mom_ext",
            "D_pol_ext",
            "D_loop",
            "u_definition",
            "external_algebra_realization",
            "construction_u",
            "unseen_holdout_u",
            "coefficient_form",
        },
        "dimension_family",
    )
    if dimensions["D_mom_ext"] != 4 or dimensions["D_pol_ext"] != 4:
        raise AmplitudeProfileIntegrandFamilyError("external momenta and helicities must remain four-dimensional")
    if dimensions["D_loop"] != "symbolic_integral_dimension_not_assigned_an_integer":
        raise AmplitudeProfileIntegrandFamilyError("D_loop must remain symbolic")
    if dimensions["u_definition"] != "u=D_spin-2":
        raise AmplitudeProfileIntegrandFamilyError("u must mean D_spin-2")
    if dimensions["external_algebra_realization"] != "four_dimensional_vectors_with_explicit_trace_state_count_u":
        raise AmplitudeProfileIntegrandFamilyError("the explicit state-count realization changed")
    construction = list(_sequence(dimensions["construction_u"], "construction_u"))
    holdouts = list(_sequence(dimensions["unseen_holdout_u"], "unseen_holdout_u"))
    if construction != [0, 1]:
        raise AmplitudeProfileIntegrandFamilyError("affine construction must use u=0,1")
    if len(holdouts) < 2 or len(set(holdouts)) != len(holdouts) or set(holdouts) & set(construction):
        raise AmplitudeProfileIntegrandFamilyError("at least two distinct unseen u holdouts are required")
    if any(isinstance(value, bool) or not isinstance(value, int) for value in holdouts):
        raise AmplitudeProfileIntegrandFamilyError("unseen u values must be integers")
    if dimensions["coefficient_form"] != "c0+c1*u_over_the_exact_prime_field":
        raise AmplitudeProfileIntegrandFamilyError("the exact affine coefficient form changed")

    inventory = _mapping(root["source_inventory"], "source_inventory")
    _exact_keys(
        inventory,
        {
            "union_scope",
            "include_identically_cancelled_after_graph_sum",
            "include_terms_zero_only_at_unseen_u6",
            "retain_negative_integral_exponents",
            "graph_numerator_payload",
            "external_bubble_payload",
        },
        "source_inventory",
    )
    if inventory["union_scope"] != "every_regular_graph_source_exponent_present_at_either_construction_u":
        raise AmplitudeProfileIntegrandFamilyError("source union scope changed")
    if any(
        inventory[key] is not True
        for key in (
            "include_identically_cancelled_after_graph_sum",
            "include_terms_zero_only_at_unseen_u6",
            "retain_negative_integral_exponents",
        )
    ):
        raise AmplitudeProfileIntegrandFamilyError("the source inventory cannot drop exact support")
    if inventory["graph_numerator_payload"] != "every_nonzero_color_graph_with_affine_polynomial_denominator_mask_and_tree_prefactor":
        raise AmplitudeProfileIntegrandFamilyError("per-graph numerator retention changed")
    if inventory["external_bubble_payload"] != "five_legs_with_affine_formal_residue_coefficients":
        raise AmplitudeProfileIntegrandFamilyError("external-bubble affine payload changed")

    audit = _mapping(root["exact_audit"], "exact_audit")
    _exact_keys(
        audit,
        {
            "require_graph_coefficient_holdout",
            "require_regular_source_coefficient_holdout",
            "require_external_bubble_coefficient_holdout",
            "require_full_exponent_support_match",
            "require_both_parity_sheets",
            "minimum_unseen_u_count",
        },
        "exact_audit",
    )
    if any(audit[key] is not True for key in set(audit) - {"minimum_unseen_u_count"}):
        raise AmplitudeProfileIntegrandFamilyError("every exact affine audit must remain enabled")
    if audit["minimum_unseen_u_count"] != 2:
        raise AmplitudeProfileIntegrandFamilyError("the minimum unseen-u count must remain two")

    policy = _mapping(root["external_bubble_policy"], "external_bubble_policy")
    _exact_keys(
        policy,
        {"zero_tree_factor", "action", "residue_grouping", "prescription_status"},
        "external_bubble_policy",
    )
    if policy["zero_tree_factor"] != "1/k_i^2 at k_i^2=0":
        raise AmplitudeProfileIntegrandFamilyError("external-bubble singular factor changed")
    if policy["action"] != "retain_formally_never_invert_or_silently_drop":
        raise AmplitudeProfileIntegrandFamilyError("external-bubble retention policy weakened")
    if policy["residue_grouping"] != "ring_channel_point_and_external_leg":
        raise AmplitudeProfileIntegrandFamilyError("external-bubble grouping changed")

    boundary = _mapping(root["claim_boundary"], "claim_boundary")
    _exact_keys(
        boundary,
        {
            "formula_shaped_ansatz_only",
            "ring_basis_coefficient_not_single_trace_partial_amplitude",
            "single_trace_partial_amplitude_complete",
            "general_ansatz_complete",
            "external_bubble_prescription_complete",
            "ibp_complete",
            "integration_complete",
            "helicity_amplitude_benchmark_complete",
            "gate1_complete",
        },
        "claim_boundary",
    )
    if (
        boundary["formula_shaped_ansatz_only"] is not True
        or boundary["ring_basis_coefficient_not_single_trace_partial_amplitude"] is not True
        or any(
        boundary[key]
        for key in set(boundary)
        - {
            "formula_shaped_ansatz_only",
            "ring_basis_coefficient_not_single_trace_partial_amplitude",
        }
        )
    ):
        raise AmplitudeProfileIntegrandFamilyError("the family cannot promote ansatz, bubbles, IBP, integration, benchmark, or Gate 1")


def _module_sha256() -> str:
    module_path = Path(inspect.getsourcefile(_fixed_bridge) or "")
    if not module_path.is_file():
        raise AmplitudeProfileIntegrandFamilyError("cannot locate the fixed bridge module")
    return hashlib.sha256(module_path.read_bytes()).hexdigest()


def _strict_inputs(
    *,
    assembly_certificate_path: str | Path,
    helicity_bundle_path: str | Path,
    helicity_point_path: str | Path,
    fixed_bridge_certificate_path: str | Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, str]]:
    for helper in _BRIDGE_HELPERS:
        if not callable(getattr(_fixed_bridge, helper, None)):
            raise AmplitudeProfileIntegrandFamilyError(f"fixed bridge helper unavailable: {helper}")
    assembly = read_artifact(assembly_certificate_path)
    assembly_verification = verify_graph_color_assembly_certificate(assembly)
    helicity = verify_helicity_kinematics_bundle(helicity_bundle_path)
    point_manifest = read_artifact(helicity_point_path)
    verify_artifact(point_manifest)
    fixed_bridge = read_artifact(fixed_bridge_certificate_path)
    verify_artifact(fixed_bridge)
    registry = build_graph_color_registry(DEFAULT_GRAPH_SPEC_PATH, convention_path=DEFAULT_CONVENTION_PATH)
    verify_graph_color_registry(registry, DEFAULT_GRAPH_SPEC_PATH, convention_path=DEFAULT_CONVENTION_PATH)
    hashes = {
        "graph_color_assembly_certificate_sha256": assembly["content_hash"],
        "graph_color_assembly_spec_sha256": assembly["spec_hash"],
        "formula_coefficient_sha256": assembly_verification.coefficient_hash,
        "helicity_bundle_sha256": helicity["manifest_hash"],
        "helicity_point_manifest_sha256": point_manifest["content_hash"],
        "fixed_integrand_bridge_certificate_sha256": fixed_bridge["content_hash"],
        "fixed_integrand_bridge_spec_sha256": fixed_bridge["spec_hash"],
        "fixed_integrand_bridge_module_sha256": _module_sha256(),
    }
    return assembly, point_manifest, registry, fixed_bridge, hashes


def load_amplitude_profile_integrand_family_spec(
    path: str | Path = DEFAULT_SPEC_PATH,
    *,
    assembly_certificate_path: str | Path = DEFAULT_ASSEMBLY_CERTIFICATE_PATH,
    helicity_bundle_path: str | Path = DEFAULT_HELICITY_BUNDLE_PATH,
    helicity_point_path: str | Path = DEFAULT_HELICITY_POINT_PATH,
    fixed_bridge_certificate_path: str | Path = DEFAULT_FIXED_BRIDGE_CERTIFICATE_PATH,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    if yaml is None:  # pragma: no cover
        raise AmplitudeProfileIntegrandFamilyError("PyYAML is required")
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise AmplitudeProfileIntegrandFamilyError(f"cannot load amplitude-profile spec: {exc}") from exc
    if not isinstance(parsed, dict):
        raise AmplitudeProfileIntegrandFamilyError("amplitude-profile spec must contain a mapping")
    assembly, points, registry, bridge, hashes = _strict_inputs(
        assembly_certificate_path=assembly_certificate_path,
        helicity_bundle_path=helicity_bundle_path,
        helicity_point_path=helicity_point_path,
        fixed_bridge_certificate_path=fixed_bridge_certificate_path,
    )
    validate_amplitude_profile_integrand_family_spec(parsed, actual_hashes=hashes)
    return (
        json.loads(canonical_json_bytes(parsed)),
        assembly,
        points,
        registry,
        bridge,
    )


def amplitude_profile_integrand_family_spec_hash(data: Mapping[str, Any]) -> str:
    validate_amplitude_profile_integrand_family_spec(data)
    return canonical_json_hash(dict(data))


def _poly_map(polynomial: FFPolynomial) -> CoefficientMap:
    return dict(polynomial.terms)


def _polynomial(prime: int, terms: Mapping[Exponent, int]) -> FFPolynomial:
    return FFPolynomial.from_terms(prime, terms)


def _add_coefficient_maps(target: CoefficientMap, source: Mapping[Exponent, int], prime: int) -> None:
    for exponent, coefficient in source.items():
        value = (target.get(exponent, 0) + coefficient) % prime
        if value:
            target[exponent] = value
        else:
            target.pop(exponent, None)


def _affine_map(
    endpoint_zero: Mapping[Exponent, int],
    endpoint_one: Mapping[Exponent, int],
    prime: int,
    *,
    support: Iterable[Exponent] | None = None,
    retain_zero: bool = False,
) -> AffineMap:
    exponents = set(endpoint_zero) | set(endpoint_one) if support is None else set(support)
    result: AffineMap = {}
    for exponent in sorted(exponents):
        c0 = endpoint_zero.get(exponent, 0) % prime
        c1 = (endpoint_one.get(exponent, 0) - c0) % prime
        if retain_zero or c0 or c1:
            result[exponent] = (c0, c1)
    return result


def _evaluate_affine_map(family: Mapping[Exponent, tuple[int, int]], u: int, prime: int) -> CoefficientMap:
    result = {}
    for exponent, (c0, c1) in family.items():
        value = (c0 + c1 * u) % prime
        if value:
            result[exponent] = value
    return result


def _serialize_plain_map(terms: Mapping[Exponent, int]) -> list[dict[str, Any]]:
    return [
        {"powers": list(exponent), "coefficient_mod_prime": coefficient}
        for exponent, coefficient in sorted(terms.items())
    ]


def _serialize_affine_map(
    family: Mapping[Exponent, tuple[int, int]],
    *,
    power_label: str,
    contributors: Mapping[Exponent, set[str]] | None = None,
    classifier: Any | None = None,
    u6: int = 6,
    prime: int,
) -> list[dict[str, Any]]:
    payload = []
    for exponent, (c0, c1) in sorted(family.items()):
        record: dict[str, Any] = {
            power_label: list(exponent),
            "c0_mod_prime": c0,
            "c1_mod_prime": c1,
            "coefficient_form": "c0+c1*u",
            "identically_zero_after_sum": c0 == 0 and c1 == 0,
            "value_at_u6_mod_prime": (c0 + u6 * c1) % prime,
            "zero_at_u6_but_not_identically_zero": (c0 + u6 * c1) % prime == 0
            and bool(c0 or c1),
        }
        if contributors is not None:
            graph_ids = sorted(contributors.get(exponent, set()))
            record["source_graph_count"] = len(graph_ids)
            record["source_graph_ids_sha256"] = canonical_json_hash(graph_ids)
        if classifier is not None:
            topology, scaleless = classifier(exponent)
            record["topology"] = topology
            record["scaleless_by_power_counting"] = scaleless
            record["retained_without_ibp_or_integration"] = True
        payload.append(record)
    return payload


def _loop_map_payload(loop_map: tuple[int, tuple[int, int, int, int, int]]) -> dict[str, Any]:
    orientation, shifts = loop_map
    return {
        "loop_orientation": orientation,
        "external_shift_coefficients": list(shifts),
        "expression": _fixed_bridge._loop_map_payload(loop_map)["expression"],
    }


def _compute_point_u_snapshot(arguments: tuple[dict[str, Any], int, dict[str, Any], dict[str, Any], dict[str, Any]]) -> dict[str, Any]:
    """Worker-safe direct coefficient construction at one exact state count."""

    point_payload, u, target_spec, assembly, registry = arguments
    point = _fixed_bridge._point_from_payload(point_payload)
    prime = point.prime
    ops = FFOps(prime, 4)
    momenta = tuple(tuple(momentum) for momentum in point.momenta)
    polarizations = tuple(
        helicity_polarization(
            point,
            leg,
            target_spec["helicities"][leg],
            (leg + target_spec["reference_offset"]) % 5,
        )
        for leg in range(5)
    )
    if any(len(vector) != 4 for vector in (*momenta, *polarizations)):
        raise AmplitudeProfileIntegrandFamilyError("profile worker received non-four-dimensional external data")
    coordinates = CanonicalDenominatorCoordinates(
        ops,
        momenta,
        canonical_word=tuple(label - 1 for label in target_spec["canonical_word"]),
    )
    evaluator = FormulaPrimitiveEvaluator(ops, state_count=u)
    static = assembly["payload"]["static_assembly"]
    graph_by_id = {graph["graph_id"]: graph for graph in static["graphs"]}
    registry_by_id = {graph["graph_id"]: graph for graph in registry["graphs"]}
    ring_channel = next(
        channel
        for channel in static["ring_channels"]
        if channel["ring_id"] == target_spec["emitted_ring_id"]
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
    master_cache: dict[
        tuple[tuple[int, ...], tuple[int, tuple[int, int, int, int, int]]], FFPolynomial
    ] = {}

    def master_polynomial(
        word: tuple[int, ...], loop_map: tuple[int, tuple[int, int, int, int, int]]
    ) -> FFPolynomial:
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

    graph_polynomials: dict[str, tuple[tuple[Exponent, int], ...]] = {}
    graph_metadata: dict[str, dict[str, Any]] = {}
    zero_color_graph_ids = []
    tadpole_graph_count = 0
    for graph_id in sorted(graph_by_id):
        graph = graph_by_id[graph_id]
        registry_graph = registry_by_id[graph_id]
        cycle = registry_graph["canonical_cycle"]
        color_coefficient = color_coefficients.get(graph_id, 0)
        rebuilt_color, representation_count = _fixed_bridge._rebuild_ring_coefficient(
            graph["descendant_master_terms"], target_word
        )
        if rebuilt_color != color_coefficient:
            raise AmplitudeProfileIntegrandFamilyError("ring coefficient failed descendant rebuild")
        loop_edges = [item for item in graph["propagators"] if item["kind"] == "loop"]
        tree_propagators = _fixed_bridge._tree_propagators(graph, momenta, ops)
        zero_tree = [record for record in tree_propagators if record["on_shell_zero"]]
        if len(loop_edges) == 1:
            tadpole_graph_count += 1
        if not color_coefficient:
            zero_color_graph_ids.append(graph_id)
            continue
        routes = _fixed_bridge._route_candidates(cycle, target_word)
        if not routes:
            raise AmplitudeProfileIntegrandFamilyError("a nonzero-color graph has no R_12345 route")
        primary = routes[0]
        mapped_edges = _fixed_bridge._loop_denominator_map(
            cycle, primary, coordinates, momenta
        )
        denominator_indices = tuple(sorted(record["target_index"] for record in mapped_edges))
        polynomial = FFPolynomial.zero(prime)
        for descendant in graph["descendant_master_terms"]:
            polynomial = polynomial + master_polynomial(
                tuple(descendant["word"]), primary
            ).scale(descendant["coefficient"])
        symmetry = _fixed_bridge._fraction_mod(graph["symmetry_factor"], prime)
        nonzero_tree_product = 1
        for tree in tree_propagators:
            if tree["value_mod_prime"]:
                nonzero_tree_product = nonzero_tree_product * tree["value_mod_prime"] % prime
        prefactor = color_coefficient * symmetry * pow(nonzero_tree_product, -1, prime) % prime
        external_leg = None
        status = "REGULAR_SOURCE_GRAPH"
        if zero_tree:
            if len(loop_edges) != 2 or len(zero_tree) != 1 or len(zero_tree[0]["leaf_set"]) != 4:
                raise AmplitudeProfileIntegrandFamilyError("unexpected zero tree propagator")
            external_leg = next(
                label for label in range(1, 6) if label not in zero_tree[0]["leaf_set"]
            )
            status = "FORMAL_EXTERNAL_BUBBLE_RESIDUE_GRAPH"
        graph_polynomials[graph_id] = polynomial.terms
        graph_metadata[graph_id] = {
            "graph_id": graph_id,
            "assembly_hash": graph["assembly_hash"],
            "color_projection_coefficient": color_coefficient,
            "color_coefficient_rebuilt_from_descendants": rebuilt_color,
            "dihedral_descendant_representation_count": representation_count,
            "one_over_S_g": graph["symmetry_factor"],
            "loop_core_length": len(loop_edges),
            "primary_loop_map": _loop_map_payload(primary),
            "denominator_indices_Y1_to_Y5_zero_based": list(denominator_indices),
            "denominator_mask_Y1_to_Y5": [
                1 if index in denominator_indices else 0 for index in range(5)
            ],
            "tree_and_color_prefactor_mod_prime": prefactor,
            "prefactor_excludes_unresolved_external_factor": external_leg is not None,
            "external_leg": external_leg,
            "source_status": status,
        }
    if len(graph_polynomials) != 56 or len(zero_color_graph_ids) != 241:
        raise AmplitudeProfileIntegrandFamilyError("nonzero ring-channel graph accounting changed")
    if sum(meta["external_leg"] is None for meta in graph_metadata.values()) != 31:
        raise AmplitudeProfileIntegrandFamilyError("regular graph accounting changed")
    if sum(meta["external_leg"] is not None for meta in graph_metadata.values()) != 25:
        raise AmplitudeProfileIntegrandFamilyError("external-bubble graph accounting changed")
    return {
        "point_id": point.point_id,
        "parity_sheet": point.parity_sheet,
        "prime": prime,
        "u": u,
        "formal_D_spin": u + 2,
        "graph_polynomials": graph_polynomials,
        "graph_metadata": graph_metadata,
        "zero_color_graph_ids": zero_color_graph_ids,
        "tadpole_graph_count": tadpole_graph_count,
        "master_polynomial_cache_entries": len(master_cache),
    }


def _snapshot_source_maps(snapshot: Mapping[str, Any]) -> tuple[CoefficientMap, dict[int, CoefficientMap], dict[Exponent, set[str]], dict[int, dict[Exponent, set[str]]]]:
    prime = snapshot["prime"]
    regular: CoefficientMap = {}
    external: dict[int, CoefficientMap] = {leg: {} for leg in range(1, 6)}
    regular_contributors: dict[Exponent, set[str]] = {}
    external_contributors: dict[int, dict[Exponent, set[str]]] = {
        leg: {} for leg in range(1, 6)
    }
    for graph_id, raw_terms in snapshot["graph_polynomials"].items():
        metadata = snapshot["graph_metadata"][graph_id]
        polynomial = FFPolynomial(prime=prime, terms=tuple(raw_terms))
        source = divide_by_squarefree_denominators(
            polynomial,
            metadata["denominator_indices_Y1_to_Y5_zero_based"],
            prefactor=metadata["tree_and_color_prefactor_mod_prime"],
        )
        leg = metadata["external_leg"]
        if leg is None:
            _add_coefficient_maps(regular, source, prime)
            for exponent in source:
                regular_contributors.setdefault(exponent, set()).add(graph_id)
        else:
            _add_coefficient_maps(external[leg], source, prime)
            for exponent in source:
                external_contributors[leg].setdefault(exponent, set()).add(graph_id)
    return regular, external, regular_contributors, external_contributors


def _snapshot_signature(snapshot: Mapping[str, Any]) -> str:
    payload = [
        {
            "graph_id": graph_id,
            "terms": _serialize_plain_map(dict(snapshot["graph_polynomials"][graph_id])),
        }
        for graph_id in sorted(snapshot["graph_polynomials"])
    ]
    return canonical_json_hash(payload)


def _build_point_family(
    point_payload: Mapping[str, Any],
    snapshots: Mapping[int, Mapping[str, Any]],
    spec: Mapping[str, Any],
    assembly: Mapping[str, Any],
) -> dict[str, Any]:
    target = spec["target"]
    construction = spec["dimension_family"]["construction_u"]
    holdout_values = spec["dimension_family"]["unseen_holdout_u"]
    endpoint_zero = snapshots[construction[0]]
    endpoint_one = snapshots[construction[1]]
    prime = endpoint_zero["prime"]
    if endpoint_one["prime"] != prime:
        raise AmplitudeProfileIntegrandFamilyError("construction endpoints changed prime")
    if endpoint_zero["graph_metadata"] != endpoint_one["graph_metadata"]:
        raise AmplitudeProfileIntegrandFamilyError("graph metadata unexpectedly depends on u")
    graph_metadata = endpoint_zero["graph_metadata"]
    graph_families = []
    internal_graph_affine: dict[str, AffineMap] = {}
    for graph_id in sorted(graph_metadata):
        zero_map = dict(endpoint_zero["graph_polynomials"][graph_id])
        one_map = dict(endpoint_one["graph_polynomials"][graph_id])
        family = _affine_map(zero_map, one_map, prime)
        internal_graph_affine[graph_id] = family
        terms = _serialize_affine_map(
            family,
            power_label="powers_Y1_to_Y5",
            prime=prime,
        )
        record = dict(graph_metadata[graph_id])
        record["numerator_affine_polynomial"] = {
            "coefficient_domain": f"GF({prime})[u] with degree <= 1",
            "term_union_count": len(terms),
            "terms": terms,
            "polynomial_family_sha256": canonical_json_hash(terms),
        }
        graph_families.append(record)

    regular_zero, external_zero, contributors_zero, external_contributors_zero = (
        _snapshot_source_maps(endpoint_zero)
    )
    regular_one, external_one, contributors_one, external_contributors_one = (
        _snapshot_source_maps(endpoint_one)
    )
    regular_support = set(contributors_zero) | set(contributors_one)
    regular_contributors: dict[Exponent, set[str]] = {}
    for exponent in regular_support:
        regular_contributors[exponent] = (
            contributors_zero.get(exponent, set()) | contributors_one.get(exponent, set())
        )
    regular_affine = _affine_map(
        regular_zero,
        regular_one,
        prime,
        support=regular_support,
        retain_zero=True,
    )
    point = _fixed_bridge._point_from_payload(point_payload)
    coordinates = CanonicalDenominatorCoordinates(
        FFOps(prime, 4), point.momenta, canonical_word=(0, 1, 2, 3, 4)
    )
    regular_records = _serialize_affine_map(
        regular_affine,
        power_label="powers_a1_to_a5",
        contributors=regular_contributors,
        classifier=lambda exponent: _fixed_bridge._classify_integral_exponent(
            exponent, coordinates
        ),
        prime=prime,
    )
    union_exponents = [record["powers_a1_to_a5"] for record in regular_records]
    materialized_u2_terms = _serialize_plain_map(
        _evaluate_affine_map(regular_affine, 2, prime)
    )
    topology_counts: dict[str, int] = {}
    for record in regular_records:
        topology_counts[record["topology"]] = topology_counts.get(record["topology"], 0) + 1

    external_payload = []
    internal_external_affine: dict[int, AffineMap] = {}
    for leg in range(1, 6):
        support = (
            set(external_contributors_zero[leg]) | set(external_contributors_one[leg])
        )
        contributors: dict[Exponent, set[str]] = {}
        for exponent in support:
            contributors[exponent] = (
                external_contributors_zero[leg].get(exponent, set())
                | external_contributors_one[leg].get(exponent, set())
            )
        affine = _affine_map(
            external_zero[leg],
            external_one[leg],
            prime,
            support=support,
            retain_zero=True,
        )
        internal_external_affine[leg] = affine
        terms = _serialize_affine_map(
            affine,
            power_label="powers_a1_to_a5",
            contributors=contributors,
            prime=prime,
        )
        graph_ids = sorted(
            graph_id
            for graph_id, metadata in graph_metadata.items()
            if metadata["external_leg"] == leg
        )
        external_payload.append(
            {
                "external_leg": leg,
                "unresolved_factor": f"1/k{leg}^2",
                "graph_ids": graph_ids,
                "graph_count": len(graph_ids),
                "coefficient_domain": f"GF({prime})[u] with degree <= 1",
                "source_exponent_union_count": len(terms),
                "residue_is_identically_zero": all(
                    record["identically_zero_after_sum"] for record in terms
                ),
                "terms": terms,
                "residue_family_sha256": canonical_json_hash(terms),
                "prescription_complete": False,
            }
        )

    holdout_payloads = []
    for u in holdout_values:
        direct = snapshots[u]
        if direct["graph_metadata"] != graph_metadata:
            raise AmplitudeProfileIntegrandFamilyError("holdout graph metadata differs from construction")
        graph_checks = 0
        for graph_id, family in internal_graph_affine.items():
            predicted = _evaluate_affine_map(family, u, prime)
            directly_recomputed = dict(direct["graph_polynomials"][graph_id])
            if predicted != directly_recomputed:
                raise AmplitudeProfileIntegrandFamilyError(
                    f"graph numerator is not affine at unseen u={u}: {graph_id}"
                )
            graph_checks += 1
        direct_regular, direct_external, _, _ = _snapshot_source_maps(direct)
        predicted_regular = _evaluate_affine_map(regular_affine, u, prime)
        if predicted_regular != direct_regular:
            raise AmplitudeProfileIntegrandFamilyError(
                f"regular source coefficients failed unseen-u holdout at u={u}"
            )
        external_checks = 0
        for leg in range(1, 6):
            predicted_residue = _evaluate_affine_map(
                internal_external_affine[leg], u, prime
            )
            if predicted_residue != direct_external[leg]:
                raise AmplitudeProfileIntegrandFamilyError(
                    f"external-bubble residue failed unseen-u holdout at u={u}, leg={leg}"
                )
            external_checks += len(internal_external_affine[leg])
        holdout_payloads.append(
            {
                "u": u,
                "formal_D_spin": u + 2,
                "construction_endpoint": False,
                "direct_recomputation": "current_formula_master_polynomials_with_explicit_state_count",
                "graph_polynomial_coefficient_checks": graph_checks,
                "regular_source_coefficient_checks": len(regular_affine),
                "external_bubble_source_coefficient_checks": external_checks,
                "full_exponent_support_match": True,
                "direct_graph_signature_sha256": _snapshot_signature(direct),
                "direct_regular_source_sha256": canonical_json_hash(
                    _serialize_plain_map(direct_regular)
                ),
                "passed": True,
            }
        )

    static = assembly["payload"]["static_assembly"]
    parity_sheet = point_payload["parity_sheet"]
    adjacent_invariants = [
        point.ops.dot(point.momenta[left], point.momenta[right])
        for left, right in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 0))
    ]
    point_record: dict[str, Any] = {
        "point_id": point_payload["point_id"],
        "seed": point_payload["seed"],
        "parity_sheet": parity_sheet,
        "prime": prime,
        "helicity_point_payload_sha256": canonical_json_hash(dict(point_payload)),
        "adjacent_dot_products_mod_prime": adjacent_invariants,
        "dimension_family": {
            "D_mom_ext": 4,
            "D_pol_ext": 4,
            "D_loop": "symbolic",
            "u": "D_spin-2",
            "construction_u": list(construction),
            "unseen_holdout_u": list(holdout_values),
            "external_vector_carrier_dimension": 4,
            "trace_state_count_is_explicit_not_inferred_from_carrier": True,
        },
        "graph_accounting": {
            "all_assembly_graphs": 297,
            "nonzero_color_projection_graphs": len(graph_families),
            "regular_source_graphs": sum(
                graph["source_status"] == "REGULAR_SOURCE_GRAPH"
                for graph in graph_families
            ),
            "external_bubble_residue_graphs": sum(
                graph["source_status"] == "FORMAL_EXTERNAL_BUBBLE_RESIDUE_GRAPH"
                for graph in graph_families
            ),
            "zero_color_projection_graphs": len(endpoint_zero["zero_color_graph_ids"]),
            "all_registry_tadpole_graphs_retained_in_upstream": endpoint_zero[
                "tadpole_graph_count"
            ],
            "zero_color_graph_ids_sha256": canonical_json_hash(
                endpoint_zero["zero_color_graph_ids"]
            ),
        },
        "graph_numerator_families": graph_families,
        "graph_numerator_manifest_sha256": canonical_json_hash(graph_families),
        "regular_source_exponent_union": {
            "union_definition": "support union over every regular graph at u=0 and u=1 before graph-sum cancellation",
            "coefficient_domain": f"GF({prime})[u] with degree <= 1",
            "source_exponent_union_count": len(regular_records),
            "union_exponents_a1_to_a5": union_exponents,
            "union_exponents_sha256": canonical_json_hash(union_exponents),
            "nonzero_affine_coefficient_count": sum(
                not record["identically_zero_after_sum"] for record in regular_records
            ),
            "identically_cancelled_after_graph_sum_count": sum(
                record["identically_zero_after_sum"] for record in regular_records
            ),
            "zero_at_u6_but_not_identically_zero_count": sum(
                record["zero_at_u6_but_not_identically_zero"] for record in regular_records
            ),
            "nonzero_at_u6_count": sum(
                bool(record["value_at_u6_mod_prime"]) for record in regular_records
            ),
            "negative_exponent_union_count": sum(
                any(power < 0 for power in record["powers_a1_to_a5"])
                for record in regular_records
            ),
            "scaleless_union_count": sum(
                record["scaleless_by_power_counting"] for record in regular_records
            ),
            "topology_counts": dict(sorted(topology_counts.items())),
            "terms": regular_records,
            "inventory_sha256": canonical_json_hash(regular_records),
            "u2_FDH_materialization": {
                "u": 2,
                "formal_D_spin": 4,
                "nonzero_source_term_count": len(materialized_u2_terms),
                "terms": materialized_u2_terms,
                "source_weight_table_sha256": canonical_json_hash(
                    materialized_u2_terms
                ),
            },
            "ibp_applied": False,
            "integration_applied": False,
        },
        "external_leg_bubble_affine_residues": {
            "families": external_payload,
            "family_count": len(external_payload),
            "nonzero_affine_family_count": sum(
                not family["residue_is_identically_zero"] for family in external_payload
            ),
            "all_unresolved_factors_retained": True,
            "prescription_complete": False,
            "family_manifest_sha256": canonical_json_hash(external_payload),
        },
        "unseen_u_exact_holdouts": {
            "values": list(holdout_values),
            "holdout_count": len(holdout_payloads),
            "all_passed": True,
            "records": holdout_payloads,
            "graph_polynomial_coefficient_checks": sum(
                record["graph_polynomial_coefficient_checks"]
                for record in holdout_payloads
            ),
            "regular_source_coefficient_checks": sum(
                record["regular_source_coefficient_checks"]
                for record in holdout_payloads
            ),
            "external_bubble_source_coefficient_checks": sum(
                record["external_bubble_source_coefficient_checks"]
                for record in holdout_payloads
            ),
        },
        "formula_lineage": {
            "formula_coefficient_sha256": static["coefficient_hash"],
            "formula_basis_sha256": static["formula_basis_hash"],
            "graph_assembly_manifest_sha256": static["graph_assembly_manifest_hash"],
            "master_polynomial_cache_entries_per_direct_u": endpoint_zero[
                "master_polynomial_cache_entries"
            ],
            "column_count": len(CURRENT_FORMULA_COLUMN_NAMES),
            "known_amplitude_target_consumed": False,
        },
    }
    point_record["point_family_sha256"] = canonical_json_hash(point_record)
    return point_record


def _worker_count(task_count: int) -> int:
    raw = os.environ.get("AUTOBCJ_PROFILE_FAMILY_WORKERS")
    if raw is not None:
        try:
            requested = int(raw)
        except ValueError as exc:
            raise AmplitudeProfileIntegrandFamilyError(
                "AUTOBCJ_PROFILE_FAMILY_WORKERS must be an integer"
            ) from exc
        if requested < 1:
            raise AmplitudeProfileIntegrandFamilyError(
                "AUTOBCJ_PROFILE_FAMILY_WORKERS must be positive"
            )
        return min(task_count, requested)
    return min(task_count, os.cpu_count() or 1, 8)


def _build_payload(
    spec: Mapping[str, Any],
    assembly: Mapping[str, Any],
    point_manifest: Mapping[str, Any],
    registry: Mapping[str, Any],
    fixed_bridge: Mapping[str, Any],
) -> dict[str, Any]:
    points_by_id = {
        point["point_id"]: point for point in point_manifest["payload"]["points"]
    }
    selected_ids = spec["target"]["point_ids"]
    missing = sorted(set(selected_ids) - set(points_by_id))
    if missing:
        raise AmplitudeProfileIntegrandFamilyError(
            f"selected points are absent from the certified manifest: {missing}"
        )
    selected_points = [points_by_id[point_id] for point_id in selected_ids]
    if {point["parity_sheet"] for point in selected_points[:2]} != {"positive", "negative"}:
        raise AmplitudeProfileIntegrandFamilyError("seed-3101 parity pair is incomplete")
    u_values = list(spec["dimension_family"]["construction_u"]) + list(
        spec["dimension_family"]["unseen_holdout_u"]
    )
    tasks = [
        (dict(point), u, dict(spec["target"]), dict(assembly), dict(registry))
        for point in selected_points
        for u in u_values
    ]
    workers = _worker_count(len(tasks))
    if workers == 1:
        snapshots = [_compute_point_u_snapshot(task) for task in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            snapshots = list(executor.map(_compute_point_u_snapshot, tasks))
    by_point: dict[str, dict[int, dict[str, Any]]] = {
        point_id: {} for point_id in selected_ids
    }
    for snapshot in snapshots:
        point_id = snapshot["point_id"]
        u = snapshot["u"]
        if u in by_point[point_id]:
            raise AmplitudeProfileIntegrandFamilyError("duplicate point/u snapshot")
        by_point[point_id][u] = snapshot
    point_families = [
        _build_point_family(points_by_id[point_id], by_point[point_id], spec, assembly)
        for point_id in selected_ids
    ]
    static = assembly["payload"]["static_assembly"]
    ring_channel = next(
        channel
        for channel in static["ring_channels"]
        if channel["ring_id"] == spec["target"]["emitted_ring_id"]
    )
    return {
        "schema_version": 1,
        "status": STATUS,
        "stage_id": spec["stage_id"],
        "spec_hash": canonical_json_hash(dict(spec)),
        "lineage": {
            "graph_color_assembly_certificate_sha256": assembly["content_hash"],
            "graph_color_assembly_spec_sha256": assembly["spec_hash"],
            "formula_coefficient_sha256": static["coefficient_hash"],
            "formula_basis_sha256": static["formula_basis_hash"],
            "assembly_graph_manifest_sha256": static["graph_assembly_manifest_hash"],
            "ring_channel_sha256": ring_channel["channel_hash"],
            "helicity_bundle_sha256": spec["upstream"]["helicity_bundle_sha256"],
            "helicity_point_manifest_sha256": point_manifest["content_hash"],
            "fixed_integrand_bridge_certificate_sha256": fixed_bridge["content_hash"],
            "fixed_integrand_bridge_spec_sha256": fixed_bridge["spec_hash"],
            "fixed_integrand_bridge_module_sha256": _module_sha256(),
            "fixed_bridge_helpers_reused": list(_BRIDGE_HELPERS),
        },
        "target": {
            "ring_id": spec["target"]["emitted_ring_id"],
            "canonical_word": spec["target"]["canonical_word"],
            "helicity_id": spec["target"]["helicity_id"],
            "point_ids": selected_ids,
            "point_selection_api": spec["target"]["point_selection_api"],
            "integral_notation": spec["target"]["integral_notation"],
            "object_interpretation": "R_12345_ring_basis_coefficient_not_single_trace_partial_amplitude",
        },
        "dimension_family": {
            "D_mom_ext": 4,
            "D_pol_ext": 4,
            "D_loop": "symbolic_integral_dimension_not_assigned_an_integer",
            "u_definition": "u=D_spin-2",
            "construction_u": spec["dimension_family"]["construction_u"],
            "unseen_holdout_u": spec["dimension_family"]["unseen_holdout_u"],
            "coefficient_form": "c0+c1*u over the exact prime field",
            "fixed_bridge_dimension_profile_was_not_reused": True,
        },
        "point_families": point_families,
        "point_family_manifest_sha256": canonical_json_hash(point_families),
        "aggregate_exact_audit": {
            "point_count": len(point_families),
            "parity_sheet_count": len(
                {point["parity_sheet"] for point in point_families}
            ),
            "unseen_u_count_per_point": len(
                spec["dimension_family"]["unseen_holdout_u"]
            ),
            "direct_point_u_recomputations": len(point_families)
            * len(spec["dimension_family"]["unseen_holdout_u"]),
            "graph_polynomial_coefficient_checks": sum(
                point["unseen_u_exact_holdouts"][
                    "graph_polynomial_coefficient_checks"
                ]
                for point in point_families
            ),
            "regular_source_coefficient_checks": sum(
                point["unseen_u_exact_holdouts"][
                    "regular_source_coefficient_checks"
                ]
                for point in point_families
            ),
            "external_bubble_source_coefficient_checks": sum(
                point["unseen_u_exact_holdouts"][
                    "external_bubble_source_coefficient_checks"
                ]
                for point in point_families
            ),
            "all_passed": True,
        },
        "claim_boundary": dict(spec["claim_boundary"]),
    }


@functools.lru_cache(maxsize=1)
def _cached_payload(
    spec_json: str,
    assembly_json: str,
    point_json: str,
    registry_json: str,
    bridge_json: str,
) -> str:
    payload = _build_payload(
        json.loads(spec_json),
        json.loads(assembly_json),
        json.loads(point_json),
        json.loads(registry_json),
        json.loads(bridge_json),
    )
    return canonical_json_bytes(payload).decode("utf-8")


def build_amplitude_profile_integrand_family_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> tuple[dict[str, Any], dict[str, Any]]:
    spec, assembly, point_manifest, registry, fixed_bridge = (
        load_amplitude_profile_integrand_family_spec(spec_path, **kwargs)
    )
    payload = json.loads(
        _cached_payload(
            canonical_json_bytes(spec).decode("utf-8"),
            canonical_json_bytes(assembly).decode("utf-8"),
            canonical_json_bytes(point_manifest).decode("utf-8"),
            canonical_json_bytes(registry).decode("utf-8"),
            canonical_json_bytes(fixed_bridge).decode("utf-8"),
        )
    )
    spec_hash = canonical_json_hash(spec)
    helicity_bundle = read_artifact(
        kwargs.get("helicity_bundle_path", DEFAULT_HELICITY_BUNDLE_PATH)
    )
    data = make_artifact(
        artifact_type=DATA_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            assembly["content_hash"],
            helicity_bundle["content_hash"],
            point_manifest["content_hash"],
            fixed_bridge["content_hash"],
        ],
    )
    point_summaries = [
        {
            "point_id": point["point_id"],
            "parity_sheet": point["parity_sheet"],
            "point_family_sha256": point["point_family_sha256"],
            "graph_numerator_manifest_sha256": point[
                "graph_numerator_manifest_sha256"
            ],
            "source_exponent_union_count": point[
                "regular_source_exponent_union"
            ]["source_exponent_union_count"],
            "regular_source_inventory_sha256": point[
                "regular_source_exponent_union"
            ]["inventory_sha256"],
            "union_exponents_sha256": point["regular_source_exponent_union"][
                "union_exponents_sha256"
            ],
            "u2_FDH_source_weight_table_sha256": point[
                "regular_source_exponent_union"
            ]["u2_FDH_materialization"]["source_weight_table_sha256"],
            "external_bubble_family_manifest_sha256": point[
                "external_leg_bubble_affine_residues"
            ]["family_manifest_sha256"],
            "unseen_u_values": point["unseen_u_exact_holdouts"]["values"],
            "graph_holdout_checks": point["unseen_u_exact_holdouts"][
                "graph_polynomial_coefficient_checks"
            ],
        }
        for point in payload["point_families"]
    ]
    certificate_payload = {
        "schema_version": 1,
        "status": STATUS,
        "stage_id": spec["stage_id"],
        "data_artifact_sha256": data["content_hash"],
        "lineage": payload["lineage"],
        "point_summaries": point_summaries,
        "point_summary_manifest_sha256": canonical_json_hash(point_summaries),
        "aggregate_exact_audit": payload["aggregate_exact_audit"],
        "claim_boundary": payload["claim_boundary"],
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[data["content_hash"]],
    )
    return data, certificate


def write_amplitude_profile_integrand_family_artifacts(
    output_directory: str | Path = DEFAULT_OUTPUT_DIRECTORY,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> tuple[Path, Path]:
    data, certificate = build_amplitude_profile_integrand_family_artifacts(
        spec_path, **kwargs
    )
    root = Path(output_directory)
    data_path = root / DEFAULT_DATA_PATH.name
    certificate_path = root / DEFAULT_CERTIFICATE_PATH.name
    write_artifact(data_path, data)
    write_artifact(certificate_path, certificate)
    return data_path, certificate_path


def verify_amplitude_profile_integrand_family_artifacts(
    data: Mapping[str, Any],
    certificate: Mapping[str, Any],
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> AmplitudeProfileIntegrandFamilyVerification:
    verify_artifact(data)
    verify_artifact(certificate)
    if data["artifact_type"] != DATA_ARTIFACT_TYPE:
        raise AmplitudeProfileIntegrandFamilyError("wrong amplitude-profile data artifact type")
    if certificate["artifact_type"] != CERTIFICATE_ARTIFACT_TYPE:
        raise AmplitudeProfileIntegrandFamilyError("wrong amplitude-profile certificate type")
    if certificate["payload"]["data_artifact_sha256"] != data["content_hash"]:
        raise AmplitudeProfileIntegrandFamilyError("certificate does not bind the data artifact")
    if certificate["upstream_hashes"] != [data["content_hash"]]:
        raise AmplitudeProfileIntegrandFamilyError("certificate upstream must be exactly the data artifact")
    boundary = certificate["payload"]["claim_boundary"]
    if (
        boundary["formula_shaped_ansatz_only"] is not True
        or boundary["ring_basis_coefficient_not_single_trace_partial_amplitude"] is not True
        or any(
        boundary[key]
        for key in (
            "single_trace_partial_amplitude_complete",
            "general_ansatz_complete",
            "external_bubble_prescription_complete",
            "ibp_complete",
            "integration_complete",
            "helicity_amplitude_benchmark_complete",
            "gate1_complete",
        )
        )
    ):
        raise AmplitudeProfileIntegrandFamilyError("amplitude-profile certificate crossed its claim boundary")
    expected_data, expected_certificate = build_amplitude_profile_integrand_family_artifacts(
        spec_path, **kwargs
    )
    if canonical_json_bytes(dict(data)) != canonical_json_bytes(expected_data):
        raise AmplitudeProfileIntegrandFamilyError("data artifact differs from strict regeneration")
    if canonical_json_bytes(dict(certificate)) != canonical_json_bytes(expected_certificate):
        raise AmplitudeProfileIntegrandFamilyError("certificate differs from strict regeneration")
    payload = data["payload"]
    point_families = payload["point_families"]
    summaries = certificate["payload"]["point_summaries"]
    return AmplitudeProfileIntegrandFamilyVerification(
        data_hash=data["content_hash"],
        certificate_hash=certificate["content_hash"],
        spec_hash=data["spec_hash"],
        assembly_certificate_hash=payload["lineage"][
            "graph_color_assembly_certificate_sha256"
        ],
        coefficient_hash=payload["lineage"]["formula_coefficient_sha256"],
        point_count=len(point_families),
        parity_sheet_count=payload["aggregate_exact_audit"]["parity_sheet_count"],
        nonzero_color_graphs_per_point=point_families[0]["graph_accounting"][
            "nonzero_color_projection_graphs"
        ],
        regular_graphs_per_point=point_families[0]["graph_accounting"][
            "regular_source_graphs"
        ],
        external_bubble_graphs_per_point=point_families[0]["graph_accounting"][
            "external_bubble_residue_graphs"
        ],
        source_union_term_counts=tuple(
            summary["source_exponent_union_count"] for summary in summaries
        ),
        unseen_u_values=tuple(summaries[0]["unseen_u_values"]),
        graph_holdout_checks=payload["aggregate_exact_audit"][
            "graph_polynomial_coefficient_checks"
        ],
        status=payload["status"],
        ibp_complete=boundary["ibp_complete"],
        gate1_complete=boundary["gate1_complete"],
    )


__all__ = [
    "CERTIFICATE_ARTIFACT_TYPE",
    "DATA_ARTIFACT_TYPE",
    "DEFAULT_ASSEMBLY_CERTIFICATE_PATH",
    "DEFAULT_CERTIFICATE_PATH",
    "DEFAULT_DATA_PATH",
    "DEFAULT_FIXED_BRIDGE_CERTIFICATE_PATH",
    "DEFAULT_HELICITY_BUNDLE_PATH",
    "DEFAULT_HELICITY_POINT_PATH",
    "DEFAULT_OUTPUT_DIRECTORY",
    "DEFAULT_SPEC_PATH",
    "MHV_NONADJACENT_TEN_POINT_PROFILE_STAGE_ID",
    "PROFILE_STAGE_ID",
    "STATUS",
    "AmplitudeProfileIntegrandFamilyError",
    "AmplitudeProfileIntegrandFamilyVerification",
    "amplitude_profile_integrand_family_spec_hash",
    "build_amplitude_profile_integrand_family_artifacts",
    "load_amplitude_profile_integrand_family_spec",
    "validate_amplitude_profile_integrand_family_spec",
    "verify_amplitude_profile_integrand_family_artifacts",
    "write_amplitude_profile_integrand_family_artifacts",
]
