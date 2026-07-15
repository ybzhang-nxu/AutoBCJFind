"""Fail-closed LSZ resolution of Stage-S residual zero-tree descriptors.

The residual descriptor dictionary deliberately forgets graph provenance after
exact aggregation.  This stage does not try to reconstruct that discarded
provenance.  Instead it proves a stronger universal-preimage statement:

* every selected regular graph has no unresolved zero-tree propagator;
* every selected formal external graph has exactly one such propagator;
* the 25 formal graph IDs are exactly the 25 basis vectors in ``ker(P_LSZ)``;
* a blocked descriptor carries the canonical singleton external leg, so every
  graph preimage allowed by the pinned construction belongs to the five kernel
  graphs on that leg.

The operation is an observable graph-space projection, never a scaleless, IBP,
or integration-zero rule.  On differences between numerator representatives,
the external-field term is representation independent and cancels without
evaluating delta-Z, so this residual-direction statement is helicity
independent.  The corresponding *physical-amplitude* authorization is limited
to all-plus, where the tree amplitude is the zero element; the module leaves
the full MHV delta-Z/off-shell bridge unresolved.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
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


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/stage_s_lsz_zero_tree_projection_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/stage-s-lsz-zero-tree-projection"

STAGE_ID = "5pt-stage-s-lsz-zero-tree-projection-v1"
STATUS = "S_RESIDUAL_ZERO_TREE_P_LSZ_RESOLVED_DIRECT_REDUCTION_PENDING"
DESCRIPTOR_SCHEMA_ID = "FB-RSC-PHYSICAL-SOURCE-v1"

GRAPH_AUDIT_TYPE = "StageSLSZGraphKernelAudit"
COVERAGE_CHUNK_TYPE = "StageSLSZBlockedDescriptorCoverageChunk"
COVERAGE_TYPE = "StageSLSZBlockedDescriptorCoverage"
CERTIFICATE_TYPE = "StageSLSZZeroTreeProjectionCertificate"
CLEAN_REPLAY_TYPE = "StageSLSZZeroTreeProjectionCleanReplay"

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}


class StageSLSZZeroTreeProjectionError(ValueError):
    """A StageSpec, graph/descriptor lineage, LSZ boundary, or replay changed."""


# Internal compatibility alias keeps the long fail paths readable while the
# public stage name emphasizes the helicity-independent residual-difference
# statement rather than an all-plus amplitude authorization.
StageSAllPlusLSZZeroTreeProjectionError = StageSLSZZeroTreeProjectionError


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise StageSLSZZeroTreeProjectionError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise StageSLSZZeroTreeProjectionError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise StageSLSZZeroTreeProjectionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise StageSLSZZeroTreeProjectionError(f"{label} is not a SHA-256")
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise StageSLSZZeroTreeProjectionError(
            f"cannot read source pin {relative_path}: {exc}"
        ) from exc


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(dict(spec))


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "upstream_full_basis_map",
            "upstream_descriptor_dictionary",
            "upstream_stage_s_inventory",
            "upstream_lsz_projection",
            "graph_preimage_contract",
            "descriptor_coverage_contract",
            "origin_sector_boundary",
            "residual_difference_contract",
            "all_plus_external_field_contract",
            "artifact_plan",
            "claim_boundary",
        },
        "Stage-S all-plus LSZ StageSpec",
    )
    pins = _mapping(spec["source_pins"], "source pins")
    full_map = _mapping(spec["upstream_full_basis_map"], "full-basis map")
    dictionary = _mapping(
        spec["upstream_descriptor_dictionary"], "descriptor dictionary"
    )
    stage_s = _mapping(spec["upstream_stage_s_inventory"], "Stage-S inventory")
    lsz = _mapping(spec["upstream_lsz_projection"], "LSZ projection")
    graph = _mapping(spec["graph_preimage_contract"], "graph preimage contract")
    coverage = _mapping(
        spec["descriptor_coverage_contract"], "descriptor coverage contract"
    )
    origin = _mapping(spec["origin_sector_boundary"], "origin-sector boundary")
    difference = _mapping(
        spec["residual_difference_contract"], "residual-difference contract"
    )
    field = _mapping(
        spec["all_plus_external_field_contract"], "external-field contract"
    )
    artifacts = _mapping(spec["artifact_plan"], "artifact plan")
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
        },
        "source pins",
    )
    _exact_keys(
        full_map,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "artifact_root",
            "graph_inventory_type",
            "graph_inventory_sha256",
            "support_inventory_type",
            "support_inventory_sha256",
            "certificate_sha256",
            "clean_replay_sha256",
        },
        "full-basis map",
    )
    _exact_keys(
        dictionary,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "artifact_root",
            "dictionary_type",
            "dictionary_sha256",
            "chunk_type",
            "ordered_chunk_count",
            "ordered_chunk_commitments_sha256",
            "descriptor_schema_id",
            "descriptor_count",
        },
        "descriptor dictionary",
    )
    _exact_keys(
        stage_s,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "artifact_root",
            "descriptor_inventory_sha256",
            "certificate_sha256",
            "clean_replay_sha256",
            "fixed_profile_id",
            "blocked_descriptor_count",
        },
        "Stage-S inventory",
    )
    _exact_keys(
        lsz,
        {
            "graph_tree_evidence_path",
            "graph_tree_evidence_sha256",
            "linear_projection_path",
            "linear_projection_sha256",
            "authorization_certificate_path",
            "authorization_certificate_sha256",
            "artifact_spec_sha256",
            "projection_id",
            "domain_dimension",
            "rank",
            "kernel_dimension",
            "kernel_basis_sha256",
            "tree_records_sha256",
        },
        "LSZ projection",
    )
    _exact_keys(
        graph,
        {
            "selected_graph_count",
            "regular_graph_count",
            "formal_external_graph_count",
            "graphs_per_external_leg",
            "external_legs",
            "formal_graph_required_channel_class",
            "formal_graph_required_topology_family",
            "formal_graph_required_loop_core_length",
            "regular_graphs_have_no_unresolved_zero_tree",
            "formal_graphs_have_exactly_one_unresolved_zero_tree",
            "zero_tree_canonical_subset_is_external_leg_singleton",
            "formal_graph_ids_equal_P_LSZ_kernel_ids",
            "projection_is_coefficientwise_over_descriptor_module",
        },
        "graph preimage contract",
    )
    _exact_keys(
        coverage,
        {
            "descriptor_component_count",
            "zero_tree_component_index",
            "direct_descriptor_count",
            "blocked_descriptor_count",
            "total_descriptor_count",
            "blocked_record_format",
            "blocked_descriptor_requires_one_singleton_leg",
            "descriptor_hash_and_all_components_live_revalidated",
            "every_blocked_descriptor_maps_to_five_kernel_graphs_on_its_leg",
            "provenance_erasure_is_handled_by_universal_preimage_not_reconstruction",
        },
        "descriptor coverage contract",
    )
    _exact_keys(
        origin,
        {
            "classification_order",
            "regular_contact_external_bubble_atom_count",
            "regular_contact_tadpole_atom_count",
            "regular_contact_zero_denominator_atom_count",
            "formal_contact_external_bubble_atom_count",
            "formal_contact_tadpole_atom_count",
            "formal_contact_zero_denominator_atom_count",
            "P_LSZ_acts_on_graph_origin_before_contact_sector",
            "regular_origin_contact_sectors_are_retained",
            "formal_origin_contact_sectors_are_projected",
        },
        "origin-sector boundary",
    )
    _exact_keys(
        difference,
        {
            "domain",
            "P_LSZ_graph_diagonal_is_helicity_independent",
            "P_LSZ_is_applied_before_helicity_scalarization",
            "external_field_term_is_numerator_representative_independent",
            "delta_Z_times_tree_cancels_in_a_residual_direction_difference",
            "delta_Z_value_or_scheme_is_not_needed_for_the_difference",
            "MHV_delta_Z_value_or_scheme_consumed",
            "helicity_independent_residual_zero_tree_projection_complete",
            "full_MHV_physical_amplitude_authorized",
        },
        "residual-difference contract",
    )
    _exact_keys(
        field,
        {
            "helicity_id",
            "helicities",
            "one_loop_identity",
            "all_plus_tree_is_zero_element",
            "tree_check_count",
            "tree_records_sha256",
            "all_plus_wavefunction_times_tree_term_zero",
            "MHV_tree_is_nonzero",
            "MHV_delta_Z_scheme_bridge_supplied",
            "MHV_authorized",
        },
        "external-field contract",
    )
    _exact_keys(
        artifacts,
        {
            "graph_audit_type",
            "coverage_chunk_type",
            "coverage_type",
            "certificate_type",
            "clean_replay_type",
            "content_addressed_create_once",
            "coverage_chunks_follow_upstream_descriptor_chunk_order",
            "strict_replay_rebuilds_all_descriptor_records",
        },
        "artifact plan",
    )
    _exact_keys(
        claim,
        {
            "status",
            "fixed_all_plus_zero_tree_blocker_resolved",
            "residual_direction_zero_tree_projection_helicity_independent",
            "all_906315_blocked_descriptors_in_P_LSZ_kernel",
            "formal_external_bubbles_called_scaleless_or_IBP_zero",
            "offshell_cancellation_proved",
            "unregulated_graph_sum_integration_equivalence_proved",
            "MHV_external_field_renormalization_complete",
            "MHV_zero_tree_blocker_resolved",
            "all_207_direct_images_reduced",
            "current_207_dimensional_kernel_eliminated",
            "integration_reduction_complete",
            "integration_zero_claim_made",
            "scientific_full_numerator_certificate",
        },
        "claim boundary",
    )

    for label, section in (
        ("source pin", pins),
        ("full map", full_map),
        ("dictionary", dictionary),
        ("Stage-S", stage_s),
        ("LSZ", lsz),
    ):
        for key, value in section.items():
            if key.endswith("sha256"):
                _require_hash(value, f"{label}.{key}")
    for key in ("module", "script", "artifact_dag"):
        if _source_sha256(pins[f"{key}_path"]) != pins[f"{key}_sha256"]:
            raise StageSAllPlusLSZZeroTreeProjectionError(
                f"source pin changed: {pins[f'{key}_path']}"
            )
    for section in (full_map, dictionary, stage_s):
        path = ROOT / section["stage_spec_path"]
        if sha256(path.read_bytes()).hexdigest() != section["stage_spec_raw_sha256"]:
            raise StageSAllPlusLSZZeroTreeProjectionError(
                f"upstream StageSpec raw pin changed: {path}"
            )
    try:
        full_map_spec = _mapping(
            yaml.safe_load((ROOT / full_map["stage_spec_path"]).read_text(encoding="utf-8")),
            "live full-map StageSpec",
        )
        residual_spec = _mapping(
            yaml.safe_load(
                (ROOT / dictionary["stage_spec_path"]).read_text(encoding="utf-8")
            ),
            "live residual StageSpec",
        )
        stage_s_spec = _mapping(
            yaml.safe_load((ROOT / stage_s["stage_spec_path"]).read_text(encoding="utf-8")),
            "live Stage-S inventory StageSpec",
        )
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAllPlusLSZZeroTreeProjectionError(
            f"cannot validate upstream source contracts: {exc}"
        ) from exc
    for label, upstream_spec, source_key in (
        ("full map", full_map_spec, "module"),
        ("residual support", residual_spec, "module"),
        ("Stage-S inventory", stage_s_spec, "module"),
    ):
        upstream_pins = _mapping(upstream_spec["source_pins"], f"{label} source pins")
        source_path = upstream_pins[f"{source_key}_path"]
        if _source_sha256(source_path) != upstream_pins[f"{source_key}_sha256"]:
            raise StageSAllPlusLSZZeroTreeProjectionError(
                f"{label} live module differs from its pinned construction"
            )
    residual_descriptor = _mapping(
        residual_spec["physical_source_descriptor"],
        "residual physical-source contract",
    )
    residual_categories = _mapping(
        residual_spec["direction_categories"], "residual category contract"
    )
    if (
        residual_descriptor["schema_id"] != DESCRIPTOR_SCHEMA_ID
        or residual_descriptor["descriptor_hash_preimage_format"]
        != ["descriptor_schema_id", "canonical_descriptor_components"]
        or "unresolved_zero_tree_factor_multiset"
        not in residual_descriptor["key_components"]
        or residual_descriptor["provenance_fields_excluded_from_key"]
        != [
            "orbit_coordinate_id",
            "standard_column_id",
            "graph_id",
            "descendant_index",
            "topology_family",
        ]
        or residual_descriptor[
            "exact_rational_cancellation_across_excluded_provenance"
        ]
        is not True
        or residual_categories[
            "formal_external_graph_precedes_contact_sector_subclassification"
        ]
        is not True
        or residual_categories["no_source_is_dropped_by_category"] is not True
    ):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "descriptor provenance erasure or graph-origin category contract changed"
        )
    false_claims = {
        "formal_external_bubbles_called_scaleless_or_IBP_zero",
        "offshell_cancellation_proved",
        "unregulated_graph_sum_integration_equivalence_proved",
        "MHV_external_field_renormalization_complete",
        "MHV_zero_tree_blocker_resolved",
        "all_207_direct_images_reduced",
        "current_207_dimensional_kernel_eliminated",
        "integration_reduction_complete",
        "integration_zero_claim_made",
        "scientific_full_numerator_certificate",
    }
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"]
        != "helicity_independent_P_LSZ_resolution_of_all_906315_residual_zero_tree_descriptors_with_all_plus_amplitude_corollary"
        or full_map["graph_inventory_type"] != "FullBasisRegularGraphRouteInventory"
        or full_map["support_inventory_type"] != "FullBasisContactSupportInventory"
        or dictionary["dictionary_type"]
        != "FullBasisPhysicalSourceDescriptorDictionary"
        or dictionary["chunk_type"] != "FullBasisPhysicalSourceDescriptorChunk"
        or dictionary["ordered_chunk_count"] != 389
        or dictionary["descriptor_schema_id"] != DESCRIPTOR_SCHEMA_ID
        or dictionary["descriptor_count"] != 1_591_610
        or stage_s["fixed_profile_id"]
        != "GF1000273_seed73100273_positive_all_plus_reference_plus_1"
        or stage_s["blocked_descriptor_count"] != 906_315
        or lsz["projection_id"] != "P_LSZ_R_12345_all_plus_u6"
        or [lsz["domain_dimension"], lsz["rank"], lsz["kernel_dimension"]]
        != [56, 31, 25]
        or graph["selected_graph_count"] != 56
        or graph["regular_graph_count"] != 31
        or graph["formal_external_graph_count"] != 25
        or graph["graphs_per_external_leg"] != 5
        or graph["external_legs"] != [1, 2, 3, 4, 5]
        or graph["formal_graph_required_channel_class"]
        != "FORMAL_EXTERNAL_BUBBLE_RETAINED"
        or graph["formal_graph_required_topology_family"] != "external_bubble"
        or graph["formal_graph_required_loop_core_length"] != 2
        or any(
            graph[key] is not True
            for key in (
                "regular_graphs_have_no_unresolved_zero_tree",
                "formal_graphs_have_exactly_one_unresolved_zero_tree",
                "zero_tree_canonical_subset_is_external_leg_singleton",
                "formal_graph_ids_equal_P_LSZ_kernel_ids",
                "projection_is_coefficientwise_over_descriptor_module",
            )
        )
        or coverage["descriptor_component_count"] != 6
        or coverage["zero_tree_component_index"] != 2
        or coverage["direct_descriptor_count"] != 685_295
        or coverage["blocked_descriptor_count"] != 906_315
        or coverage["total_descriptor_count"] != 1_591_610
        or coverage["blocked_record_format"]
        != ["physical_source_descriptor_sha256", "external_leg"]
        or any(
            coverage[key] is not True
            for key in (
                "blocked_descriptor_requires_one_singleton_leg",
                "descriptor_hash_and_all_components_live_revalidated",
                "every_blocked_descriptor_maps_to_five_kernel_graphs_on_its_leg",
                "provenance_erasure_is_handled_by_universal_preimage_not_reconstruction",
            )
        )
        or origin["classification_order"]
        != ["graph_origin", "raw_denominator_sector"]
        or any(
            origin[key] is not True
            for key in (
                "P_LSZ_acts_on_graph_origin_before_contact_sector",
                "regular_origin_contact_sectors_are_retained",
                "formal_origin_contact_sectors_are_projected",
            )
        )
        or origin["regular_contact_external_bubble_atom_count"] != 111_710
        or origin["regular_contact_tadpole_atom_count"] != 195_380
        or origin["regular_contact_zero_denominator_atom_count"] != 4_560
        or origin["formal_contact_external_bubble_atom_count"] != 1_618_400
        or origin["formal_contact_tadpole_atom_count"] != 462_800
        or origin["formal_contact_zero_denominator_atom_count"] != 11_400
        or difference["domain"]
        != "differences_between_Q_Dspin_kernel_related_numerator_representatives"
        or any(
            difference[key] is not True
            for key in (
                "P_LSZ_graph_diagonal_is_helicity_independent",
                "P_LSZ_is_applied_before_helicity_scalarization",
                "external_field_term_is_numerator_representative_independent",
                "delta_Z_times_tree_cancels_in_a_residual_direction_difference",
                "delta_Z_value_or_scheme_is_not_needed_for_the_difference",
                "helicity_independent_residual_zero_tree_projection_complete",
            )
        )
        or difference["MHV_delta_Z_value_or_scheme_consumed"] is not False
        or difference["full_MHV_physical_amplitude_authorized"] is not False
        or field["helicity_id"] != "all_plus"
        or field["helicities"] != [1, 1, 1, 1, 1]
        or field["all_plus_tree_is_zero_element"] is not True
        or field["tree_check_count"] != 4
        or field["tree_records_sha256"] != lsz["tree_records_sha256"]
        or field["all_plus_wavefunction_times_tree_term_zero"] is not True
        or field["MHV_tree_is_nonzero"] is not True
        or field["MHV_delta_Z_scheme_bridge_supplied"] is not False
        or field["MHV_authorized"] is not False
        or artifacts["graph_audit_type"] != GRAPH_AUDIT_TYPE
        or artifacts["coverage_chunk_type"] != COVERAGE_CHUNK_TYPE
        or artifacts["coverage_type"] != COVERAGE_TYPE
        or artifacts["certificate_type"] != CERTIFICATE_TYPE
        or artifacts["clean_replay_type"] != CLEAN_REPLAY_TYPE
        or any(
            artifacts[key] is not True
            for key in (
                "content_addressed_create_once",
                "coverage_chunks_follow_upstream_descriptor_chunk_order",
                "strict_replay_rebuilds_all_descriptor_records",
            )
        )
        or claim["status"] != STATUS
        or claim["fixed_all_plus_zero_tree_blocker_resolved"] is not True
        or claim[
            "residual_direction_zero_tree_projection_helicity_independent"
        ]
        is not True
        or claim["all_906315_blocked_descriptors_in_P_LSZ_kernel"] is not True
        or any(claim[key] is not False for key in false_claims)
    ):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "Stage-S all-plus LSZ StageSpec contract changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSAllPlusLSZZeroTreeProjectionError(
            f"cannot load StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _read_typed(
    path: Path,
    artifact_type: str,
    content_hash: str,
    *,
    spec_hash: str | None = None,
) -> dict[str, Any]:
    artifact = read_artifact(path, expected_content_hash=content_hash)
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
    if artifact["artifact_type"] != artifact_type:
        raise StageSAllPlusLSZZeroTreeProjectionError(
            f"foreign artifact type at {path}"
        )
    if spec_hash is not None and artifact["spec_hash"] != spec_hash:
        raise StageSAllPlusLSZZeroTreeProjectionError(
            f"foreign StageSpec for {artifact_type}"
        )
    return artifact


@dataclass(frozen=True, slots=True)
class _FrozenInputs:
    graph_inventory: dict[str, Any]
    support_inventory: dict[str, Any]
    descriptor_dictionary: dict[str, Any]
    stage_s_descriptor_inventory: dict[str, Any]
    stage_s_certificate: dict[str, Any]
    lsz_graph_evidence: dict[str, Any]
    lsz_projection: dict[str, Any]
    lsz_certificate: dict[str, Any]


def _load_frozen_inputs(spec: Mapping[str, Any]) -> _FrozenInputs:
    full_map = spec["upstream_full_basis_map"]
    map_root = ROOT / full_map["artifact_root"]
    graph_inventory = _read_typed(
        map_root
        / full_map["graph_inventory_type"]
        / f"{full_map['graph_inventory_sha256']}.json",
        full_map["graph_inventory_type"],
        full_map["graph_inventory_sha256"],
        spec_hash=full_map["stage_spec_sha256"],
    )
    support_inventory = _read_typed(
        map_root
        / full_map["support_inventory_type"]
        / f"{full_map['support_inventory_sha256']}.json",
        full_map["support_inventory_type"],
        full_map["support_inventory_sha256"],
        spec_hash=full_map["stage_spec_sha256"],
    )

    dictionary_spec = spec["upstream_descriptor_dictionary"]
    descriptor_root = ROOT / dictionary_spec["artifact_root"]
    descriptor_dictionary = _read_typed(
        descriptor_root
        / dictionary_spec["dictionary_type"]
        / f"{dictionary_spec['dictionary_sha256']}.json",
        dictionary_spec["dictionary_type"],
        dictionary_spec["dictionary_sha256"],
        spec_hash=dictionary_spec["stage_spec_sha256"],
    )

    stage_s = spec["upstream_stage_s_inventory"]
    stage_s_root = ROOT / stage_s["artifact_root"]
    stage_s_descriptor_inventory = _read_typed(
        stage_s_root
        / "StageS4DDescriptorScalarizationInventory"
        / f"{stage_s['descriptor_inventory_sha256']}.json",
        "StageS4DDescriptorScalarizationInventory",
        stage_s["descriptor_inventory_sha256"],
        spec_hash=stage_s["stage_spec_sha256"],
    )
    stage_s_certificate = _read_typed(
        stage_s_root
        / "StageS4DScalarizationInventoryCertificate"
        / f"{stage_s['certificate_sha256']}.json",
        "StageS4DScalarizationInventoryCertificate",
        stage_s["certificate_sha256"],
        spec_hash=stage_s["stage_spec_sha256"],
    )

    lsz = spec["upstream_lsz_projection"]
    lsz_graph_evidence = _read_typed(
        ROOT / lsz["graph_tree_evidence_path"],
        "external_bubble_lsz_graph_tree_evidence",
        lsz["graph_tree_evidence_sha256"],
        spec_hash=lsz["artifact_spec_sha256"],
    )
    lsz_projection = _read_typed(
        ROOT / lsz["linear_projection_path"],
        "external_bubble_lsz_linear_projection",
        lsz["linear_projection_sha256"],
        spec_hash=lsz["artifact_spec_sha256"],
    )
    lsz_certificate = _read_typed(
        ROOT / lsz["authorization_certificate_path"],
        "external_bubble_lsz_scoped_authorization",
        lsz["authorization_certificate_sha256"],
        spec_hash=lsz["artifact_spec_sha256"],
    )

    dictionary_payload = descriptor_dictionary["payload"]
    inventory_payload = stage_s_descriptor_inventory["payload"]
    stage_s_spec_payload = _mapping(
        yaml.safe_load(
            (ROOT / stage_s["stage_spec_path"]).read_text(encoding="utf-8")
        ),
        "Stage-S upstream StageSpec",
    )
    residual_lineage = _mapping(
        stage_s_spec_payload["upstream_residual_support"],
        "Stage-S residual lineage",
    )
    required_stage_s_upstreams = {
        full_map["certificate_sha256"],
        full_map["clean_replay_sha256"],
        dictionary_spec["dictionary_sha256"],
        residual_lineage["certificate_sha256"],
        residual_lineage["clean_replay_sha256"],
        stage_s["descriptor_inventory_sha256"],
    }
    if (
        graph_inventory["payload"]["graph_count"] != 297
        or graph_inventory["payload"]["formal_external_bubble_graph_ids_sha256"]
        != canonical_json_hash(
            graph_inventory["payload"]["formal_external_bubble_graph_ids"]
        )
        or support_inventory["payload"]["integration_zero_claim"] is not False
        or dictionary_payload["descriptor_schema_id"] != DESCRIPTOR_SCHEMA_ID
        or dictionary_payload["physical_source_descriptor_count"] != 1_591_610
        or dictionary_payload["ordered_chunk_count"] != 389
        or dictionary_payload["ordered_chunk_commitments_sha256"]
        != spec["upstream_descriptor_dictionary"][
            "ordered_chunk_commitments_sha256"
        ]
        or inventory_payload["upstream_descriptor_dictionary_sha256"]
        != spec["upstream_descriptor_dictionary"]["dictionary_sha256"]
        or inventory_payload["zero_tree_regulated_offshell_LSZ_required_descriptor_count"]
        != 906_315
        or inventory_payload["blocked_descriptors_called_zero_scaleless_or_IBP_reducible"]
        is not False
        or stage_s_certificate["payload"]["claim_boundary"]["S_layer_complete"]
        is not False
        or not required_stage_s_upstreams.issubset(
            set(stage_s_certificate["upstream_hashes"])
        )
        or lsz_certificate["payload"]["status"]
        != "ALL_PLUS_LSZ_AMPUTATED_PROJECTION_AUTHORIZED"
        or lsz_certificate["payload"]["authorization"]["mhv_authorized"] is not False
        or lsz_certificate["payload"]["claim_boundary"]
        ["external_bubbles_called_scaleless_or_IBP_zero"]
        is not False
    ):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "upstream map, descriptor, Stage-S, or LSZ claim boundary changed"
        )
    return _FrozenInputs(
        graph_inventory=graph_inventory,
        support_inventory=support_inventory,
        descriptor_dictionary=descriptor_dictionary,
        stage_s_descriptor_inventory=stage_s_descriptor_inventory,
        stage_s_certificate=stage_s_certificate,
        lsz_graph_evidence=lsz_graph_evidence,
        lsz_projection=lsz_projection,
        lsz_certificate=lsz_certificate,
    )


def _canonical_tree_subset(leaves: Sequence[int]) -> list[int]:
    subset = sorted(int(value) for value in leaves)
    complement = [value for value in range(1, 6) if value not in subset]
    return min((subset, complement), key=lambda value: (len(value), value))


@dataclass(frozen=True, slots=True)
class _GraphAudit:
    artifact: dict[str, Any]
    graph_ids_by_leg: dict[int, tuple[str, ...]]


def _build_graph_audit(
    spec: Mapping[str, Any], frozen: _FrozenInputs, spec_hash: str
) -> _GraphAudit:
    graph_payload = frozen.graph_inventory["payload"]
    projection = frozen.lsz_projection["payload"]
    evidence = frozen.lsz_graph_evidence["payload"]
    support = frozen.support_inventory["payload"]
    graphs = list(_sequence(graph_payload["graphs"], "graph inventory"))
    selected = [
        graph
        for graph in graphs
        if graph["channel_class"]
        in {"REGULAR_RETAINED", "FORMAL_EXTERNAL_BUBBLE_RETAINED"}
    ]
    regular = [graph for graph in selected if graph["channel_class"] == "REGULAR_RETAINED"]
    formal = [
        graph
        for graph in selected
        if graph["channel_class"] == "FORMAL_EXTERNAL_BUBBLE_RETAINED"
    ]
    basis = list(_sequence(evidence["input_basis"], "LSZ input basis"))
    diagonal = list(_sequence(projection["diagonal"], "LSZ diagonal"))
    kernel = list(_sequence(projection["kernel_basis"], "LSZ kernel basis"))
    retained = list(_sequence(projection["retained_basis"], "LSZ retained basis"))
    topology_records = list(
        _sequence(evidence["external_topology_audit"]["records"], "topology audit")
    )
    basis_by_id = {record["graph_id"]: record for record in basis}
    kernel_by_id = {record["graph_id"]: record for record in kernel}
    retained_by_id = {record["graph_id"]: record for record in retained}
    topology_by_id = {record["graph_id"]: record for record in topology_records}
    if (
        len(basis) != 56
        or len(diagonal) != 56
        or len(kernel) != 25
        or len(retained) != 31
        or projection["projection_id"] != spec["upstream_lsz_projection"]["projection_id"]
        or projection["rank"] != 31
        or projection["kernel_dimension"] != 25
        or projection["idempotent"] is not True
        or any(projection["idempotence_residual"])
        or projection["kernel_basis_hash"]
        != spec["upstream_lsz_projection"]["kernel_basis_sha256"]
        or evidence["all_plus_tree_zero_audit"]["records_hash"]
        != spec["upstream_lsz_projection"]["tree_records_sha256"]
        or evidence["all_plus_tree_zero_audit"]["all_zero"] is not True
    ):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "P_LSZ matrix or all-plus tree evidence changed"
        )

    graph_records: list[dict[str, Any]] = []
    graph_ids_by_leg: dict[int, list[str]] = {leg: [] for leg in range(1, 6)}
    for graph in sorted(formal, key=lambda record: record["graph_id"]):
        zero_trees = [
            propagator
            for propagator in graph["propagators"]
            if propagator["kind"] == "tree"
            and propagator["inverse_forbidden_due_to_zero_factor"] is True
        ]
        if (
            graph["topology_family"] != "external_bubble"
            or graph["loop_core_length"] != 2
            or graph["zero_tree_factors_retained_without_inverse"] != 1
            or graph["integration_zero_claim"] is not False
            or len(zero_trees) != 1
        ):
            raise StageSAllPlusLSZZeroTreeProjectionError(
                f"formal graph boundary changed: {graph['graph_id']}"
            )
        canonical = _canonical_tree_subset(zero_trees[0]["leaf_set"])
        if len(canonical) != 1:
            raise StageSAllPlusLSZZeroTreeProjectionError(
                "formal zero-tree edge is not an external-leg singleton"
            )
        leg = canonical[0]
        kernel_record = kernel_by_id.get(graph["graph_id"])
        topology_record = topology_by_id.get(graph["graph_id"])
        basis_record = basis_by_id.get(graph["graph_id"])
        if (
            kernel_record is None
            or topology_record is None
            or basis_record is None
            or kernel_record["column"] != basis_record["column"]
            or diagonal[kernel_record["column"]] != 0
            or kernel_record["graph_class"]
            != "external_line_self_energy_1PR_graph"
            or topology_record["external_leg"] != leg
            or topology_record["registry_topology_family"] != "external_bubble"
            or topology_record["loop_core_length"] != 2
            or topology_record["corner_sizes"] != [1, 4]
            or topology_record["one_particle_reducible"] is not True
        ):
            raise StageSAllPlusLSZZeroTreeProjectionError(
                f"formal graph is not termwise in ker(P_LSZ): {graph['graph_id']}"
            )
        graph_ids_by_leg[leg].append(graph["graph_id"])
        graph_records.append(
            {
                "graph_id": graph["graph_id"],
                "graph_route_sha256": graph["graph_route_sha256"],
                "external_leg": leg,
                "zero_tree_leaf_set": zero_trees[0]["leaf_set"],
                "zero_tree_canonical_subset": canonical,
                "P_LSZ_column": kernel_record["column"],
                "P_LSZ_diagonal_entry": 0,
                "LSZ_complete_bridge_graph_record_sha256": kernel_record[
                    "complete_bridge_graph_record_hash"
                ],
                "graph_origin_class": "FORMAL_EXTERNAL_GRAPH",
                "raw_contact_sector_irrelevant_to_P_LSZ_membership": True,
            }
        )

    regular_records = []
    for graph in sorted(regular, key=lambda record: record["graph_id"]):
        zero_trees = [
            propagator
            for propagator in graph["propagators"]
            if propagator["kind"] == "tree"
            and propagator["inverse_forbidden_due_to_zero_factor"] is True
        ]
        retained_record = retained_by_id.get(graph["graph_id"])
        basis_record = basis_by_id.get(graph["graph_id"])
        if (
            zero_trees
            or graph["zero_tree_factors_retained_without_inverse"] != 0
            or retained_record is None
            or basis_record is None
            or retained_record["column"] != basis_record["column"]
            or diagonal[retained_record["column"]] != 1
        ):
            raise StageSAllPlusLSZZeroTreeProjectionError(
                f"regular graph/retained-basis boundary changed: {graph['graph_id']}"
            )
        regular_records.append(
            [graph["graph_id"], graph["graph_route_sha256"], retained_record["column"]]
        )

    final_ids_by_leg = {
        leg: tuple(sorted(graph_ids)) for leg, graph_ids in graph_ids_by_leg.items()
    }
    if (
        len(selected) != 56
        or len(regular) != 31
        or len(formal) != 25
        or set(kernel_by_id) != {graph["graph_id"] for graph in formal}
        or set(retained_by_id) != {graph["graph_id"] for graph in regular}
        or any(len(graph_ids) != 5 for graph_ids in final_ids_by_leg.values())
        or graph_payload["formal_external_bubble_graph_ids"]
        != sorted(kernel_by_id)
    ):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "56-graph FullBasis/P_LSZ partition changed"
        )

    regular_counts = support["regular_contact_generated_sector_atom_counts"]
    formal_counts = support[
        "formal_external_bubble_contact_generated_sector_atom_counts"
    ]
    expected_origin = spec["origin_sector_boundary"]
    if (
        regular_counts["EXTERNAL_BUBBLE_SCALAR_SOURCE"]
        != expected_origin["regular_contact_external_bubble_atom_count"]
        or regular_counts["TADPOLE_SCALAR_SOURCE"]
        != expected_origin["regular_contact_tadpole_atom_count"]
        or regular_counts["NO_DENOMINATOR_SCALAR_SOURCE"]
        != expected_origin["regular_contact_zero_denominator_atom_count"]
        or formal_counts["EXTERNAL_BUBBLE_SCALAR_SOURCE"]
        != expected_origin["formal_contact_external_bubble_atom_count"]
        or formal_counts["TADPOLE_SCALAR_SOURCE"]
        != expected_origin["formal_contact_tadpole_atom_count"]
        or formal_counts["NO_DENOMINATOR_SCALAR_SOURCE"]
        != expected_origin["formal_contact_zero_denominator_atom_count"]
    ):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "regular/formal contact-origin accounting changed"
        )

    per_leg_records = [
        {
            "external_leg": leg,
            "kernel_graph_ids": list(final_ids_by_leg[leg]),
            "kernel_graph_ids_sha256": canonical_json_hash(
                list(final_ids_by_leg[leg])
            ),
            "kernel_graph_count": len(final_ids_by_leg[leg]),
        }
        for leg in range(1, 6)
    ]
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "projection_id": projection["projection_id"],
        "P_LSZ_domain_dimension": 56,
        "P_LSZ_rank": 31,
        "P_LSZ_kernel_dimension": 25,
        "P_LSZ_is_topology_diagonal_and_idempotent": True,
        "P_LSZ_action_is_coefficientwise_over_the_free_descriptor_module": True,
        "P_LSZ_graph_diagonal_is_helicity_independent": True,
        "P_LSZ_is_applied_before_helicity_scalarization": True,
        "formal_graph_records": graph_records,
        "formal_graph_records_sha256": canonical_json_hash(graph_records),
        "formal_graph_count": len(graph_records),
        "regular_graph_records": regular_records,
        "regular_graph_records_sha256": canonical_json_hash(regular_records),
        "regular_graph_count": len(regular_records),
        "kernel_graphs_by_external_leg": per_leg_records,
        "kernel_graphs_by_external_leg_sha256": canonical_json_hash(per_leg_records),
        "every_formal_graph_is_in_P_LSZ_kernel": True,
        "every_regular_graph_is_retained_by_P_LSZ": True,
        "regular_graphs_have_no_zero_tree_factor": True,
        "formal_graphs_have_exactly_one_external_leg_zero_tree_factor": True,
        "origin_sector_partition": {
            "classification_order": ["graph_origin", "raw_denominator_sector"],
            "regular_contact_generated_sector_atom_counts": regular_counts,
            "formal_contact_generated_sector_atom_counts": formal_counts,
            "regular_origin_contact_external_bubbles_and_tadpoles_retained": True,
            "formal_origin_contact_descendants_projected_with_parent_graph": True,
        },
        "formal_external_bubbles_called_scaleless_IBP_or_integration_zero": False,
        "regular_origin_contact_bubbles_or_tadpoles_removed_by_P_LSZ": False,
    }
    artifact = make_artifact(
        artifact_type=GRAPH_AUDIT_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            frozen.graph_inventory["content_hash"],
            frozen.support_inventory["content_hash"],
            frozen.lsz_graph_evidence["content_hash"],
            frozen.lsz_projection["content_hash"],
            frozen.lsz_certificate["content_hash"],
        ],
    )
    return _GraphAudit(
        artifact=artifact,
        graph_ids_by_leg=final_ids_by_leg,
    )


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
                raise StageSAllPlusLSZZeroTreeProjectionError(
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


def _store_or_verify(
    root: Path,
    artifact: Mapping[str, Any],
    *,
    spec_hash: str,
    store: bool,
    verify_existing: bool,
) -> None:
    if store and verify_existing:
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "cannot store and verify one generated artifact simultaneously"
        )
    if store:
        _store(root, artifact)
        return
    if not verify_existing:
        return
    existing = _read_typed(
        root / artifact["artifact_type"] / f"{artifact['content_hash']}.json",
        artifact["artifact_type"],
        artifact["content_hash"],
        spec_hash=spec_hash,
    )
    if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "strict replay artifact differs from live regeneration"
        )


@dataclass(frozen=True, slots=True)
class _CoverageBuild:
    artifact: dict[str, Any]
    direct_count: int
    blocked_count: int
    blocked_count_by_leg: dict[int, int]
    chunk_artifact_hashes: tuple[str, ...]


def _blocked_external_leg(
    components: Any, graph_ids_by_leg: Mapping[int, Sequence[str]]
) -> int | None:
    """Return the unique zero-tree leg, rejecting any widened descriptor shape."""

    if not isinstance(components, list) or len(components) != 6:
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "physical descriptor must have six canonical components"
        )
    zero_tree = components[2]
    if zero_tree == []:
        return None
    if (
        not isinstance(zero_tree, list)
        or len(zero_tree) != 1
        or not isinstance(zero_tree[0], list)
        or len(zero_tree[0]) != 1
        or type(zero_tree[0][0]) is not int
        or zero_tree[0][0] not in graph_ids_by_leg
    ):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "blocked descriptor has no unique external-leg zero-tree witness"
        )
    leg = zero_tree[0][0]
    if len(graph_ids_by_leg[leg]) != 5:
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "blocked descriptor leg lost its five P_LSZ kernel graphs"
        )
    return leg


def _scan_descriptor_coverage(
    spec: Mapping[str, Any],
    frozen: _FrozenInputs,
    graph_audit: _GraphAudit,
    spec_hash: str,
    artifact_root: Path,
    *,
    store: bool,
    verify_existing: bool,
) -> _CoverageBuild:
    dictionary_spec = spec["upstream_descriptor_dictionary"]
    descriptor_root = ROOT / dictionary_spec["artifact_root"]
    dictionary_payload = frozen.descriptor_dictionary["payload"]
    commitments = list(dictionary_payload["ordered_chunk_commitments"])
    if canonical_json_hash(commitments) != dictionary_spec[
        "ordered_chunk_commitments_sha256"
    ]:
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "descriptor ordered chunk commitments changed"
        )

    output_commitments = []
    chunk_artifact_hashes = []
    direct_count = 0
    blocked_count = 0
    counts_by_leg: Counter[int] = Counter()
    previous_descriptor_hash: str | None = None
    for expected_index, commitment in enumerate(commitments):
        if (
            commitment["chunk_index"] != expected_index
            or commitment["record_offset"] != direct_count + blocked_count
        ):
            raise StageSAllPlusLSZZeroTreeProjectionError(
                "descriptor chunk order or offset changed"
            )
        source_hash = commitment["chunk_sha256"]
        chunk = _read_typed(
            descriptor_root
            / dictionary_spec["chunk_type"]
            / f"{source_hash}.json",
            dictionary_spec["chunk_type"],
            source_hash,
            spec_hash=dictionary_spec["stage_spec_sha256"],
        )
        payload = chunk["payload"]
        records = list(_sequence(payload["records"], "descriptor chunk records"))
        if (
            payload["chunk_index"] != expected_index
            or payload["record_offset"] != commitment["record_offset"]
            or payload["record_count"] != commitment["record_count"]
            or len(records) != commitment["record_count"]
            or canonical_json_hash(records) != commitment["records_sha256"]
            or payload["records_sha256"] != commitment["records_sha256"]
            or payload["first_physical_source_descriptor_sha256"]
            != commitment["first_physical_source_descriptor_sha256"]
            or payload["last_physical_source_descriptor_sha256"]
            != commitment["last_physical_source_descriptor_sha256"]
        ):
            raise StageSAllPlusLSZZeroTreeProjectionError(
                "descriptor source chunk commitment changed"
            )
        blocked_records = []
        chunk_counts: Counter[int] = Counter()
        for record in records:
            if not isinstance(record, list) or len(record) != 2:
                raise StageSAllPlusLSZZeroTreeProjectionError(
                    "descriptor record format changed"
                )
            descriptor_hash, components = record
            _require_hash(descriptor_hash, "physical descriptor hash")
            if (
                previous_descriptor_hash is not None
                and descriptor_hash <= previous_descriptor_hash
            ):
                raise StageSAllPlusLSZZeroTreeProjectionError(
                    "physical descriptors are not globally strictly sorted"
                )
            previous_descriptor_hash = descriptor_hash
            if (
                not isinstance(components, list)
                or len(components) != 6
                or sha256(
                    canonical_json_bytes([DESCRIPTOR_SCHEMA_ID, components])
                ).hexdigest()
                != descriptor_hash
            ):
                raise StageSAllPlusLSZZeroTreeProjectionError(
                    "physical descriptor hash/components changed"
                )
            leg = _blocked_external_leg(components, graph_audit.graph_ids_by_leg)
            if leg is None:
                direct_count += 1
                continue
            blocked_records.append([descriptor_hash, leg])
            blocked_count += 1
            counts_by_leg[leg] += 1
            chunk_counts[leg] += 1
        coverage_payload = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "upstream_descriptor_chunk_index": expected_index,
            "upstream_descriptor_chunk_sha256": source_hash,
            "upstream_record_offset": commitment["record_offset"],
            "upstream_record_count": commitment["record_count"],
            "blocked_record_format": [
                "physical_source_descriptor_sha256",
                "external_leg",
            ],
            "blocked_records": blocked_records,
            "blocked_records_sha256": canonical_json_hash(blocked_records),
            "blocked_record_count": len(blocked_records),
            "blocked_record_counts_by_external_leg": [
                {"external_leg": leg, "record_count": chunk_counts[leg]}
                for leg in range(1, 6)
            ],
            "all_blocked_records_have_singleton_zero_tree_witness": True,
            "all_possible_graph_preimages_on_witness_leg_are_in_P_LSZ_kernel": True,
        }
        artifact = make_artifact(
            artifact_type=COVERAGE_CHUNK_TYPE,
            spec_hash=spec_hash,
            payload=coverage_payload,
            upstream_hashes=[source_hash, graph_audit.artifact["content_hash"]],
        )
        _store_or_verify(
            artifact_root,
            artifact,
            spec_hash=spec_hash,
            store=store,
            verify_existing=verify_existing,
        )
        chunk_artifact_hashes.append(artifact["content_hash"])
        output_commitments.append(
            {
                "chunk_index": expected_index,
                "upstream_descriptor_chunk_sha256": source_hash,
                "upstream_record_offset": commitment["record_offset"],
                "upstream_record_count": commitment["record_count"],
                "blocked_record_count": len(blocked_records),
                "blocked_records_sha256": coverage_payload[
                    "blocked_records_sha256"
                ],
                "blocked_coverage_chunk_sha256": artifact["content_hash"],
            }
        )

    expected = spec["descriptor_coverage_contract"]
    if (
        direct_count != expected["direct_descriptor_count"]
        or blocked_count != expected["blocked_descriptor_count"]
        or direct_count + blocked_count != expected["total_descriptor_count"]
        or len(output_commitments) != 389
        or set(counts_by_leg) != {1, 2, 3, 4, 5}
    ):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "complete zero-tree descriptor partition changed"
        )
    per_leg = [
        {
            "external_leg": leg,
            "blocked_descriptor_count": counts_by_leg[leg],
            "kernel_graph_ids": list(graph_audit.graph_ids_by_leg[leg]),
            "kernel_graph_ids_sha256": canonical_json_hash(
                list(graph_audit.graph_ids_by_leg[leg])
            ),
            "kernel_graph_count": 5,
        }
        for leg in range(1, 6)
    ]
    coverage_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "descriptor_schema_id": DESCRIPTOR_SCHEMA_ID,
        "upstream_descriptor_dictionary_sha256": frozen.descriptor_dictionary[
            "content_hash"
        ],
        "graph_kernel_audit_sha256": graph_audit.artifact["content_hash"],
        "descriptor_count": direct_count + blocked_count,
        "direct_descriptor_count": direct_count,
        "blocked_descriptor_count": blocked_count,
        "blocked_descriptor_counts_and_kernel_graphs_by_external_leg": per_leg,
        "blocked_descriptor_counts_and_kernel_graphs_by_external_leg_sha256": canonical_json_hash(
            per_leg
        ),
        "ordered_coverage_chunk_commitments": output_commitments,
        "ordered_coverage_chunk_commitments_sha256": canonical_json_hash(
            output_commitments
        ),
        "ordered_coverage_chunk_count": len(output_commitments),
        "blocked_record_format": [
            "physical_source_descriptor_sha256",
            "external_leg",
        ],
        "every_descriptor_hash_and_all_six_components_live_revalidated": True,
        "every_blocked_descriptor_has_one_external_leg_singleton": True,
        "every_blocked_descriptor_universal_graph_preimage_is_in_P_LSZ_kernel": True,
        "descriptor_provenance_was_not_invented_after_physical_key_aggregation": True,
        "formal_external_graphs_called_scaleless_IBP_or_integration_zero": False,
    }
    artifact = make_artifact(
        artifact_type=COVERAGE_TYPE,
        spec_hash=spec_hash,
        payload=coverage_payload,
        upstream_hashes=[
            frozen.descriptor_dictionary["content_hash"],
            graph_audit.artifact["content_hash"],
            *chunk_artifact_hashes,
        ],
    )
    _store_or_verify(
        artifact_root,
        artifact,
        spec_hash=spec_hash,
        store=store,
        verify_existing=verify_existing,
    )
    return _CoverageBuild(
        artifact=artifact,
        direct_count=direct_count,
        blocked_count=blocked_count,
        blocked_count_by_leg={leg: counts_by_leg[leg] for leg in range(1, 6)},
        chunk_artifact_hashes=tuple(chunk_artifact_hashes),
    )


def _certificate(
    spec: Mapping[str, Any],
    frozen: _FrozenInputs,
    graph_audit: _GraphAudit,
    coverage: _CoverageBuild,
    spec_hash: str,
) -> dict[str, Any]:
    tree = frozen.lsz_graph_evidence["payload"]["all_plus_tree_zero_audit"]
    external_field = frozen.lsz_certificate["payload"]["external_field_factor"]
    if (
        tree["all_zero"] is not True
        or tree["check_count"] != 4
        or external_field["all_plus_tree_identically_zero_source_backed"] is not True
        or external_field["wavefunction_times_tree_term"] != 0
        or external_field["multiplicative_counterterms_times_tree"] != 0
        or external_field["renormalized_MHV_external_field_factor_supplied"]
        is not False
        or external_field["mhv_status"]
        != "MHV_EXTERNAL_FIELD_RENORMALIZATION_BRIDGE_REQUIRED"
    ):
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "all-plus/MHV external-field-factor boundary changed"
        )
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "fixed_profile_id": spec["upstream_stage_s_inventory"]["fixed_profile_id"],
        "projection_helicity_scope": "helicity_independent_residual_direction_difference",
        "all_plus_physical_amplitude_corollary": True,
        "graph_kernel_audit_sha256": graph_audit.artifact["content_hash"],
        "blocked_descriptor_coverage_sha256": coverage.artifact["content_hash"],
        "blocked_descriptor_count": coverage.blocked_count,
        "blocked_descriptor_count_by_external_leg": [
            {"external_leg": leg, "blocked_descriptor_count": coverage.blocked_count_by_leg[leg]}
            for leg in range(1, 6)
        ],
        "formal_external_graph_count": 25,
        "P_LSZ_kernel_dimension": 25,
        "P_LSZ_resolution": {
            "operation": "observable_graph_space_projection_before_physical_descriptor_aggregation",
            "all_formal_graph_sources_projected": True,
            "all_906315_zero_tree_descriptors_have_only_kernel_graph_preimages": True,
            "regular_origin_contact_bubbles_tadpoles_and_zero_denominator_terms_retained": True,
            "formal_origin_contact_descendants_follow_the_parent_graph_projection": True,
            "scaleless_IBP_offshell_or_integration_zero_rule_used": False,
        },
        "residual_direction_difference": {
            "domain": "differences_between_Q_Dspin_kernel_related_numerator_representatives",
            "P_LSZ_graph_diagonal_is_helicity_independent": True,
            "P_LSZ_is_applied_before_helicity_scalarization": True,
            "external_field_term_is_numerator_representative_independent": True,
            "delta_Z_times_tree_cancels_between_representatives_without_evaluating_delta_Z": True,
            "MHV_delta_Z_value_or_scheme_consumed": False,
            "helicity_independent_zero_tree_projection_complete": True,
            "full_MHV_physical_amplitude_authorized": False,
        },
        "external_field_factor": {
            "one_loop_identity": external_field["one_loop_identity"],
            "all_plus_tree_is_zero_element": True,
            "exact_tree_check_count": tree["check_count"],
            "exact_tree_records_sha256": tree["records_hash"],
            "all_plus_wavefunction_times_tree_term": 0,
            "MHV_status": "MHV_EXTERNAL_FIELD_RENORMALIZATION_BRIDGE_REQUIRED",
            "MHV_delta_Z_scheme_bridge_supplied": False,
            "MHV_authorized": False,
        },
        "claim_boundary": {
            "fixed_all_plus_zero_tree_blocker_resolved": True,
            "residual_direction_zero_tree_projection_helicity_independent": True,
            "all_906315_blocked_descriptors_in_P_LSZ_kernel": True,
            "formal_external_bubbles_called_scaleless_or_IBP_zero": False,
            "offshell_cancellation_proved": False,
            "unregulated_graph_sum_integration_equivalence_proved": False,
            "MHV_external_field_renormalization_complete": False,
            "MHV_zero_tree_blocker_resolved": False,
            "all_207_direct_images_reduced": False,
            "current_207_dimensional_kernel_eliminated": False,
            "integration_reduction_complete": False,
            "integration_zero_claim_made": False,
            "scientific_full_numerator_certificate": False,
        },
    }
    return make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            graph_audit.artifact["content_hash"],
            coverage.artifact["content_hash"],
            frozen.stage_s_certificate["content_hash"],
            frozen.lsz_certificate["content_hash"],
        ],
    )


def build_stage_s_lsz_zero_tree_projection(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    frozen = _load_frozen_inputs(spec)
    root = Path(artifact_root)
    graph_audit = _build_graph_audit(spec, frozen, spec_hash)
    _store(root, graph_audit.artifact)
    coverage = _scan_descriptor_coverage(
        spec,
        frozen,
        graph_audit,
        spec_hash,
        root,
        store=True,
        verify_existing=False,
    )
    certificate = _certificate(spec, frozen, graph_audit, coverage, spec_hash)
    _store(root, certificate)
    return {
        "ok": True,
        "status": STATUS,
        "spec_sha256": spec_hash,
        "graph_kernel_audit_sha256": graph_audit.artifact["content_hash"],
        "blocked_descriptor_coverage_sha256": coverage.artifact["content_hash"],
        "certificate_sha256": certificate["content_hash"],
        "direct_descriptor_count": coverage.direct_count,
        "blocked_descriptor_count": coverage.blocked_count,
        "blocked_descriptor_count_by_external_leg": coverage.blocked_count_by_leg,
        "formal_CAS_promotion_authorized_by_builder": False,
    }


def replay_stage_s_lsz_zero_tree_projection(
    certificate_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    _require_hash(certificate_sha256, "certificate_sha256")
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    frozen = _load_frozen_inputs(spec)
    root = Path(artifact_root)
    graph_audit = _build_graph_audit(spec, frozen, spec_hash)
    _store_or_verify(
        root,
        graph_audit.artifact,
        spec_hash=spec_hash,
        store=False,
        verify_existing=True,
    )
    coverage = _scan_descriptor_coverage(
        spec,
        frozen,
        graph_audit,
        spec_hash,
        root,
        store=False,
        verify_existing=True,
    )
    certificate = _certificate(spec, frozen, graph_audit, coverage, spec_hash)
    if certificate["content_hash"] != certificate_sha256:
        raise StageSAllPlusLSZZeroTreeProjectionError(
            "requested certificate differs from live regeneration"
        )
    _store_or_verify(
        root,
        certificate,
        spec_hash=spec_hash,
        store=False,
        verify_existing=True,
    )
    clean_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "certificate_sha256": certificate_sha256,
        "graph_kernel_audit_live_rebuilt": True,
        "all_389_upstream_descriptor_chunks_live_reopened": True,
        "all_1591610_descriptor_hashes_and_components_live_revalidated": True,
        "all_906315_blocked_descriptor_records_live_rebuilt": True,
        "all_389_coverage_chunks_exactly_reproduced": True,
        "regular_origin_contact_sectors_retained": True,
        "formal_external_graphs_called_scaleless_IBP_or_integration_zero": False,
        "MHV_authorized": False,
    }
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload=clean_payload,
        upstream_hashes=[
            certificate_sha256,
            graph_audit.artifact["content_hash"],
            coverage.artifact["content_hash"],
        ],
    )
    _store(root, clean)
    return {
        "ok": True,
        "status": STATUS,
        "spec_sha256": spec_hash,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "blocked_descriptor_count": coverage.blocked_count,
        "blocked_descriptor_count_by_external_leg": coverage.blocked_count_by_leg,
        "formal_CAS_promotion_authorized_by_replay": False,
    }


__all__ = [
    "CERTIFICATE_TYPE",
    "CLEAN_REPLAY_TYPE",
    "COVERAGE_CHUNK_TYPE",
    "COVERAGE_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "GRAPH_AUDIT_TYPE",
    "STAGE_ID",
    "STATUS",
    "StageSLSZZeroTreeProjectionError",
    "build_stage_s_lsz_zero_tree_projection",
    "load_stage_spec",
    "replay_stage_s_lsz_zero_tree_projection",
    "stage_spec_hash",
    "validate_stage_spec",
]
