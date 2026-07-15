"""Strict Path-A/Path-B regular-integrand coefficient agreement stage.

The answer-blind production solver lives in :mod:`path_b_cut_solver` and sees
only a sanitized graph oracle plus an unweighted exponent dictionary.  This
module is the orchestration and verification boundary: it creates the sealed
input, runs the cut extraction, audits the scaleless kernel against the final
symbolic Kira table, and only then reads the independently recorded Path-A
weights for a canonical-IBP-vector comparison.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import functools
from hashlib import sha256
import json
import os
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
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .graph_color_assembly import verify_graph_color_assembly_certificate
from .path_b_cut_solver import solve_cut_solver_input


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/path_b_cut_extraction_5pt.yaml"
DEFAULT_PROFILE_DATA_PATH = (
    ROOT
    / "artifacts/amplitude-profile-integrand-family/AmplitudeProfileIntegrandFamilyData.json"
)
DEFAULT_PROFILE_CERTIFICATE_PATH = (
    ROOT
    / "artifacts/amplitude-profile-integrand-family/AmplitudeProfileIntegrandFamilyCertificate.json"
)
DEFAULT_ASSEMBLY_PATH = (
    ROOT / "artifacts/graph-color-assembly/graph_color_assembly_certificate.json"
)
DEFAULT_SYMBOLIC_MANIFEST_PATH = ROOT / "artifacts/symbolic_dynamic_kira_5pt_reduction_bundle.json"
DEFAULT_SYMBOLIC_TABLE_PATH = (
    ROOT
    / "artifacts/symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionTable.json"
)
DEFAULT_SYMBOLIC_CERTIFICATE_PATH = (
    ROOT
    / "artifacts/symbolic-dynamic-kira/certificates/SymbolicDynamicKiraReductionCertificate.json"
)
DEFAULT_LSZ_CERTIFICATE_PATH = (
    ROOT
    / "artifacts/external-bubble-lsz-projection/certificates/"
    "ScopedExternalBubbleLSZAuthorizationCertificate.json"
)
DEFAULT_LSZ_SOURCE_PATH = (
    ROOT / "artifacts/external-bubble-lsz-projection/dag/primary_source_evidence.json"
)
DEFAULT_LSZ_INPUT_PATH = (
    ROOT
    / "artifacts/external-bubble-lsz-projection/dag/graph_and_tree_input_evidence.json"
)
DEFAULT_LSZ_PROJECTION_PATH = (
    ROOT / "artifacts/external-bubble-lsz-projection/dag/lsz_linear_projection.json"
)
DEFAULT_OUTPUT_DIRECTORY = ROOT / "artifacts/path-b-cut-extraction"
DEFAULT_INPUT_ARTIFACT_PATH = DEFAULT_OUTPUT_DIRECTORY / "PathBCutSolverInput.json"
DEFAULT_EXTRACTION_ARTIFACT_PATH = (
    DEFAULT_OUTPUT_DIRECTORY / "PathBCoefficientExtraction.json"
)
DEFAULT_CERTIFICATE_PATH = (
    DEFAULT_OUTPUT_DIRECTORY / "PathAPathBAgreementCertificate.json"
)

INPUT_ARTIFACT_TYPE = "DdimensionalPathBCutSolverInput"
EXTRACTION_ARTIFACT_TYPE = "DdimensionalPathBCoefficientExtraction"
CERTIFICATE_ARTIFACT_TYPE = "PathAPathBRegularIBPAgreementCertificate"
STATUS = "PATH_A_B_AGREE_REGULAR_IBP_QUOTIENT_EXTERNAL_GRAPH_BUBBLE_BLOCKED"

TWO_POINT_STAGE_ID = "5pt-d-dimensional-path-b-cut-coefficient-extraction-v1"
TEN_POINT_STAGE_ID = "5pt-d-dimensional-path-b-cut-coefficient-extraction-10point-v1"
MHV_TEN_POINT_STAGE_ID = (
    "5pt-d-dimensional-path-b-cut-coefficient-extraction-mhv-10point-v1"
)
MHV_NONADJACENT_TEN_POINT_STAGE_ID = (
    "5pt-d-dimensional-path-b-cut-coefficient-extraction-mhv-nonadjacent-10point-v1"
)
MHV_TEN_POINT_STAGE_IDS = frozenset(
    {MHV_TEN_POINT_STAGE_ID, MHV_NONADJACENT_TEN_POINT_STAGE_ID}
)
TWO_POINT_IDS = (
    "seed-3101-sheet-positive",
    "seed-3101-sheet-negative",
)
TEN_POINT_IDS = (
    "seed-3101-sheet-positive",
    "seed-3101-sheet-negative",
    "seed-3253-sheet-positive",
    "seed-3253-sheet-negative",
    "seed-3469-sheet-positive",
    "seed-3469-sheet-negative",
    "seed-3671-sheet-positive",
    "seed-3671-sheet-negative",
    "seed-3907-sheet-positive",
    "seed-3907-sheet-negative",
)


class PathBCutExtractionError(ValueError):
    """Raised when a sealed input, cut extraction, kernel, or IBP audit fails."""


@dataclass(frozen=True)
class PathBCutExtractionVerification:
    input_hash: str
    extraction_hash: str
    certificate_hash: str
    spec_hash: str
    point_count: int
    recovered_source_count: int
    kernel_source_count: int
    training_sample_count: int
    holdout_sample_count: int
    component_comparison_count: int
    vector_hashes: tuple[str, ...]
    status: str
    external_graph_bubble_resolved: bool
    gate1_complete: bool


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise PathBCutExtractionError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise PathBCutExtractionError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise PathBCutExtractionError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def validate_path_b_cut_extraction_spec(
    data: Mapping[str, Any], *, actual_hashes: Mapping[str, str] | None = None
) -> None:
    root = _mapping(data, "PathBCutExtractionSpec")
    mhv_instance = root.get("stage_id") in MHV_TEN_POINT_STAGE_IDS
    expected_root_keys = {
            "schema_version",
            "stage_id",
            "upstream",
            "target",
            "solver_input_policy",
            "cut_layers",
            "sampling",
            "kernel_policy",
            "IBP_comparison",
            "claim_boundary",
    }
    if mhv_instance:
        expected_root_keys.add("observable_boundary")
    _exact_keys(root, expected_root_keys, "PathBCutExtractionSpec")
    if root["schema_version"] != 1 or root["stage_id"] not in {
        TWO_POINT_STAGE_ID,
        TEN_POINT_STAGE_ID,
        MHV_TEN_POINT_STAGE_ID,
        MHV_NONADJACENT_TEN_POINT_STAGE_ID,
    }:
        raise PathBCutExtractionError("unexpected Path-B schema or stage ID")
    expected_point_ids = (
        TWO_POINT_IDS if root["stage_id"] == TWO_POINT_STAGE_ID else TEN_POINT_IDS
    )
    upstream = _mapping(root["upstream"], "upstream")
    expected_upstreams = {
        "amplitude_profile_data_sha256",
        "amplitude_profile_certificate_sha256",
        "amplitude_profile_spec_sha256",
        "graph_color_assembly_certificate_sha256",
        "graph_color_assembly_spec_sha256",
        "formula_coefficient_sha256",
        "symbolic_dynamic_kira_manifest_sha256",
        "symbolic_dynamic_kira_table_sha256",
        "symbolic_dynamic_kira_certificate_sha256",
    }
    if mhv_instance:
        expected_upstreams |= {"lsz_spec_sha256", "lsz_certificate_sha256"}
    _exact_keys(upstream, expected_upstreams, "upstream")
    if actual_hashes is not None:
        for key, expected in actual_hashes.items():
            if upstream.get(key) != expected:
                raise PathBCutExtractionError(f"stale upstream hash: {key}")

    target = _mapping(root["target"], "target")
    expected_target_keys = {
            "ring_basis_id",
            "leading_single_trace_id",
            "ring_to_leading_trace_relation",
            "color_image_rank",
            "point_ids",
            "u",
            "formal_D_spin",
            "D_loop",
            "canonical_basis_id",
    }
    if mhv_instance:
        expected_target_keys |= {"helicity_id", "helicities"}
    _exact_keys(target, expected_target_keys, "target")
    expected_target = {
        "ring_basis_id": "R_12345",
        "leading_single_trace_id": "S_12345",
        "ring_to_leading_trace_relation": "exact_equal_56_graph_coefficient_vector",
        "color_image_rank": 12,
        "point_ids": list(expected_point_ids),
        "u": 2,
        "formal_D_spin": 4,
        "D_loop": "symbolic",
        "canonical_basis_id": "exact_shifted_scalar_5pt_v2",
    }
    if mhv_instance:
        expected_target |= (
            {
                "helicity_id": "mhv_nonadjacent",
                "helicities": [-1, 1, -1, 1, 1],
            }
            if root["stage_id"] == MHV_NONADJACENT_TEN_POINT_STAGE_ID
            else {
                "helicity_id": "mhv_adjacent",
                "helicities": [-1, -1, 1, 1, 1],
            }
        )
    if target != expected_target:
        raise PathBCutExtractionError("Path-B target contract changed")

    policy = _mapping(root["solver_input_policy"], "solver_input_policy")
    _exact_keys(
        policy,
        {
            "allowed_graph_fields",
            "allowed_candidate_data",
            "forbidden_recorded_data",
            "require_sanitized_content_addressed_input",
            "require_solver_AST_boundary",
        },
        "solver_input_policy",
    )
    required_graph_fields = {
        "graph_id",
        "assembly_hash",
        "source_status",
        "denominator_indices_Y1_to_Y5_zero_based",
        "denominator_mask_Y1_to_Y5",
        "tree_and_color_prefactor_mod_prime",
        "prefactor_excludes_unresolved_external_factor",
        "external_leg",
        "numerator_terms",
    }
    if set(policy["allowed_graph_fields"]) != required_graph_fields:
        raise PathBCutExtractionError("allowed graph fields changed")
    if policy["allowed_candidate_data"] != "ordered_unweighted_472_exponent_dictionary":
        raise PathBCutExtractionError("solver candidate input must stay unweighted")
    expected_forbidden = {
        "regular_source_affine_coefficients",
        "regular_source_u2_weights",
        "dynamic_Kira_rows",
        "known_MHV_target" if mhv_instance else "known_all_plus_target",
    }
    if set(policy["forbidden_recorded_data"]) != expected_forbidden or policy[
        "require_sanitized_content_addressed_input"
    ] is not True or policy[
        "require_solver_AST_boundary"
    ] is not True:
        raise PathBCutExtractionError("solver answer boundary was weakened")

    layers = _mapping(root["cut_layers"], "cut_layers")
    _exact_keys(
        layers,
        {
            "order",
            "higher_sector_action",
            "total_fitted_source_count",
            "coordinate_domain",
        },
        "cut_layers",
    )
    if layers["order"] != [
        {"layer_id": "pentuple", "sector_count": 1, "candidate_count": 1},
        {"layer_id": "quadruple", "sector_count": 5, "candidate_count": 25},
        {"layer_id": "triple", "sector_count": 10, "candidate_count": 100},
        {
            "layer_id": "nonadjacent_double",
            "sector_count": 5,
            "candidate_count": 50,
        },
    ] or layers["total_fitted_source_count"] != 176:
        raise PathBCutExtractionError("cut layer inventory changed")
    if layers["higher_sector_action"] != "subtract_before_lower_sector_interpolation":
        raise PathBCutExtractionError("higher-sector subtraction is mandatory")
    if layers["coordinate_domain"] != (
        "five_independent_D_dimensional_inverse_propagators_Y1_to_Y5"
    ):
        raise PathBCutExtractionError("Path B must use D-dimensional Y coordinates")

    sampling = _mapping(root["sampling"], "sampling")
    _exact_keys(
        sampling,
        {
            "training_namespace",
            "holdout_namespace",
            "fresh_holdouts_per_nonmaximal_sector",
            "maximal_cut_exact_recomputation_count",
            "adaptive_trial_limit_per_candidate",
            "rank_policy",
        },
        "sampling",
    )
    if sampling["training_namespace"] == sampling["holdout_namespace"]:
        raise PathBCutExtractionError("training and holdout namespaces must differ")
    if sampling["fresh_holdouts_per_nonmaximal_sector"] < 2 or sampling[
        "maximal_cut_exact_recomputation_count"
    ] != 1:
        raise PathBCutExtractionError("fresh cut holdout policy weakened")
    if sampling["adaptive_trial_limit_per_candidate"] < 16 or sampling[
        "rank_policy"
    ] != "accept_only_rank_increasing_legal_samples_without_source_weights":
        raise PathBCutExtractionError("answer-blind adaptive rank policy changed")

    kernel = _mapping(root["kernel_policy"], "kernel_policy")
    _exact_keys(
        kernel,
        {
            "cut_invisible_source_count",
            "topology_counts",
            "solver_action",
            "verifier_action",
        },
        "kernel_policy",
    )
    if kernel["cut_invisible_source_count"] != 296 or kernel[
        "topology_counts"
    ] != {
        "external_bubble": 100,
        "tadpole": 175,
        "polynomial_no_loop_denominator": 21,
    }:
        raise PathBCutExtractionError("cut-invisible kernel inventory changed")
    if kernel["solver_action"] != "exclude_from_fit_and_emit_independent_scale_witness":
        raise PathBCutExtractionError("solver must not fit the scaleless kernel")
    if kernel["verifier_action"] != (
        "require_symbolic_dynamic_Kira_zero_row_and_independent_witness"
    ):
        raise PathBCutExtractionError("kernel needs both independent and Kira witnesses")

    comparison = _mapping(root["IBP_comparison"], "IBP_comparison")
    expected_comparison_keys = {
        "path_A_weights",
        "path_B_weights",
        "reduction_table",
        "comparison",
    }
    if mhv_instance:
        expected_comparison_keys.add("parallel_point_workers")
    _exact_keys(comparison, expected_comparison_keys, "IBP_comparison")
    if comparison["path_A_weights"] != (
        "sealed_amplitude_profile_u2_source_table_postsolve_only"
    ) or comparison["path_B_weights"] != (
        "176_cut_coefficients_plus_296_certified_zero_row_placeholders"
    ) or comparison["reduction_table"] != (
        "final_symbolic_dynamic_Kira_472_source_table"
    ) or comparison["comparison"] != (
        "every_one_of_11_GFp_of_d_canonical_components_equal"
    ):
        raise PathBCutExtractionError("IBP quotient comparison contract changed")
    if mhv_instance and comparison["parallel_point_workers"] != 10:
        raise PathBCutExtractionError("MHV ten-point comparison parallelism changed")

    if mhv_instance:
        observable = _mapping(root["observable_boundary"], "observable_boundary")
        if observable != {
            "definition": "LSZ_amputated_on_shell_graph_set",
            "primary_source": "runkel_szor_vesga_weinzierl_2020_Equation_17",
            "domain_graph_count": 56,
            "retained_regular_graph_count": 31,
            "omitted_external_line_self_energy_graph_count": 25,
            "omission_reason": "observable_definition_not_integration_zero",
            "external_graph_integral_zero_claimed": False,
            "unregulated_56_graph_integration_equivalence_claimed": False,
        }:
            raise PathBCutExtractionError("MHV LSZ observable boundary changed")

    boundary = _mapping(root["claim_boundary"], "claim_boundary")
    expected_boundary_keys = {
            "formula_shaped_ansatz_only",
            "R_12345_equals_S_12345_leading_trace_coefficient",
            "regular_cut_coefficient_extraction_complete",
            "regular_path_A_B_IBP_quotient_agreement_complete",
            "cut_invisible_kernel_fitted",
            "external_graph_bubble_resolved",
            "full_path_B_complete",
            "integrated",
            "partial_amplitude_complete",
            "gate1_complete",
    }
    if mhv_instance:
        expected_boundary_keys |= {
            "lsz_amputated_observable_definition_complete",
            "external_graph_bubbles_outside_amputated_observable",
            "external_graph_bubbles_integrate_to_zero_claimed",
            "unregulated_56_graph_integration_equivalence_claimed",
        }
    _exact_keys(boundary, expected_boundary_keys, "claim_boundary")
    true_keys = {
        "formula_shaped_ansatz_only",
        "R_12345_equals_S_12345_leading_trace_coefficient",
        "regular_cut_coefficient_extraction_complete",
        "regular_path_A_B_IBP_quotient_agreement_complete",
    }
    if mhv_instance:
        true_keys |= {
            "lsz_amputated_observable_definition_complete",
            "external_graph_bubbles_outside_amputated_observable",
        }
    if any(boundary[key] is not True for key in true_keys) or any(
        boundary[key] for key in set(boundary) - true_keys
    ):
        raise PathBCutExtractionError("Path-B claim boundary changed or was promoted")


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _solver_ast_audit() -> dict[str, Any]:
    solver_path = Path(__file__).with_name("path_b_cut_solver.py")
    tree = ast.parse(solver_path.read_text(encoding="utf-8"))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    forbidden = (
        "amplitude_profile_integrand_family",
        "symbolic_dynamic_kira_reduction",
        "mhv_universal_pole_target",
        "all_plus_benchmark",
        "path_b_cut_extraction",
    )
    hits = [name for name in imports if any(item in name for item in forbidden)]
    if hits:
        raise PathBCutExtractionError(f"production cut solver imports forbidden data: {hits}")
    return {
        "module": "autobcj_minireplay.path_b_cut_solver",
        "module_sha256": _sha256_file(solver_path),
        "static_imports": sorted(set(imports)),
        "forbidden_module_fragments": list(forbidden),
        "forbidden_imports": [],
        "AST_import_boundary_passed": True,
    }


def _load_mhv_lsz_artifacts() -> tuple[dict[str, Any], ...]:
    certificate = read_artifact(DEFAULT_LSZ_CERTIFICATE_PATH)
    lineage = certificate["payload"]["lineage"]
    source = read_artifact(
        DEFAULT_LSZ_SOURCE_PATH,
        expected_content_hash=lineage["primary_source_evidence_sha256"],
    )
    graph_input = read_artifact(
        DEFAULT_LSZ_INPUT_PATH,
        expected_content_hash=lineage["graph_tree_input_evidence_sha256"],
    )
    projection = read_artifact(
        DEFAULT_LSZ_PROJECTION_PATH,
        expected_content_hash=lineage["projection_sha256"],
    )
    return certificate, source, graph_input, projection


def _mhv_lsz_observable_audit(
    spec: Mapping[str, Any], profile_payload: Mapping[str, Any]
) -> dict[str, Any]:
    certificate, source, graph_input, projection = _load_mhv_lsz_artifacts()
    if (
        certificate["content_hash"] != spec["upstream"]["lsz_certificate_sha256"]
        or certificate["spec_hash"] != spec["upstream"]["lsz_spec_sha256"]
    ):
        raise PathBCutExtractionError("MHV LSZ evidence hash changed")
    cert_payload = certificate["payload"]
    if (
        cert_payload["lsz_projection"]["rank"] != 31
        or cert_payload["lsz_projection"]["kernel_dimension"] != 25
        or cert_payload["authorization"]["mhv_authorized"] is not False
        or cert_payload["claim_boundary"][
            "observable_projection_not_unregulated_integration_equivalence"
        ]
        is not True
    ):
        raise PathBCutExtractionError("LSZ projection boundary changed")
    runkel = [
        row
        for row in source["payload"]["sources"]
        if row.get("source_id") == "runkel_szor_vesga_weinzierl_2020"
    ]
    if (
        len(runkel) != 1
        or runkel[0]["pdf_sha256"]
        != "737e157baf7081ff9a8c21becf726bfec6fd00de5696dab5faf52b529e949149"
        or "Equation_17" not in runkel[0]["references"]
    ):
        raise PathBCutExtractionError("Runkel Eq.17 evidence changed")
    basis = graph_input["payload"]["input_basis"]
    diagonal = projection["payload"]["diagonal"]
    if len(basis) != 56 or len(diagonal) != 56 or sum(diagonal) != 31:
        raise PathBCutExtractionError("LSZ graph projector changed")
    basis_ids = [row["graph_id"] for row in basis]
    point_records = []
    points_by_id = {
        point["point_id"]: point for point in profile_payload["point_families"]
    }
    for point_id in spec["target"]["point_ids"]:
        point = points_by_id[point_id]
        graphs = point["graph_numerator_families"]
        if [graph["graph_id"] for graph in graphs] != basis_ids:
            raise PathBCutExtractionError("MHV point differs from ordered LSZ graph basis")
        for graph, basis_record, keep in zip(graphs, basis, diagonal):
            external = graph["source_status"] == "FORMAL_EXTERNAL_BUBBLE_RESIDUE_GRAPH"
            expected_class = (
                "external_line_self_energy_1PR_graph" if external else "regular_graph"
            )
            if (
                basis_record["graph_class"] != expected_class
                or keep != (0 if external else 1)
            ):
                raise PathBCutExtractionError("LSZ omission is not topology-only")
        point_records.append(
            {
                "point_id": point_id,
                "ordered_graph_basis_equal": True,
                "regular_graph_count": 31,
                "external_line_self_energy_graph_count": 25,
            }
        )
    return {
        "definition": "LSZ_amputated_on_shell_graph_set",
        "primary_source": "runkel_szor_vesga_weinzierl_2020_Equation_17",
        "lsz_certificate_sha256": certificate["content_hash"],
        "source_evidence_sha256": source["content_hash"],
        "projection_sha256": projection["content_hash"],
        "domain_graph_count": 56,
        "retained_regular_graph_count": 31,
        "omitted_external_line_self_energy_graph_count": 25,
        "point_records_sha256": canonical_json_hash(point_records),
        "all_ten_points_match_topology_projector": True,
        "upstream_all_plus_numeric_authorization_reused": False,
        "upstream_certificate_mhv_authorized": False,
        "omission_reason": "observable_definition_not_integration_zero",
        "external_graph_integral_zero_claimed": False,
        "unregulated_56_graph_integration_equivalence_claimed": False,
    }


def _strict_inputs(
    *,
    profile_data_path: str | Path,
    profile_certificate_path: str | Path,
    assembly_path: str | Path,
    symbolic_manifest_path: str | Path,
    symbolic_table_path: str | Path,
    symbolic_certificate_path: str | Path,
    include_mhv_lsz: bool = False,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, str]]:
    profile_data = read_artifact(profile_data_path)
    profile_certificate = read_artifact(profile_certificate_path)
    assembly = read_artifact(assembly_path)
    verify_graph_color_assembly_certificate(assembly)
    if profile_certificate["payload"]["data_artifact_sha256"] != profile_data[
        "content_hash"
    ]:
        raise PathBCutExtractionError("amplitude-profile certificate does not bind its data")
    manifest_path = Path(symbolic_manifest_path)
    symbolic_manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest_path, bundle_root=manifest_path.parent)
    symbolic_table = read_artifact(symbolic_table_path)
    symbolic_certificate = read_artifact(symbolic_certificate_path)
    if symbolic_certificate["payload"]["table"]["content_sha256"] != symbolic_table[
        "content_hash"
    ]:
        raise PathBCutExtractionError("symbolic certificate does not bind its table")
    hashes = {
        "amplitude_profile_data_sha256": profile_data["content_hash"],
        "amplitude_profile_certificate_sha256": profile_certificate["content_hash"],
        "amplitude_profile_spec_sha256": profile_data["spec_hash"],
        "graph_color_assembly_certificate_sha256": assembly["content_hash"],
        "graph_color_assembly_spec_sha256": assembly["spec_hash"],
        "formula_coefficient_sha256": profile_data["payload"]["lineage"][
            "formula_coefficient_sha256"
        ],
        "symbolic_dynamic_kira_manifest_sha256": symbolic_manifest["content_hash"],
        "symbolic_dynamic_kira_table_sha256": symbolic_table["content_hash"],
        "symbolic_dynamic_kira_certificate_sha256": symbolic_certificate[
            "content_hash"
        ],
    }
    if include_mhv_lsz:
        lsz_certificate, _source, _graph_input, _projection = _load_mhv_lsz_artifacts()
        hashes.update(
            {
                "lsz_spec_sha256": lsz_certificate["spec_hash"],
                "lsz_certificate_sha256": lsz_certificate["content_hash"],
            }
        )
    return (
        profile_data,
        profile_certificate,
        assembly,
        symbolic_manifest,
        symbolic_table,
        symbolic_certificate,
        hashes,
    )


def load_path_b_cut_extraction_spec(
    path: str | Path = DEFAULT_SPEC_PATH,
    *,
    profile_data_path: str | Path = DEFAULT_PROFILE_DATA_PATH,
    profile_certificate_path: str | Path = DEFAULT_PROFILE_CERTIFICATE_PATH,
    assembly_path: str | Path = DEFAULT_ASSEMBLY_PATH,
    symbolic_manifest_path: str | Path = DEFAULT_SYMBOLIC_MANIFEST_PATH,
    symbolic_table_path: str | Path = DEFAULT_SYMBOLIC_TABLE_PATH,
    symbolic_certificate_path: str | Path = DEFAULT_SYMBOLIC_CERTIFICATE_PATH,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    if yaml is None:  # pragma: no cover
        raise PathBCutExtractionError("PyYAML is required")
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise PathBCutExtractionError(f"cannot load Path-B spec: {exc}") from exc
    if not isinstance(parsed, dict):
        raise PathBCutExtractionError("Path-B spec must contain a mapping")
    profile, profile_certificate, assembly, manifest, table, symbolic_certificate, hashes = (
        _strict_inputs(
            profile_data_path=profile_data_path,
            profile_certificate_path=profile_certificate_path,
            assembly_path=assembly_path,
            symbolic_manifest_path=symbolic_manifest_path,
            symbolic_table_path=symbolic_table_path,
            symbolic_certificate_path=symbolic_certificate_path,
            include_mhv_lsz=parsed["stage_id"] in MHV_TEN_POINT_STAGE_IDS,
        )
    )
    validate_path_b_cut_extraction_spec(parsed, actual_hashes=hashes)
    return (
        json.loads(canonical_json_bytes(parsed)),
        profile,
        profile_certificate,
        assembly,
        manifest,
        table,
        symbolic_certificate,
    )


def path_b_cut_extraction_spec_hash(data: Mapping[str, Any]) -> str:
    validate_path_b_cut_extraction_spec(data)
    return canonical_json_hash(dict(data))


def _color_identity_audit(assembly: Mapping[str, Any]) -> dict[str, Any]:
    static = assembly["payload"]["static_assembly"]
    ring = next(
        channel for channel in static["ring_channels"] if channel["ring_id"] == "R_12345"
    )
    trace = next(
        channel
        for channel in static["trace_channels"]
        if channel["trace_structure_id"] == "S_12345"
    )

    def normalized(channel: Mapping[str, Any]) -> list[dict[str, Any]]:
        return sorted(
            (
                {
                    "graph_id": item["graph_id"],
                    "graph_assembly_hash": item["graph_assembly_hash"],
                    "color_coefficient": item["color_coefficient"],
                }
                for item in channel["contributions"]
            ),
            key=lambda item: item["graph_id"],
        )

    ring_vector = normalized(ring)
    trace_vector = normalized(trace)
    if ring_vector != trace_vector or len(ring_vector) != 56:
        raise PathBCutExtractionError("R_12345 and S_12345 graph coefficient vectors differ")
    if static["graph_to_ring"]["rank"] != 12 or static["graph_to_trace"]["rank"] != 12:
        raise PathBCutExtractionError("color image rank changed")
    return {
        "ring_basis_id": "R_12345",
        "leading_single_trace_id": "S_12345",
        "ring_channel_sha256": ring["channel_hash"],
        "trace_channel_sha256": trace["channel_hash"],
        "graph_coefficient_count": len(ring_vector),
        "graph_coefficient_vector_sha256": canonical_json_hash(ring_vector),
        "graph_ids_and_coefficients_exactly_equal": True,
        "graph_to_ring_rank": static["graph_to_ring"]["rank"],
        "graph_to_trace_rank": static["graph_to_trace"]["rank"],
        "interpretation": "R_12345_coefficient_equals_S_12345_leading_single_trace_coefficient",
        "double_trace_channels_not_claimed_equal": True,
    }


def _materialized_graph(graph: Mapping[str, Any], prime: int) -> dict[str, Any]:
    terms = []
    for term in graph["numerator_affine_polynomial"]["terms"]:
        coefficient = (term["c0_mod_prime"] + 2 * term["c1_mod_prime"]) % prime
        if coefficient:
            terms.append(
                {
                    "powers_Y1_to_Y5": term["powers_Y1_to_Y5"],
                    "coefficient_mod_prime": coefficient,
                }
            )
    result = {
        key: graph[key]
        for key in (
            "graph_id",
            "assembly_hash",
            "source_status",
            "denominator_indices_Y1_to_Y5_zero_based",
            "denominator_mask_Y1_to_Y5",
            "tree_and_color_prefactor_mod_prime",
            "prefactor_excludes_unresolved_external_factor",
            "external_leg",
        )
    }
    result["numerator_terms"] = terms
    result["numerator_sha256"] = canonical_json_hash(terms)
    return result


def derive_sanitized_solver_input_payload(
    profile_payload: Mapping[str, Any], spec: Mapping[str, Any]
) -> dict[str, Any]:
    """Derive the solver input without copying any recorded source weight."""

    points_by_id = {
        point["point_id"]: point for point in profile_payload["point_families"]
    }
    points = []
    for point_id in spec["target"]["point_ids"]:
        point = points_by_id.get(point_id)
        if point is None:
            raise PathBCutExtractionError(f"profile point is missing: {point_id}")
        prime = point["prime"]
        graphs = [_materialized_graph(graph, prime) for graph in point["graph_numerator_families"]]
        candidate_exponents = point["regular_source_exponent_union"][
            "union_exponents_a1_to_a5"
        ]
        solver_point = {
            "schema_version": 1,
            "point_id": point_id,
            "parity_sheet": point["parity_sheet"],
            "prime": prime,
            "u": 2,
            "formal_D_spin": 4,
            "candidate_exponents": candidate_exponents,
            "candidate_exponents_sha256": canonical_json_hash(candidate_exponents),
            "graph_oracle": {
                "graph_count": len(graphs),
                "regular_graph_count": sum(
                    graph["source_status"] == "REGULAR_SOURCE_GRAPH" for graph in graphs
                ),
                "external_bubble_graph_count": sum(
                    graph["source_status"]
                    == "FORMAL_EXTERNAL_BUBBLE_RESIDUE_GRAPH"
                    for graph in graphs
                ),
                "graphs": graphs,
                "graph_manifest_sha256": canonical_json_hash(graphs),
            },
            "sampling": {
                "training_namespace": spec["sampling"]["training_namespace"],
                "holdout_namespace": spec["sampling"]["holdout_namespace"],
                "fresh_holdouts_per_nonmaximal_sector": spec["sampling"][
                    "fresh_holdouts_per_nonmaximal_sector"
                ],
                "adaptive_trial_limit_per_candidate": spec["sampling"][
                    "adaptive_trial_limit_per_candidate"
                ],
            },
        }
        points.append(solver_point)
    return {"schema_version": 1, "points": points}


def _build_input_payload(
    spec: Mapping[str, Any], profile_data: Mapping[str, Any], assembly: Mapping[str, Any]
) -> dict[str, Any]:
    solver_input = derive_sanitized_solver_input_payload(profile_data["payload"], spec)
    payload = {
        "schema_version": 1,
        "status": "SANITIZED_GRAPH_ORACLE_AND_UNWEIGHTED_CANDIDATES_SEALED",
        "stage_id": spec["stage_id"],
        "spec_hash": canonical_json_hash(dict(spec)),
        "lineage": {
            "amplitude_profile_data_sha256": profile_data["content_hash"],
            "graph_color_assembly_certificate_sha256": assembly["content_hash"],
            "formula_coefficient_sha256": profile_data["payload"]["lineage"][
                "formula_coefficient_sha256"
            ],
        },
        "color_identity_audit": _color_identity_audit(assembly),
        "solver_input": solver_input,
        "solver_input_sha256": canonical_json_hash(solver_input),
        "access_boundary": {
            "graph_numerator_materialized_at_u2": True,
            "candidate_exponents_unweighted": True,
            "recorded_regular_source_coefficients_present": False,
            "known_amplitude_target_present": False,
            "IBP_rows_present": False,
        },
    }
    if spec["stage_id"] in MHV_TEN_POINT_STAGE_IDS:
        lsz_audit = _mhv_lsz_observable_audit(spec, profile_data["payload"])
        payload["lineage"]["lsz_certificate_sha256"] = lsz_audit[
            "lsz_certificate_sha256"
        ]
        payload["lsz_amputated_observable_audit"] = lsz_audit
        payload["production_solver_AST_boundary"] = _solver_ast_audit()
        payload["access_boundary"].update(
            {
                "known_MHV_target_present": False,
                "external_graph_integral_zero_assumption_present": False,
                "LSZ_definition_consumed_by_solver": False,
            }
        )
    return payload


def _build_extraction_payload(
    spec: Mapping[str, Any], input_artifact: Mapping[str, Any]
) -> dict[str, Any]:
    result = solve_cut_solver_input(input_artifact["payload"]["solver_input"])
    payload = {
        "schema_version": 1,
        "status": result["status"],
        "stage_id": spec["stage_id"],
        "spec_hash": canonical_json_hash(dict(spec)),
        "solver_input_artifact_sha256": input_artifact["content_hash"],
        "solver_input_sha256": input_artifact["payload"]["solver_input_sha256"],
        "result": result,
        "claim_boundary": {
            "production_solver_read_recorded_source_weights": False,
            "regular_cut_coefficient_extraction_complete": True,
            "kernel_IBP_zero_audited": False,
            "path_A_B_compared": False,
            "external_graph_bubble_resolved": False,
            "full_path_B_complete": False,
            "gate1_complete": False,
        },
    }
    if spec["stage_id"] in MHV_TEN_POINT_STAGE_IDS:
        for point in result["point_results"]:
            accounting = point["oracle_accounting"]
            count = accounting.pop(
                "external_bubble_graphs_excluded_with_unresolved_factor"
            )
            accounting[
                "external_line_self_energy_graphs_outside_LSZ_amputated_observable"
            ] = count
            point["claim_boundary"].update(
                {
                    "lsz_amputated_observable_definition_consumed_by_orchestrator": True,
                    "external_graph_integral_zero_claimed": False,
                    "unregulated_56_graph_integration_equivalence_claimed": False,
                }
            )
        result["point_result_manifest_sha256"] = canonical_json_hash(
            result["point_results"]
        )
        payload["observable_boundary"] = input_artifact["payload"][
            "lsz_amputated_observable_audit"
        ]
        payload["claim_boundary"].update(
            {
                "external_graphs_excluded_only_by_LSZ_observable_definition": True,
                "external_graph_integral_zero_claimed": False,
                "unregulated_56_graph_integration_equivalence_claimed": False,
            }
        )
    return payload


def _kernel_dynamic_audit(
    extraction_payload: Mapping[str, Any], symbolic_table: Mapping[str, Any]
) -> dict[str, Any]:
    rows = {tuple(row["indices"]): row for row in symbolic_table["payload"]["rows"]}
    if len(rows) != 472:
        raise PathBCutExtractionError("symbolic table does not contain 472 rows")
    first = extraction_payload["result"]["point_results"][0]
    kernel = first["cut_invisible_kernel"]
    sources = kernel["sources"]
    if any(
        point["cut_invisible_kernel"]["independent_witness_manifest_sha256"]
        != kernel["independent_witness_manifest_sha256"]
        for point in extraction_payload["result"]["point_results"]
    ):
        raise PathBCutExtractionError("parity sheets disagree on the kernel inventory")
    dynamic_witnesses = []
    for source in sources:
        indices = tuple(source["indices"])
        row = rows.get(indices)
        if row is None:
            raise PathBCutExtractionError("symbolic table lacks a kernel exponent")
        if (
            row["topology"] != source["topology"]
            or row["symbolic_zero"] is not True
            or row["same_D_terms"]
            or row["shifted_terms"]
            or not isinstance(row["scaleless_witness"], Mapping)
            or row["scaleless_witness"].get("kira_raw_zero_confirmed") is not True
            or row["scaleless_witness"].get("independent_witness_passed") is not True
        ):
            raise PathBCutExtractionError("a kernel source lacks its symbolic Kira zero witness")
        if row["scaleless_witness"]["positive_denominator_positions_zero_based"] != source[
            "positive_denominator_positions_zero_based"
        ]:
            raise PathBCutExtractionError("independent and Kira support witnesses disagree")
        dynamic_witnesses.append(
            {
                "indices": source["indices"],
                "topology": source["topology"],
                "symbolic_zero": True,
                "raw_kira_status": row["raw_kira_status"],
                "scaleless_witness_sha256": canonical_json_hash(
                    row["scaleless_witness"]
                ),
            }
        )
    fitted = {
        tuple(item["indices"])
        for item in first["recovered_non_scaleless_source_weights"]
    }
    if any(rows[indices]["symbolic_zero"] for indices in fitted):
        raise PathBCutExtractionError("a cut-fitted source unexpectedly has a zero Kira row")
    return {
        "source_count": len(sources),
        "symbolic_Kira_zero_count": len(dynamic_witnesses),
        "independent_scale_witness_count": len(sources),
        "topology_counts": kernel["topology_counts"],
        "independent_witness_manifest_sha256": kernel[
            "independent_witness_manifest_sha256"
        ],
        "dynamic_zero_witnesses": dynamic_witnesses,
        "dynamic_zero_witness_manifest_sha256": canonical_json_hash(dynamic_witnesses),
        "all_296_sources_have_both_witnesses": True,
        "kernel_weights_fitted": False,
    }


def _adjacent_invariants(point: Mapping[str, Any]) -> dict[str, int]:
    prime = point["prime"]
    values = point["adjacent_dot_products_mod_prime"]
    return {
        name: 2 * value % prime
        for name, value in zip(("s12", "s23", "s34", "s45", "s51"), values)
    }


def _recorded_path_a_weights(point: Mapping[str, Any]) -> dict[tuple[int, ...], int]:
    """Post-solve adapter: this function is never imported by the cut solver."""

    materialized = point["regular_source_exponent_union"]["u2_FDH_materialization"]
    terms = materialized["terms"]
    if materialized["source_weight_table_sha256"] != canonical_json_hash(terms):
        raise PathBCutExtractionError("recorded Path-A u2 source table hash is stale")
    weights = {tuple(term["powers"]): term["coefficient_mod_prime"] for term in terms}
    if len(weights) != 472:
        raise PathBCutExtractionError("Path A must contain the exact 472-source inventory")
    return weights


def _symbolic_reweight(
    weights: Mapping[tuple[int, ...], int],
    invariants: Mapping[str, int],
    prime: int,
    manifest_path: str | Path,
) -> dict[str, Any]:
    from .symbolic_dynamic_kira_reduction import (  # local verification-only import
        specialize_and_reweight_symbolic_inventory,
    )

    return specialize_and_reweight_symbolic_inventory(
        weights,
        invariants,
        prime,
        manifest_path=manifest_path,
        verify_raw_bundle=False,
    )


def _path_a_b_comparison_record(
    point: Mapping[str, Any],
    result: Mapping[str, Any],
    symbolic_manifest_path: str,
) -> dict[str, Any]:
    path_a_weights = _recorded_path_a_weights(point)
    candidates = set(path_a_weights)
    path_b_weights = {indices: 0 for indices in candidates}
    recovered = {
        tuple(item["indices"]): item["weight_mod_prime"]
        for item in result["recovered_non_scaleless_source_weights"]
    }
    if not set(recovered) <= candidates or len(recovered) != 176:
        raise PathBCutExtractionError("Path-B recovered inventory is not the fitted subset")
    path_b_weights.update(recovered)
    invariants = _adjacent_invariants(point)
    path_a_vector = _symbolic_reweight(
        path_a_weights,
        invariants,
        point["prime"],
        symbolic_manifest_path,
    )
    path_b_vector = _symbolic_reweight(
        path_b_weights,
        invariants,
        point["prime"],
        symbolic_manifest_path,
    )
    components_a = path_a_vector["components"]
    components_b = path_b_vector["components"]
    if set(components_a) != set(components_b) or len(components_a) != 11:
        raise PathBCutExtractionError("canonical Path-A/B bases differ")
    component_records = []
    for master in sorted(components_a):
        if components_a[master] != components_b[master]:
            raise PathBCutExtractionError(
                f"Path A/B GF(p)(d) component mismatch: {master}"
            )
        component_records.append(
            {
                "master_id": master,
                "path_A_component_sha256": canonical_json_hash(components_a[master]),
                "path_B_component_sha256": canonical_json_hash(components_b[master]),
                "canonical_GFp_of_d_payload_equal": True,
            }
        )
    vector_hash_a = canonical_json_hash(components_a)
    vector_hash_b = canonical_json_hash(components_b)
    if (
        vector_hash_a != vector_hash_b
        or path_a_vector.get("component_vector_sha256") != vector_hash_a
        or path_b_vector.get("component_vector_sha256") != vector_hash_b
    ):
        raise PathBCutExtractionError("Path A/B vector hashes differ")
    materialized = point["regular_source_exponent_union"]["u2_FDH_materialization"]
    return {
        "point_id": point["point_id"],
        "parity_sheet": point["parity_sheet"],
        "prime": point["prime"],
        "adjacent_invariants": invariants,
        "path_A_source_weight_table_sha256": materialized[
            "source_weight_table_sha256"
        ],
        "path_B_recovered_non_scaleless_weight_sha256": result[
            "recovered_non_scaleless_weight_sha256"
        ],
        "path_B_kernel_placeholder_weight": 0,
        "kernel_placeholder_is_valid_only_after_296_zero_rows_verified": True,
        "path_A_reweighting_sha256": path_a_vector["weight_vector_sha256"],
        "path_B_reweighting_sha256": path_b_vector["weight_vector_sha256"],
        "canonical_basis_id": path_a_vector["basis_id"],
        "coefficient_field": path_a_vector["coefficient_field"],
        "component_count": len(component_records),
        "component_comparisons": component_records,
        "component_comparison_manifest_sha256": canonical_json_hash(component_records),
        "path_A_vector_sha256": vector_hash_a,
        "path_B_vector_sha256": vector_hash_b,
        "vectors_equal_componentwise": True,
        "canonical_components": components_a,
    }


def _parallel_comparison_worker(job: Mapping[str, Any]) -> dict[str, Any]:
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    return _path_a_b_comparison_record(
        job["point"], job["result"], job["symbolic_manifest_path"]
    )


def _agreement_payload(
    *,
    spec: Mapping[str, Any],
    profile_data: Mapping[str, Any],
    input_artifact: Mapping[str, Any],
    extraction_artifact: Mapping[str, Any],
    assembly: Mapping[str, Any],
    symbolic_manifest: Mapping[str, Any],
    symbolic_table: Mapping[str, Any],
    symbolic_certificate: Mapping[str, Any],
    symbolic_manifest_path: str | Path,
) -> dict[str, Any]:
    # This post-solve verifier reaches _recorded_path_a_weights through
    # _path_a_b_comparison_record; _build_extraction_payload never does.
    extraction = extraction_artifact["payload"]
    kernel_audit = _kernel_dynamic_audit(extraction, symbolic_table)
    profile_by_id = {
        point["point_id"]: point for point in profile_data["payload"]["point_families"]
    }
    results = extraction["result"]["point_results"]
    if spec["stage_id"] in MHV_TEN_POINT_STAGE_IDS:
        jobs = []
        for result in results:
            point = profile_by_id[result["point_id"]]
            point_view = {
                "point_id": point["point_id"],
                "parity_sheet": point["parity_sheet"],
                "prime": point["prime"],
                "adjacent_dot_products_mod_prime": point[
                    "adjacent_dot_products_mod_prime"
                ],
                "regular_source_exponent_union": {
                    "u2_FDH_materialization": point[
                        "regular_source_exponent_union"
                    ]["u2_FDH_materialization"]
                },
            }
            result_view = {
                "recovered_non_scaleless_source_weights": result[
                    "recovered_non_scaleless_source_weights"
                ],
                "recovered_non_scaleless_weight_sha256": result[
                    "recovered_non_scaleless_weight_sha256"
                ],
            }
            jobs.append(
                {
                    "point": point_view,
                    "result": result_view,
                    "symbolic_manifest_path": symbolic_manifest_path,
                }
            )
        with ProcessPoolExecutor(
            max_workers=spec["IBP_comparison"]["parallel_point_workers"]
        ) as executor:
            comparisons = list(executor.map(_parallel_comparison_worker, jobs))
    else:
        comparisons = [
            _path_a_b_comparison_record(
                profile_by_id[result["point_id"]], result, symbolic_manifest_path
            )
            for result in results
        ]
    color_audit = input_artifact["payload"]["color_identity_audit"]
    if color_audit != _color_identity_audit(assembly):
        raise PathBCutExtractionError("live color identity audit changed")
    boundary = dict(spec["claim_boundary"])
    payload = {
        "schema_version": 1,
        "status": STATUS,
        "stage_id": spec["stage_id"],
        "spec_hash": canonical_json_hash(dict(spec)),
        "lineage": {
            "solver_input_artifact_sha256": input_artifact["content_hash"],
            "coefficient_extraction_artifact_sha256": extraction_artifact[
                "content_hash"
            ],
            "amplitude_profile_data_sha256": profile_data["content_hash"],
            "graph_color_assembly_certificate_sha256": assembly["content_hash"],
            "symbolic_dynamic_kira_manifest_sha256": symbolic_manifest["content_hash"],
            "symbolic_dynamic_kira_table_sha256": symbolic_table["content_hash"],
            "symbolic_dynamic_kira_certificate_sha256": symbolic_certificate[
                "content_hash"
            ],
        },
        "object": {
            "ring_basis_id": "R_12345",
            "leading_single_trace_id": "S_12345",
            "interpretation": "leading_single_trace_coefficient_regular_IBP_quotient",
            "partial_amplitude_claimed": False,
        },
        "color_identity_audit": color_audit,
        "cut_extraction_summary": extraction["result"]["aggregate"],
        "cut_layer_summaries_by_point": [
            {
                "point_id": result["point_id"],
                "layers": result["cut_layers"],
                "recovered_weight_sha256": result[
                    "recovered_non_scaleless_weight_sha256"
                ],
                "holdout_manifest_sha256": result["sealed_fresh_cut_holdouts"][
                    "holdout_manifest_sha256"
                ],
            }
            for result in extraction["result"]["point_results"]
        ],
        "cut_invisible_kernel_audit": kernel_audit,
        "path_A_path_B_comparisons": comparisons,
        "comparison_manifest_sha256": canonical_json_hash(comparisons),
        "claim_boundary": boundary,
    }
    if spec["stage_id"] in MHV_TEN_POINT_STAGE_IDS:
        payload["object"].update(
            {
                "helicity_id": spec["target"]["helicity_id"],
                "helicities": spec["target"]["helicities"],
                "observable_graph_definition": "LSZ_amputated_on_shell_graph_set",
            }
        )
        payload["lsz_amputated_observable_audit"] = input_artifact["payload"][
            "lsz_amputated_observable_audit"
        ]
        payload["production_solver_AST_boundary"] = input_artifact["payload"][
            "production_solver_AST_boundary"
        ]
        payload["postsolve_comparison_execution"] = {
            "parallel_point_workers": spec["IBP_comparison"][
                "parallel_point_workers"
            ],
            "point_count": len(comparisons),
            "symbolic_public_API_calls": 2 * len(comparisons),
            "outer_processes_single_threaded": True,
            "production_cut_solver_consumed_recorded_Path_A_weights": False,
        }
    return payload


@functools.lru_cache(maxsize=1)
def _cached_payloads(
    spec_json: str,
    profile_json: str,
    profile_certificate_json: str,
    assembly_json: str,
    manifest_json: str,
    table_json: str,
    symbolic_certificate_json: str,
    symbolic_manifest_path: str,
) -> tuple[str, str, str]:
    spec = json.loads(spec_json)
    profile = json.loads(profile_json)
    profile_certificate = json.loads(profile_certificate_json)
    assembly = json.loads(assembly_json)
    manifest = json.loads(manifest_json)
    table = json.loads(table_json)
    symbolic_certificate = json.loads(symbolic_certificate_json)
    input_payload = _build_input_payload(spec, profile, assembly)
    input_upstream_hashes = [
        profile["content_hash"],
        profile_certificate["content_hash"],
        assembly["content_hash"],
    ]
    if spec["stage_id"] in MHV_TEN_POINT_STAGE_IDS:
        input_upstream_hashes.append(spec["upstream"]["lsz_certificate_sha256"])
    input_artifact = make_artifact(
        artifact_type=INPUT_ARTIFACT_TYPE,
        spec_hash=canonical_json_hash(spec),
        payload=input_payload,
        upstream_hashes=input_upstream_hashes,
    )
    extraction_payload = _build_extraction_payload(spec, input_artifact)
    extraction_artifact = make_artifact(
        artifact_type=EXTRACTION_ARTIFACT_TYPE,
        spec_hash=canonical_json_hash(spec),
        payload=extraction_payload,
        upstream_hashes=[input_artifact["content_hash"]],
    )
    certificate_payload = _agreement_payload(
        spec=spec,
        profile_data=profile,
        input_artifact=input_artifact,
        extraction_artifact=extraction_artifact,
        assembly=assembly,
        symbolic_manifest=manifest,
        symbolic_table=table,
        symbolic_certificate=symbolic_certificate,
        symbolic_manifest_path=symbolic_manifest_path,
    )
    return (
        canonical_json_bytes(input_payload).decode("utf-8"),
        canonical_json_bytes(extraction_payload).decode("utf-8"),
        canonical_json_bytes(certificate_payload).decode("utf-8"),
    )


def build_path_b_cut_extraction_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    spec, profile, profile_certificate, assembly, manifest, table, symbolic_certificate = (
        load_path_b_cut_extraction_spec(spec_path, **kwargs)
    )
    manifest_path = str(
        Path(kwargs.get("symbolic_manifest_path", DEFAULT_SYMBOLIC_MANIFEST_PATH)).resolve()
    )
    input_json, extraction_json, certificate_json = _cached_payloads(
        canonical_json_bytes(spec).decode("utf-8"),
        canonical_json_bytes(profile).decode("utf-8"),
        canonical_json_bytes(profile_certificate).decode("utf-8"),
        canonical_json_bytes(assembly).decode("utf-8"),
        canonical_json_bytes(manifest).decode("utf-8"),
        canonical_json_bytes(table).decode("utf-8"),
        canonical_json_bytes(symbolic_certificate).decode("utf-8"),
        manifest_path,
    )
    spec_hash = canonical_json_hash(spec)
    input_upstream_hashes = [
        profile["content_hash"],
        profile_certificate["content_hash"],
        assembly["content_hash"],
    ]
    if spec["stage_id"] in MHV_TEN_POINT_STAGE_IDS:
        input_upstream_hashes.append(spec["upstream"]["lsz_certificate_sha256"])
    input_artifact = make_artifact(
        artifact_type=INPUT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=json.loads(input_json),
        upstream_hashes=input_upstream_hashes,
    )
    extraction_artifact = make_artifact(
        artifact_type=EXTRACTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=json.loads(extraction_json),
        upstream_hashes=[input_artifact["content_hash"]],
    )
    certificate_artifact = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=json.loads(certificate_json),
        upstream_hashes=[
            extraction_artifact["content_hash"],
            manifest["content_hash"],
            table["content_hash"],
            symbolic_certificate["content_hash"],
        ],
    )
    if profile_certificate["content_hash"] != spec["upstream"][
        "amplitude_profile_certificate_sha256"
    ]:
        raise PathBCutExtractionError("profile certificate changed after spec load")
    return input_artifact, extraction_artifact, certificate_artifact


def write_path_b_cut_extraction_artifacts(
    output_directory: str | Path = DEFAULT_OUTPUT_DIRECTORY,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> tuple[Path, Path, Path]:
    artifacts = build_path_b_cut_extraction_artifacts(spec_path, **kwargs)
    root = Path(output_directory)
    paths = (
        root / DEFAULT_INPUT_ARTIFACT_PATH.name,
        root / DEFAULT_EXTRACTION_ARTIFACT_PATH.name,
        root / DEFAULT_CERTIFICATE_PATH.name,
    )
    for path, artifact in zip(paths, artifacts):
        write_artifact(path, artifact)
    return paths


def verify_path_b_cut_extraction_artifacts(
    input_artifact: Mapping[str, Any],
    extraction_artifact: Mapping[str, Any],
    certificate_artifact: Mapping[str, Any],
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    **kwargs: Any,
) -> PathBCutExtractionVerification:
    for artifact in (input_artifact, extraction_artifact, certificate_artifact):
        verify_artifact(artifact)
    if input_artifact["artifact_type"] != INPUT_ARTIFACT_TYPE:
        raise PathBCutExtractionError("wrong Path-B solver-input artifact type")
    if extraction_artifact["artifact_type"] != EXTRACTION_ARTIFACT_TYPE:
        raise PathBCutExtractionError("wrong Path-B extraction artifact type")
    if certificate_artifact["artifact_type"] != CERTIFICATE_ARTIFACT_TYPE:
        raise PathBCutExtractionError("wrong Path-A/B agreement certificate type")
    if extraction_artifact["upstream_hashes"] != [input_artifact["content_hash"]]:
        raise PathBCutExtractionError("extraction does not bind the solver input")
    if extraction_artifact["content_hash"] not in certificate_artifact[
        "upstream_hashes"
    ]:
        raise PathBCutExtractionError("agreement certificate does not bind extraction")
    boundary = certificate_artifact["payload"]["claim_boundary"]
    if any(
        boundary[key]
        for key in (
            "cut_invisible_kernel_fitted",
            "external_graph_bubble_resolved",
            "full_path_B_complete",
            "integrated",
            "partial_amplitude_complete",
            "gate1_complete",
        )
    ):
        raise PathBCutExtractionError("Path-B certificate crossed its claim boundary")
    expected = build_path_b_cut_extraction_artifacts(spec_path, **kwargs)
    for label, actual, regenerated in zip(
        ("input", "extraction", "certificate"),
        (input_artifact, extraction_artifact, certificate_artifact),
        expected,
    ):
        if canonical_json_bytes(dict(actual)) != canonical_json_bytes(regenerated):
            raise PathBCutExtractionError(
                f"Path-B {label} artifact differs from strict regeneration"
            )
    payload = certificate_artifact["payload"]
    extraction = extraction_artifact["payload"]["result"]
    comparisons = payload["path_A_path_B_comparisons"]
    return PathBCutExtractionVerification(
        input_hash=input_artifact["content_hash"],
        extraction_hash=extraction_artifact["content_hash"],
        certificate_hash=certificate_artifact["content_hash"],
        spec_hash=certificate_artifact["spec_hash"],
        point_count=extraction["aggregate"]["point_count"],
        recovered_source_count=extraction["aggregate"][
            "recovered_non_scaleless_source_count"
        ],
        kernel_source_count=extraction["aggregate"][
            "cut_invisible_kernel_source_count"
        ],
        training_sample_count=extraction["aggregate"]["training_sample_count"],
        holdout_sample_count=extraction["aggregate"]["sealed_holdout_sample_count"],
        component_comparison_count=sum(
            comparison["component_count"] for comparison in comparisons
        ),
        vector_hashes=tuple(
            comparison["path_A_vector_sha256"] for comparison in comparisons
        ),
        status=payload["status"],
        external_graph_bubble_resolved=boundary["external_graph_bubble_resolved"],
        gate1_complete=boundary["gate1_complete"],
    )


__all__ = [
    "CERTIFICATE_ARTIFACT_TYPE",
    "DEFAULT_ASSEMBLY_PATH",
    "DEFAULT_CERTIFICATE_PATH",
    "DEFAULT_EXTRACTION_ARTIFACT_PATH",
    "DEFAULT_INPUT_ARTIFACT_PATH",
    "DEFAULT_LSZ_CERTIFICATE_PATH",
    "DEFAULT_OUTPUT_DIRECTORY",
    "DEFAULT_PROFILE_CERTIFICATE_PATH",
    "DEFAULT_PROFILE_DATA_PATH",
    "DEFAULT_SPEC_PATH",
    "DEFAULT_SYMBOLIC_CERTIFICATE_PATH",
    "DEFAULT_SYMBOLIC_MANIFEST_PATH",
    "DEFAULT_SYMBOLIC_TABLE_PATH",
    "EXTRACTION_ARTIFACT_TYPE",
    "INPUT_ARTIFACT_TYPE",
    "MHV_NONADJACENT_TEN_POINT_STAGE_ID",
    "MHV_TEN_POINT_STAGE_ID",
    "MHV_TEN_POINT_STAGE_IDS",
    "STATUS",
    "TEN_POINT_IDS",
    "TEN_POINT_STAGE_ID",
    "TWO_POINT_IDS",
    "TWO_POINT_STAGE_ID",
    "PathBCutExtractionError",
    "PathBCutExtractionVerification",
    "build_path_b_cut_extraction_artifacts",
    "derive_sanitized_solver_input_payload",
    "load_path_b_cut_extraction_spec",
    "path_b_cut_extraction_spec_hash",
    "validate_path_b_cut_extraction_spec",
    "verify_path_b_cut_extraction_artifacts",
    "write_path_b_cut_extraction_artifacts",
]
