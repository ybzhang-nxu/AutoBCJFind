"""Fail-closed Phase-3 H1--H4 gauge hard-gate successor.

This module freezes the *obligations* for the five-leg Ward substitution
``epsilon_i -> k_i``.  It deliberately does not manufacture the missing
functional streams.  Tree Ward checks, point-specialized current-formula
checks, ordinary-source Kira reduction, route-scaleless rows, and the
``P_LSZ`` graph kernel are kept as five different evidence levels.

The production StageSpec is blocked and cannot write formal artifacts.  A
small create-once/root-last protocol is retained for schema testing under a
temporary directory; those tests never promote the scientific gauge gate.
"""

from __future__ import annotations

import ast
from dataclasses import asdict, dataclass
from hashlib import sha256
import importlib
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
    ROOT / "specs/phase3_h1_h4_gauge_hard_gate_successor_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = ROOT / "artifacts/phase3-h1-h4-gauge-hard-gate-successor"

STAGE_ID = "5pt-phase3-h1-h4-gauge-hard-gate-successor-v1"
STATUS = "BLOCKED_ON_40_FUNCTIONAL_GAUGE_STREAMS_AND_FINAL_CANDIDATE_LINEAGE"

CONTRACT_TYPE = "Phase3H1H4GaugeHardGateContract"
WITNESS_TYPE = "Phase3H1H4GaugeWitnessSeparation"
READINESS_TYPE = "Phase3H1H4GaugeHardGateReadiness"
CLEAN_TYPE = "Phase3H1H4GaugeHardGateReadinessCleanReplay"
ARTIFACT_TYPES = (CONTRACT_TYPE, WITNESS_TYPE, READINESS_TYPE, CLEAN_TYPE)

FAMILY_ORDER = ("H1", "H2", "H3", "H4")
SHEET_ORDER = ("positive", "parity_swap")
PROFILE_ORDER = tuple(
    f"{family}_{sheet}" for family in FAMILY_ORDER for sheet in SHEET_ORDER
)
FAMILY_HELICITIES: dict[str, tuple[int, ...]] = {
    "H1": (1, 1, 1, 1, 1),
    "H2": (-1, 1, 1, 1, 1),
    "H3": (-1, -1, 1, 1, 1),
    "H4": (-1, 1, -1, 1, 1),
}
LEG_ORDER = (1, 2, 3, 4, 5)
JOB_IDS = tuple(
    f"{profile}_leg{leg}" for profile in PROFILE_ORDER for leg in LEG_ORDER
)

SOURCE_COUNT = 522
SCALELESS_SOURCE_COUNT = 296
ORDINARY_SOURCE_COUNT = 226
MASTER_COUNT = 11
AFFINE_COEFFICIENT_COUNT = 2
JOB_COUNT = 40
EXACT_FUNCTIONAL_COEFFICIENT_COUNT = 880
FORMAL_GRAPH_COUNT = 25
REGULAR_GRAPH_COUNT = 31

COMBINED_EXPONENTS_SHA256 = (
    "de8bb8abb19fde775973be5e1ff1885443d71f40569705a4362055506f4e379a"
)
SCALELESS_EXPONENTS_SHA256 = (
    "53e7edb2ca5adda2aff43bb4ac7a77dc30fdafbd7854fdff26af32c23adb9ef3"
)
ORDINARY_EXPONENTS_SHA256 = (
    "ab0df3792da916847161382b962fd079dd2b551ce0bd203e2c926f8cd5a526b6"
)
FORMAL_GRAPH_IDS_SHA256 = (
    "8914e234aac5b8f7878432411112dbcc9693abd22f5479b5ddd5bd72cfe34cdf"
)
REGULAR_GRAPH_IDS_SHA256 = (
    "bdf5450bdf80f625d4ee9d13c76333b22375c3d1989eb480d8062a7a91cc8bd6"
)


class Phase3GaugeHardGateError(ValueError):
    """Raised on a source, obligation, witness, or replay violation."""


@dataclass(frozen=True, slots=True)
class ReplayResult:
    status: str
    contract_sha256: str
    witness_sha256: str
    readiness_sha256: str
    clean_replay_sha256: str | None
    file_count: int
    write_count: int
    gauge_hard_gate: bool


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader with recursive duplicate-key rejection."""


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
            raise Phase3GaugeHardGateError("unhashable YAML mapping key") from exc
        if duplicate:
            raise Phase3GaugeHardGateError(
                f"duplicate YAML key rejected recursively: {key!r}"
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3GaugeHardGateError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3GaugeHardGateError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise Phase3GaugeHardGateError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3GaugeHardGateError(f"{label} is not a lowercase SHA-256")
    return value


def _raw_sha256(path: Path) -> str:
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise Phase3GaugeHardGateError(f"cannot read pinned path {path}: {exc}") from exc


def _load_yaml_unvalidated(path: Path, label: str) -> Mapping[str, Any]:
    try:
        parsed = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except Phase3GaugeHardGateError:
        raise
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3GaugeHardGateError(f"cannot read {label}: {exc}") from exc
    return _mapping(parsed, label)


def _claim_boundary() -> dict[str, Any]:
    return {
        "status": STATUS,
        "obligation_ledger_complete": True,
        "historical_tree_or_point_Ward_consumed": False,
        "P_LSZ_formal_graph_witness_bound_separately": True,
        "route_scaleless_296_witness_bound_separately": True,
        "ordinary_226_to_11MI_gate_defined": True,
        "functional_gauge_replacement_stream_count": 0,
        "required_functional_gauge_replacement_stream_count": JOB_COUNT,
        "exact_functional_zero_coefficients_verified": 0,
        "required_exact_functional_zero_coefficients": EXACT_FUNCTIONAL_COEFFICIENT_COUNT,
        "final_reconstructed_candidate_lineage_bound": False,
        "gauge_hard_gate": False,
        "external_target_read": False,
        "formal_production_artifacts_written": False,
        "scientific_full_numerator_certificate": False,
    }


def _expected_job_registry() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for profile in PROFILE_ORDER:
        family, sheet = profile.split("_", 1)
        for leg in LEG_ORDER:
            records.append(
                {
                    "job_id": f"{profile}_leg{leg}",
                    "family_id": family,
                    "parity_sheet": sheet,
                    "profile_id": profile,
                    "helicities": list(FAMILY_HELICITIES[family]),
                    "replaced_external_leg": leg,
                    "registered_functional_stream": False,
                    "source_stream_root_sha256": "UNREGISTERED",
                    "canonical_MI_root_sha256": "UNREGISTERED",
                }
            )
    return records


def build_obligation_ledger() -> dict[str, Any]:
    jobs = _expected_job_registry()
    if len(jobs) != JOB_COUNT or [record["job_id"] for record in jobs] != list(JOB_IDS):
        raise Phase3GaugeHardGateError("gauge job enumeration changed")
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "coefficient_domain": "Frac(Q(d,x,y,z,a,b))[u]_degree_le_1",
        "chart_variable_order": ["d", "x", "y", "z", "a", "b", "u"],
        "family_order": list(FAMILY_ORDER),
        "profile_order": list(PROFILE_ORDER),
        "leg_order": list(LEG_ORDER),
        "job_count": len(jobs),
        "jobs": jobs,
        "jobs_sha256": canonical_json_hash(jobs),
        "per_job_contract": {
            "replacement": "epsilon_i_to_k_i_before_graph_scalarization",
            "target_unread": True,
            "P_LSZ_retained_regular_graph_count": REGULAR_GRAPH_COUNT,
            "P_LSZ_formal_graph_count_bound_separately": FORMAL_GRAPH_COUNT,
            "ordered_source_count": SOURCE_COUNT,
            "route_scaleless_source_count": SCALELESS_SOURCE_COUNT,
            "ordinary_source_count_reduced_to_MI": ORDINARY_SOURCE_COUNT,
            "canonical_shifted_master_count": MASTER_COUNT,
            "affine_u_coefficient_count_per_master": AFFINE_COEFFICIENT_COUNT,
            "ordinary_sources_required_individually_zero": False,
            "summed_canonical_MI_coefficients_required_zero": True,
        },
        "aggregate_obligations": {
            "ordered_source_slots": JOB_COUNT * SOURCE_COUNT,
            "route_scaleless_witness_bindings": JOB_COUNT * SCALELESS_SOURCE_COUNT,
            "ordinary_source_reduction_bindings": JOB_COUNT * ORDINARY_SOURCE_COUNT,
            "canonical_MI_affine_pairs": JOB_COUNT * MASTER_COUNT,
            "exact_functional_zero_coefficients": EXACT_FUNCTIONAL_COEFFICIENT_COUNT,
            "formal_graph_P_LSZ_bindings": JOB_COUNT * FORMAL_GRAPH_COUNT,
            "retained_regular_graph_bindings": JOB_COUNT * REGULAR_GRAPH_COUNT,
        },
        "point_or_tree_Ward_evidence_can_discharge_job": False,
        "endpoint_specialization_can_discharge_job": False,
        "ledger_complete": True,
    }


def _validate_source_pins(pins: Mapping[str, Any]) -> None:
    expected = {
        "module",
        "script",
        "test",
        "documentation",
        "artifact_dag",
        "gate0_module",
        "gate0_spec",
        "helicity_module",
        "helicity_spec",
        "single_minus_module",
        "single_minus_spec",
        "H1_H2_successor_module",
        "H1_H2_successor_spec_science",
        "H3_H4_functional_module",
        "H3_H4_functional_spec",
        "particular_11MI_spec",
        "old_472_spec",
        "old_472_table",
        "route_scaleless_module",
        "route_scaleless_spec",
        "route_scaleless_witness",
        "promoted_522_spec",
        "promoted_522_table",
        "P_LSZ_module",
        "P_LSZ_spec",
        "P_LSZ_graph_audit",
        "forbidden_target_modules",
    }
    _exact_keys(pins, expected, "source pins")
    for name in sorted(expected - {"forbidden_target_modules", "H1_H2_successor_spec_science"}):
        record = _mapping(pins[name], f"source_pins.{name}")
        required = {"path", "raw_sha256"}
        if name in {
            "old_472_table",
            "route_scaleless_witness",
            "promoted_522_table",
            "P_LSZ_graph_audit",
        }:
            required |= {"artifact_type", "content_sha256"}
        _exact_keys(record, required, f"source_pins.{name}")
        logical = record["path"]
        if not isinstance(logical, str) or not logical or Path(logical).is_absolute():
            raise Phase3GaugeHardGateError(f"invalid source path for {name}")
        if _raw_sha256(ROOT / logical) != _require_hash(
            record["raw_sha256"], f"source_pins.{name}.raw_sha256"
        ):
            raise Phase3GaugeHardGateError(f"stale raw source pin for {name}")
        if "content_sha256" in record:
            _require_hash(record["content_sha256"], f"{name}.content_sha256")

    science = _mapping(
        pins["H1_H2_successor_spec_science"],
        "source_pins.H1_H2_successor_spec_science",
    )
    _exact_keys(science, {"path", "scientific_sha256"}, "H1/H2 science pin")
    logical = science["path"]
    if not isinstance(logical, str) or not logical or Path(logical).is_absolute():
        raise Phase3GaugeHardGateError("invalid H1/H2 successor StageSpec path")
    expected_science = _require_hash(science["scientific_sha256"], "H1/H2 science hash")
    try:
        successor = importlib.import_module(
            "autobcj_minireplay.phase3_h1_h2_rational_function_formal_successor"
        )
        H1_spec = successor.load_stage_spec(ROOT / logical, verify_pins=False)
        observed_science = successor.stage_spec_scientific_hash(H1_spec)
    except Exception as exc:
        raise Phase3GaugeHardGateError(
            f"cannot verify H1/H2 registration-normalized science pin: {exc}"
        ) from exc
    if observed_science != expected_science:
        raise Phase3GaugeHardGateError("stale H1/H2 successor scientific pin")

    forbidden = _sequence(pins["forbidden_target_modules"], "forbidden target modules")
    if len(forbidden) < 4 or any(not isinstance(item, str) or not item for item in forbidden):
        raise Phase3GaugeHardGateError("forbidden target module registry changed")


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    root = _mapping(spec, "Gauge hard-gate StageSpec")
    _exact_keys(
        root,
        {
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "historical_evidence_boundary",
            "reduction_witness_contract",
            "P_LSZ_witness_contract",
            "gauge_job_contract",
            "functional_stream_registry",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        },
        "Gauge hard-gate StageSpec",
    )
    if (
        root["schema_version"] != 1
        or root["stage_id"] != STAGE_ID
        or root["status"] != STATUS
        or root["scope"]
        != "target_unread_functional_epsilon_to_k_MI_zero_readiness_not_a_gauge_proof"
    ):
        raise Phase3GaugeHardGateError("StageSpec identity or scope changed")
    _validate_source_pins(_mapping(root["source_pins"], "source pins"))

    historical = _mapping(root["historical_evidence_boundary"], "historical evidence")
    _exact_keys(
        historical,
        {"records", "all_records_historical_not_consumed", "point_or_tree_cannot_prove_functional_MI_zero"},
        "historical evidence",
    )
    records = _sequence(historical["records"], "historical evidence records")
    expected_ids = [
        "gate0_T1_T2_four_five_point_tree_Ward",
        "exact_helicity_adjacent_MHV_tree_Ward",
        "single_minus_ten_point_tree_Ward_inside_current_formula_stage",
        "H1_H2_normal_polarization_functional_successor",
        "H3_H4_normal_polarization_functional_readiness",
        "affine_particular_normal_helicity_11MI_matrix",
    ]
    if [item.get("evidence_id") for item in records if isinstance(item, Mapping)] != expected_ids:
        raise Phase3GaugeHardGateError("historical evidence order changed")
    for item in records:
        record = _mapping(item, "historical evidence record")
        if record.get("consumed_by_gauge_hard_gate") is not False:
            raise Phase3GaugeHardGateError("historical evidence was promoted into gauge proof")
    if (
        historical["all_records_historical_not_consumed"] is not True
        or historical["point_or_tree_cannot_prove_functional_MI_zero"] is not True
    ):
        raise Phase3GaugeHardGateError("historical evidence boundary widened")

    reduction = _mapping(root["reduction_witness_contract"], "reduction witness")
    expected_reduction = {
        "old_472": {
            "source_count": 472,
            "route_scaleless_count": 296,
            "ordinary_count": 176,
            "canonical_shifted_master_count": MASTER_COUNT,
            "may_substitute_for_522": False,
        },
        "promoted_522": {
            "source_count": SOURCE_COUNT,
            "route_scaleless_count": SCALELESS_SOURCE_COUNT,
            "ordinary_count": ORDINARY_SOURCE_COUNT,
            "promoted_ordinary_extension_count": 50,
            "canonical_shifted_master_count": MASTER_COUNT,
            "ordered_exponents_sha256": COMBINED_EXPONENTS_SHA256,
            "route_scaleless_exponents_sha256": SCALELESS_EXPONENTS_SHA256,
            "ordinary_exponents_sha256": ORDINARY_EXPONENTS_SHA256,
        },
        "scaleless_rows_require_independent_route_witness": True,
        "ordinary_rows_are_summed_through_Kira_before_zero_test": True,
        "ordinary_source_coefficients_individually_zero_required": False,
    }
    if dict(reduction) != expected_reduction:
        raise Phase3GaugeHardGateError("472/522 reduction witness contract changed")

    p_lsz = _mapping(root["P_LSZ_witness_contract"], "P_LSZ witness")
    expected_p_lsz = {
        "domain_dimension": 56,
        "rank": REGULAR_GRAPH_COUNT,
        "kernel_dimension": FORMAL_GRAPH_COUNT,
        "formal_graph_count": FORMAL_GRAPH_COUNT,
        "regular_graph_count": REGULAR_GRAPH_COUNT,
        "graphs_per_external_leg": 5,
        "formal_graph_ids_sha256": FORMAL_GRAPH_IDS_SHA256,
        "regular_graph_ids_sha256": REGULAR_GRAPH_IDS_SHA256,
        "acts_before_helicity_scalarization": True,
        "formal_graphs_are_not_called_scaleless_IBP_or_integration_zero": True,
        "witness_namespace": "formal_external_graph_ids",
        "strictly_separate_from_296_source_exponent_namespace": True,
    }
    if dict(p_lsz) != expected_p_lsz:
        raise Phase3GaugeHardGateError("P_LSZ witness contract changed")

    jobs = _mapping(root["gauge_job_contract"], "gauge job contract")
    expected_jobs = {
        "families": list(FAMILY_ORDER),
        "parity_sheets": list(SHEET_ORDER),
        "external_legs": list(LEG_ORDER),
        "job_order": list(JOB_IDS),
        "job_count": JOB_COUNT,
        "coefficient_domain": "Frac(Q(d,x,y,z,a,b))[u]_degree_le_1",
        "ordered_source_count_per_job": SOURCE_COUNT,
        "route_scaleless_count_per_job": SCALELESS_SOURCE_COUNT,
        "ordinary_count_per_job": ORDINARY_SOURCE_COUNT,
        "canonical_shifted_master_count_per_job": MASTER_COUNT,
        "affine_u_coefficients_per_master": AFFINE_COEFFICIENT_COUNT,
        "exact_functional_zero_coefficient_count": EXACT_FUNCTIONAL_COEFFICIENT_COUNT,
        "replacement_before_graph_scalarization": True,
        "target_unread": True,
    }
    if dict(jobs) != expected_jobs:
        raise Phase3GaugeHardGateError("40-job gauge contract changed")

    registry = _sequence(root["functional_stream_registry"], "functional stream registry")
    if list(registry) != _expected_job_registry():
        raise Phase3GaugeHardGateError("functional stream registry must remain 40-way blocked")

    formal = _mapping(root["formal_artifact_contract"], "formal artifact contract")
    if dict(formal) != {
        "artifact_root": "artifacts/phase3-h1-h4-gauge-hard-gate-successor",
        "ordered_artifact_types": list(ARTIFACT_TYPES),
        "build_prefix_length": 3,
        "build_root_last": True,
        "fresh_replay_appends_clean_root_last": True,
        "registered_public_replay_zero_write": True,
        "recursive_inventory_exact": True,
        "content_addressed_create_once": True,
        "production_formal_write_forbidden_while_blocked": True,
        "synthetic_protocol_tests_tmp_only": True,
    }:
        raise Phase3GaugeHardGateError("formal artifact contract changed")

    promotion = _mapping(root["formal_promotion_registry"], "formal promotion registry")
    _exact_keys(
        promotion,
        {
            "registration_state",
            "formal_build_authorized",
            "fresh_replay_authorized",
            "public_zero_write_replay_authorized",
            "contract_sha256",
            "witness_sha256",
            "readiness_sha256",
            "clean_replay_sha256",
        },
        "formal promotion registry",
    )
    state = promotion["registration_state"]
    if state == "DRAFT_BLOCKED_UNREGISTERED":
        if (
            any(
                promotion[key] is not False
                for key in (
                    "formal_build_authorized",
                    "fresh_replay_authorized",
                    "public_zero_write_replay_authorized",
                )
            )
            or any(
                promotion[key] != "DRAFT_PENDING_DISCOVERY"
                for key in (
                    "contract_sha256",
                    "witness_sha256",
                    "readiness_sha256",
                    "clean_replay_sha256",
                )
            )
        ):
            raise Phase3GaugeHardGateError("draft promotion registry is inconsistent")
    elif state == "SYNTHETIC_PROTOCOL_BUILD_REGISTERED":
        if (
            promotion["formal_build_authorized"] is not True
            or promotion["fresh_replay_authorized"] is not False
            or promotion["public_zero_write_replay_authorized"] is not False
            or promotion["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY"
        ):
            raise Phase3GaugeHardGateError("synthetic build registry is inconsistent")
        for key in ("contract_sha256", "witness_sha256", "readiness_sha256"):
            _require_hash(promotion[key], key)
    elif state == "SYNTHETIC_PROTOCOL_FULLY_REGISTERED":
        if any(
            promotion[key] is not True
            for key in (
                "formal_build_authorized",
                "fresh_replay_authorized",
                "public_zero_write_replay_authorized",
            )
        ):
            raise Phase3GaugeHardGateError("synthetic full registry is incomplete")
        for key in (
            "contract_sha256",
            "witness_sha256",
            "readiness_sha256",
            "clean_replay_sha256",
        ):
            _require_hash(promotion[key], key)
    else:
        raise Phase3GaugeHardGateError("unknown promotion registry state")

    if dict(_mapping(root["claim_boundary"], "claim boundary")) != _claim_boundary():
        raise Phase3GaugeHardGateError("gauge claim boundary widened")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    parsed = _load_yaml_unvalidated(Path(path), "Gauge hard-gate StageSpec")
    validate_stage_spec(parsed)
    return json.loads(canonical_json_bytes(parsed).decode("utf-8"))


def scientific_stage_spec(spec: Mapping[str, Any]) -> dict[str, Any]:
    validate_stage_spec(spec)
    normalized = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    normalized.pop("formal_promotion_registry")
    return normalized


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(scientific_stage_spec(spec))


def _read_pinned_artifact(
    pins: Mapping[str, Any], pin_id: str
) -> dict[str, Any]:
    pin = _mapping(pins[pin_id], f"source_pins.{pin_id}")
    try:
        artifact = read_artifact(
            ROOT / pin["path"], expected_content_hash=pin["content_sha256"]
        )
    except ArtifactValidationError as exc:
        raise Phase3GaugeHardGateError(f"invalid pinned artifact {pin_id}: {exc}") from exc
    if artifact["artifact_type"] != pin["artifact_type"]:
        raise Phase3GaugeHardGateError(f"pinned artifact type changed for {pin_id}")
    return artifact


def _load_and_audit_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    imported: set[str] = set()
    for pin_id in ("module", "script"):
        source = (ROOT / pins[pin_id]["path"]).read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
    forbidden = set(pins["forbidden_target_modules"])
    forbidden_hits = sorted(
        name
        for name in imported
        if any(name == target or name.startswith(target + ".") for target in forbidden)
    )
    if forbidden_hits:
        raise Phase3GaugeHardGateError(
            f"target-unread import boundary failed: {forbidden_hits}"
        )
    gate0 = _load_yaml_unvalidated(ROOT / pins["gate0_spec"]["path"], "Gate0 StageSpec")
    helicity = _load_yaml_unvalidated(
        ROOT / pins["helicity_spec"]["path"], "helicity StageSpec"
    )
    single = _load_yaml_unvalidated(
        ROOT / pins["single_minus_spec"]["path"], "single-minus StageSpec"
    )
    H3_H4 = _load_yaml_unvalidated(
        ROOT / pins["H3_H4_functional_spec"]["path"], "H3/H4 functional StageSpec"
    )
    particular = _load_yaml_unvalidated(
        ROOT / pins["particular_11MI_spec"]["path"], "particular 11MI StageSpec"
    )
    if gate0["acceptance"]["ward_leg_check_count"] != 36:
        raise Phase3GaugeHardGateError("Gate0 tree Ward evidence changed")
    if (
        helicity["acceptance"]["one_loop_benchmark_complete_on_success"] is not False
        or helicity["benchmark_interfaces"][0]["status"] != "KINEMATICS_ONLY_NOT_RUN"
    ):
        raise Phase3GaugeHardGateError("tree-only helicity boundary changed")
    if (
        single["scope"]["helicity_id"] != "single_minus"
        or single["lsz_amputated_scope"]["single_minus_tree_ward_zero_required"] is not True
        or single["predeclared_ansatz_and_holdout"]["function_theorem_claimed"] is not False
    ):
        raise Phase3GaugeHardGateError("single-minus point/function boundary changed")
    H3_claim = _mapping(H3_H4["claim_boundary"], "H3/H4 claim boundary")
    if (
        H3_claim["full_31_graph_functional_522_source_stream_complete"] is not False
        or H3_claim["functional_Kira_coefficient_residue_gate_executed"] is not False
    ):
        raise Phase3GaugeHardGateError("H3/H4 readiness was widened")
    particular_claim = _mapping(particular["claim_boundary"], "particular claim boundary")
    if (
        particular_claim["H1_H6_validated"] is not False
        or particular_claim["scientific_full_numerator_certificate"] is not False
    ):
        raise Phase3GaugeHardGateError("particular 11MI evidence was widened")

    old = _read_pinned_artifact(pins, "old_472_table")
    route = _read_pinned_artifact(pins, "route_scaleless_witness")
    promoted = _read_pinned_artifact(pins, "promoted_522_table")
    graph = _read_pinned_artifact(pins, "P_LSZ_graph_audit")
    old_coverage = _mapping(old["payload"]["source_coverage"], "old source coverage")
    old_bases = _mapping(old["payload"]["bases"], "old MI bases")
    if (
        old_coverage["source_count"] != 472
        or old_coverage["symbolic_zero_count"] != 296
        or old_coverage["ordinary_nonzero_count"] != 176
    ):
        raise Phase3GaugeHardGateError("old 472 reduction partition changed")
    route_payload = _mapping(route["payload"], "independent route-scaleless witness")
    if (
        route_payload["actual_row_count"] != SCALELESS_SOURCE_COUNT
        or route_payload["actual_rows_sha256"] != SCALELESS_EXPONENTS_SHA256
        or route_payload["route_scaleless_class_counts"]
        != {
            "adjacent_massless_external_bubble_after_loop_shift": 100,
            "massless_tadpole_after_loop_shift": 175,
            "polynomial_no_loop_denominator": 21,
        }
        or route_payload["all_296_independently_dimreg_scaleless_zero"] is not True
        or route_payload["raw_integralfamily_routes_and_kinematics_parsed_live"]
        is not True
        or route_payload["normalized_kira_scaleless_witness_consumed"] is not False
        or route_payload["formal_external_graphs_called_scaleless_or_IBP_zero"]
        is not False
    ):
        raise Phase3GaugeHardGateError("independent 296-row route witness changed")
    promoted_payload = promoted["payload"]
    promoted_coverage = _mapping(promoted_payload["source_coverage"], "522 source coverage")
    promoted_bases = _mapping(promoted_payload["bases"], "522 MI bases")
    if (
        len(old_bases["shifted_master_ids"]) != MASTER_COUNT
        or old_bases["shifted_master_ids"] != promoted_bases["shifted_master_ids"]
        or len(promoted_bases["same_D_master_ids"]) != MASTER_COUNT
    ):
        raise Phase3GaugeHardGateError("canonical 11-master basis changed")
    rows = _sequence(promoted_payload["rows"], "522 reduction rows")
    zero_exponents = [row["indices"] for row in rows if row["symbolic_zero"]]
    ordinary_exponents = [row["indices"] for row in rows if not row["symbolic_zero"]]
    if (
        promoted_coverage["source_count"] != SOURCE_COUNT
        or promoted_coverage["symbolic_zero_count"] != SCALELESS_SOURCE_COUNT
        or promoted_coverage["ordinary_nonzero_count"] != ORDINARY_SOURCE_COUNT
        or promoted_coverage["ordered_exponents_sha256"] != COMBINED_EXPONENTS_SHA256
        or canonical_json_hash(zero_exponents) != SCALELESS_EXPONENTS_SHA256
        or canonical_json_hash(ordinary_exponents) != ORDINARY_EXPONENTS_SHA256
    ):
        raise Phase3GaugeHardGateError("promoted 522 reduction partition changed")

    graph_payload = graph["payload"]
    formal_records = _sequence(graph_payload["formal_graph_records"], "formal graphs")
    regular_records = _sequence(graph_payload["regular_graph_records"], "regular graphs")
    formal_ids = sorted(record["graph_id"] for record in formal_records)
    regular_ids = sorted(record[0] for record in regular_records)
    per_leg = _sequence(
        graph_payload["kernel_graphs_by_external_leg"], "kernel graphs by leg"
    )
    if (
        graph_payload["P_LSZ_domain_dimension"] != 56
        or graph_payload["P_LSZ_rank"] != REGULAR_GRAPH_COUNT
        or graph_payload["P_LSZ_kernel_dimension"] != FORMAL_GRAPH_COUNT
        or len(formal_ids) != FORMAL_GRAPH_COUNT
        or len(regular_ids) != REGULAR_GRAPH_COUNT
        or canonical_json_hash(formal_ids) != FORMAL_GRAPH_IDS_SHA256
        or canonical_json_hash(regular_ids) != REGULAR_GRAPH_IDS_SHA256
        or len(per_leg) != 5
        or any(record["kernel_graph_count"] != 5 for record in per_leg)
        or graph_payload["formal_external_bubbles_called_scaleless_IBP_or_integration_zero"]
        is not False
    ):
        raise Phase3GaugeHardGateError("P_LSZ graph witness changed")

    # Source exponents and graph IDs are different typed namespaces.  Their
    # commitments and uses stay separate throughout the formal evidence.
    source_tokens = {tuple(row["indices"]) for row in rows}
    if len(source_tokens) != SOURCE_COUNT or set(formal_ids) & set(regular_ids):
        raise Phase3GaugeHardGateError("source or graph witness namespace is not disjoint")

    snapshots = [
        {
            "pin_id": name,
            "path": record["path"],
            "commitment": record.get("raw_sha256", record.get("scientific_sha256")),
        }
        for name, record in sorted(pins.items())
        if isinstance(record, Mapping)
    ]
    return {
        "source_snapshot_count": len(snapshots),
        "source_snapshots": snapshots,
        "source_snapshots_sha256": canonical_json_hash(snapshots),
        "historical_evidence": {
            "Gate0_tree_Ward_backend_leg_checks": 36,
            "single_minus_tree_Ward_checks_inside_point_stage": 100,
            "all_historical_records_consumed_by_gauge_gate": False,
        },
        "old_472_partition": [472, 296, 176, MASTER_COUNT],
        "promoted_522_partition": [SOURCE_COUNT, SCALELESS_SOURCE_COUNT, ORDINARY_SOURCE_COUNT, MASTER_COUNT],
        "ordered_522_exponents_sha256": COMBINED_EXPONENTS_SHA256,
        "route_scaleless_296_exponents_sha256": SCALELESS_EXPONENTS_SHA256,
        "independent_route_scaleless_witness_sha256": route["content_hash"],
        "ordinary_226_exponents_sha256": ORDINARY_EXPONENTS_SHA256,
        "P_LSZ_partition": [56, REGULAR_GRAPH_COUNT, FORMAL_GRAPH_COUNT],
        "formal_graph_ids_sha256": FORMAL_GRAPH_IDS_SHA256,
        "regular_graph_ids_sha256": REGULAR_GRAPH_IDS_SHA256,
        "witness_namespaces_strictly_separate": True,
        "forbidden_target_import_count": 0,
        "external_target_read": False,
    }


def _formal_artifacts(spec: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    validate_stage_spec(spec)
    science_hash = scientific_stage_spec_hash(spec)
    inputs = _load_and_audit_inputs(spec)
    ledger = build_obligation_ledger()
    source_roots = [
        spec["source_pins"][name]["content_sha256"]
        for name in (
            "old_472_table",
            "route_scaleless_witness",
            "promoted_522_table",
            "P_LSZ_graph_audit",
        )
    ]
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science_hash,
        upstream_hashes=source_roots,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "input_snapshot_root_sha256": inputs["source_snapshots_sha256"],
            "obligation_ledger": ledger,
            "claim_boundary": _claim_boundary(),
        },
    )
    witness = make_artifact(
        artifact_type=WITNESS_TYPE,
        spec_hash=science_hash,
        upstream_hashes=[contract["content_hash"], *source_roots],
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "input_audit": inputs,
            "source_witness_namespace": {
                "kind": "canonical_five_index_exponents",
                "count": SOURCE_COUNT,
                "route_scaleless_count": SCALELESS_SOURCE_COUNT,
                "ordinary_count": ORDINARY_SOURCE_COUNT,
                "route_scaleless_exponents_sha256": SCALELESS_EXPONENTS_SHA256,
                "ordinary_exponents_sha256": ORDINARY_EXPONENTS_SHA256,
            },
            "graph_witness_namespace": {
                "kind": "formal_external_graph_ids",
                "formal_count": FORMAL_GRAPH_COUNT,
                "regular_count": REGULAR_GRAPH_COUNT,
                "formal_graph_ids_sha256": FORMAL_GRAPH_IDS_SHA256,
                "regular_graph_ids_sha256": REGULAR_GRAPH_IDS_SHA256,
            },
            "P_LSZ_25_graphs_not_counted_among_296_scaleless_sources": True,
            "formal_graphs_called_scaleless_IBP_or_integration_zero": False,
            "historical_tree_or_point_Ward_consumed": False,
            "witness_separation_complete": True,
        },
    )
    blockers = ["FINAL_RECONSTRUCTED_CANDIDATE_LINEAGE_MISSING"] + [
        f"{job_id}_FUNCTIONAL_GAUGE_STREAM_MISSING" for job_id in JOB_IDS
    ]
    readiness = make_artifact(
        artifact_type=READINESS_TYPE,
        spec_hash=science_hash,
        upstream_hashes=[contract["content_hash"], witness["content_hash"]],
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "contract_sha256": contract["content_hash"],
            "witness_sha256": witness["content_hash"],
            "obligation_job_count": JOB_COUNT,
            "registered_functional_gauge_stream_count": 0,
            "required_functional_gauge_stream_count": JOB_COUNT,
            "verified_exact_functional_zero_coefficient_count": 0,
            "required_exact_functional_zero_coefficient_count": EXACT_FUNCTIONAL_COEFFICIENT_COUNT,
            "historical_tree_or_point_Ward_evidence_level": "historical_not_consumed",
            "ordered_blockers": blockers,
            "blocker_count": len(blockers),
            "gauge_hard_gate": False,
            "claim_boundary": _claim_boundary(),
        },
    )
    return {CONTRACT_TYPE: contract, WITNESS_TYPE: witness, READINESS_TYPE: readiness}


def _serialized_artifact(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(artifact, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        + "\n"
    ).encode("utf-8")


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _prefix_inventory(artifacts: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    records = []
    for artifact_type in ARTIFACT_TYPES[:3]:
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
            "gauge_hard_gate": False,
            "synthetic_protocol_only": True,
        },
    )


def discover_no_store(*, spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    artifacts = _formal_artifacts(spec)
    clean = _clean_artifact(spec, artifacts)
    return {
        "status": STATUS,
        "persistent_write_count": 0,
        "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
        "contract_sha256": artifacts[CONTRACT_TYPE]["content_hash"],
        "witness_sha256": artifacts[WITNESS_TYPE]["content_hash"],
        "readiness_sha256": artifacts[READINESS_TYPE]["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "gauge_job_count": JOB_COUNT,
        "source_partition": [SOURCE_COUNT, SCALELESS_SOURCE_COUNT, ORDINARY_SOURCE_COUNT],
        "P_LSZ_partition": [56, REGULAR_GRAPH_COUNT, FORMAL_GRAPH_COUNT],
        "required_exact_functional_zero_coefficient_count": EXACT_FUNCTIONAL_COEFFICIENT_COUNT,
        "registered_functional_gauge_stream_count": 0,
        "gauge_hard_gate": False,
        "ordered_blockers": artifacts[READINESS_TYPE]["payload"]["ordered_blockers"],
    }


def inspect_readiness(*, spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    discovered = discover_no_store(spec_path=spec_path)
    return {
        "status": discovered["status"],
        "gauge_job_count": discovered["gauge_job_count"],
        "source_partition": discovered["source_partition"],
        "P_LSZ_partition": discovered["P_LSZ_partition"],
        "required_exact_functional_zero_coefficient_count": discovered[
            "required_exact_functional_zero_coefficient_count"
        ],
        "registered_functional_gauge_stream_count": 0,
        "historical_tree_or_point_Ward_evidence_level": "historical_not_consumed",
        "ordered_blockers": discovered["ordered_blockers"],
        "gauge_hard_gate": False,
        "persistent_write_count": 0,
    }


def validate_synthetic_functional_bundle(bundle: Mapping[str, Any]) -> dict[str, Any]:
    """Exercise the future gate schema without making a scientific claim.

    Synthetic source IDs are intentionally not physical exponents.  The
    routine tests cardinalities, namespace separation, per-job completeness,
    target-unread flags, and all 880 exact integer-zero slots.  A successful
    return still sets ``scientific_gauge_hard_gate`` to ``False``.
    """

    payload = _mapping(bundle, "synthetic functional bundle")
    _exact_keys(
        payload,
        {"schema_version", "synthetic_only", "source_registry", "P_LSZ_registry", "jobs"},
        "synthetic functional bundle",
    )
    if payload["schema_version"] != 1 or payload["synthetic_only"] is not True:
        raise Phase3GaugeHardGateError("functional-bundle validator is synthetic-only")
    sources = _sequence(payload["source_registry"], "synthetic source registry")
    if len(sources) != SOURCE_COUNT:
        raise Phase3GaugeHardGateError("synthetic registry must contain 522 sources")
    source_ids: list[str] = []
    scaleless_ids: list[str] = []
    ordinary_ids: list[str] = []
    for ordinal, raw_record in enumerate(sources):
        record = _mapping(raw_record, "synthetic source record")
        _exact_keys(record, {"source_id", "source_ordinal", "route_scaleless"}, "source record")
        source_id = record["source_id"]
        if (
            not isinstance(source_id, str)
            or not source_id.startswith("source:")
            or record["source_ordinal"] != ordinal
            or type(record["route_scaleless"]) is not bool
        ):
            raise Phase3GaugeHardGateError("synthetic source registry is not canonical")
        source_ids.append(source_id)
        (scaleless_ids if record["route_scaleless"] else ordinary_ids).append(source_id)
    if (
        len(set(source_ids)) != SOURCE_COUNT
        or len(scaleless_ids) != SCALELESS_SOURCE_COUNT
        or len(ordinary_ids) != ORDINARY_SOURCE_COUNT
    ):
        raise Phase3GaugeHardGateError("synthetic 522=296+226 partition failed")

    p_lsz = _mapping(payload["P_LSZ_registry"], "synthetic P_LSZ registry")
    _exact_keys(p_lsz, {"formal_graph_ids", "regular_graph_ids"}, "P_LSZ registry")
    formal_ids = list(_sequence(p_lsz["formal_graph_ids"], "formal graph IDs"))
    regular_ids = list(_sequence(p_lsz["regular_graph_ids"], "regular graph IDs"))
    if (
        len(formal_ids) != FORMAL_GRAPH_COUNT
        or len(regular_ids) != REGULAR_GRAPH_COUNT
        or len(set(formal_ids)) != FORMAL_GRAPH_COUNT
        or len(set(regular_ids)) != REGULAR_GRAPH_COUNT
        or set(formal_ids) & set(regular_ids)
        or any(not isinstance(value, str) or not value.startswith("graph:") for value in formal_ids + regular_ids)
        or set(source_ids) & (set(formal_ids) | set(regular_ids))
    ):
        raise Phase3GaugeHardGateError("P_LSZ/source witness namespaces overlap or have wrong size")

    jobs = _sequence(payload["jobs"], "synthetic jobs")
    if len(jobs) != JOB_COUNT:
        raise Phase3GaugeHardGateError("synthetic bundle must contain 40 ordered jobs")
    zero_count = 0
    for expected, raw_job in zip(_expected_job_registry(), jobs, strict=True):
        job = _mapping(raw_job, "synthetic job")
        _exact_keys(
            job,
            {
                "job_id",
                "profile_id",
                "replaced_external_leg",
                "target_unread",
                "replacement_before_graph_scalarization",
                "historical_tree_or_point_Ward_consumed",
                "ordered_source_ids",
                "route_scaleless_witness_source_ids",
                "ordinary_reduced_source_ids",
                "P_LSZ_formal_graph_ids",
                "P_LSZ_regular_graph_ids",
                "formal_graphs_called_scaleless_or_IBP",
                "canonical_11MI_affine_coefficients",
            },
            "synthetic job",
        )
        if (
            job["job_id"] != expected["job_id"]
            or job["profile_id"] != expected["profile_id"]
            or job["replaced_external_leg"] != expected["replaced_external_leg"]
            or job["target_unread"] is not True
            or job["replacement_before_graph_scalarization"] is not True
            or job["historical_tree_or_point_Ward_consumed"] is not False
            or list(job["ordered_source_ids"]) != source_ids
            or list(job["route_scaleless_witness_source_ids"]) != scaleless_ids
            or list(job["ordinary_reduced_source_ids"]) != ordinary_ids
            or list(job["P_LSZ_formal_graph_ids"]) != formal_ids
            or list(job["P_LSZ_regular_graph_ids"]) != regular_ids
            or job["formal_graphs_called_scaleless_or_IBP"] is not False
        ):
            raise Phase3GaugeHardGateError(f"synthetic job contract failed: {expected['job_id']}")
        coefficients = _sequence(
            job["canonical_11MI_affine_coefficients"], "canonical MI coefficients"
        )
        if len(coefficients) != MASTER_COUNT:
            raise Phase3GaugeHardGateError("each job must contain 11 MI affine pairs")
        for pair in coefficients:
            values = _sequence(pair, "MI affine pair")
            if len(values) != AFFINE_COEFFICIENT_COUNT or any(
                type(value) is not int or value != 0 for value in values
            ):
                raise Phase3GaugeHardGateError("synthetic exact MI coefficient is nonzero")
            zero_count += len(values)
    if zero_count != EXACT_FUNCTIONAL_COEFFICIENT_COUNT:
        raise Phase3GaugeHardGateError("synthetic 11x2x40 zero count changed")
    return {
        "synthetic_schema_gate_passed": True,
        "validated_job_count": JOB_COUNT,
        "validated_source_partition": [SOURCE_COUNT, SCALELESS_SOURCE_COUNT, ORDINARY_SOURCE_COUNT],
        "validated_P_LSZ_partition": [56, REGULAR_GRAPH_COUNT, FORMAL_GRAPH_COUNT],
        "validated_exact_zero_coefficient_count": zero_count,
        "historical_tree_or_point_Ward_consumed": False,
        "scientific_gauge_hard_gate": False,
    }


def _snapshot(root: Path) -> dict[str, dict[str, Any]]:
    if not root.exists():
        return {}
    snapshot: dict[str, dict[str, Any]] = {}
    for path in sorted(candidate for candidate in root.rglob("*") if candidate.is_file()):
        raw = path.read_bytes()
        stat = path.stat()
        snapshot[path.relative_to(root).as_posix()] = {
            "sha256": sha256(raw).hexdigest(),
            "size": len(raw),
            "mtime_ns": stat.st_mtime_ns,
            "inode": stat.st_ino,
        }
    return snapshot


def _expected_paths(
    artifacts: Mapping[str, Mapping[str, Any]], *, include_clean: bool
) -> set[str]:
    selected = ARTIFACT_TYPES if include_clean else ARTIFACT_TYPES[:3]
    return {
        f"{artifact_type}/{artifacts[artifact_type]['content_hash']}.json"
        for artifact_type in selected
    }


def _require_exact_inventory(
    root: Path, artifacts: Mapping[str, Mapping[str, Any]], *, include_clean: bool
) -> dict[str, dict[str, Any]]:
    snapshot = _snapshot(root)
    expected = _expected_paths(artifacts, include_clean=include_clean)
    if set(snapshot) != expected:
        raise Phase3GaugeHardGateError(
            f"formal root inventory mismatch: expected={sorted(expected)}, found={sorted(snapshot)}"
        )
    selected = ARTIFACT_TYPES if include_clean else ARTIFACT_TYPES[:3]
    for artifact_type in selected:
        artifact = artifacts[artifact_type]
        path = _artifact_path(root, artifact)
        try:
            loaded = read_artifact(path, expected_content_hash=artifact["content_hash"])
        except ArtifactValidationError as exc:
            raise Phase3GaugeHardGateError(f"formal artifact invalid: {exc}") from exc
        if canonical_json_bytes(loaded) != canonical_json_bytes(artifact):
            raise Phase3GaugeHardGateError("formal artifact differs from fresh recompute")
        if path.read_bytes() != _serialized_artifact(artifact):
            raise Phase3GaugeHardGateError("formal artifact bytes are noncanonical")
    return snapshot


def _write_create_once(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as exc:
        raise Phase3GaugeHardGateError(f"create-once path already exists: {path}") from exc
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
        "witness_sha256": artifacts[WITNESS_TYPE]["content_hash"],
        "readiness_sha256": artifacts[READINESS_TYPE]["content_hash"],
    }
    if require_clean:
        expected["clean_replay_sha256"] = artifacts[CLEAN_TYPE]["content_hash"]
    for key, value in expected.items():
        if registry[key] != value:
            raise Phase3GaugeHardGateError(f"registered {key} differs from fresh root")


def build_registered(
    *, output_root: str | Path = DEFAULT_OUTPUT_ROOT, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"]
        not in {"SYNTHETIC_PROTOCOL_BUILD_REGISTERED", "SYNTHETIC_PROTOCOL_FULLY_REGISTERED"}
        or registry["formal_build_authorized"] is not True
    ):
        raise Phase3GaugeHardGateError("formal build is not registered or authorized")
    root = Path(output_root)
    if _snapshot(root):
        raise Phase3GaugeHardGateError("formal build requires an empty artifact root")
    artifacts = _formal_artifacts(spec)
    _assert_registered_roots(spec, artifacts, require_clean=False)
    for artifact_type in ARTIFACT_TYPES[:3]:
        artifact = artifacts[artifact_type]
        _write_create_once(_artifact_path(root, artifact), _serialized_artifact(artifact))
    _require_exact_inventory(root, artifacts, include_clean=False)
    return ReplayResult(
        STATUS,
        artifacts[CONTRACT_TYPE]["content_hash"],
        artifacts[WITNESS_TYPE]["content_hash"],
        artifacts[READINESS_TYPE]["content_hash"],
        None,
        3,
        3,
        False,
    )


def append_fresh_clean_replay(
    *, output_root: str | Path = DEFAULT_OUTPUT_ROOT, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "SYNTHETIC_PROTOCOL_FULLY_REGISTERED"
        or registry["fresh_replay_authorized"] is not True
    ):
        raise Phase3GaugeHardGateError("fresh replay is not registered or authorized")
    root = Path(output_root)
    artifacts = _formal_artifacts(spec)
    artifacts[CLEAN_TYPE] = _clean_artifact(spec, artifacts)
    _assert_registered_roots(spec, artifacts, require_clean=True)
    before = _require_exact_inventory(root, artifacts, include_clean=False)
    boundary = _require_exact_inventory(root, artifacts, include_clean=False)
    if before != boundary:
        raise Phase3GaugeHardGateError("prefix changed before clean append")
    clean = artifacts[CLEAN_TYPE]
    _write_create_once(_artifact_path(root, clean), _serialized_artifact(clean))
    _require_exact_inventory(root, artifacts, include_clean=True)
    return ReplayResult(
        STATUS,
        artifacts[CONTRACT_TYPE]["content_hash"],
        artifacts[WITNESS_TYPE]["content_hash"],
        artifacts[READINESS_TYPE]["content_hash"],
        clean["content_hash"],
        4,
        1,
        False,
    )


def public_zero_write_replay(
    *, output_root: str | Path = DEFAULT_OUTPUT_ROOT, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        registry["registration_state"] != "SYNTHETIC_PROTOCOL_FULLY_REGISTERED"
        or registry["public_zero_write_replay_authorized"] is not True
    ):
        raise Phase3GaugeHardGateError("public zero-write replay is not registered")
    root = Path(output_root)
    before = _snapshot(root)
    artifacts = _formal_artifacts(spec)
    artifacts[CLEAN_TYPE] = _clean_artifact(spec, artifacts)
    _assert_registered_roots(spec, artifacts, require_clean=True)
    verified = _require_exact_inventory(root, artifacts, include_clean=True)
    after = _snapshot(root)
    if before != verified or verified != after:
        raise Phase3GaugeHardGateError("public replay changed formal artifacts")
    return ReplayResult(
        STATUS,
        artifacts[CONTRACT_TYPE]["content_hash"],
        artifacts[WITNESS_TYPE]["content_hash"],
        artifacts[READINESS_TYPE]["content_hash"],
        artifacts[CLEAN_TYPE]["content_hash"],
        4,
        0,
        False,
    )


def replay_result_dict(result: ReplayResult) -> dict[str, Any]:
    return asdict(result)


__all__ = [
    "AFFINE_COEFFICIENT_COUNT",
    "ARTIFACT_TYPES",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EXACT_FUNCTIONAL_COEFFICIENT_COUNT",
    "FAMILY_HELICITIES",
    "JOB_COUNT",
    "JOB_IDS",
    "MASTER_COUNT",
    "ORDINARY_SOURCE_COUNT",
    "PROFILE_ORDER",
    "Phase3GaugeHardGateError",
    "READINESS_TYPE",
    "REGULAR_GRAPH_COUNT",
    "SCALELESS_SOURCE_COUNT",
    "SOURCE_COUNT",
    "WITNESS_TYPE",
    "append_fresh_clean_replay",
    "build_obligation_ledger",
    "build_registered",
    "discover_no_store",
    "inspect_readiness",
    "load_stage_spec",
    "public_zero_write_replay",
    "scientific_stage_spec_hash",
    "validate_synthetic_functional_bundle",
]
