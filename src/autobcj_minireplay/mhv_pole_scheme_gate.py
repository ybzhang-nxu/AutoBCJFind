"""Ten-point MHV pole and FDH/HV scheme gate.

The production prefix consumes all 472 affine ``c0+c1*u`` source weights at
each certified point, specializes the reusable symbolic Kira table, constructs
``V_FDH=V0+2*V1`` and ``V_HV=V0+(d-2)*V1``, and freezes a complete formal
Laurent prediction.  Only then is the isolated universal target module loaded.

The finite part retained here is a formal basis, not a Euclidean scalar-
integral evaluation.  The LSZ evidence is used only to define the amputated
graph observable; no equality with the unregulated 56-graph integral is made.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

import yaml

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
from .conventions import convention_spec_hash, load_convention_spec
from .dynamic_kira_reduction import GFRational


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/mhv_ten_point_pole_scheme_gate_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = (
    DEFAULT_ARTIFACT_ROOT / "mhv_ten_point_pole_scheme_gate_bundle.json"
)

STAGE_PATH = "mhv-ten-point-pole-scheme-gate/dag/stage_spec.json"
INPUT_EVIDENCE_PATH = (
    "mhv-ten-point-pole-scheme-gate/dag/input_evidence.json"
)
PREDICTION_PATH = (
    "mhv-ten-point-pole-scheme-gate/dag/pre_target_prediction.json"
)
TARGET_SNAPSHOT_PATH = (
    "mhv-ten-point-pole-scheme-gate/dag/post_audit_target_snapshot.json"
)
CERTIFICATE_PATH = (
    "mhv-ten-point-pole-scheme-gate/certificates/"
    "MHVTenPointPoleSchemeGateCertificate.json"
)

STAGE_ARTIFACT_TYPE = "MHVTenPointPoleSchemeGateStageSpec"
INPUT_ARTIFACT_TYPE = "MHVTenPointPoleSchemeGateInputEvidence"
PREDICTION_ARTIFACT_TYPE = "MHVTenPointPoleSchemePreTargetPrediction"
TARGET_ARTIFACT_TYPE = "MHVTenPointPoleSchemePostAuditTargetSnapshot"
CERTIFICATE_ARTIFACT_TYPE = "MHVTenPointPoleSchemeGateCertificate"
AUTHORIZED_STATUS = "MHV_TEN_POINT_POLE_SCHEME_GATE_VERIFIED"

PRIME = 1_000_033
POINT_IDS = (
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
INVARIANTS = ("s12", "s23", "s34", "s45", "s51")
LOG_LETTERS = tuple(f"L_{name}" for name in INVARIANTS)
MASTER_IDS = (
    "P5_Dplus2",
    "B4_hat1",
    "B4_hat2",
    "B4_hat3",
    "B4_hat4",
    "B4_hat5",
    "U2_13",
    "U2_24",
    "U2_35",
    "U2_14",
    "U2_25",
)
BOX_KINEMATICS = {
    "B4_hat1": ("s23", "s34", "s51"),
    "B4_hat2": ("s34", "s45", "s12"),
    "B4_hat3": ("s45", "s51", "s23"),
    "B4_hat4": ("s51", "s12", "s34"),
    "B4_hat5": ("s12", "s23", "s45"),
}
BUBBLE_KINEMATICS = {
    "U2_13": "s12",
    "U2_24": "s23",
    "U2_35": "s34",
    "U2_14": "s45",
    "U2_25": "s51",
}
BOX_FUNCTIONS = tuple(f"F_{master}" for master in BOX_KINEMATICS)

FAMILY_DATA_PATH = (
    DEFAULT_ARTIFACT_ROOT
    / "amplitude-profile-integrand-family-mhv-10pt/"
    "AmplitudeProfileIntegrandFamilyData.json"
)
FAMILY_CERTIFICATE_PATH = (
    DEFAULT_ARTIFACT_ROOT
    / "amplitude-profile-integrand-family-mhv-10pt/"
    "AmplitudeProfileIntegrandFamilyCertificate.json"
)
SYMBOLIC_MANIFEST_PATH = (
    DEFAULT_ARTIFACT_ROOT / "symbolic_dynamic_kira_5pt_reduction_bundle.json"
)
SYMBOLIC_TABLE_PATH = (
    DEFAULT_ARTIFACT_ROOT
    / "symbolic-dynamic-kira/certificates/"
    "SymbolicDynamicKiraReductionTable.json"
)
SYMBOLIC_CERTIFICATE_PATH = (
    DEFAULT_ARTIFACT_ROOT
    / "symbolic-dynamic-kira/certificates/"
    "SymbolicDynamicKiraReductionCertificate.json"
)
HELICITY_BUNDLE_PATH = DEFAULT_ARTIFACT_ROOT / "helicity-kinematics/bundle.json"
HELICITY_POINT_PATH = (
    DEFAULT_ARTIFACT_ROOT
    / "helicity-kinematics/artifacts/kinematics_point_manifest.json"
)
HELICITY_STAGE_PATH = (
    DEFAULT_ARTIFACT_ROOT
    / "helicity-kinematics/artifacts/helicity_kinematics_stage_spec.json"
)
TREE_AUDIT_PATH = (
    DEFAULT_ARTIFACT_ROOT
    / "helicity-kinematics/certificates/tree_helicity_audit.json"
)
COLOR_CERTIFICATE_PATH = (
    DEFAULT_ARTIFACT_ROOT / "graph-color-assembly/graph_color_assembly_certificate.json"
)
LSZ_ROOT = DEFAULT_ARTIFACT_ROOT / "external-bubble-lsz-projection"
LSZ_CERTIFICATE_PATH = (
    LSZ_ROOT / "certificates/ScopedExternalBubbleLSZAuthorizationCertificate.json"
)
LSZ_SOURCE_PATH = LSZ_ROOT / "dag/primary_source_evidence.json"
LSZ_INPUT_PATH = LSZ_ROOT / "dag/graph_and_tree_input_evidence.json"
LSZ_PROJECTION_PATH = LSZ_ROOT / "dag/lsz_linear_projection.json"
TARGET_SOURCE_PATH = Path(__file__).with_name("mhv_universal_pole_target.py")


class MHVPoleSchemeGateError(ValueError):
    """Raised for a stale input, invalid Laurent series, or failed gate."""


@dataclass(frozen=True)
class MHVPoleSchemeGateVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    prediction_hash: str
    target_snapshot_hash: str
    point_count: int
    residual_manifest_hash: str
    status: str
    euclidean_finite_smoke_complete: bool
    gate1b_complete: bool
    gate1_complete: bool


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise MHVPoleSchemeGateError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise MHVPoleSchemeGateError(f"{label} must be a lowercase SHA-256")
    return value


EXPECTED_UPSTREAM = {
    "mhv_profile_spec_sha256": "c58dc6a6881f17fbb08f21d3f433b55811e89ac3ce6773a2f9655feec0d4fa4b",
    "mhv_profile_data_sha256": "231a4c9409c7449a20e86730bcae13dd347d4011803d3c6d6478966b3bea7b12",
    "mhv_profile_certificate_sha256": "a31e3d161788c1d7ce799f49fa5e07f270cb6e91b2b0068597b8065eb2e7ced9",
    "symbolic_kira_spec_sha256": "7a94d58a4c02c5dae67950933461301b5aeb480a1c8b5a4d6f6f72da8ed4b8d6",
    "symbolic_kira_table_sha256": "5b7ce38dd7cafceb6f1d96605ccca0b7509019dcb87239f65fb56d5e3b628951",
    "symbolic_kira_certificate_sha256": "b0e1da15e52cf19e58ca0c2415ad2b10745b0cc6947bb8b8b7ac1e02637a4c1c",
    "symbolic_kira_manifest_sha256": "7cbd306025e28b93d34fc883450f00e552170095533024a797cedff9130457bf",
    "helicity_bundle_sha256": "b8863b42cdec7b63af772b9031babaf7f2095ca552791d007ef6b086781ad3d9",
    "helicity_point_manifest_sha256": "e8e644775766d0bc8c6a57858534eecd9a639954b1ec647181ff77fa68939f8c",
    "convention_spec_sha256": "0717c04379ae9013feded17b5e462fd25debef52d2b36d521238c619b924424f",
    "lsz_spec_sha256": "ec95117079c2706a34830c75b90a01a91ca3583bbc117c93971c530d3cd07120",
    "lsz_certificate_sha256": "84a6b22c0b640d9c3de0de544deaff8f1339ec32ddbaba4c2eb3d30070b6b245",
}


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "upstream",
            "observable",
            "dimension_and_normalization",
            "prediction_boundary",
            "post_audit_pole_target",
            "primary_sources",
            "acceptance",
            "claim_boundary",
        },
        "MHVTenPointPoleSchemeGateSpec",
    )
    if spec["schema_version"] != 1 or spec["stage_id"] != (
        "5pt-mhv-ten-point-pole-scheme-gate-v1"
    ):
        raise MHVPoleSchemeGateError("unsupported MHV pole/scheme StageSpec")
    if dict(spec["upstream"]) != EXPECTED_UPSTREAM:
        raise MHVPoleSchemeGateError("MHV pole/scheme upstream pins changed")
    expected_observable = {
        "ring_id": "R_12345",
        "leading_single_trace_id": "S_12345",
        "ring_to_trace_relation": "exact_equal_56_graph_coefficient_vector",
        "helicity_id": "mhv_adjacent",
        "helicities": [-1, -1, 1, 1, 1],
        "point_ids": list(POINT_IDS),
        "external_state_scope": "four_dimensional_helicity_states",
        "graph_definition": "LSZ_amputated_on_shell_graph_set",
        "graph_projection_rank": 31,
        "graph_projection_kernel_dimension": 25,
        "unregulated_56_graph_integration_equivalence_claimed": False,
    }
    if dict(spec["observable"]) != expected_observable:
        raise MHVPoleSchemeGateError("observable scope changed")
    expected_dimension = {
        "D_loop": "d=4-2*epsilon",
        "FDH": "D_spin=4_and_u=2",
        "HV": "D_spin=D_loop_and_u=d-2",
        "affine_source_rule": "weight(d,u)=c0+c1*u",
        "tree_prefactor": "ParkeTaylor_12",
        "tree_backend_normalization": "sqrt(2)^3*A5_T2=ParkeTaylor_--+++",
        "loop_normalization": "multiply_regular_integral_result_by_sqrt(2)^5",
        "scalar_basis": "exact_shifted_scalar_5pt_v2",
        "scalar_integral_factor": "cGamma",
    }
    if dict(spec["dimension_and_normalization"]) != expected_dimension:
        raise MHVPoleSchemeGateError("dimension or normalization contract changed")
    boundary = spec["prediction_boundary"]
    if not isinstance(boundary, Mapping):
        raise MHVPoleSchemeGateError("prediction_boundary must be a mapping")
    if (
        boundary.get("source_inventory_count_per_point") != 472
        or boundary.get("prediction_frozen_before_pole_target_import") is not True
        or boundary.get("derive_FDH_from_affine_weights") != "c0+2*c1"
        or boundary.get("derive_HV_from_affine_weights") != "c0+(d-2)*c1"
        or list(boundary.get("retain_formal_logs", ())) != list(LOG_LETTERS)
        or list(boundary.get("production_forbidden_modules", ()))
        != [
            "autobcj_minireplay.mhv_universal_pole_target",
            "autobcj_minireplay.all_plus_benchmark",
        ]
    ):
        raise MHVPoleSchemeGateError("prediction boundary changed")
    if list(boundary.get("retain_formal_finite_basis", ())) != [
        "rational_constant",
        "five_single_logs",
        "five_one_mass_box_finite_functions",
        "shifted_six_dimensional_pentagon",
    ]:
        raise MHVPoleSchemeGateError("formal finite basis changed")
    target = spec["post_audit_pole_target"]
    if not isinstance(target, Mapping):
        raise MHVPoleSchemeGateError("post-audit target must be a mapping")
    _exact_keys(
        target,
        {
            "source",
            "n",
            "b0",
            "bare_double_pole_times_tree",
            "bare_adjacent_log_single_pole_times_tree",
            "bare_constant_single_pole_times_tree",
            "bare_to_MSbar_single_pole_shift_times_tree",
            "MSbar_constant_single_pole_times_tree",
            "FDH_to_HV_finite_shift_times_tree",
        },
        "post_audit_pole_target",
    )
    if (
        target["source"] != "ConventionAndSourceSpec_massless_gluon_pole_bridge"
        or target["n"] != 5
        or target["b0"] != "11/3"
    ):
        raise MHVPoleSchemeGateError("post-audit target derivation arguments changed")
    if not isinstance(spec["primary_sources"], list) or len(spec["primary_sources"]) != 3:
        raise MHVPoleSchemeGateError("primary-source registry changed")
    source_ids = [row.get("source_id") for row in spec["primary_sources"]]
    if source_ids != [
        "bern_dixon_kosower_1993",
        "giele_zanderighi_2008",
        "runkel_szor_vesga_weinzierl_2020",
    ]:
        raise MHVPoleSchemeGateError("primary-source order changed")
    for index, source in enumerate(spec["primary_sources"]):
        _require_hash(source.get("pdf_sha256"), f"primary_sources[{index}].pdf_sha256")
    acceptance = spec["acceptance"]
    if (
        not isinstance(acceptance, Mapping)
        or acceptance.get("require_all_ten_points") is not True
        or acceptance.get("require_both_parity_sheets_per_seed") is not True
        or acceptance.get("require_FDH_bare_double_pole") is not True
        or acceptance.get("require_FDH_bare_single_pole_logs_and_constant") is not True
        or acceptance.get("require_HV_poles_equal_FDH") is not True
        or acceptance.get("require_direct_affine_FDH_to_HV_finite_shift") is not True
        or acceptance.get("require_bare_to_MSbar_bridge") is not True
        or acceptance.get("require_p5_no_pole") is not True
        or acceptance.get("high_precision_Euclidean_finite_smoke_complete") is not False
    ):
        raise MHVPoleSchemeGateError("acceptance contract changed")
    claim = spec["claim_boundary"]
    if (
        not isinstance(claim, Mapping)
        or claim.get("formula_shaped_ansatz_only") is not True
        or claim.get("mhv_pole_gate_complete") is not True
        or claim.get("scheme_bridge_complete_at_poles_and_FDH_HV_finite_difference")
        is not True
        or claim.get("Euclidean_finite_smoke_complete") is not False
        or claim.get("gate1b_complete") is not False
        or claim.get("gate1_complete") is not False
        or claim.get("general_ansatz_complete") is not False
    ):
        raise MHVPoleSchemeGateError("claim boundary changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise MHVPoleSchemeGateError(f"cannot load MHV pole StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise MHVPoleSchemeGateError("MHV pole StageSpec must be a mapping")
    spec = _plain(dict(parsed))
    validate_stage_spec(spec)
    return spec


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise MHVPoleSchemeGateError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _production_import_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    source = Path(__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
    forbidden = list(spec["prediction_boundary"]["production_forbidden_modules"])
    hits = [
        name
        for name in imported
        if any(name == item or name.endswith(item.rsplit(".", 1)[-1]) for item in forbidden)
    ]
    if hits:
        raise MHVPoleSchemeGateError(f"production imports post-audit modules: {hits}")
    return {
        "production_module": "autobcj_minireplay.mhv_pole_scheme_gate",
        "production_module_sha256": _sha256_file(Path(__file__)),
        "static_imports": sorted(set(imported)),
        "forbidden_modules": forbidden,
        "forbidden_static_imports": [],
        "ast_import_boundary_passed": True,
    }


def _read_expected(
    path: Path,
    *,
    content_hash: str,
    spec_hash: str | None = None,
    artifact_type: str | None = None,
) -> dict[str, Any]:
    artifact = read_artifact(path, expected_content_hash=content_hash)
    if spec_hash is not None and artifact["spec_hash"] != spec_hash:
        raise MHVPoleSchemeGateError(f"spec hash changed at {path}")
    if artifact_type is not None and artifact["artifact_type"] != artifact_type:
        raise MHVPoleSchemeGateError(f"artifact type changed at {path}")
    return artifact


def _color_column_audit(color_artifact: Mapping[str, Any]) -> dict[str, Any]:
    static = color_artifact["payload"]["static_assembly"]
    rings = [row for row in static["ring_channels"] if row.get("ring_id") == "R_12345"]
    traces = [
        row
        for row in static["trace_channels"]
        if row.get("trace_structure_id") == "S_12345"
    ]
    if len(rings) != 1 or len(traces) != 1:
        raise MHVPoleSchemeGateError("R_12345/S_12345 columns are not unique")
    ring_terms = rings[0]["contributions"]
    trace_terms = traces[0]["contributions"]
    if len(ring_terms) != 56 or len(trace_terms) != 56:
        raise MHVPoleSchemeGateError("color-column support changed")
    records = []
    for ordinal, (ring, trace) in enumerate(zip(ring_terms, trace_terms)):
        record = {
            "ordinal": ordinal,
            "graph_id": ring["graph_id"],
            "graph_id_equal": ring["graph_id"] == trace["graph_id"],
            "graph_assembly_hash_equal": (
                ring["graph_assembly_hash"] == trace["graph_assembly_hash"]
            ),
            "ring_coefficient": ring["color_coefficient"],
            "trace_coefficient": trace["color_coefficient"],
            "coefficient_residual": (
                ring["color_coefficient"] - trace["color_coefficient"]
            ),
        }
        if (
            record["graph_id_equal"] is not True
            or record["graph_assembly_hash_equal"] is not True
            or record["coefficient_residual"] != 0
        ):
            raise MHVPoleSchemeGateError(f"color columns differ at ordinal {ordinal}")
        records.append(record)
    return {
        "relation_kind": "algebraic_color_coefficient_vector_only",
        "ring_column": "R_12345",
        "leading_single_trace_column": "S_12345",
        "term_count": 56,
        "records_sha256": canonical_json_hash(records),
        "all_terms_equal": True,
        "integration_equivalence_inferred": False,
    }


def _lsz_graph_definition_audit(
    points: Sequence[Mapping[str, Any]],
    certificate: Mapping[str, Any],
    source_evidence: Mapping[str, Any],
    graph_input: Mapping[str, Any],
    projection: Mapping[str, Any],
) -> dict[str, Any]:
    cert = certificate["payload"]
    if (
        cert["lsz_projection"]["rank"] != 31
        or cert["lsz_projection"]["kernel_dimension"] != 25
        or cert["literature_decision"]["lsz_amputation_projection_supported"] is not True
        or cert["literature_decision"]["decision_scope"]
        != (
            "source evidence supports an observable-definition projection only, "
            "not integration equivalence for the unregulated graph sum"
        )
    ):
        raise MHVPoleSchemeGateError("LSZ definition evidence changed")
    runkel = [
        row
        for row in source_evidence["payload"]["sources"]
        if row.get("source_id") == "runkel_szor_vesga_weinzierl_2020"
    ]
    if (
        len(runkel) != 1
        or runkel[0]["pdf_sha256"]
        != "737e157baf7081ff9a8c21becf726bfec6fd00de5696dab5faf52b529e949149"
        or "Equation_17" not in runkel[0]["references"]
    ):
        raise MHVPoleSchemeGateError("Runkel Eq.17 source evidence changed")
    basis = graph_input["payload"]["input_basis"]
    diagonal = projection["payload"]["diagonal"]
    if len(basis) != 56 or len(diagonal) != 56 or sum(diagonal) != 31:
        raise MHVPoleSchemeGateError("LSZ graph basis changed")
    basis_ids = [row["graph_id"] for row in basis]
    point_records = []
    for point in points:
        graphs = point.get("graph_numerator_families")
        if not isinstance(graphs, list) or [row.get("graph_id") for row in graphs] != basis_ids:
            raise MHVPoleSchemeGateError(
                f"{point.get('point_id')} does not use the ordered LSZ graph basis"
            )
        for graph, basis_record, keep in zip(graphs, basis, diagonal):
            external = graph.get("external_leg") is not None
            if basis_record["graph_class"] != (
                "external_line_self_energy_1PR_graph" if external else "regular_graph"
            ) or keep != (0 if external else 1):
                raise MHVPoleSchemeGateError("LSZ projector ceased to be topology-only")
        accounting = point["graph_accounting"]
        if (
            accounting["nonzero_color_projection_graphs"] != 56
            or accounting["regular_source_graphs"] != 31
            or accounting["external_bubble_residue_graphs"] != 25
        ):
            raise MHVPoleSchemeGateError("MHV graph accounting changed")
        point_records.append(
            {
                "point_id": point["point_id"],
                "ordered_graph_ids_sha256": canonical_json_hash(basis_ids),
                "ordered_graph_basis_equal": True,
                "regular_graph_count": 31,
                "omitted_external_line_self_energy_graph_count": 25,
            }
        )
    return {
        "use_kind": "Runkel_Eq17_amputated_observable_graph_definition_only",
        "source_evidence_sha256": source_evidence["content_hash"],
        "runkel_source_record_sha256": canonical_json_hash(runkel[0]),
        "domain_graph_count": 56,
        "amputated_graph_count": 31,
        "projection_rank": 31,
        "projection_kernel_dimension": 25,
        "point_records_sha256": canonical_json_hash(point_records),
        "all_ten_points_use_same_topological_graph_definition": True,
        "upstream_all_plus_numeric_authorization_reused": False,
        "upstream_certificate_mhv_authorized": cert["authorization"]["mhv_authorized"],
        "external_field_factor_imported": False,
        "unregulated_56_graph_integration_equivalence_claimed": False,
        "integration_performed_by_this_definition_audit": False,
    }


def _load_pre_target_inputs(spec: Mapping[str, Any]) -> dict[str, Any]:
    upstream = spec["upstream"]
    family_data = _read_expected(
        FAMILY_DATA_PATH,
        content_hash=upstream["mhv_profile_data_sha256"],
        spec_hash=upstream["mhv_profile_spec_sha256"],
        artifact_type="five_point_amplitude_profile_integrand_family_data",
    )
    family_certificate = _read_expected(
        FAMILY_CERTIFICATE_PATH,
        content_hash=upstream["mhv_profile_certificate_sha256"],
        spec_hash=upstream["mhv_profile_spec_sha256"],
        artifact_type="five_point_amplitude_profile_integrand_family_certificate",
    )
    if family_certificate["upstream_hashes"] != [family_data["content_hash"]]:
        raise MHVPoleSchemeGateError("MHV family certificate lineage changed")
    payload = family_data["payload"]
    points = payload.get("point_families")
    if (
        not isinstance(points, list)
        or [row.get("point_id") for row in points] != list(POINT_IDS)
        or payload["aggregate_exact_audit"]["all_passed"] is not True
    ):
        raise MHVPoleSchemeGateError("MHV family does not contain the sealed ten points")

    symbolic_manifest = _read_expected(
        SYMBOLIC_MANIFEST_PATH,
        content_hash=upstream["symbolic_kira_manifest_sha256"],
        spec_hash=upstream["symbolic_kira_spec_sha256"],
        artifact_type="artifact_bundle_manifest",
    )
    verify_bundle_manifest(SYMBOLIC_MANIFEST_PATH, bundle_root=SYMBOLIC_MANIFEST_PATH.parent)
    symbolic_table = _read_expected(
        SYMBOLIC_TABLE_PATH,
        content_hash=upstream["symbolic_kira_table_sha256"],
        spec_hash=upstream["symbolic_kira_spec_sha256"],
        artifact_type="SymbolicDynamicKiraReductionTable",
    )
    symbolic_certificate = _read_expected(
        SYMBOLIC_CERTIFICATE_PATH,
        content_hash=upstream["symbolic_kira_certificate_sha256"],
        spec_hash=upstream["symbolic_kira_spec_sha256"],
        artifact_type="SymbolicDynamicKiraReductionCertificate",
    )
    if (
        symbolic_table["payload"]["source_coverage"]["source_count"] != 472
        or len(symbolic_table["payload"]["rows"]) != 472
        or symbolic_certificate["payload"]["status"]
        != "SYMBOLIC_SINGLE_KIRA_REDUCTION_TABLE_VERIFIED"
    ):
        raise MHVPoleSchemeGateError("symbolic Kira table scope changed")

    helicity_bundle = _read_expected(
        HELICITY_BUNDLE_PATH,
        content_hash=upstream["helicity_bundle_sha256"],
        artifact_type="artifact_bundle_manifest",
    )
    verify_bundle_manifest(HELICITY_BUNDLE_PATH, bundle_root=HELICITY_BUNDLE_PATH.parent)
    point_manifest = _read_expected(
        HELICITY_POINT_PATH,
        content_hash=upstream["helicity_point_manifest_sha256"],
    )
    helicity_stage = read_artifact(HELICITY_STAGE_PATH)
    tree_audit = read_artifact(TREE_AUDIT_PATH)
    member_hashes = {
        row["content_hash"] for row in helicity_bundle["payload"]["members"]
    }
    if (
        point_manifest["content_hash"] not in member_hashes
        or helicity_stage["content_hash"] not in member_hashes
        or tree_audit["content_hash"] not in member_hashes
        or tree_audit["payload"]["normalization"]
        != "sqrt(2)^3*A5_T2=ParkeTaylor_--+++"
    ):
        raise MHVPoleSchemeGateError("helicity/tree bundle evidence changed")
    tree_by_id = {row["point_id"]: row for row in tree_audit["payload"]["records"]}
    if list(tree_by_id) != list(POINT_IDS) or any(
        tree_by_id[point_id]["passed"] is not True for point_id in POINT_IDS
    ):
        raise MHVPoleSchemeGateError("tree audit does not cover all ten points")

    convention = load_convention_spec(ROOT / "specs/conventions_5pt.yaml")
    if convention_spec_hash(convention) != upstream["convention_spec_sha256"]:
        raise MHVPoleSchemeGateError("convention spec hash changed")

    lsz_certificate = _read_expected(
        LSZ_CERTIFICATE_PATH,
        content_hash=upstream["lsz_certificate_sha256"],
        spec_hash=upstream["lsz_spec_sha256"],
        artifact_type="external_bubble_lsz_scoped_authorization",
    )
    lineage = lsz_certificate["payload"]["lineage"]
    lsz_source = _read_expected(
        LSZ_SOURCE_PATH, content_hash=lineage["primary_source_evidence_sha256"]
    )
    lsz_input = _read_expected(
        LSZ_INPUT_PATH, content_hash=lineage["graph_tree_input_evidence_sha256"]
    )
    lsz_projection = _read_expected(
        LSZ_PROJECTION_PATH, content_hash=lineage["projection_sha256"]
    )

    color_hash = payload["lineage"]["graph_color_assembly_certificate_sha256"]
    color_certificate = _read_expected(
        COLOR_CERTIFICATE_PATH,
        content_hash=color_hash,
        artifact_type="five_point_formula_shaped_graph_color_assembly_certificate",
    )
    return {
        "family_data": family_data,
        "family_certificate": family_certificate,
        "points": points,
        "symbolic_manifest": symbolic_manifest,
        "symbolic_table": symbolic_table,
        "symbolic_certificate": symbolic_certificate,
        "helicity_bundle": helicity_bundle,
        "point_manifest": point_manifest,
        "helicity_stage": helicity_stage,
        "tree_audit": tree_audit,
        "tree_by_id": tree_by_id,
        "convention": convention,
        "lsz_certificate": lsz_certificate,
        "lsz_source": lsz_source,
        "lsz_input": lsz_input,
        "lsz_projection": lsz_projection,
        "color_certificate": color_certificate,
    }


def _normalization_bridge(inputs: Mapping[str, Any]) -> dict[str, Any]:
    stripping = inputs["convention"].section("stripping")
    tree_normalization = inputs["tree_audit"]["payload"]["normalization"]
    n = 5
    loop_order = 1
    tree_power = n - 2
    loop_power = n - 2 + 2 * loop_order
    if (
        tree_power != 3
        or loop_power != 5
        or tree_normalization != "sqrt(2)^3*A5_T2=ParkeTaylor_--+++"
        or "(g/sqrt(2))^(n-2+2L)" not in stripping["coupling"]
    ):
        raise MHVPoleSchemeGateError("sqrt(2) normalization derivation failed")
    return {
        "n": n,
        "L": loop_order,
        "tree_exponent_n_minus_2": tree_power,
        "loop_vertex_increment_2L": 2 * loop_order,
        "loop_coupling_power_n_minus_2_plus_2L": loop_power,
        "derived_sqrt2_exponent": loop_power,
        "bridge_direction": (
            "multiply the regular graph integral by sqrt(2)^5 before comparison "
            "with ParkeTaylor"
        ),
        "source_coupling_convention": stripping["coupling"],
        "independent_tree_normalization": tree_normalization,
        "target_value_consumed": False,
        "exponent_selected_before_target_import": True,
    }


def _input_evidence_payload(
    spec: Mapping[str, Any], inputs: Mapping[str, Any]
) -> dict[str, Any]:
    points = inputs["points"]
    lsz = _lsz_graph_definition_audit(
        points,
        inputs["lsz_certificate"],
        inputs["lsz_source"],
        inputs["lsz_input"],
        inputs["lsz_projection"],
    )
    color = _color_column_audit(inputs["color_certificate"])
    tree_records = [
        {
            "point_id": point_id,
            "parity_sheet": inputs["tree_by_id"][point_id]["point_id"].rsplit("-", 1)[-1],
            "parke_taylor_mod_prime": inputs["tree_by_id"][point_id]["parke_taylor"],
            "backend_normalization_residual_mod_prime": inputs["tree_by_id"][point_id][
                "backend_normalization_residual"
            ],
            "passed": inputs["tree_by_id"][point_id]["passed"],
        }
        for point_id in POINT_IDS
    ]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "lineage": {
            "mhv_profile_data_sha256": inputs["family_data"]["content_hash"],
            "mhv_profile_certificate_sha256": inputs["family_certificate"]["content_hash"],
            "symbolic_kira_manifest_sha256": inputs["symbolic_manifest"]["content_hash"],
            "symbolic_kira_table_sha256": inputs["symbolic_table"]["content_hash"],
            "symbolic_kira_certificate_sha256": inputs["symbolic_certificate"]["content_hash"],
            "helicity_bundle_sha256": inputs["helicity_bundle"]["content_hash"],
            "helicity_point_manifest_sha256": inputs["point_manifest"]["content_hash"],
            "tree_audit_sha256": inputs["tree_audit"]["content_hash"],
            "convention_spec_sha256": convention_spec_hash(inputs["convention"]),
            "lsz_certificate_sha256": inputs["lsz_certificate"]["content_hash"],
            "color_assembly_certificate_sha256": inputs["color_certificate"]["content_hash"],
        },
        "family_scope": {
            "point_count": 10,
            "point_ids": list(POINT_IDS),
            "parity_sheets_per_seed": 2,
            "source_inventory_count_per_point": 472,
            "affine_coefficient_form": "c0+c1*u",
            "regular_graph_count": 31,
            "family_status": inputs["family_data"]["payload"]["status"],
        },
        "symbolic_reduction_API": {
            "module": "autobcj_minireplay.symbolic_dynamic_kira_reduction",
            "function": "specialize_and_reweight_symbolic_inventory",
            "coefficient_field": f"GF({PRIME})(d)",
            "basis_id": "exact_shifted_scalar_5pt_v2",
            "source_count": 472,
            "full_symbolic_manifest_strictly_verified_before_parallel_calls": True,
        },
        "tree_audit": {
            "normalization": inputs["tree_audit"]["payload"]["normalization"],
            "records": tree_records,
            "records_sha256": canonical_json_hash(tree_records),
            "all_ten_nonzero_MHV_trees_verified": all(
                row["passed"] and row["parke_taylor_mod_prime"] != 0
                for row in tree_records
            ),
        },
        "formal_scalar_integral_contract": {
            "common_factor": "cGamma",
            "one_mass_box": {
                "epsilon^-2": "2/(s*t)",
                "epsilon^-1": "2/(s*t)*(L_M-L_s-L_t)",
                "epsilon^0_basis": "F_B4_hat_i",
            },
            "massless_bubble": {
                "epsilon^-1": "1",
                "epsilon^0": "2-L_s",
            },
            "shifted_pentagon": {
                "integral": "P5_Dplus2",
                "holomorphic_at_epsilon_zero": True,
                "retained_in_formal_finite_basis": True,
            },
        },
        "normalization_bridge": _normalization_bridge(inputs),
        "color_relation": color,
        "lsz_observable_definition": lsz,
        "production_import_boundary": _production_import_audit(spec),
        "pre_target_boundary": {
            "target_module_imported": False,
            "target_coefficients_consumed": False,
            "known_all_plus_answer_consumed": False,
            "normalization_frozen": True,
        },
    }


def _extract_affine_job(point: Mapping[str, Any]) -> dict[str, Any]:
    union = point.get("regular_source_exponent_union")
    if not isinstance(union, Mapping):
        raise MHVPoleSchemeGateError("point lacks regular affine source union")
    terms = union.get("terms")
    if (
        union.get("source_exponent_union_count") != 472
        or union.get("nonzero_affine_coefficient_count") != 472
        or not isinstance(terms, list)
        or len(terms) != 472
    ):
        raise MHVPoleSchemeGateError("affine source union must contain 472 terms")
    c0: dict[tuple[int, int, int, int, int], int] = {}
    c1: dict[tuple[int, int, int, int, int], int] = {}
    source_records = []
    for term in terms:
        powers = term.get("powers_a1_to_a5")
        if (
            term.get("coefficient_form") != "c0+c1*u"
            or not isinstance(powers, list)
            or len(powers) != 5
            or any(type(value) is not int for value in powers)
            or type(term.get("c0_mod_prime")) is not int
            or type(term.get("c1_mod_prime")) is not int
        ):
            raise MHVPoleSchemeGateError("malformed affine source term")
        indices = tuple(powers)
        if indices in c0:
            raise MHVPoleSchemeGateError("duplicate affine source exponent")
        c0[indices] = term["c0_mod_prime"] % PRIME
        c1[indices] = term["c1_mod_prime"] % PRIME
        source_records.append(
            {
                "indices": list(indices),
                "c0_mod_prime": c0[indices],
                "c1_mod_prime": c1[indices],
            }
        )
    dots = point.get("adjacent_dot_products_mod_prime")
    if not isinstance(dots, list) or len(dots) != 5 or any(type(x) is not int for x in dots):
        raise MHVPoleSchemeGateError("point lacks five adjacent dot products")
    invariants = {name: 2 * value % PRIME for name, value in zip(INVARIANTS, dots)}
    return {
        "point_id": point["point_id"],
        "parity_sheet": point["parity_sheet"],
        "seed": point["seed"],
        "invariants": invariants,
        "weights_c0": c0,
        "weights_c1": c1,
        "affine_source_records_sha256": canonical_json_hash(source_records),
        "c0_weight_vector_sha256": canonical_json_hash(
            [{"indices": list(key), "weight_mod_prime": c0[key]} for key in sorted(c0)]
        ),
        "c1_weight_vector_sha256": canonical_json_hash(
            [{"indices": list(key), "weight_mod_prime": c1[key]} for key in sorted(c1)]
        ),
        "recorded_u2_materialization_used_as_solver_input": False,
    }


def _symbolic_reweight_worker(job: Mapping[str, Any]) -> dict[str, Any]:
    # Keep each outer process single-threaded; the workload is ten independent
    # exact symbolic specializations and benefits from process-level parallelism.
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"
    from .symbolic_dynamic_kira_reduction import (  # local worker import
        specialize_and_reweight_symbolic_inventory,
    )

    manifest_path = str(job["manifest_path"])
    v0 = specialize_and_reweight_symbolic_inventory(
        job["weights_c0"],
        job["invariants"],
        PRIME,
        manifest_path=manifest_path,
        verify_raw_bundle=False,
    )
    # The point-specialized expression cache makes this second affine component
    # substantially cheaper than a second independent specialization.
    v1 = specialize_and_reweight_symbolic_inventory(
        job["weights_c1"],
        job["invariants"],
        PRIME,
        manifest_path=manifest_path,
        verify_raw_bundle=False,
    )
    return {
        "point_id": job["point_id"],
        "parity_sheet": job["parity_sheet"],
        "seed": job["seed"],
        "invariants": job["invariants"],
        "affine_source_records_sha256": job["affine_source_records_sha256"],
        "c0_weight_vector_sha256": job["c0_weight_vector_sha256"],
        "c1_weight_vector_sha256": job["c1_weight_vector_sha256"],
        "recorded_u2_materialization_used_as_solver_input": False,
        "V0": v0,
        "V1": v1,
    }


def reweight_ten_affine_points(
    points: Sequence[Mapping[str, Any]],
    *,
    manifest_path: str | Path = SYMBOLIC_MANIFEST_PATH,
    workers: int = 10,
) -> list[dict[str, Any]]:
    """Use the symbolic public API for both affine components at every point."""

    if len(points) != 10 or [row.get("point_id") for row in points] != list(POINT_IDS):
        raise MHVPoleSchemeGateError("production reweighting requires the sealed ten points")
    if type(workers) is not int or not 1 <= workers <= 10:
        raise MHVPoleSchemeGateError("workers must be between one and ten")
    jobs = []
    for point in points:
        job = _extract_affine_job(point)
        job["manifest_path"] = str(Path(manifest_path).resolve())
        jobs.append(job)
    if workers == 1:
        results = [_symbolic_reweight_worker(job) for job in jobs]
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(_symbolic_reweight_worker, jobs))
    if [row["point_id"] for row in results] != list(POINT_IDS):
        raise MHVPoleSchemeGateError("parallel reweighting changed point order")
    return results


def _epsilon_polynomial(coefficients: Sequence[int], prime: int) -> list[int]:
    output = [0] * len(coefficients)
    for degree, coefficient in enumerate(coefficients):
        for epsilon_power in range(degree + 1):
            output[epsilon_power] = (
                output[epsilon_power]
                + coefficient
                * math.comb(degree, epsilon_power)
                * pow(4, degree - epsilon_power, prime)
                * pow(-2, epsilon_power, prime)
            ) % prime
    return output


def epsilon_series(rational: GFRational, *, through_power: int) -> dict[str, Any]:
    """Expand an exact GF(p)(d) rational at ``d=4-2*epsilon``."""

    prime = rational.prime
    numerator = _epsilon_polynomial(rational.numerator, prime)
    denominator = _epsilon_polynomial(rational.denominator, prime)
    numerator_order = next((i for i, value in enumerate(numerator) if value % prime), None)
    if numerator_order is None:
        return {
            "status": "ZERO_RATIONAL_FUNCTION",
            "epsilon_valuation": 0,
            "coefficients_mod_prime": {
                f"epsilon^{power}": 0 for power in range(through_power + 1)
            },
        }
    denominator_order = next((i for i, value in enumerate(denominator) if value % prime), None)
    if denominator_order is None:
        raise MHVPoleSchemeGateError("zero denominator after epsilon substitution")
    valuation = numerator_order - denominator_order
    if valuation > through_power:
        return {
            "status": "NONZERO_RATIONAL_FUNCTION",
            "epsilon_valuation": valuation,
            "coefficients_mod_prime": {},
        }
    reduced_num = numerator[numerator_order:]
    reduced_den = denominator[denominator_order:]
    quotient: list[int] = []
    for index in range(through_power - valuation + 1):
        rhs = reduced_num[index] if index < len(reduced_num) else 0
        for offset in range(1, min(index, len(reduced_den) - 1) + 1):
            rhs = (rhs - reduced_den[offset] * quotient[index - offset]) % prime
        quotient.append(rhs * pow(reduced_den[0], -1, prime) % prime)
    return {
        "status": "NONZERO_RATIONAL_FUNCTION",
        "epsilon_valuation": valuation,
        "coefficients_mod_prime": {
            f"epsilon^{valuation + index}": value
            for index, value in enumerate(quotient)
        },
    }


def _coefficient(series: Mapping[str, Any], power: int) -> int:
    value = series["coefficients_mod_prime"].get(f"epsilon^{power}", 0)
    if type(value) is not int:
        raise MHVPoleSchemeGateError("epsilon-series coefficient is not an integer")
    return value


def _vector_from_payload(payload: Mapping[str, Any]) -> dict[str, GFRational]:
    if (
        payload.get("basis_id") != "exact_shifted_scalar_5pt_v2"
        or payload.get("coefficient_field") != f"GF({PRIME})(d)"
        or payload.get("source_inventory_count") != 472
        or set(payload.get("components", {})) != set(MASTER_IDS)
    ):
        raise MHVPoleSchemeGateError("symbolic API returned the wrong vector scope")
    return {
        master: GFRational.from_payload(payload["components"][master])
        for master in MASTER_IDS
    }


def _combine_affine_vectors(
    v0_payload: Mapping[str, Any], v1_payload: Mapping[str, Any]
) -> tuple[dict[str, GFRational], dict[str, GFRational]]:
    v0 = _vector_from_payload(v0_payload)
    v1 = _vector_from_payload(v1_payload)
    two = GFRational.make(PRIME, (2,))
    d_minus_two = GFRational.make(PRIME, (-2, 1))
    fdh = {master: v0[master] + v1[master] * two for master in MASTER_IDS}
    hv = {master: v0[master] + v1[master] * d_minus_two for master in MASTER_IDS}
    return fdh, hv


def _formal_zero() -> dict[str, Any]:
    return {
        "epsilon^-2": {"rational_constant_mod_prime": 0},
        "epsilon^-1": {
            "rational_constant_mod_prime": 0,
            "single_logs_mod_prime": {letter: 0 for letter in LOG_LETTERS},
        },
        "epsilon^0": {
            "rational_constant_mod_prime": 0,
            "single_logs_mod_prime": {letter: 0 for letter in LOG_LETTERS},
            "one_mass_box_finite_functions_mod_prime": {
                function: 0 for function in BOX_FUNCTIONS
            },
            "shifted_six_dimensional_pentagon_mod_prime": 0,
        },
    }


def _extract_formal_laurent(
    vector: Mapping[str, GFRational], invariants: Mapping[str, int]
) -> dict[str, Any]:
    formal = _formal_zero()
    records = []
    for master, (s_name, t_name, mass_name) in BOX_KINEMATICS.items():
        series = epsilon_series(vector[master], through_power=2)
        if series["epsilon_valuation"] < 0:
            raise MHVPoleSchemeGateError(f"{master} coefficient has an unexpected pole")
        c0 = _coefficient(series, 0)
        c1 = _coefficient(series, 1)
        c2 = _coefficient(series, 2)
        scale = 2 * pow(invariants[s_name] * invariants[t_name] % PRIME, -1, PRIME) % PRIME
        double = c0 * scale % PRIME
        single_constant = c1 * scale % PRIME
        finite_constant = c2 * scale % PRIME
        formal["epsilon^-2"]["rational_constant_mod_prime"] = (
            formal["epsilon^-2"]["rational_constant_mod_prime"] + double
        ) % PRIME
        formal["epsilon^-1"]["rational_constant_mod_prime"] = (
            formal["epsilon^-1"]["rational_constant_mod_prime"] + single_constant
        ) % PRIME
        formal["epsilon^0"]["rational_constant_mod_prime"] = (
            formal["epsilon^0"]["rational_constant_mod_prime"] + finite_constant
        ) % PRIME
        signs = {f"L_{mass_name}": 1, f"L_{s_name}": -1, f"L_{t_name}": -1}
        for letter, sign in signs.items():
            formal["epsilon^-1"]["single_logs_mod_prime"][letter] = (
                formal["epsilon^-1"]["single_logs_mod_prime"][letter]
                + sign * double
            ) % PRIME
            formal["epsilon^0"]["single_logs_mod_prime"][letter] = (
                formal["epsilon^0"]["single_logs_mod_prime"][letter]
                + sign * single_constant
            ) % PRIME
        formal["epsilon^0"]["one_mass_box_finite_functions_mod_prime"][
            f"F_{master}"
        ] = double
        records.append(
            {
                "master": master,
                "topology": "one_mass_box",
                "kinematics": {"s": s_name, "t": t_name, "M": mass_name},
                "coefficient_series": series,
                "scale_2_over_s_t_mod_prime": scale,
                "double_pole_mod_prime": double,
                "single_pole_constant_mod_prime": single_constant,
                "finite_rational_constant_mod_prime": finite_constant,
            }
        )
    for master, invariant_name in BUBBLE_KINEMATICS.items():
        series = epsilon_series(vector[master], through_power=1)
        if series["epsilon_valuation"] < 0:
            raise MHVPoleSchemeGateError(f"{master} coefficient has an unexpected pole")
        c0 = _coefficient(series, 0)
        c1 = _coefficient(series, 1)
        formal["epsilon^-1"]["rational_constant_mod_prime"] = (
            formal["epsilon^-1"]["rational_constant_mod_prime"] + c0
        ) % PRIME
        formal["epsilon^0"]["rational_constant_mod_prime"] = (
            formal["epsilon^0"]["rational_constant_mod_prime"] + 2 * c0 + c1
        ) % PRIME
        letter = f"L_{invariant_name}"
        formal["epsilon^0"]["single_logs_mod_prime"][letter] = (
            formal["epsilon^0"]["single_logs_mod_prime"][letter] - c0
        ) % PRIME
        records.append(
            {
                "master": master,
                "topology": "massless_bubble",
                "kinematics": {"s": invariant_name},
                "coefficient_series": series,
                "single_pole_constant_mod_prime": c0,
                "finite_rational_constant_mod_prime": (2 * c0 + c1) % PRIME,
                "finite_single_log_mod_prime": (-c0) % PRIME,
            }
        )
    p5_series = epsilon_series(vector["P5_Dplus2"], through_power=0)
    if p5_series["epsilon_valuation"] < 0:
        raise MHVPoleSchemeGateError("P5_Dplus2 coefficient would generate a pole")
    p5_finite = _coefficient(p5_series, 0)
    formal["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"] = p5_finite
    records.append(
        {
            "master": "P5_Dplus2",
            "topology": "shifted_six_dimensional_pentagon",
            "coefficient_series": p5_series,
            "integral_holomorphic_at_epsilon_zero": True,
            "pole_contribution_mod_prime": 0,
            "finite_basis_coefficient_mod_prime": p5_finite,
        }
    )
    return {
        "formal_coefficients": formal,
        "master_records": records,
        "master_records_sha256": canonical_json_hash(records),
        "p5_no_pole": True,
        "p5_coefficient_epsilon_valuation": p5_series["epsilon_valuation"],
    }


def _scale_formal(formal: Mapping[str, Any], factor: int) -> dict[str, Any]:
    result = _plain(formal)
    result["epsilon^-2"]["rational_constant_mod_prime"] = (
        result["epsilon^-2"]["rational_constant_mod_prime"] * factor % PRIME
    )
    for power in ("epsilon^-1", "epsilon^0"):
        result[power]["rational_constant_mod_prime"] = (
            result[power]["rational_constant_mod_prime"] * factor % PRIME
        )
        result[power]["single_logs_mod_prime"] = {
            key: value * factor % PRIME
            for key, value in result[power]["single_logs_mod_prime"].items()
        }
    result["epsilon^0"]["one_mass_box_finite_functions_mod_prime"] = {
        key: value * factor % PRIME
        for key, value in result["epsilon^0"][
            "one_mass_box_finite_functions_mod_prime"
        ].items()
    }
    result["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"] = (
        result["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"]
        * factor
        % PRIME
    )
    return result


def _subtract_formal(left: Mapping[str, Any], right: Mapping[str, Any]) -> dict[str, Any]:
    result = _formal_zero()
    result["epsilon^-2"]["rational_constant_mod_prime"] = (
        left["epsilon^-2"]["rational_constant_mod_prime"]
        - right["epsilon^-2"]["rational_constant_mod_prime"]
    ) % PRIME
    for power in ("epsilon^-1", "epsilon^0"):
        result[power]["rational_constant_mod_prime"] = (
            left[power]["rational_constant_mod_prime"]
            - right[power]["rational_constant_mod_prime"]
        ) % PRIME
        result[power]["single_logs_mod_prime"] = {
            key: (
                left[power]["single_logs_mod_prime"][key]
                - right[power]["single_logs_mod_prime"][key]
            )
            % PRIME
            for key in LOG_LETTERS
        }
    result["epsilon^0"]["one_mass_box_finite_functions_mod_prime"] = {
        key: (
            left["epsilon^0"]["one_mass_box_finite_functions_mod_prime"][key]
            - right["epsilon^0"]["one_mass_box_finite_functions_mod_prime"][key]
        )
        % PRIME
        for key in BOX_FUNCTIONS
    }
    result["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"] = (
        left["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"]
        - right["epsilon^0"]["shifted_six_dimensional_pentagon_mod_prime"]
    ) % PRIME
    return result


def _components_payload(vector: Mapping[str, GFRational]) -> dict[str, Any]:
    return {master: vector[master].payload() for master in MASTER_IDS}


def _point_prediction(
    worker_result: Mapping[str, Any],
    tree_record: Mapping[str, Any],
    *,
    sqrt2: int,
) -> dict[str, Any]:
    fdh_vector, hv_vector = _combine_affine_vectors(worker_result["V0"], worker_result["V1"])
    fdh_components = _components_payload(fdh_vector)
    hv_components = _components_payload(hv_vector)
    fdh_laurent = _extract_formal_laurent(fdh_vector, worker_result["invariants"])
    hv_laurent = _extract_formal_laurent(hv_vector, worker_result["invariants"])
    factor = pow(sqrt2, 5, PRIME)
    fdh_normalized = _scale_formal(fdh_laurent["formal_coefficients"], factor)
    hv_normalized = _scale_formal(hv_laurent["formal_coefficients"], factor)
    difference = _subtract_formal(hv_normalized, fdh_normalized)
    return {
        "point_id": worker_result["point_id"],
        "parity_sheet": worker_result["parity_sheet"],
        "seed": worker_result["seed"],
        "prime": PRIME,
        "adjacent_invariants_mod_prime": worker_result["invariants"],
        "tree_parke_taylor_mod_prime": tree_record["parke_taylor"],
        "source_inventory_count": 472,
        "affine_source_records_sha256": worker_result["affine_source_records_sha256"],
        "c0_weight_vector_sha256": worker_result["c0_weight_vector_sha256"],
        "c1_weight_vector_sha256": worker_result["c1_weight_vector_sha256"],
        "recorded_u2_materialization_used_as_solver_input": False,
        "symbolic_public_API_calls": [
            {
                "affine_component": "V0",
                "weight_vector_sha256": worker_result["V0"]["weight_vector_sha256"],
                "component_vector_sha256": worker_result["V0"]["component_vector_sha256"],
                "specialized_component_count": worker_result["V0"][
                    "specialized_nonzero_symbolic_component_count"
                ],
            },
            {
                "affine_component": "V1",
                "weight_vector_sha256": worker_result["V1"]["weight_vector_sha256"],
                "component_vector_sha256": worker_result["V1"]["component_vector_sha256"],
                "specialized_component_count": worker_result["V1"][
                    "specialized_nonzero_symbolic_component_count"
                ],
            },
        ],
        "affine_vectors": {
            "V0_components": worker_result["V0"]["components"],
            "V1_components": worker_result["V1"]["components"],
            "FDH_V0_plus_2V1_components": fdh_components,
            "HV_V0_plus_d_minus_2_V1_components": hv_components,
            "FDH_component_vector_sha256": canonical_json_hash(fdh_components),
            "HV_component_vector_sha256": canonical_json_hash(hv_components),
        },
        "laurent_extraction": {
            "FDH_raw": fdh_laurent,
            "HV_raw": hv_laurent,
            "FDH_sqrt2_power5_normalized": fdh_normalized,
            "HV_sqrt2_power5_normalized": hv_normalized,
            "HV_minus_FDH_sqrt2_power5_normalized": difference,
        },
        "normalization": {
            "sqrt2_mod_prime": sqrt2,
            "sqrt2_exponent": 5,
            "sqrt2_power5_mod_prime": factor,
            "target_used_to_select_exponent": False,
        },
        "p5_no_pole_in_FDH_and_HV": (
            fdh_laurent["p5_no_pole"] and hv_laurent["p5_no_pole"]
        ),
    }


def _prediction_payload(
    spec: Mapping[str, Any],
    inputs: Mapping[str, Any],
    input_evidence: Mapping[str, Any],
) -> dict[str, Any]:
    square_root_two = inputs["point_manifest"]["payload"]["field"]["square_root_two"]
    if square_root_two != 95913 or square_root_two * square_root_two % PRIME != 2:
        raise MHVPoleSchemeGateError("certified square root of two changed")
    worker_results = reweight_ten_affine_points(
        inputs["points"], manifest_path=SYMBOLIC_MANIFEST_PATH, workers=10
    )
    predictions = [
        _point_prediction(
            result,
            inputs["tree_by_id"][result["point_id"]],
            sqrt2=square_root_two,
        )
        for result in worker_results
    ]
    if (
        [row["point_id"] for row in predictions] != list(POINT_IDS)
        or not all(row["p5_no_pole_in_FDH_and_HV"] for row in predictions)
    ):
        raise MHVPoleSchemeGateError("ten-point prediction scope changed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "prediction_scope": {
            "point_count": 10,
            "point_ids": list(POINT_IDS),
            "five_base_seeds": [3101, 3253, 3469, 3671, 3907],
            "two_parity_sheets_per_seed": True,
            "source_inventory_count_per_point": 472,
            "affine_components_reweighted_per_point": 2,
            "symbolic_public_API_call_count": 20,
            "point_parallel_worker_count": 10,
            "outer_processes_single_threaded": True,
        },
        "dimension_schemes": {
            "FDH": "V0+2*V1",
            "HV": "V0+(d-2)*V1",
            "D_loop_substitution": "d=4-2*epsilon",
            "affine_scheme_vectors_formed_before_Laurent_extraction": True,
        },
        "normalization_bridge": input_evidence["payload"]["normalization_bridge"],
        "formal_basis": {
            "single_logs": list(LOG_LETTERS),
            "one_mass_box_finite_functions": list(BOX_FUNCTIONS),
            "shifted_six_dimensional_pentagon": "P5_Dplus2",
            "Euclidean_finite_integrals_evaluated": False,
        },
        "point_predictions": predictions,
        "point_predictions_sha256": canonical_json_hash(predictions),
        "pre_target_freeze": {
            "content_addressed_prediction_complete": True,
            "target_module_imported": False,
            "target_coefficients_consumed": False,
            "known_all_plus_answer_consumed": False,
            "normalization_exponent_frozen": 5,
            "all_ten_FDH_and_HV_vectors_complete": True,
            "all_ten_formal_Laurent_extractions_complete": True,
        },
    }


def build_pre_target_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    """Build the complete target-independent prefix of the scientific DAG."""

    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    inputs = _load_pre_target_inputs(spec)
    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={"stage_spec": spec, "stage_spec_hash": spec_hash},
    )
    evidence = make_artifact(
        artifact_type=INPUT_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_input_evidence_payload(spec, inputs),
        upstream_hashes=[stage["content_hash"]],
    )
    prediction = make_artifact(
        artifact_type=PREDICTION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=_prediction_payload(spec, inputs, evidence),
        upstream_hashes=[evidence["content_hash"]],
    )
    verify_artifact(prediction)
    return {STAGE_PATH: stage, INPUT_EVIDENCE_PATH: evidence, PREDICTION_PATH: prediction}


def _load_isolated_target() -> tuple[dict[str, Any], str]:
    """Load the target source under a private name, ignoring poisoned imports."""

    source_hash = _sha256_file(TARGET_SOURCE_PATH)
    module_name = f"autobcj_minireplay._isolated_mhv_pole_target_{source_hash[:16]}"
    module_spec = importlib.util.spec_from_file_location(module_name, TARGET_SOURCE_PATH)
    if module_spec is None or module_spec.loader is None:
        raise MHVPoleSchemeGateError("cannot construct isolated target module")
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_name] = module
    try:
        module_spec.loader.exec_module(module)
        derive = getattr(module, "derive_universal_pole_target", None)
        if not callable(derive):
            raise MHVPoleSchemeGateError("isolated target lacks its derivation function")
        target = derive(5, "11/3")
    finally:
        sys.modules.pop(module_name, None)
    return _plain(target), source_hash


def _fraction_mod(value: Any) -> int:
    try:
        exact = Fraction(value)
    except (TypeError, ValueError, ZeroDivisionError) as exc:
        raise MHVPoleSchemeGateError(f"invalid exact target coefficient {value!r}") from exc
    denominator = exact.denominator % PRIME
    if denominator == 0:
        raise MHVPoleSchemeGateError("target denominator vanishes in the finite field")
    return exact.numerator % PRIME * pow(denominator, -1, PRIME) % PRIME


def _post_target_snapshot_payload(
    spec: Mapping[str, Any], prediction: Mapping[str, Any]
) -> dict[str, Any]:
    verify_artifact(prediction)
    if prediction["artifact_type"] != PREDICTION_ARTIFACT_TYPE:
        raise MHVPoleSchemeGateError("post-audit target requires a frozen prediction")
    freeze = prediction["payload"]["pre_target_freeze"]
    if (
        freeze["content_addressed_prediction_complete"] is not True
        or freeze["target_module_imported"] is not False
        or freeze["target_coefficients_consumed"] is not False
    ):
        raise MHVPoleSchemeGateError("prediction was not frozen before target import")

    # This is the sole target import boundary and occurs after the checks above.
    target, target_source_hash = _load_isolated_target()
    bridge = target["bridge"]
    stage_target = spec["post_audit_pole_target"]
    stage_to_bridge = {
        "bare_double_pole_times_tree": "double_pole",
        "bare_adjacent_log_single_pole_times_tree": "adjacent_log_single_pole",
        "bare_constant_single_pole_times_tree": "bare_constant_single_pole",
        "bare_to_MSbar_single_pole_shift_times_tree": "bare_to_msbar_single_pole_shift",
        "MSbar_constant_single_pole_times_tree": "msbar_constant_single_pole",
        "FDH_to_HV_finite_shift_times_tree": "fdh_to_hv_finite_shift",
    }
    residuals = {
        stage_key: (
            _fraction_mod(stage_target[stage_key]) - _fraction_mod(bridge[bridge_key])
        )
        % PRIME
        for stage_key, bridge_key in stage_to_bridge.items()
    }
    if any(residuals.values()) or bridge["multiplicity"] != 5 or bridge["b0"] != "11/3":
        raise MHVPoleSchemeGateError("StageSpec target differs from the convention bridge")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "read_order_proof": {
            "prediction_artifact_content_hash": prediction["content_hash"],
            "prediction_artifact_verified_before_target_import": True,
            "prediction_upstream_of_target_snapshot": True,
            "all_ten_predictions_already_complete": True,
            "normalization_exponent_already_frozen": 5,
        },
        "isolated_target_module": {
            "path": "src/autobcj_minireplay/mhv_universal_pole_target.py",
            "source_sha256": target_source_hash,
            "canonical_import_cache_used": False,
            "loaded_only_after_prediction_freeze": True,
        },
        "derived_target": target,
        "stage_spec_target_bridge_residuals_mod_prime": residuals,
        "all_stage_spec_target_bridge_residuals_zero": True,
    }


def _certificate_payload(
    spec: Mapping[str, Any],
    evidence: Mapping[str, Any],
    prediction: Mapping[str, Any],
    target_snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    bridge = target_snapshot["payload"]["derived_target"]["bridge"]
    ratios = {
        "double": _fraction_mod(bridge["double_pole"]),
        "log": _fraction_mod(bridge["adjacent_log_single_pole"]),
        "bare_constant": _fraction_mod(bridge["bare_constant_single_pole"]),
        "uv_shift": _fraction_mod(bridge["bare_to_msbar_single_pole_shift"]),
        "msbar_constant": _fraction_mod(bridge["msbar_constant_single_pole"]),
        "scheme_finite": _fraction_mod(bridge["fdh_to_hv_finite_shift"]),
    }
    records = []
    for point in prediction["payload"]["point_predictions"]:
        tree = point["tree_parke_taylor_mod_prime"]
        fdh = point["laurent_extraction"]["FDH_sqrt2_power5_normalized"]
        hv = point["laurent_extraction"]["HV_sqrt2_power5_normalized"]
        difference = point["laurent_extraction"]["HV_minus_FDH_sqrt2_power5_normalized"]
        expected = {name: ratio * tree % PRIME for name, ratio in ratios.items()}
        fdh_msbar = (
            fdh["epsilon^-1"]["rational_constant_mod_prime"] + expected["uv_shift"]
        ) % PRIME
        hv_msbar = (
            hv["epsilon^-1"]["rational_constant_mod_prime"] + expected["uv_shift"]
        ) % PRIME
        residuals = {
            "FDH_double_pole": (
                fdh["epsilon^-2"]["rational_constant_mod_prime"] - expected["double"]
            ) % PRIME,
            "HV_double_pole": (
                hv["epsilon^-2"]["rational_constant_mod_prime"] - expected["double"]
            ) % PRIME,
            "FDH_bare_constant_single_pole": (
                fdh["epsilon^-1"]["rational_constant_mod_prime"]
                - expected["bare_constant"]
            ) % PRIME,
            "HV_bare_constant_single_pole": (
                hv["epsilon^-1"]["rational_constant_mod_prime"]
                - expected["bare_constant"]
            ) % PRIME,
            "FDH_MSbar_constant_single_pole": (
                fdh_msbar - expected["msbar_constant"]
            ) % PRIME,
            "HV_MSbar_constant_single_pole": (
                hv_msbar - expected["msbar_constant"]
            ) % PRIME,
            "HV_minus_FDH_double_pole": difference["epsilon^-2"][
                "rational_constant_mod_prime"
            ],
            "HV_minus_FDH_single_pole_constant": difference["epsilon^-1"][
                "rational_constant_mod_prime"
            ],
            "HV_minus_FDH_finite_rational_constant": (
                difference["epsilon^0"]["rational_constant_mod_prime"]
                - expected["scheme_finite"]
            ) % PRIME,
            "HV_minus_FDH_finite_pentagon": difference["epsilon^0"][
                "shifted_six_dimensional_pentagon_mod_prime"
            ],
        }
        for letter in LOG_LETTERS:
            residuals[f"FDH_single_pole_{letter}"] = (
                fdh["epsilon^-1"]["single_logs_mod_prime"][letter] - expected["log"]
            ) % PRIME
            residuals[f"HV_single_pole_{letter}"] = (
                hv["epsilon^-1"]["single_logs_mod_prime"][letter] - expected["log"]
            ) % PRIME
            residuals[f"HV_minus_FDH_single_pole_{letter}"] = difference[
                "epsilon^-1"
            ]["single_logs_mod_prime"][letter]
            residuals[f"HV_minus_FDH_finite_{letter}"] = difference["epsilon^0"][
                "single_logs_mod_prime"
            ][letter]
        for function in BOX_FUNCTIONS:
            residuals[f"HV_minus_FDH_finite_{function}"] = difference["epsilon^0"][
                "one_mass_box_finite_functions_mod_prime"
            ][function]
        if any(residuals.values()) or point["p5_no_pole_in_FDH_and_HV"] is not True:
            nonzero = {key: value for key, value in residuals.items() if value}
            raise MHVPoleSchemeGateError(
                f"pole/scheme comparison failed at {point['point_id']}: {nonzero}"
            )
        records.append(
            {
                "point_id": point["point_id"],
                "parity_sheet": point["parity_sheet"],
                "tree_parke_taylor_mod_prime": tree,
                "expected_from_post_audit_bridge_mod_prime": expected,
                "FDH_MSbar_constant_single_pole_mod_prime": fdh_msbar,
                "HV_MSbar_constant_single_pole_mod_prime": hv_msbar,
                "p5_no_pole_in_FDH_and_HV": True,
                "residuals_mod_prime": residuals,
                "all_residuals_zero": True,
            }
        )
    if len(records) != 10:
        raise MHVPoleSchemeGateError("certificate requires all ten points")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": AUTHORIZED_STATUS,
        "lineage": {
            "input_evidence_sha256": evidence["content_hash"],
            "pre_target_prediction_sha256": prediction["content_hash"],
            "post_audit_target_snapshot_sha256": target_snapshot["content_hash"],
            **evidence["payload"]["lineage"],
        },
        "post_audit_target_bridge": bridge,
        "ten_point_comparisons": records,
        "ten_point_comparisons_sha256": canonical_json_hash(records),
        "acceptance": {
            "all_ten_points_verified": True,
            "both_parity_sheets_per_seed_verified": True,
            "FDH_bare_double_poles_verified": True,
            "FDH_bare_single_pole_logs_and_constant_verified": True,
            "HV_poles_equal_FDH_verified": True,
            "bare_to_MSbar_bridge_verified": True,
            "direct_affine_FDH_to_HV_finite_shift_verified": True,
            "HV_minus_FDH_finite_logs_zero": True,
            "HV_minus_FDH_finite_box_functions_zero": True,
            "HV_minus_FDH_finite_pentagon_zero": True,
            "P5_has_no_pole_in_FDH_or_HV": True,
        },
        "lsz_and_color_boundary": {
            "observable": "Runkel_Eq17_LSZ_amputated_on_shell_graph_set",
            "ring_to_trace_relation": "algebraic_56_graph_color_coefficient_vector_only",
            "unregulated_56_graph_integration_equivalence_claimed": False,
            "upstream_all_plus_numeric_LSZ_authorization_reused": False,
            "external_field_factor_imported": False,
        },
        "claim_boundary": {
            "formula_shaped_ansatz_only": True,
            "mhv_pole_gate_complete": True,
            "scheme_bridge_complete_at_poles_and_FDH_HV_finite_difference": True,
            "Euclidean_finite_smoke_complete": False,
            "gate1b_complete": False,
            "gate1_complete": False,
            "general_ansatz_complete": False,
        },
    }


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    artifacts = build_pre_target_artifacts(spec_path)
    prediction = artifacts[PREDICTION_PATH]
    # ``prediction`` is already a verified, content-addressed artifact here.
    target = make_artifact(
        artifact_type=TARGET_ARTIFACT_TYPE,
        spec_hash=prediction["spec_hash"],
        payload=_post_target_snapshot_payload(
            artifacts[STAGE_PATH]["payload"]["stage_spec"], prediction
        ),
        upstream_hashes=[prediction["content_hash"]],
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=prediction["spec_hash"],
        payload=_certificate_payload(
            artifacts[STAGE_PATH]["payload"]["stage_spec"],
            artifacts[INPUT_EVIDENCE_PATH],
            prediction,
            target,
        ),
        upstream_hashes=[target["content_hash"]],
    )
    artifacts[TARGET_SNAPSHOT_PATH] = target
    artifacts[CERTIFICATE_PATH] = certificate
    return artifacts


def build_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(spec_path)
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-mhv-ten-point-pole-scheme-gate-v1"},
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


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> MHVPoleSchemeGateVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    actual = {
        logical_path: read_artifact(root / logical_path)
        for logical_path in expected_artifacts
    }
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise MHVPoleSchemeGateError("MHV pole/scheme manifest differs from regeneration")
    for logical_path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[logical_path]) != canonical_json_bytes(expected):
            raise MHVPoleSchemeGateError(
                f"{logical_path} differs from strict live regeneration"
            )
    certificate = actual[CERTIFICATE_PATH]
    payload = certificate["payload"]
    return MHVPoleSchemeGateVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        prediction_hash=actual[PREDICTION_PATH]["content_hash"],
        target_snapshot_hash=actual[TARGET_SNAPSHOT_PATH]["content_hash"],
        point_count=len(payload["ten_point_comparisons"]),
        residual_manifest_hash=payload["ten_point_comparisons_sha256"],
        status=payload["status"],
        euclidean_finite_smoke_complete=payload["claim_boundary"][
            "Euclidean_finite_smoke_complete"
        ],
        gate1b_complete=payload["claim_boundary"]["gate1b_complete"],
        gate1_complete=payload["claim_boundary"]["gate1_complete"],
    )


__all__ = [
    "AUTHORIZED_STATUS",
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "INPUT_EVIDENCE_PATH",
    "PREDICTION_PATH",
    "STAGE_PATH",
    "TARGET_SNAPSHOT_PATH",
    "MHVPoleSchemeGateError",
    "MHVPoleSchemeGateVerification",
    "build_bundle",
    "build_bundle_artifacts",
    "build_pre_target_artifacts",
    "epsilon_series",
    "load_stage_spec",
    "reweight_ten_affine_points",
    "stage_spec_hash",
    "validate_stage_spec",
    "verify_bundle",
    "write_bundle",
]
