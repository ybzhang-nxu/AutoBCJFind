"""Target-unread Phase-3 H5 symmetry/routing hard-gate successor.

The stage constructed here is deliberately a *readiness* stage.  It closes the
finite ``D5 x P`` routing algebra on the eight frozen H1--H4 sheet seeds and
binds the already registered endpoint evidence, but it does not turn endpoint
samples into rational-function identities.  Until four independently
registered function-theorem roots exist, the final H5 hard gate remains
blocked.

Formal output follows a four-object, root-last state machine: three scientific
objects are built in order, a fresh replay appends one terminal clean root, and
the registered public replay is strictly zero-write.
"""

from __future__ import annotations

import ast
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h5_symmetry_routing_hard_gate_successor_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase3-h5-symmetry-routing-hard-gate-successor"

STAGE_ID = "5pt-phase3-h5-symmetry-routing-hard-gate-successor-v1"
STATUS = "BLOCKED_PHASE3_H5_ROUTING_READY_FUNCTION_THEOREM_ROOTS_MISSING"

CONTRACT_TYPE = "Phase3H5SymmetryRoutingContract"
EVIDENCE_TYPE = "Phase3H5EndpointEvidenceBoundary"
READINESS_TYPE = "Phase3H5SymmetryRoutingHardGateReadiness"
CLEAN_TYPE = "Phase3H5SymmetryRoutingHardGateReadinessCleanReplay"
ARTIFACT_TYPES = (CONTRACT_TYPE, EVIDENCE_TYPE, READINESS_TYPE, CLEAN_TYPE)

LEG_COUNT = 5
SHEET_ORDER = ("positive", "parity_swap")
FAMILY_ORDER = ("H1", "H2", "H3", "H4")
SEED_PROFILE_ORDER = tuple(
    f"{family}_{sheet}" for family in FAMILY_ORDER for sheet in SHEET_ORDER
)

FAMILY_HELICITIES: dict[str, tuple[int, ...]] = {
    "H1": (1, 1, 1, 1, 1),
    "H2": (-1, 1, 1, 1, 1),
    "H3": (-1, -1, 1, 1, 1),
    "H4": (-1, 1, -1, 1, 1),
}
EXPECTED_D5_STABILIZERS: dict[str, tuple[str, ...]] = {
    "H1": ("C0", "C1", "C2", "C3", "C4", "C0R", "C1R", "C2R", "C3R", "C4R"),
    "H2": ("C0", "C0R"),
    "H3": ("C0", "C1R"),
    "H4": ("C0", "C2R"),
}


class Phase3H5SymmetryRoutingError(ValueError):
    """Raised on a source-pin, routing, evidence, or replay violation."""


@dataclass(frozen=True, slots=True)
class AffineRoute:
    """External-leg permutation and affine loop-momentum route.

    ``loop_shift_coefficients`` is represented in
    ``Z^5 / <(1,1,1,1,1)>`` and is canonicalized by fixing its last entry to
    zero.  This quotient is exactly momentum conservation.
    """

    permutation: tuple[int, ...]
    loop_orientation: int
    loop_shift_coefficients: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ReplayResult:
    status: str
    contract_sha256: str
    evidence_sha256: str
    readiness_sha256: str
    clean_replay_sha256: str | None
    file_count: int
    write_count: int
    H5_function_theorem_registered: bool


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects duplicate keys at every nesting level."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.nodes.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in result
        except TypeError as exc:
            raise Phase3H5SymmetryRoutingError("unhashable YAML mapping key") from exc
        if duplicate:
            raise Phase3H5SymmetryRoutingError(
                f"duplicate YAML key rejected recursively: {key!r}"
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H5SymmetryRoutingError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H5SymmetryRoutingError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise Phase3H5SymmetryRoutingError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H5SymmetryRoutingError(f"{label} is not a lowercase SHA-256")
    return value


def _raw_sha256(path: Path) -> str:
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise Phase3H5SymmetryRoutingError(f"cannot read pinned path {path}: {exc}") from exc


def _canonical_shift(values: Sequence[int]) -> tuple[int, ...]:
    if len(values) != LEG_COUNT or any(type(value) is not int for value in values):
        raise Phase3H5SymmetryRoutingError("loop shift must have five integer coefficients")
    baseline = values[-1]
    return tuple(value - baseline for value in values)


IDENTITY_ROUTE = AffineRoute(tuple(range(LEG_COUNT)), 1, (0, 0, 0, 0, 0))
C_ROUTE = AffineRoute((1, 2, 3, 4, 0), 1, (1, 0, 0, 0, 0))
R_ROUTE = AffineRoute((0, 4, 3, 2, 1), -1, (-1, 0, 0, 0, 0))


def compose_routes(first: AffineRoute, second: AffineRoute) -> AffineRoute:
    """Compose routes by applying ``first`` and then ``second``.

    If ``p' = p[first.permutation]`` and
    ``ell' = s_first ell + q_first.p``, applying ``second`` gives the formula
    below.  The final shift is reduced only by momentum conservation.
    """

    for label, route in (("first", first), ("second", second)):
        if sorted(route.permutation) != list(range(LEG_COUNT)):
            raise Phase3H5SymmetryRoutingError(f"{label} route is not a permutation")
        if route.loop_orientation not in {-1, 1}:
            raise Phase3H5SymmetryRoutingError(f"{label} orientation must be +/-1")
    permutation = tuple(
        first.permutation[second.permutation[index]] for index in range(LEG_COUNT)
    )
    shift = [
        second.loop_orientation * first.loop_shift_coefficients[index]
        for index in range(LEG_COUNT)
    ]
    for index, coefficient in enumerate(second.loop_shift_coefficients):
        shift[first.permutation[index]] += coefficient
    return AffineRoute(
        permutation,
        first.loop_orientation * second.loop_orientation,
        _canonical_shift(shift),
    )


def route_power(route: AffineRoute, exponent: int) -> AffineRoute:
    if type(exponent) is not int or exponent < 0:
        raise Phase3H5SymmetryRoutingError("route exponent must be a nonnegative integer")
    result = IDENTITY_ROUTE
    for _ in range(exponent):
        result = compose_routes(result, route)
    return result


def d5_routes() -> dict[str, AffineRoute]:
    routes: dict[str, AffineRoute] = {}
    for exponent in range(5):
        cyclic = route_power(C_ROUTE, exponent)
        routes[f"C{exponent}"] = cyclic
    for exponent in range(5):
        routes[f"C{exponent}R"] = compose_routes(routes[f"C{exponent}"], R_ROUTE)
    if len(routes) != 10 or len(set(routes.values())) != 10:
        raise Phase3H5SymmetryRoutingError("D5 route enumeration is not faithful")
    return routes


def d5_element_order() -> tuple[str, ...]:
    return tuple([f"C{k}" for k in range(5)] + [f"C{k}R" for k in range(5)])


def _route_id(route: AffineRoute, routes: Mapping[str, AffineRoute]) -> str:
    matches = [element_id for element_id, candidate in routes.items() if candidate == route]
    if len(matches) != 1:
        raise Phase3H5SymmetryRoutingError("route composition left the exact D5 closure")
    return matches[0]


def d5_multiplication_table() -> list[dict[str, str]]:
    routes = d5_routes()
    return [
        {
            "first": first,
            "second": second,
            "product": _route_id(compose_routes(routes[first], routes[second]), routes),
        }
        for first in d5_element_order()
        for second in d5_element_order()
    ]


def act_on_word(word: Sequence[int], route: AffineRoute) -> tuple[int, ...]:
    if len(word) != LEG_COUNT or any(value not in {-1, 1} for value in word):
        raise Phase3H5SymmetryRoutingError("helicity word must contain five +/-1 entries")
    return tuple(word[index] for index in route.permutation)


def _sheet_after(sheet: str, parity_power: int) -> str:
    if sheet not in SHEET_ORDER or parity_power not in {0, 1}:
        raise Phase3H5SymmetryRoutingError("invalid parity-sheet action")
    return SHEET_ORDER[SHEET_ORDER.index(sheet) ^ parity_power]


def _route_payload(route: AffineRoute) -> dict[str, Any]:
    return {
        "leg_permutation": list(route.permutation),
        "loop_orientation": route.loop_orientation,
        "loop_shift_coefficients_mod_momentum_conservation": list(
            route.loop_shift_coefficients
        ),
    }


def build_routing_contract() -> dict[str, Any]:
    """Build and internally prove the exact 8 x D5 x P routing ledger."""

    routes = d5_routes()
    order = d5_element_order()
    multiplication = d5_multiplication_table()

    C5 = route_power(C_ROUTE, 5)
    R2 = compose_routes(R_ROUTE, R_ROUTE)
    RCR = compose_routes(compose_routes(R_ROUTE, C_ROUTE), R_ROUTE)
    C_inverse = route_power(C_ROUTE, 4)
    if C5 != IDENTITY_ROUTE or R2 != IDENTITY_ROUTE or RCR != C_inverse:
        raise Phase3H5SymmetryRoutingError("C^5, R^2, or R C R = C^-1 failed")

    # Every entry in the multiplication table is independently checked on the
    # permutation, affine loop route, helicity word, and parity sheet below.
    lookup = {
        (row["first"], row["second"]): row["product"] for row in multiplication
    }
    if len(lookup) != 100:
        raise Phase3H5SymmetryRoutingError("D5 multiplication table is incomplete")

    seed_records: list[dict[str, Any]] = []
    route_records: list[dict[str, Any]] = []
    family_summaries: list[dict[str, Any]] = []
    unique_global_states: set[tuple[str, tuple[int, ...], str]] = set()

    for family in FAMILY_ORDER:
        seed_word = FAMILY_HELICITIES[family]
        stabilizer = tuple(
            element_id
            for element_id in order
            if act_on_word(seed_word, routes[element_id]) == seed_word
        )
        if stabilizer != EXPECTED_D5_STABILIZERS[family]:
            raise Phase3H5SymmetryRoutingError(f"{family} stabilizer changed")
        d5_orbit = {act_on_word(seed_word, route) for route in routes.values()}
        if len(stabilizer) * len(d5_orbit) != 10:
            raise Phase3H5SymmetryRoutingError(f"{family} orbit-stabilizer failed")

        family_states: set[tuple[tuple[int, ...], str]] = set()
        for sheet in SHEET_ORDER:
            seed_id = f"{family}_{sheet}"
            seed_records.append(
                {
                    "seed_profile_id": seed_id,
                    "family_id": family,
                    "sheet": sheet,
                    "helicities": list(seed_word),
                }
            )
            seed_states: set[tuple[tuple[int, ...], str]] = set()
            for element_id in order:
                route = routes[element_id]
                output_word = act_on_word(seed_word, route)
                for parity_power in (0, 1):
                    output_sheet = _sheet_after(sheet, parity_power)
                    state = (output_word, output_sheet)
                    seed_states.add(state)
                    family_states.add(state)
                    unique_global_states.add((family, output_word, output_sheet))
                    route_records.append(
                        {
                            "seed_profile_id": seed_id,
                            "family_id": family,
                            "D5_element_id": element_id,
                            "parity_power": parity_power,
                            "transformation_id": f"{element_id}P{parity_power}",
                            "input_sheet": sheet,
                            "output_sheet": output_sheet,
                            "input_helicities": list(seed_word),
                            "output_helicities": list(output_word),
                            "parity_action_on_helicity_labels": "identity",
                            **_route_payload(route),
                        }
                    )
            expected_seed_orbit = 2 * len(d5_orbit)
            if len(seed_states) != expected_seed_orbit:
                raise Phase3H5SymmetryRoutingError(
                    f"{seed_id} D5 x P orbit cardinality failed"
                )
        if len(family_states) != 2 * len(d5_orbit):
            raise Phase3H5SymmetryRoutingError(f"{family} two-sheet closure failed")
        family_summaries.append(
            {
                "family_id": family,
                "seed_helicities": list(seed_word),
                "D5_stabilizer_ids": list(stabilizer),
                "D5_stabilizer_order": len(stabilizer),
                "D5_helicity_orbit_size": len(d5_orbit),
                "D5xP_word_sheet_orbit_size": 2 * len(d5_orbit),
                "orbit_stabilizer_product": len(stabilizer) * len(d5_orbit),
            }
        )

    if len(seed_records) != 8 or len(route_records) != 160:
        raise Phase3H5SymmetryRoutingError("8 x D5 x P routing ledger count failed")
    if len(unique_global_states) != 32:
        raise Phase3H5SymmetryRoutingError("global routed word/sheet state count changed")

    # Exhaustive representation/action composition: 8 seeds x 100 D5 pairs x
    # 4 parity pairs = 3,200 checks.  P commutes with every D5 element.
    composition_check_count = 0
    for seed in seed_records:
        word = tuple(seed["helicities"])
        sheet = seed["sheet"]
        for first in order:
            for second in order:
                product = lookup[(first, second)]
                sequential_word = act_on_word(
                    act_on_word(word, routes[first]), routes[second]
                )
                direct_word = act_on_word(word, routes[product])
                if sequential_word != direct_word:
                    raise Phase3H5SymmetryRoutingError("helicity route composition failed")
                if compose_routes(routes[first], routes[second]) != routes[product]:
                    raise Phase3H5SymmetryRoutingError("affine route composition failed")
                for first_parity in (0, 1):
                    for second_parity in (0, 1):
                        sequential_sheet = _sheet_after(
                            _sheet_after(sheet, first_parity), second_parity
                        )
                        direct_sheet = _sheet_after(sheet, first_parity ^ second_parity)
                        if sequential_sheet != direct_sheet:
                            raise Phase3H5SymmetryRoutingError("parity action failed")
                        composition_check_count += 1
    if composition_check_count != 3_200:
        raise Phase3H5SymmetryRoutingError("composition check count changed")

    route_table = [
        {"D5_element_id": element_id, **_route_payload(routes[element_id])}
        for element_id in order
    ]
    return {
        "schema_version": 1,
        "group": "D5_x_kinematic_sheet_parity_Z2",
        "D5_element_order": list(order),
        "D5_element_count": 10,
        "parity_element_count": 2,
        "D5xP_element_count": 20,
        "seed_profile_order": list(SEED_PROFILE_ORDER),
        "seed_profile_count": len(seed_records),
        "raw_route_record_count": len(route_records),
        "unique_family_helicity_sheet_state_count": len(unique_global_states),
        "group_relations": {
            "C5_equals_identity": True,
            "R2_equals_identity": True,
            "R_C_R_equals_C_inverse": True,
            "P2_equals_identity": True,
            "P_commutes_with_D5": True,
        },
        "momentum_conservation_route_quotient": (
            "Z^5_mod_span_of_(1,1,1,1,1)_canonical_last_coefficient_zero"
        ),
        "parity_semantics": {
            "kind": "kinematic_sheet_parity_not_helicity_conjugation",
            "acts_on_chart": "exchange_lambda_and_tilde_lambda_before_fixed_helicity_specialization",
            "acts_on_helicity_labels": False,
            "preserves_sij": True,
            "flips_tr5": True,
            "commutes_with_leg_routing": True,
        },
        "route_table": route_table,
        "route_table_sha256": canonical_json_hash(route_table),
        "D5_multiplication_table": multiplication,
        "D5_multiplication_table_sha256": canonical_json_hash(multiplication),
        "seed_records": seed_records,
        "family_orbit_summaries": family_summaries,
        "route_records": route_records,
        "route_records_sha256": canonical_json_hash(route_records),
        "exhaustive_route_composition_check_count": composition_check_count,
        "routing_contract_complete": True,
        "helicity_function_identity_compared": False,
        "endpoint_values_used_as_function_proof": False,
    }


def _claim_boundary() -> dict[str, Any]:
    return {
        "status": STATUS,
        "routing_contract_complete": True,
        "endpoint_evidence_bound": True,
        "H1_function_theorem_registered": False,
        "H2_function_theorem_registered": False,
        "H3_function_theorem_registered": False,
        "H4_function_theorem_registered": False,
        "function_level_symmetry_comparison_executed": False,
        "H5_final_hard_gate_complete": False,
        "helicity_amplitudes_complete": False,
        "full_color_complete": False,
        "factorization_limits_verified": False,
        "scientific_full_numerator_certificate": False,
        "external_target_read": False,
        "formal_H5_function_theorem_artifacts_written": False,
    }


def _validate_source_pins(pins: Mapping[str, Any]) -> None:
    expected = {
        "module",
        "script",
        "test",
        "documentation",
        "artifact_dag",
        "structural_spec",
        "structural_H5_certificate",
        "H1_H2_draft_spec",
        "H3_H4_adapter_spec",
        "H3_H4_source_MI_spec",
        "H3_H4_affine_spec",
        "H3_H4_laurent_spec",
        "H3_H4_P5_spec",
        "forbidden_target_modules",
    }
    _exact_keys(pins, expected, "source pins")
    for name in sorted(expected - {"forbidden_target_modules"}):
        record = _mapping(pins[name], f"source_pins.{name}")
        required = {"path", "raw_sha256"}
        if name == "structural_H5_certificate":
            required |= {"artifact_type", "content_sha256"}
        _exact_keys(record, required, f"source_pins.{name}")
        path = record["path"]
        if not isinstance(path, str) or not path or Path(path).is_absolute():
            raise Phase3H5SymmetryRoutingError(f"invalid source path for {name}")
        expected_raw = _require_hash(record["raw_sha256"], f"{name}.raw_sha256")
        if _raw_sha256(ROOT / path) != expected_raw:
            raise Phase3H5SymmetryRoutingError(f"stale raw source pin for {name}")
        if name == "structural_H5_certificate":
            expected_content = _require_hash(
                record["content_sha256"], "structural H5 content hash"
            )
            try:
                artifact = read_artifact(
                    ROOT / path, expected_content_hash=expected_content
                )
            except ArtifactValidationError as exc:
                raise Phase3H5SymmetryRoutingError(
                    f"structural H5 certificate binding failed: {exc}"
                ) from exc
            if artifact["artifact_type"] != record["artifact_type"]:
                raise Phase3H5SymmetryRoutingError("structural H5 artifact type changed")
    forbidden = _sequence(pins["forbidden_target_modules"], "forbidden target modules")
    if len(forbidden) != 4 or any(not isinstance(item, str) or not item for item in forbidden):
        raise Phase3H5SymmetryRoutingError("forbidden target module registry changed")


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    root = _mapping(spec, "Phase3 H5 symmetry-routing StageSpec")
    _exact_keys(
        root,
        {
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "upstream_evidence",
            "routing_contract",
            "function_root_registry",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        },
        "Phase3 H5 symmetry-routing StageSpec",
    )
    if (
        root["schema_version"] != 1
        or root["stage_id"] != STAGE_ID
        or root["status"] != STATUS
        or root["scope"]
        != "target_unread_H1_H4_D5xP_routing_readiness_not_function_theorem"
    ):
        raise Phase3H5SymmetryRoutingError("StageSpec identity or scope changed")
    _validate_source_pins(_mapping(root["source_pins"], "source pins"))

    evidence = _mapping(root["upstream_evidence"], "upstream evidence")
    _exact_keys(
        evidence,
        {
            "structural_integrand_D5",
            "endpoint_roots",
            "endpoint_evidence_is_not_function_identity",
        },
        "upstream evidence",
    )
    structural = _mapping(evidence["structural_integrand_D5"], "structural D5 evidence")
    _exact_keys(
        structural,
        {
            "certificate_sha256",
            "standard_column_count",
            "orbit_coordinate_count",
            "evidence_level",
            "H5_final_hard_gate_complete",
        },
        "structural D5 evidence",
    )
    expected_structural_hash = root["source_pins"]["structural_H5_certificate"][
        "content_sha256"
    ]
    if structural != {
        "certificate_sha256": expected_structural_hash,
        "standard_column_count": 10_724,
        "orbit_coordinate_count": 1_127,
        "evidence_level": "exact_integrand_coordinate_and_affine_route_interface",
        "H5_final_hard_gate_complete": False,
    }:
        raise Phase3H5SymmetryRoutingError("structural integrand D5 evidence changed")
    endpoint_roots = _sequence(evidence["endpoint_roots"], "endpoint roots")
    expected_endpoint_ids = [
        "H3_H4_adapter",
        "H3_H4_source_MI",
        "H3_H4_affine_u_HV",
        "H3_H4_Laurent",
        "H3_H4_P5_path",
    ]
    if [record.get("evidence_id") for record in endpoint_roots if isinstance(record, Mapping)] != expected_endpoint_ids:
        raise Phase3H5SymmetryRoutingError("endpoint evidence order changed")
    for record in endpoint_roots:
        item = _mapping(record, "endpoint root")
        _exact_keys(
            item,
            {"evidence_id", "registered_root_sha256", "evidence_level", "function_identity"},
            "endpoint root",
        )
        _require_hash(item["registered_root_sha256"], f"{item['evidence_id']} root")
        if item["evidence_level"] != "point_specialized_or_endpoint" or item["function_identity"] is not False:
            raise Phase3H5SymmetryRoutingError("endpoint evidence was promoted to a function claim")
    if evidence["endpoint_evidence_is_not_function_identity"] is not True:
        raise Phase3H5SymmetryRoutingError("endpoint/function claim boundary widened")

    routing = _mapping(root["routing_contract"], "routing contract")
    if dict(routing) != {
        "leg_labels": [0, 1, 2, 3, 4],
        "group": "D5_x_kinematic_sheet_parity_Z2",
        "D5_element_order": list(d5_element_order()),
        "D5xP_element_count": 20,
        "seed_profile_order": list(SEED_PROFILE_ORDER),
        "raw_route_record_count": 160,
        "unique_family_helicity_sheet_state_count": 32,
        "route_quotient": "integer_external_momentum_shifts_mod_total_momentum",
        "parity_does_not_flip_fixed_helicity_labels": True,
        "exact_group_and_route_composition_required": True,
    }:
        raise Phase3H5SymmetryRoutingError("routing contract changed")

    registry = _sequence(root["function_root_registry"], "function root registry")
    if len(registry) != 4 or [record.get("family_id") for record in registry] != list(FAMILY_ORDER):
        raise Phase3H5SymmetryRoutingError("function-root family registry changed")
    for record in registry:
        item = _mapping(record, "function root record")
        _exact_keys(
            item,
            {
                "family_id",
                "registered_function_theorem",
                "function_root_sha256",
                "endpoint_substitution_forbidden",
            },
            "function root record",
        )
        if (
            item["registered_function_theorem"] is not False
            or item["function_root_sha256"] != "UNREGISTERED"
            or item["endpoint_substitution_forbidden"] is not True
        ):
            raise Phase3H5SymmetryRoutingError(
                "this readiness version must remain blocked on all four function roots"
            )

    artifact_contract = _mapping(root["formal_artifact_contract"], "formal artifact contract")
    if dict(artifact_contract) != {
        "artifact_root": "artifacts/phase3-h5-symmetry-routing-hard-gate-successor",
        "ordered_artifact_types": list(ARTIFACT_TYPES),
        "build_prefix_length": 3,
        "build_root_last": True,
        "fresh_replay_appends_clean_root_last": True,
        "registered_public_replay_zero_write": True,
        "recursive_inventory_exact": True,
        "content_addressed_create_once": True,
    }:
        raise Phase3H5SymmetryRoutingError("formal artifact contract changed")

    promotion = _mapping(root["formal_promotion_registry"], "formal promotion registry")
    _exact_keys(
        promotion,
        {
            "registration_state",
            "formal_build_authorized",
            "fresh_replay_authorized",
            "public_zero_write_replay_authorized",
            "contract_sha256",
            "evidence_sha256",
            "readiness_sha256",
            "clean_replay_sha256",
        },
        "formal promotion registry",
    )
    state = promotion["registration_state"]
    if state == "DRAFT_UNREGISTERED":
        if (
            promotion["formal_build_authorized"] is not False
            or promotion["fresh_replay_authorized"] is not False
            or promotion["public_zero_write_replay_authorized"] is not False
            or any(
                promotion[key] != placeholder
                for key, placeholder in (
                    ("contract_sha256", "DRAFT_PENDING_DISCOVERY"),
                    ("evidence_sha256", "DRAFT_PENDING_DISCOVERY"),
                    ("readiness_sha256", "DRAFT_PENDING_DISCOVERY"),
                    ("clean_replay_sha256", "DRAFT_PENDING_DISCOVERY"),
                )
            )
        ):
            raise Phase3H5SymmetryRoutingError("draft promotion registry is inconsistent")
    elif state == "ROUTING_READINESS_BUILD_REGISTERED":
        if (
            promotion["formal_build_authorized"] is not True
            or promotion["fresh_replay_authorized"] is not False
            or promotion["public_zero_write_replay_authorized"] is not False
            or promotion["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY"
        ):
            raise Phase3H5SymmetryRoutingError("build registry is inconsistent")
        for key in ("contract_sha256", "evidence_sha256", "readiness_sha256"):
            _require_hash(promotion[key], f"promotion.{key}")
    elif state == "ROUTING_READINESS_FULLY_REGISTERED":
        if any(
            promotion[key] is not True
            for key in (
                "formal_build_authorized",
                "fresh_replay_authorized",
                "public_zero_write_replay_authorized",
            )
        ):
            raise Phase3H5SymmetryRoutingError("full registry authorization is incomplete")
        for key in (
            "contract_sha256",
            "evidence_sha256",
            "readiness_sha256",
            "clean_replay_sha256",
        ):
            _require_hash(promotion[key], f"promotion.{key}")
    else:
        raise Phase3H5SymmetryRoutingError("unknown promotion registry state")

    if dict(_mapping(root["claim_boundary"], "claim boundary")) != _claim_boundary():
        raise Phase3H5SymmetryRoutingError("claim boundary widened")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        text = Path(path).read_text(encoding="utf-8")
        parsed = yaml.load(text, Loader=_UniqueKeyLoader)
    except Phase3H5SymmetryRoutingError:
        raise
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H5SymmetryRoutingError(f"cannot load H5 StageSpec: {exc}") from exc
    if not isinstance(parsed, dict):
        raise Phase3H5SymmetryRoutingError("H5 StageSpec must contain a mapping")
    validate_stage_spec(parsed)
    return json.loads(canonical_json_bytes(parsed).decode("utf-8"))


def scientific_stage_spec(spec: Mapping[str, Any]) -> dict[str, Any]:
    validate_stage_spec(spec)
    normalized = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    normalized.pop("formal_promotion_registry")
    return normalized


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(scientific_stage_spec(spec))


def _load_and_audit_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    structural_pin = pins["structural_H5_certificate"]
    try:
        structural = read_artifact(
            ROOT / structural_pin["path"],
            expected_content_hash=structural_pin["content_sha256"],
        )
    except ArtifactValidationError as exc:
        raise Phase3H5SymmetryRoutingError(f"cannot bind structural H5: {exc}") from exc
    payload = _mapping(structural["payload"], "structural H5 payload")
    group = _mapping(
        payload.get("signed_D5_group_and_orbit_audit"), "structural signed D5 audit"
    )
    claim = _mapping(payload.get("claim_boundary"), "structural H5 claim boundary")
    if (
        group.get("all_signed_group_relations_exact") is not True
        or group.get("all_active_orbit_character_transports_exact") is not True
        or group.get("standard_column_count") != 10_724
        or group.get("active_required_character_orbit_count") != 1_127
        or claim.get("H5_final_hard_gate_complete") is not False
    ):
        raise Phase3H5SymmetryRoutingError("structural H5 payload claims changed")

    module_source = (ROOT / pins["module"]["path"]).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(module_source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = set(pins["forbidden_target_modules"])
    forbidden_hits = sorted(
        name for name in imported if any(name == item or name.startswith(item + ".") for item in forbidden)
    )
    if forbidden_hits:
        raise Phase3H5SymmetryRoutingError(
            f"target-unread import boundary failed: {forbidden_hits}"
        )

    def pinned_yaml(pin_id: str) -> Mapping[str, Any]:
        path = ROOT / pins[pin_id]["path"]
        try:
            value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
        except Phase3H5SymmetryRoutingError:
            raise
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise Phase3H5SymmetryRoutingError(
                f"cannot audit pinned StageSpec {pin_id}: {exc}"
            ) from exc
        return _mapping(value, f"pinned StageSpec {pin_id}")

    # Bind each endpoint root to the exact registered field in its pinned
    # upstream StageSpec.  Merely accepting an arbitrary 64-character digest
    # here would not establish evidence lineage.
    endpoint_by_id = {
        record["evidence_id"]: record
        for record in spec["upstream_evidence"]["endpoint_roots"]
    }
    endpoint_bindings = (
        (
            "H3_H4_adapter",
            "H3_H4_adapter_spec",
            "PHASE3_H3_H4_FROZEN_PROFILE_ADAPTER_522_READER_NO_STORE_REGISTERED",
            ("registration", "no_store_proof_root_sha256"),
        ),
        (
            "H3_H4_source_MI",
            "H3_H4_source_MI_spec",
            "PHASE3_H3_H4_COMPLETE_SOURCE_MI_STREAM_NO_STORE_REGISTERED",
            ("registration", "registered_total_root_sha256"),
        ),
        (
            "H3_H4_affine_u_HV",
            "H3_H4_affine_spec",
            "PHASE3_H3_H4_AFFINE_U_HV_SOURCE_MI_STREAM_NO_STORE_REGISTERED",
            ("registration", "registered_total_root_sha256"),
        ),
        (
            "H3_H4_Laurent",
            "H3_H4_laurent_spec",
            "PHASE3_H3_H4_LAURENT_POLE_LOG_PRETARGET_NO_STORE_REGISTERED",
            ("registration", "registered_total_root_sha256"),
        ),
        (
            "H3_H4_P5_path",
            "H3_H4_P5_spec",
            "PHASE3_H3_H4_P5_COMPLEX_PATH_HOLOMORPHY_COMPOSITION_NO_STORE_REGISTERED",
            ("registration", "registered_total_root_sha256"),
        ),
    )
    endpoint_binding_audits: list[dict[str, Any]] = []
    pinned_specs: dict[str, Mapping[str, Any]] = {}
    for evidence_id, pin_id, expected_status, root_path in endpoint_bindings:
        upstream_spec = pinned_yaml(pin_id)
        pinned_specs[pin_id] = upstream_spec
        if upstream_spec.get("status") != expected_status:
            raise Phase3H5SymmetryRoutingError(
                f"{evidence_id} registered upstream status changed"
            )
        cursor: Any = upstream_spec
        for component in root_path:
            cursor = _mapping(cursor, f"{evidence_id}.{component}").get(component)
        if cursor != endpoint_by_id[evidence_id]["registered_root_sha256"]:
            raise Phase3H5SymmetryRoutingError(
                f"{evidence_id} root is not bound to its pinned StageSpec"
            )
        endpoint_binding_audits.append(
            {
                "evidence_id": evidence_id,
                "pinned_spec_id": pin_id,
                "registered_status": expected_status,
                "registered_root_sha256": cursor,
                "function_identity": False,
            }
        )

    H1_H2 = pinned_yaml("H1_H2_draft_spec")
    H1_H2_claim = _mapping(H1_H2.get("claim_boundary"), "H1/H2 draft claim boundary")
    if (
        H1_H2_claim.get("H1_function_identity_verified") is not False
        or H1_H2_claim.get("H2_function_identity_verified") is not False
    ):
        raise Phase3H5SymmetryRoutingError("H1/H2 draft/function boundary changed")
    adapter_claim = _mapping(
        pinned_specs["H3_H4_adapter_spec"].get("claim_boundary"),
        "H3/H4 adapter claim boundary",
    )
    source_claim = _mapping(
        pinned_specs["H3_H4_source_MI_spec"].get("claim_boundary"),
        "H3/H4 source claim boundary",
    )
    laurent_spec = pinned_specs["H3_H4_laurent_spec"]
    laurent_residue = _mapping(
        laurent_spec.get("residue_readiness_contract"),
        "H3/H4 Laurent residue boundary",
    )
    P5_claim = _mapping(
        pinned_specs["H3_H4_P5_spec"].get("claim_boundary"),
        "H3/H4 P5 claim boundary",
    )
    if (
        adapter_claim.get("scientific_full_numerator_certificate") is not False
        or source_claim.get("candidate_MI_vector_formally_frozen") is not False
        or laurent_residue.get("point_specialized_vectors_can_prove_functional_residues")
        is not False
        or P5_claim.get("coefficient_function_along_path_claimed") is not False
    ):
        raise Phase3H5SymmetryRoutingError(
            "a point-specialized H3/H4 root was widened to a function theorem"
        )

    snapshots = [
        {
            "pin_id": name,
            "path": record["path"],
            "raw_sha256": record["raw_sha256"],
        }
        for name, record in sorted(pins.items())
        if isinstance(record, Mapping)
    ]
    return {
        "source_snapshot_count": len(snapshots),
        "source_snapshots": snapshots,
        "source_snapshots_sha256": canonical_json_hash(snapshots),
        "structural_H5_certificate_sha256": structural["content_hash"],
        "structural_H5_integrand_route_interface_exact": True,
        "registered_endpoint_root_binding_count": len(endpoint_binding_audits),
        "registered_endpoint_root_binding_audits": endpoint_binding_audits,
        "H1_H2_pinned_claims_both_function_identities_false": True,
        "H3_H4_pinned_endpoint_to_function_promotion_forbidden": True,
        "forbidden_target_import_count": 0,
        "target_values_or_artifacts_read": False,
    }


def _formal_artifacts(spec: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    validate_stage_spec(spec)
    science_hash = scientific_stage_spec_hash(spec)
    inputs = _load_and_audit_inputs(spec)
    routing = build_routing_contract()
    structural_hash = spec["source_pins"]["structural_H5_certificate"]["content_sha256"]

    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science_hash,
        upstream_hashes=[structural_hash],
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "input_snapshot_root_sha256": inputs["source_snapshots_sha256"],
            "routing_contract": routing,
            "claim_boundary": _claim_boundary(),
        },
    )
    endpoint_roots = list(spec["upstream_evidence"]["endpoint_roots"])
    endpoint_hashes = [record["registered_root_sha256"] for record in endpoint_roots]
    evidence = make_artifact(
        artifact_type=EVIDENCE_TYPE,
        spec_hash=science_hash,
        upstream_hashes=[contract["content_hash"], *endpoint_hashes],
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "input_evidence": inputs,
            "structural_integrand_D5": dict(
                spec["upstream_evidence"]["structural_integrand_D5"]
            ),
            "endpoint_roots": endpoint_roots,
            "endpoint_evidence_is_not_function_identity": True,
            "function_root_registry": list(spec["function_root_registry"]),
            "registered_function_root_count": 0,
            "missing_function_root_count": 4,
            "endpoint_substitution_for_function_root_forbidden": True,
            "external_target_read": False,
        },
    )
    blockers = [
        f"{family}_REGISTERED_FUNCTION_THEOREM_ROOT_MISSING" for family in FAMILY_ORDER
    ]
    readiness = make_artifact(
        artifact_type=READINESS_TYPE,
        spec_hash=science_hash,
        upstream_hashes=[contract["content_hash"], evidence["content_hash"]],
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "routing_contract_sha256": contract["content_hash"],
            "endpoint_evidence_sha256": evidence["content_hash"],
            "routing_contract_complete": True,
            "eight_seed_D5xP_closure_complete": True,
            "endpoint_evidence_bound": True,
            "function_theorem_roots_complete": False,
            "function_level_symmetry_comparison_executed": False,
            "ordered_blockers": blockers,
            "blocker_count": len(blockers),
            "H5_function_theorem_registered": False,
            "H5_final_hard_gate_complete": False,
            "claim_boundary": _claim_boundary(),
        },
    )
    return {
        CONTRACT_TYPE: contract,
        EVIDENCE_TYPE: evidence,
        READINESS_TYPE: readiness,
    }


def _serialized_artifact(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(
            artifact,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _artifact_path(output_root: Path, artifact: Mapping[str, Any]) -> Path:
    return output_root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _prefix_inventory(artifacts: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    records = []
    for artifact_type in (CONTRACT_TYPE, EVIDENCE_TYPE, READINESS_TYPE):
        artifact = artifacts[artifact_type]
        raw = _serialized_artifact(artifact)
        records.append(
            {
                "relative_path": f"{artifact_type}/{artifact['content_hash']}.json",
                "artifact_type": artifact_type,
                "content_sha256": artifact["content_hash"],
                "file_sha256": sha256(raw).hexdigest(),
                "size_bytes": len(raw),
            }
        )
    return records


def _clean_artifact(
    spec: Mapping[str, Any], artifacts: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    inventory = _prefix_inventory(artifacts)
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=scientific_stage_spec_hash(spec),
        upstream_hashes=[artifacts[READINESS_TYPE]["content_hash"]],
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "prefix_artifact_count": 3,
            "prefix_inventory": inventory,
            "prefix_inventory_sha256": canonical_json_hash(inventory),
            "fresh_scientific_recompute_equal": True,
            "prefix_bytes_sizes_mtimes_unchanged_before_clean_append": True,
            "clean_replay_is_terminal_root": True,
            "H5_function_theorem_registered": False,
        },
    )


def discover_no_store(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    artifacts = _formal_artifacts(spec)
    clean = _clean_artifact(spec, artifacts)
    routing = artifacts[CONTRACT_TYPE]["payload"]["routing_contract"]
    return {
        "status": STATUS,
        "persistent_write_count": 0,
        "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
        "contract_sha256": artifacts[CONTRACT_TYPE]["content_hash"],
        "evidence_sha256": artifacts[EVIDENCE_TYPE]["content_hash"],
        "readiness_sha256": artifacts[READINESS_TYPE]["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "route_records_sha256": routing["route_records_sha256"],
        "route_composition_sha256": routing["D5_multiplication_table_sha256"],
        "seed_profile_count": routing["seed_profile_count"],
        "D5xP_element_count": routing["D5xP_element_count"],
        "raw_route_record_count": routing["raw_route_record_count"],
        "unique_family_helicity_sheet_state_count": routing[
            "unique_family_helicity_sheet_state_count"
        ],
        "routing_contract_complete": True,
        "H5_function_theorem_registered": False,
        "ordered_blockers": artifacts[READINESS_TYPE]["payload"]["ordered_blockers"],
    }


def inspect_readiness(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> dict[str, Any]:
    discovered = discover_no_store(spec_path=spec_path)
    return {
        "status": discovered["status"],
        "routing_contract_complete": discovered["routing_contract_complete"],
        "seed_profile_count": discovered["seed_profile_count"],
        "D5xP_element_count": discovered["D5xP_element_count"],
        "raw_route_record_count": discovered["raw_route_record_count"],
        "unique_family_helicity_sheet_state_count": discovered[
            "unique_family_helicity_sheet_state_count"
        ],
        "registered_endpoint_root_count": 5,
        "registered_function_root_count": 0,
        "ordered_blockers": discovered["ordered_blockers"],
        "H5_function_theorem_registered": False,
        "H5_final_hard_gate_complete": False,
        "persistent_write_count": 0,
    }


def _snapshot(root: Path) -> dict[str, dict[str, Any]]:
    if not root.exists():
        return {}
    snapshot: dict[str, dict[str, Any]] = {}
    for path in sorted(candidate for candidate in root.rglob("*") if candidate.is_file()):
        relative = path.relative_to(root).as_posix()
        stat = path.stat()
        raw = path.read_bytes()
        snapshot[relative] = {
            "sha256": sha256(raw).hexdigest(),
            "size": len(raw),
            "mtime_ns": stat.st_mtime_ns,
            "inode": stat.st_ino,
        }
    return snapshot


def _expected_paths(artifacts: Mapping[str, Mapping[str, Any]], include_clean: bool) -> set[str]:
    types = ARTIFACT_TYPES if include_clean else ARTIFACT_TYPES[:3]
    return {
        f"{artifact_type}/{artifacts[artifact_type]['content_hash']}.json"
        for artifact_type in types
    }


def _require_exact_inventory(
    root: Path, artifacts: Mapping[str, Mapping[str, Any]], *, include_clean: bool
) -> dict[str, dict[str, Any]]:
    snapshot = _snapshot(root)
    expected = _expected_paths(artifacts, include_clean)
    if set(snapshot) != expected:
        raise Phase3H5SymmetryRoutingError(
            f"formal root inventory mismatch: expected={sorted(expected)}, found={sorted(snapshot)}"
        )
    for artifact_type in (ARTIFACT_TYPES if include_clean else ARTIFACT_TYPES[:3]):
        artifact = artifacts[artifact_type]
        path = _artifact_path(root, artifact)
        try:
            loaded = read_artifact(path, expected_content_hash=artifact["content_hash"])
        except ArtifactValidationError as exc:
            raise Phase3H5SymmetryRoutingError(f"formal artifact invalid: {exc}") from exc
        if canonical_json_bytes(loaded) != canonical_json_bytes(artifact):
            raise Phase3H5SymmetryRoutingError("formal artifact differs from fresh recompute")
        expected_raw = _serialized_artifact(artifact)
        actual_raw = path.read_bytes()
        if actual_raw != expected_raw:
            raise Phase3H5SymmetryRoutingError(
                "formal artifact bytes are not the registered canonical serialization"
            )
    return snapshot


def _write_create_once(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as exc:
        raise Phase3H5SymmetryRoutingError(f"create-once path already exists: {path}") from exc
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise


def _assert_registered_roots(
    spec: Mapping[str, Any], artifacts: Mapping[str, Mapping[str, Any]], *, require_clean: bool
) -> None:
    registry = spec["formal_promotion_registry"]
    expected = {
        "contract_sha256": artifacts[CONTRACT_TYPE]["content_hash"],
        "evidence_sha256": artifacts[EVIDENCE_TYPE]["content_hash"],
        "readiness_sha256": artifacts[READINESS_TYPE]["content_hash"],
    }
    if require_clean:
        expected["clean_replay_sha256"] = artifacts[CLEAN_TYPE]["content_hash"]
    for key, value in expected.items():
        if registry[key] != value:
            raise Phase3H5SymmetryRoutingError(
                f"registered {key} does not match fresh scientific root"
            )


def build_registered(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"]
        not in {"ROUTING_READINESS_BUILD_REGISTERED", "ROUTING_READINESS_FULLY_REGISTERED"}
        or registry["formal_build_authorized"] is not True
    ):
        raise Phase3H5SymmetryRoutingError("formal build is not registered or authorized")
    root = Path(output_root)
    if _snapshot(root):
        raise Phase3H5SymmetryRoutingError("formal build requires an empty artifact root")
    artifacts = _formal_artifacts(spec)
    _assert_registered_roots(spec, artifacts, require_clean=False)
    for artifact_type in ARTIFACT_TYPES[:3]:
        artifact = artifacts[artifact_type]
        _write_create_once(_artifact_path(root, artifact), _serialized_artifact(artifact))
    _require_exact_inventory(root, artifacts, include_clean=False)
    return ReplayResult(
        status=STATUS,
        contract_sha256=artifacts[CONTRACT_TYPE]["content_hash"],
        evidence_sha256=artifacts[EVIDENCE_TYPE]["content_hash"],
        readiness_sha256=artifacts[READINESS_TYPE]["content_hash"],
        clean_replay_sha256=None,
        file_count=3,
        write_count=3,
        H5_function_theorem_registered=False,
    )


def append_fresh_clean_replay(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "ROUTING_READINESS_FULLY_REGISTERED"
        or registry["fresh_replay_authorized"] is not True
    ):
        raise Phase3H5SymmetryRoutingError("fresh clean replay is not registered or authorized")
    root = Path(output_root)
    artifacts = _formal_artifacts(spec)
    clean = _clean_artifact(spec, artifacts)
    artifacts[CLEAN_TYPE] = clean
    _assert_registered_roots(spec, artifacts, require_clean=True)
    before = _require_exact_inventory(root, artifacts, include_clean=False)

    # Fresh scientific regeneration has already happened above.  Re-read the
    # exact prefix immediately at the write boundary and require inode, mtime,
    # size, and bytes to be unchanged before appending the terminal root.
    boundary = _require_exact_inventory(root, artifacts, include_clean=False)
    if before != boundary:
        raise Phase3H5SymmetryRoutingError("build prefix changed during fresh replay")
    _write_create_once(_artifact_path(root, clean), _serialized_artifact(clean))
    _require_exact_inventory(root, artifacts, include_clean=True)
    return ReplayResult(
        status=STATUS,
        contract_sha256=artifacts[CONTRACT_TYPE]["content_hash"],
        evidence_sha256=artifacts[EVIDENCE_TYPE]["content_hash"],
        readiness_sha256=artifacts[READINESS_TYPE]["content_hash"],
        clean_replay_sha256=clean["content_hash"],
        file_count=4,
        write_count=1,
        H5_function_theorem_registered=False,
    )


def public_zero_write_replay(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "ROUTING_READINESS_FULLY_REGISTERED"
        or registry["public_zero_write_replay_authorized"] is not True
    ):
        raise Phase3H5SymmetryRoutingError("public zero-write replay is not registered")
    root = Path(output_root)
    before = _snapshot(root)
    artifacts = _formal_artifacts(spec)
    artifacts[CLEAN_TYPE] = _clean_artifact(spec, artifacts)
    _assert_registered_roots(spec, artifacts, require_clean=True)
    verified = _require_exact_inventory(root, artifacts, include_clean=True)
    after = _snapshot(root)
    if before != verified or verified != after:
        raise Phase3H5SymmetryRoutingError("registered public replay changed formal artifacts")
    return ReplayResult(
        status=STATUS,
        contract_sha256=artifacts[CONTRACT_TYPE]["content_hash"],
        evidence_sha256=artifacts[EVIDENCE_TYPE]["content_hash"],
        readiness_sha256=artifacts[READINESS_TYPE]["content_hash"],
        clean_replay_sha256=artifacts[CLEAN_TYPE]["content_hash"],
        file_count=4,
        write_count=0,
        H5_function_theorem_registered=False,
    )


def replay_result_dict(result: ReplayResult) -> dict[str, Any]:
    return asdict(result)
