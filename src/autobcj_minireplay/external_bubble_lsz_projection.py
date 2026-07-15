"""Scoped LSZ amputation projection for five-point external-line bubbles.

The graph-summed bridge deliberately retained 25 singular external-line bubble
graphs.  Their nonzero tensor-leading residues are *not* reclassified here as
scaleless or IBP zero.  Instead this stage implements a different operation:
the linear graph-set projection defining an LSZ-amputated on-shell observable.

The authorization is restricted to the frozen all-plus ``R_12345`` input.  A
one-loop external-field factor multiplies the tree amplitude, which vanishes
identically in the all-plus sector and is also checked by an independent exact
tree backend.  MHV and any claim of equality to the unregulated 56-graph sum
remain explicitly blocked.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
import json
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
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .graph_color_registry import (
    build_graph_color_registry,
    graph_color_spec_hash,
    load_graph_color_spec,
    verify_graph_color_registry,
)
from .helicity_kinematics import SpinorPoint, helicity_polarization
from .stage04i.explicit_tree import T2_BACKEND_ID, explicit_tree_amplitude
from .stage04i.finite_field import FFOps


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/external_bubble_lsz_projection_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "external_bubble_lsz_projection_bundle.json"

STAGE_PATH = "external-bubble-lsz-projection/dag/stage_spec.json"
SOURCE_EVIDENCE_PATH = "external-bubble-lsz-projection/dag/primary_source_evidence.json"
INPUT_EVIDENCE_PATH = "external-bubble-lsz-projection/dag/graph_and_tree_input_evidence.json"
PROJECTION_PATH = "external-bubble-lsz-projection/dag/lsz_linear_projection.json"
CERTIFICATE_PATH = (
    "external-bubble-lsz-projection/certificates/"
    "ScopedExternalBubbleLSZAuthorizationCertificate.json"
)

STAGE_ARTIFACT_TYPE = "external_bubble_lsz_stage_spec"
SOURCE_ARTIFACT_TYPE = "external_bubble_lsz_primary_source_evidence"
INPUT_ARTIFACT_TYPE = "external_bubble_lsz_graph_tree_evidence"
PROJECTION_ARTIFACT_TYPE = "external_bubble_lsz_linear_projection"
CERTIFICATE_ARTIFACT_TYPE = "external_bubble_lsz_scoped_authorization"

AUTHORIZED_STATUS = "ALL_PLUS_LSZ_AMPUTATED_PROJECTION_AUTHORIZED"
MHV_BLOCKED_STATUS = "MHV_EXTERNAL_FIELD_RENORMALIZATION_BRIDGE_REQUIRED"


class ExternalBubbleLSZProjectionError(ValueError):
    """Raised for stale evidence, topology failures, or overclaimed scopes."""


@dataclass(frozen=True)
class ExternalBubbleLSZProjectionVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    bridge_hash: str
    tensor_leading_hash: str
    projected_rank: int
    projected_kernel_dimension: int
    status: str
    external_bubble_blocker_resolved: bool
    gate1a_complete: bool
    gate1_complete: bool


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise ExternalBubbleLSZProjectionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ExternalBubbleLSZProjectionError(f"{label} must be a SHA-256 hash")
    return value


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "upstream",
            "scope",
            "primary_sources",
            "projection_contract",
            "lsz_field_factor_contract",
            "claim_boundary",
            "artifact_chain",
        },
        "ExternalBubbleLSZStageSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != (
        "5pt-external-bubble-lsz-amputation-projection-v1"
    ):
        raise ExternalBubbleLSZProjectionError("unexpected LSZ StageSpec version")

    upstream = spec["upstream"]
    if not isinstance(upstream, Mapping):
        raise ExternalBubbleLSZProjectionError("upstream must be a mapping")
    _exact_keys(
        upstream,
        {"integrand_bridge", "tensor_leading", "graph_registry", "helicity_points"},
        "upstream",
    )
    for label in ("integrand_bridge", "tensor_leading"):
        record = upstream[label]
        if not isinstance(record, Mapping):
            raise ExternalBubbleLSZProjectionError(f"upstream.{label} must be a mapping")
        _exact_keys(record, {"path", "artifact_type", "spec_sha256", "content_sha256"}, label)
        _require_hash(record["spec_sha256"], f"{label}.spec_sha256")
        _require_hash(record["content_sha256"], f"{label}.content_sha256")
    registry = upstream["graph_registry"]
    if not isinstance(registry, Mapping):
        raise ExternalBubbleLSZProjectionError("graph_registry must be a mapping")
    _exact_keys(registry, {"spec_path", "spec_sha256", "registry_sha256"}, "graph_registry")
    _require_hash(registry["spec_sha256"], "graph_registry.spec_sha256")
    _require_hash(registry["registry_sha256"], "graph_registry.registry_sha256")
    points = upstream["helicity_points"]
    if not isinstance(points, Mapping):
        raise ExternalBubbleLSZProjectionError("helicity_points must be a mapping")
    _exact_keys(points, {"path", "artifact_type", "content_sha256"}, "helicity_points")
    _require_hash(points["content_sha256"], "helicity_points.content_sha256")

    scope = spec["scope"]
    if not isinstance(scope, Mapping):
        raise ExternalBubbleLSZProjectionError("scope must be a mapping")
    _exact_keys(
        scope,
        {
            "color_channel",
            "graph_universe",
            "projection_input",
            "projected_output",
            "helicity_id",
            "helicities",
            "point_id",
            "dimension_profile",
            "state_count_u",
            "formula_shaped_ansatz_only",
            "ring_basis_coefficient_not_single_trace_partial_amplitude",
        },
        "scope",
    )
    expected_scope = {
        "color_channel": "R_12345",
        "graph_universe": "297_complete_labeled_one_loop_cubic_graphs",
        "projection_input": "56_nonzero_R_12345_graph_components",
        "projected_output": "31_graph_LSZ_amputated_R_12345_integrand",
        "helicity_id": "all_plus",
        "helicities": [1, 1, 1, 1, 1],
        "point_id": "seed-3101-sheet-positive",
        "dimension_profile": {"D_mom_ext": 4, "D_pol_ext": 4, "D_loop": 6, "D_spin": 8},
        "state_count_u": 6,
        "formula_shaped_ansatz_only": True,
        "ring_basis_coefficient_not_single_trace_partial_amplitude": True,
    }
    if dict(scope) != expected_scope:
        raise ExternalBubbleLSZProjectionError("LSZ projection scope changed")

    sources = spec["primary_sources"]
    if not isinstance(sources, list) or len(sources) != 5:
        raise ExternalBubbleLSZProjectionError("five primary source records are required")
    expected_source_ids = {
        "bern_davies_dennen_huang_nohle_2013",
        "nohle_2013",
        "runkel_szor_vesga_weinzierl_2020",
        "bern_dixon_kosower_1993",
        "lehmann_symanzik_zimmermann_1955",
    }
    if {record.get("source_id") for record in sources if isinstance(record, Mapping)} != expected_source_ids:
        raise ExternalBubbleLSZProjectionError("primary source registry changed")
    expected_pdf_hashes = {
        "bern_davies_dennen_huang_nohle_2013": "9d8a8ef81d3331d9a894b0472a638bced0a06f47dcfc8b6be229eba91c5cc864",
        "nohle_2013": "13e3360e7da10540430acc4b0ad23ad22f9a8bf531130ee655cef57db00fea0b",
        "runkel_szor_vesga_weinzierl_2020": "737e157baf7081ff9a8c21becf726bfec6fd00de5696dab5faf52b529e949149",
        "bern_dixon_kosower_1993": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
    }
    for record in sources:
        if not isinstance(record, Mapping) or not isinstance(record.get("references"), list) and record[
            "source_id"
        ] != "lehmann_symanzik_zimmermann_1955":
            raise ExternalBubbleLSZProjectionError("primary source record is malformed")
        source_id = record["source_id"]
        if source_id in expected_pdf_hashes:
            if record.get("pdf_sha256") != expected_pdf_hashes[source_id]:
                raise ExternalBubbleLSZProjectionError("primary PDF pin changed")
        elif record.get("doi") != "10.1007/BF02731765":
            raise ExternalBubbleLSZProjectionError("original LSZ DOI pin changed")

    projection = spec["projection_contract"]
    if not isinstance(projection, Mapping):
        raise ExternalBubbleLSZProjectionError("projection_contract must be a mapping")
    _exact_keys(
        projection,
        {
            "name",
            "domain_order",
            "diagonal_action",
            "required_topology_checks",
            "input_retention",
            "output_identity",
        },
        "projection_contract",
    )
    if projection["name"] != "P_LSZ" or projection["diagonal_action"] != {
        "regular_graph": 1,
        "external_line_self_energy_1PR_graph": 0,
    }:
        raise ExternalBubbleLSZProjectionError("P_LSZ definition changed")
    topology = projection["required_topology_checks"]
    if not isinstance(topology, Mapping) or dict(topology) != {
        "registry_topology_family": "external_bubble",
        "loop_core_length": 2,
        "corner_sizes": [1, 4],
        "graph_is_1PR_after_cutting_unique_on_shell_tree_edge": True,
        "external_family_count": 5,
        "graphs_per_external_leg": 5,
    }:
        raise ExternalBubbleLSZProjectionError("required 1PR topology checks changed")

    field = spec["lsz_field_factor_contract"]
    if not isinstance(field, Mapping):
        raise ExternalBubbleLSZProjectionError("lsz_field_factor_contract must be a mapping")
    _exact_keys(
        field,
        {
            "one_loop_formula",
            "multiplicative_tree_counterterms",
            "all_plus_tree_status",
            "require_exact_tree_backend_checks",
            "tree_check_point_ids",
            "tree_check_reference_offsets",
            "all_plus_authorization",
            "mhv_authorization",
            "mhv_blocker",
        },
        "lsz_field_factor_contract",
    )
    if field["all_plus_tree_status"] != "identically_zero" or field[
        "require_exact_tree_backend_checks"
    ] is not True:
        raise ExternalBubbleLSZProjectionError("all-plus tree-zero contract changed")
    if field["mhv_authorization"] != "blocked":
        raise ExternalBubbleLSZProjectionError("MHV cannot be authorized by this stage")

    boundary = spec["claim_boundary"]
    if not isinstance(boundary, Mapping):
        raise ExternalBubbleLSZProjectionError("claim_boundary must be a mapping")
    _exact_keys(
        boundary,
        {
            "authorized_status",
            "scoped_external_bubble_prescription_complete",
            "gate1a_external_bubble_blocker_resolved",
            "unregulated_graph_sum_integration_equivalence",
            "external_bubbles_scaleless_or_IBP_zero",
            "offshell_cancellation_proved",
            "offshell_green_function_lineage_proved",
            "generalized_gauge_projection_equivalence_proved",
            "projected_integrand_gauge_invariance_complete",
            "mhv_external_bubble_prescription_complete",
            "single_trace_partial_amplitude_complete",
            "formula_shaped_ansatz_only",
            "general_ansatz_complete",
            "scheme_interpolation_complete",
            "ibp_complete",
            "integration_complete",
            "helicity_amplitude_benchmark_complete",
            "gate1a_complete",
            "gate1b_complete",
            "gate1_complete",
        },
        "claim_boundary",
    )
    if boundary["authorized_status"] != AUTHORIZED_STATUS:
        raise ExternalBubbleLSZProjectionError("authorized status changed")
    required_true = {
        "scoped_external_bubble_prescription_complete",
        "gate1a_external_bubble_blocker_resolved",
        "formula_shaped_ansatz_only",
    }
    required_false = set(boundary) - required_true - {"authorized_status"}
    if any(boundary[key] is not True for key in required_true) or any(
        boundary[key] is not False for key in required_false
    ):
        raise ExternalBubbleLSZProjectionError("StageSpec crossed its scoped claim boundary")

    if spec["artifact_chain"] != [
        "ExternalBubbleLSZStageSpec",
        "PrimarySourceEvidence",
        "GraphAndTreeInputEvidence",
        "LSZLinearProjection",
        "ScopedLSZAuthorizationCertificate",
    ]:
        raise ExternalBubbleLSZProjectionError("artifact chain changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    if yaml is None:  # pragma: no cover
        raise ExternalBubbleLSZProjectionError("PyYAML is required")
    try:
        value = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ExternalBubbleLSZProjectionError(f"cannot load LSZ StageSpec: {exc}") from exc
    if not isinstance(value, dict):
        raise ExternalBubbleLSZProjectionError("LSZ StageSpec must contain a mapping")
    value = _plain(value)
    validate_stage_spec(value)
    return value


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _resolve(path: str) -> Path:
    return ROOT / path


def _read_pinned_artifact(record: Mapping[str, Any]) -> dict[str, Any]:
    artifact = read_artifact(_resolve(record["path"]), expected_content_hash=record["content_sha256"])
    if artifact["artifact_type"] != record["artifact_type"]:
        raise ExternalBubbleLSZProjectionError("pinned upstream artifact type changed")
    if "spec_sha256" in record and artifact["spec_hash"] != record["spec_sha256"]:
        raise ExternalBubbleLSZProjectionError("pinned upstream StageSpec hash changed")
    return artifact


def _tree_leaves(tree: Any) -> tuple[int, ...]:
    if isinstance(tree, int) and not isinstance(tree, bool):
        return (tree,)
    if not isinstance(tree, list) or len(tree) != 2:
        raise ExternalBubbleLSZProjectionError("malformed canonical-cycle tree")
    return _tree_leaves(tree[0]) + _tree_leaves(tree[1])


def _external_components_after_cut(
    graph: Mapping[str, Any], edge_id: str
) -> tuple[tuple[int, ...], ...]:
    adjacency: dict[str, set[str]] = defaultdict(set)
    nodes: set[str] = set()
    matched = 0
    for edge in graph["edges"]:
        source, target = edge["source"], edge["target"]
        nodes.update((source, target))
        if edge["edge_id"] == edge_id:
            matched += 1
            continue
        adjacency[source].add(target)
        adjacency[target].add(source)
    if matched != 1:
        raise ExternalBubbleLSZProjectionError("1PR cut edge is absent or duplicated")
    components = []
    unseen = set(nodes)
    while unseen:
        start = min(unseen)
        queue = deque((start,))
        visited = {start}
        while queue:
            node = queue.popleft()
            for neighbor in adjacency[node]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        unseen -= visited
        external = tuple(sorted(int(node[1:]) for node in visited if node.startswith("x")))
        components.append(external)
    return tuple(sorted(components, key=lambda values: (len(values), values)))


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


def _tree_zero_audit(spec: Mapping[str, Any], point_manifest: Mapping[str, Any]) -> dict[str, Any]:
    points = {point["point_id"]: point for point in point_manifest["payload"]["points"]}
    records = []
    for point_id in spec["lsz_field_factor_contract"]["tree_check_point_ids"]:
        if point_id not in points:
            raise ExternalBubbleLSZProjectionError("tree-check point is missing")
        point = _point_from_payload(points[point_id])
        ops = FFOps(point.prime, 4)
        for offset in spec["lsz_field_factor_contract"]["tree_check_reference_offsets"]:
            polarizations = tuple(
                helicity_polarization(point, leg, 1, (leg + offset) % 5)
                for leg in range(5)
            )
            value = explicit_tree_amplitude(ops, point.momenta, polarizations)
            if value:
                raise ExternalBubbleLSZProjectionError("all-plus exact tree check is nonzero")
            records.append(
                {
                    "point_id": point_id,
                    "parity_sheet": point.parity_sheet,
                    "reference_offset": offset,
                    "tree_value_mod_prime": value,
                    "passed": True,
                }
            )
    return {
        "backend": T2_BACKEND_ID,
        "helicities": [1, 1, 1, 1, 1],
        "records": records,
        "check_count": len(records),
        "all_zero": True,
        "records_hash": canonical_json_hash(records),
        "role": "exact convention check; the identically-zero claim is source-backed",
    }


def _source_evidence_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    sources = _plain(spec["primary_sources"])
    return {
        "sources": sources,
        "source_registry_hash": canonical_json_hash(sources),
        "findings": {
            "ordinary_external_bubble_zero_argument_applicable_to_current_residue": False,
            "reason_zero_argument_fails": (
                "1303.6605 and 1309.7416 require numerator/current-conservation "
                "conditions; the pinned tensor-leading certificate instead has five "
                "nonzero leading coefficients"
            ),
            "lsz_amputated_graph_set_excludes_external_line_self_energies": True,
            "external_field_normalization_is_a_separate_tree_proportional_term": True,
            "all_plus_tree_zero_removes_that_term_in_the_authorized_scope": True,
            "mhv_requires_explicit_external_field_renormalization": True,
        },
        "interpretation_boundary": (
            "source evidence supports an observable-definition projection only, not "
            "integration equivalence for the unregulated graph sum"
        ),
    }


def _input_evidence_payload(
    spec: Mapping[str, Any],
    bridge: Mapping[str, Any],
    tensor: Mapping[str, Any],
    registry: Mapping[str, Any],
    point_manifest: Mapping[str, Any],
) -> dict[str, Any]:
    bridge_payload = bridge["payload"]
    tensor_payload = tensor["payload"]
    if bridge_payload["target"]["ring_id"] != "R_12345" or bridge_payload["target"][
        "helicity_id"
    ] != "all_plus":
        raise ExternalBubbleLSZProjectionError("bridge target left the LSZ scope")
    if bridge_payload["target"]["dimension_profile"] != spec["scope"]["dimension_profile"]:
        raise ExternalBubbleLSZProjectionError("bridge dimension profile changed")
    if tensor_payload["status"] != "INTEGRATED_LEADING_EXTERNAL_BUBBLE_PRESCRIPTION_BLOCKER":
        raise ExternalBubbleLSZProjectionError("tensor-leading blocker status changed")
    if tensor_payload["nonzero_leading_family_count"] != 5:
        raise ExternalBubbleLSZProjectionError("all five tensor-leading families must be nonzero")

    registry_by_id = {graph["graph_id"]: graph for graph in registry["graphs"]}
    graph_records = bridge_payload["graph_accounting"]["graphs"]
    nonzero = sorted(
        (graph for graph in graph_records if graph["color_projection_coefficient"]),
        key=lambda graph: graph["graph_id"],
    )
    external = [
        graph
        for graph in nonzero
        if graph["target_status"] == "RETAINED_EXTERNAL_BUBBLE_REQUIRES_OFFSHELL_REGULATOR"
    ]
    regular = [
        graph for graph in nonzero if graph["target_status"] == "INCLUDED_REGULAR_SCALAR_TARGET"
    ]
    if (len(nonzero), len(external), len(regular)) != (56, 25, 31):
        raise ExternalBubbleLSZProjectionError("56=25+31 graph accounting changed")

    topology_records = []
    by_leg: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    for bridge_graph in external:
        graph_id = bridge_graph["graph_id"]
        registry_graph = registry_by_id.get(graph_id)
        if registry_graph is None:
            raise ExternalBubbleLSZProjectionError("bridge graph is absent from registry")
        corner_sizes = sorted(len(_tree_leaves(tree)) for tree in registry_graph["canonical_cycle"])
        zero_trees = [tree for tree in bridge_graph["tree_propagators"] if tree["on_shell_zero"]]
        if (
            registry_graph["topology_family"] != "external_bubble"
            or registry_graph["loop_core_length"] != 2
            or corner_sizes != [1, 4]
            or len(zero_trees) != 1
            or len(zero_trees[0]["leaf_set"]) != 4
        ):
            raise ExternalBubbleLSZProjectionError("an external graph failed the (1,4) topology audit")
        missing = sorted(set(range(1, 6)) - set(zero_trees[0]["leaf_set"]))
        if len(missing) != 1:
            raise ExternalBubbleLSZProjectionError("external leg is not uniquely determined")
        leg = missing[0]
        components = _external_components_after_cut(registry_graph, zero_trees[0]["edge_id"])
        expected_components = ((leg,), tuple(label for label in range(1, 6) if label != leg))
        if components != expected_components:
            raise ExternalBubbleLSZProjectionError("cutting the on-shell edge did not prove 1PR")
        by_leg[leg].append(bridge_graph)
        topology_records.append(
            {
                "graph_id": graph_id,
                "external_leg": leg,
                "registry_topology_family": registry_graph["topology_family"],
                "loop_core_length": registry_graph["loop_core_length"],
                "corner_sizes": corner_sizes,
                "unique_on_shell_tree_edge": zero_trees[0]["edge_id"],
                "components_after_cut_external_labels": [list(value) for value in components],
                "one_particle_reducible": True,
                "bridge_graph_record_hash": canonical_json_hash(bridge_graph),
                "registry_graph_record_hash": canonical_json_hash(registry_graph),
                "weighted_numerator_hash": bridge_graph["numerator_polynomial"]["polynomial_hash"],
                "formal_residue_terms_hash": canonical_json_hash(
                    bridge_graph["formal_residue_scalar_terms"]
                ),
            }
        )
    topology_records.sort(key=lambda record: record["graph_id"])
    if set(by_leg) != set(range(1, 6)) or any(len(by_leg[leg]) != 5 for leg in by_leg):
        raise ExternalBubbleLSZProjectionError("external graphs are not five-by-five families")

    residue_families = bridge_payload["external_leg_bubble_residues"]["families"]
    family_by_leg = {family["external_leg"]: family for family in residue_families}
    family_records = []
    for leg in range(1, 6):
        graphs = sorted(by_leg[leg], key=lambda graph: graph["graph_id"])
        family = family_by_leg[leg]
        tensor_family = next(
            record for record in tensor_payload["families"] if record["external_leg"] == leg
        )
        if tensor_family["leading_coefficient_is_identically_zero"]:
            raise ExternalBubbleLSZProjectionError("tensor-leading family unexpectedly vanished")
        family_records.append(
            {
                "external_leg": leg,
                "graph_ids": [graph["graph_id"] for graph in graphs],
                "complete_five_bridge_graph_records_hash": canonical_json_hash(graphs),
                "complete_bridge_residue_family_hash": canonical_json_hash(family),
                "bridge_weighted_numerator_hash": family["weighted_numerator_polynomial"][
                    "polynomial_hash"
                ],
                "tensor_leading_function_hash": canonical_json_hash(
                    tensor_family["leading_coefficient_GFp_d"]
                ),
                "tensor_leading_nonzero": True,
            }
        )

    input_basis = []
    for column, graph in enumerate(nonzero):
        graph_class = "external_line_self_energy_1PR_graph" if graph in external else "regular_graph"
        input_basis.append(
            {
                "column": column,
                "graph_id": graph["graph_id"],
                "graph_class": graph_class,
                "complete_bridge_graph_record_hash": canonical_json_hash(graph),
            }
        )
    regular_target = bridge_payload["regular_unreduced_scalar_target"]
    samples = [
        {
            "seed": sample["seed"],
            "signature_hash": sample["signature_hash"],
            "direct_regular_graph_sum": sample["direct_regular_graph_sum"],
            "scalar_target_evaluation": sample["scalar_target_evaluation"],
            "passed": sample["passed"],
        }
        for sample in bridge_payload["exact_cross_checks"]["samples"]
    ]
    if any(sample["direct_regular_graph_sum"] != sample["scalar_target_evaluation"] for sample in samples):
        raise ExternalBubbleLSZProjectionError("regular graph sum no longer matches its scalar target")

    return {
        "lineage": {
            "integrand_bridge_sha256": bridge["content_hash"],
            "tensor_leading_sha256": tensor["content_hash"],
            "graph_registry_sha256": registry["registry_hash"],
            "helicity_point_manifest_sha256": point_manifest["content_hash"],
        },
        "complete_registry_graph_count": len(registry["graphs"]),
        "bridge_graph_manifest_hash": bridge_payload["graph_accounting"]["graph_manifest_hash"],
        "input_basis": input_basis,
        "input_basis_hash": canonical_json_hash(input_basis),
        "complete_56_nonzero_bridge_graph_records_hash": canonical_json_hash(nonzero),
        "complete_25_external_bridge_graph_records_hash": canonical_json_hash(external),
        "complete_31_regular_bridge_graph_records_hash": canonical_json_hash(regular),
        "external_topology_audit": {
            "records": topology_records,
            "records_hash": canonical_json_hash(topology_records),
            "graph_count": 25,
            "all_registry_external_bubble": True,
            "all_corner_sizes_1_4": True,
            "all_one_particle_reducible": True,
        },
        "external_families": family_records,
        "external_family_manifest_hash": canonical_json_hash(family_records),
        "tensor_leading_interpretation": {
            "nonzero_family_count": 5,
            "may_be_called_scaleless_or_IBP_zero": False,
            "may_be_dropped_by_unregulated_integration_equivalence": False,
            "role_in_this_stage": "hash-bound input removed only by LSZ observable projection",
        },
        "regular_output_evidence": {
            "graph_count": len(regular),
            "graph_ids": [graph["graph_id"] for graph in regular],
            "regular_target_hash": regular_target["target_hash"],
            "regular_target_term_count": regular_target["term_count"],
            "regular_target_topology_counts": regular_target["topology_counts"],
            "exact_graph_sum_samples": samples,
            "exact_graph_sum_samples_hash": canonical_json_hash(samples),
        },
        "all_plus_tree_zero_audit": _tree_zero_audit(spec, point_manifest),
    }


def _projection_payload(input_evidence: Mapping[str, Any]) -> dict[str, Any]:
    evidence = input_evidence["payload"]
    basis = evidence["input_basis"]
    diagonal = [1 if record["graph_class"] == "regular_graph" else 0 for record in basis]
    if len(diagonal) != 56 or sum(diagonal) != 31 or len(diagonal) - sum(diagonal) != 25:
        raise ExternalBubbleLSZProjectionError("P_LSZ rank/nullity changed")
    if [value * value for value in diagonal] != diagonal:
        raise ExternalBubbleLSZProjectionError("P_LSZ is not idempotent")
    retained = [record for record, value in zip(basis, diagonal) if value]
    removed = [record for record, value in zip(basis, diagonal) if not value]
    output = evidence["regular_output_evidence"]
    if [record["graph_id"] for record in retained] != output["graph_ids"]:
        raise ExternalBubbleLSZProjectionError("P_LSZ output basis differs from regular graph order")
    matrix_data = [
        {"row_and_column": index, "coefficient": value, "graph_id": record["graph_id"]}
        for index, (record, value) in enumerate(zip(basis, diagonal))
    ]
    return {
        "projection_id": "P_LSZ_R_12345_all_plus_u6",
        "definition": "diagonal graph-space projection before compacting zero rows",
        "domain_dimension": 56,
        "rank": 31,
        "kernel_dimension": 25,
        "diagonal": diagonal,
        "sparse_diagonal_records": matrix_data,
        "projection_matrix_hash": canonical_json_hash(matrix_data),
        "idempotence_residual": [value * value - value for value in diagonal],
        "idempotent": True,
        "retained_basis": retained,
        "retained_basis_hash": canonical_json_hash(retained),
        "kernel_basis": removed,
        "kernel_basis_hash": canonical_json_hash(removed),
        "external_family_manifest_hash": evidence["external_family_manifest_hash"],
        "input_retention_proof": {
            "complete_25_external_bridge_graph_records_hash": evidence[
                "complete_25_external_bridge_graph_records_hash"
            ],
            "external_inputs_deleted_from_evidence": False,
            "operation": "observable graph-set projection, not integral simplification",
        },
        "projected_output": output,
    }


def _certificate_payload(
    spec: Mapping[str, Any],
    source_evidence: Mapping[str, Any],
    input_evidence: Mapping[str, Any],
    projection: Mapping[str, Any],
) -> dict[str, Any]:
    sources = source_evidence["payload"]
    inputs = input_evidence["payload"]
    projected = projection["payload"]
    tree = inputs["all_plus_tree_zero_audit"]
    if not tree["all_zero"] or tree["check_count"] != 4:
        raise ExternalBubbleLSZProjectionError("all-plus tree-zero audit is incomplete")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": AUTHORIZED_STATUS,
        "lineage": {
            **inputs["lineage"],
            "primary_source_evidence_sha256": source_evidence["content_hash"],
            "graph_tree_input_evidence_sha256": input_evidence["content_hash"],
            "projection_sha256": projection["content_hash"],
        },
        "literature_decision": {
            "lsz_amputation_projection_supported": sources["findings"][
                "lsz_amputated_graph_set_excludes_external_line_self_energies"
            ],
            "ordinary_external_bubble_zero_argument_rejected": True,
            "rejection_reason": sources["findings"]["reason_zero_argument_fails"],
            "source_registry_hash": sources["source_registry_hash"],
            "decision_scope": sources["interpretation_boundary"],
        },
        "topology_decision": {
            "selected_graph_count": inputs["external_topology_audit"]["graph_count"],
            "all_selected_graphs_are_registry_external_bubbles": True,
            "all_selected_graphs_have_corner_sizes_1_4": True,
            "all_selected_graphs_are_1PR": True,
            "external_family_count": len(inputs["external_families"]),
            "graphs_per_external_leg": [len(record["graph_ids"]) for record in inputs[
                "external_families"
            ]],
            "topology_records_hash": inputs["external_topology_audit"]["records_hash"],
        },
        "lsz_projection": {
            "projection_id": projected["projection_id"],
            "projection_matrix_hash": projected["projection_matrix_hash"],
            "domain_dimension": projected["domain_dimension"],
            "rank": projected["rank"],
            "kernel_dimension": projected["kernel_dimension"],
            "idempotent": projected["idempotent"],
            "complete_external_input_hash": projected["input_retention_proof"][
                "complete_25_external_bridge_graph_records_hash"
            ],
            "external_inputs_remain_hash_bound": True,
        },
        "projected_integrand": {
            "observable": "LSZ-amputated on-shell R_12345 all-plus graph integrand",
            "graph_count": projected["projected_output"]["graph_count"],
            "graph_ids": projected["projected_output"]["graph_ids"],
            "graph_basis_hash": projected["retained_basis_hash"],
            "unreduced_scalar_target_hash": projected["projected_output"][
                "regular_target_hash"
            ],
            "unreduced_scalar_target_term_count": projected["projected_output"][
                "regular_target_term_count"
            ],
            "topology_counts": projected["projected_output"][
                "regular_target_topology_counts"
            ],
            "scalar_external_bubble_pinch_terms_retained": projected[
                "projected_output"
            ]["regular_target_topology_counts"]["external_bubble"],
            "scalar_pinch_terms_removed_by_P_LSZ": False,
            "scalar_pinch_note": (
                "these are denominator pinches generated inside retained regular graphs, "
                "not the 25 external-line 1PR graph components"
            ),
            "exact_graph_sum_samples_hash": projected["projected_output"][
                "exact_graph_sum_samples_hash"
            ],
            "integration_performed": False,
            "IBP_performed": False,
        },
        "external_field_factor": {
            "one_loop_identity": spec["lsz_field_factor_contract"]["one_loop_formula"],
            "all_plus_tree_identically_zero_source_backed": True,
            "exact_tree_backend": tree["backend"],
            "exact_tree_check_count": tree["check_count"],
            "exact_tree_records_hash": tree["records_hash"],
            "wavefunction_times_tree_term": 0,
            "multiplicative_counterterms_times_tree": 0,
            "zero_reason": "the all-plus tree is the zero element before Laurent coefficients are applied",
            "renormalized_MHV_external_field_factor_supplied": False,
            "mhv_status": MHV_BLOCKED_STATUS,
            "mhv_first_missing_condition": spec["lsz_field_factor_contract"]["mhv_blocker"],
        },
        "authorization": {
            "all_plus_LSZ_projection_authorized": True,
            "scoped_external_bubble_prescription_complete": True,
            "gate1a_external_bubble_blocker_resolved": True,
            "gate1a_complete": False,
            "gate1b_complete": False,
            "gate1_complete": False,
            "mhv_authorized": False,
        },
        "claim_boundary": {
            "observable_projection_not_unregulated_integration_equivalence": True,
            "external_bubbles_called_scaleless_or_IBP_zero": False,
            "offshell_cancellation_proved": False,
            "offshell_green_function_lineage_proved": False,
            "generalized_gauge_projection_equivalence_proved": False,
            "projected_integrand_gauge_invariance_complete": False,
            "formula_shaped_ansatz_only": True,
            "ring_basis_coefficient_not_single_trace_partial_amplitude": True,
            "single_trace_partial_amplitude_complete": False,
            "general_ansatz_complete": False,
            "scheme_interpolation_complete": False,
            "ibp_complete": False,
            "integration_complete": False,
            "helicity_amplitude_benchmark_complete": False,
            "gate1a_complete": False,
            "gate1b_complete": False,
            "gate1_complete": False,
        },
    }


def _load_inputs(spec: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    bridge = _read_pinned_artifact(spec["upstream"]["integrand_bridge"])
    tensor = _read_pinned_artifact(spec["upstream"]["tensor_leading"])
    point_manifest = _read_pinned_artifact(spec["upstream"]["helicity_points"])
    registry_record = spec["upstream"]["graph_registry"]
    registry_path = _resolve(registry_record["spec_path"])
    graph_spec = load_graph_color_spec(registry_path)
    if graph_color_spec_hash(graph_spec) != registry_record["spec_sha256"]:
        raise ExternalBubbleLSZProjectionError("live graph StageSpec hash changed")
    registry = build_graph_color_registry(registry_path)
    verification = verify_graph_color_registry(registry, registry_path)
    if verification.registry_hash != registry_record["registry_sha256"]:
        raise ExternalBubbleLSZProjectionError("live graph registry hash changed")
    return bridge, tensor, registry, point_manifest


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    bridge, tensor, registry, points = _load_inputs(spec)
    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={"stage_spec": spec, "stage_spec_hash": spec_hash},
    )
    source = make_artifact(
        artifact_type=SOURCE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_source_evidence_payload(spec),
        upstream_hashes=[stage["content_hash"]],
    )
    inputs = make_artifact(
        artifact_type=INPUT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_input_evidence_payload(spec, bridge, tensor, registry, points),
        upstream_hashes=[stage["content_hash"]],
    )
    projection = make_artifact(
        artifact_type=PROJECTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_projection_payload(inputs),
        upstream_hashes=[source["content_hash"], inputs["content_hash"]],
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_certificate_payload(spec, source, inputs, projection),
        upstream_hashes=[projection["content_hash"]],
    )
    return {
        STAGE_PATH: stage,
        SOURCE_EVIDENCE_PATH: source,
        INPUT_EVIDENCE_PATH: inputs,
        PROJECTION_PATH: projection,
        CERTIFICATE_PATH: certificate,
    }


def build_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(spec_path)
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-external-bubble-lsz-amputation-projection-v1"},
    )
    return artifacts, manifest


def write_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Path:
    artifacts, manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    return write_artifact(manifest_path, manifest)


def verify_certificate(
    certificate: Mapping[str, Any],
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> str:
    verify_artifact(certificate)
    if certificate["artifact_type"] != CERTIFICATE_ARTIFACT_TYPE:
        raise ExternalBubbleLSZProjectionError("wrong LSZ certificate type")
    expected = build_bundle_artifacts(spec_path)[CERTIFICATE_PATH]
    if canonical_json_bytes(dict(certificate)) != canonical_json_bytes(expected):
        raise ExternalBubbleLSZProjectionError(
            "LSZ certificate differs from strict live regeneration"
        )
    return certificate["content_hash"]


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> ExternalBubbleLSZProjectionVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    manifest = read_artifact(manifest_path)
    root = Path(artifact_root)
    actual = {
        logical_path: read_artifact(root / logical_path) for logical_path in expected_artifacts
    }
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise ExternalBubbleLSZProjectionError("LSZ manifest differs from strict live regeneration")
    for logical_path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[logical_path]) != canonical_json_bytes(expected):
            raise ExternalBubbleLSZProjectionError(
                f"{logical_path} differs from strict live regeneration"
            )
    certificate = actual[CERTIFICATE_PATH]
    payload = certificate["payload"]
    return ExternalBubbleLSZProjectionVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        bridge_hash=payload["lineage"]["integrand_bridge_sha256"],
        tensor_leading_hash=payload["lineage"]["tensor_leading_sha256"],
        projected_rank=payload["lsz_projection"]["rank"],
        projected_kernel_dimension=payload["lsz_projection"]["kernel_dimension"],
        status=payload["status"],
        external_bubble_blocker_resolved=payload["authorization"][
            "gate1a_external_bubble_blocker_resolved"
        ],
        gate1a_complete=payload["authorization"]["gate1a_complete"],
        gate1_complete=payload["authorization"]["gate1_complete"],
    )


__all__ = [
    "AUTHORIZED_STATUS",
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "ExternalBubbleLSZProjectionError",
    "ExternalBubbleLSZProjectionVerification",
    "INPUT_EVIDENCE_PATH",
    "MHV_BLOCKED_STATUS",
    "PROJECTION_PATH",
    "SOURCE_EVIDENCE_PATH",
    "STAGE_PATH",
    "build_bundle",
    "build_bundle_artifacts",
    "load_stage_spec",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "verify_certificate",
    "write_bundle",
]
