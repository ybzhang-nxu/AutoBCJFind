"""Fail-closed MHV amputated-observable and external-field delta-Z audit.

This module deliberately does not infer a gluon field-renormalisation constant
from a total amplitude pole or a total FDH/HV conversion.  It verifies the
versioned primary-source PDFs byte-for-byte, checks the frozen LSZ and MHV
lineage.  It authorizes the repository's renormalized LSZ-amputated BDK
benchmark convention without an additional numerical delta-Z insertion, while
retaining an exact blocker for any explicit Yang--Mills two-point-residue
decomposition by gauge, UV/IR part, scheme, and normalization.
"""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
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
DEFAULT_SPEC_PATH = ROOT / "specs/mhv_external_field_delta_z_bridge_5pt.yaml"
DEFAULT_SOURCE_ROOT = Path("artifacts/mhv-deltaz-primary-sources")
DEFAULT_ARTIFACT_ROOT = Path("artifacts/mhv-external-field-deltaz-bridge-audit")

STAGE_ID = "5pt-mhv-external-field-delta-z-bridge-audit-v1"
STATUS = "MHV_AMPUTATED_OBSERVABLE_AUTHORIZED"
DELTA_Z_BLOCKER_STATUS = (
    "BLOCKED_EXPLICIT_YANG_MILLS_DELTA_Z_DECOMPOSITION_NOT_IDENTIFIABLE"
)
OFFLINE_RELEASE_STATUS = "BLOCKED_OFFLINE_PRIMARY_SOURCE_CACHE_NOT_BUNDLED"
EVIDENCE_TYPE = "MHVExternalFieldDeltaZEvidenceAudit"
AUTHORIZATION_TYPE = "MHVAmputatedObservableAuthorizationCertificate"
CLEAN_REPLAY_TYPE = "MHVAmputatedObservableAuthorizationCleanReplay"

STRICT_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}

SCOPED_AUTHORIZATION = (
    "repository_BDK_MHV_renormalized_LSZ_amputated_observable"
)
STAGE_SCOPE = (
    "authorize_repository_BDK_MHV_renormalized_LSZ_amputated_observable_"
    "without_extra_delta_Z_while_blocking_explicit_residue_decomposition"
)
LSZ_ONE_LOOP_IDENTITY = (
    "A_MHV_physical^(1)=P_LSZ(A_graph^(1))+(1/2*sum_i(delta_Z_i))*A_tree^(0)"
)
MISSING_DELTA_Z_FIELDS = [
    "gauge_fixing_and_gauge_parameter",
    "field_renormalization_scheme_and_residue_definition",
    "pure_YM_gluon_two_point_transverse_self_energy_coefficient",
    "UV_pole_coefficient",
    "IR_or_collinear_pole_coefficient_and_overlap_prescription",
    "FDH_and_HV_state_content_for_field_residue",
    "cGamma_CA_color_coupling_normalization_and_sign",
    "counterterm_partition_avoiding_double_count_with_bare_to_MSbar_and_FDH_HV_bridges",
]
DELTA_Z_RESOLUTION_RULE = (
    "supply_all_eight_fields_from_one_compatible_primary_derivation_then_"
    "rebuild_without_relabelling_total_amplitude_shifts_as_delta_Z"
)

EXPECTED_PRIMARY_SOURCES: dict[str, dict[str, Any]] = {
    "giele_zanderighi_2008": {
        "versioned_url": "https://arxiv.org/pdf/0805.2152v2",
        "filename": "0805.2152v2.pdf",
        "pdf_sha256": "8eb33f33b88e0f0801927131d4535b1aea076c55a47dcbaa6d2ba409ab9e6699",
        "pdf_byte_count": 274584,
        "pdf_page_count": 24,
        "pdftotext_layout_sha256": "dd93c31d953a2bb605e3689211b5ef8cf09b5f3488d5c0febd5bf322a3d12284",
        "required_text_fragments": [
            "The unrenormalized one-loop N -gluon results are given in the four dimensional helicity",
            "scheme (FDH). The conversion to the ’t Hooft-Veltman (HV) scheme is given by",
        ],
        "scoped_finding": (
            "unrenormalized_FDH_total_amplitude_and_total_FDH_to_HV_"
            "conversion_only_not_a_field_residue_decomposition"
        ),
    },
    "bern_davies_dennen_huang_nohle_2013": {
        "versioned_url": "https://arxiv.org/pdf/1303.6605v4",
        "filename": "1303.6605v4.pdf",
        "pdf_sha256": "9d8a8ef81d3331d9a894b0472a638bced0a06f47dcfc8b6be229eba91c5cc864",
        "pdf_byte_count": 413087,
        "pdf_page_count": 37,
        "pdftotext_layout_sha256": "504f4263917bcc88b5b3908635cda0ff0da9cb318abeecfb3835d0675cd705d0",
        "required_text_fragments": [
            "All terms in the bubble-on-external-leg diagrams integrate to zero",
            "While it is not necessary to impose these conditions, they greatly simplify the construction.",
        ],
        "scoped_finding": (
            "external_bubble_integration_zero_is_an_auxiliary_representation_"
            "condition_not_the_current_residue_bridge"
        ),
    },
    "nohle_2013": {
        "versioned_url": "https://arxiv.org/pdf/1309.7416v2",
        "filename": "1309.7416v2.pdf",
        "pdf_sha256": "13e3360e7da10540430acc4b0ad23ad22f9a8bf531130ee655cef57db00fea0b",
        "pdf_byte_count": 299760,
        "pdf_page_count": 24,
        "pdftotext_layout_sha256": "cf2eb271c4599cd5e1e272f0fb8614ec29a24a3c3c6ea8302d79246345b95928",
        "required_text_fragments": [
            "vanishes through a cancellation of UV and collinear singularities",
            "these integrals need to be included when calculating UV divergences",
        ],
        "scoped_finding": (
            "net_dimreg_zero_is_a_UV_collinear_cancellation_and_cannot_"
            "supply_an_explicit_delta_Z_split"
        ),
    },
    "runkel_szor_vesga_weinzierl_2020": {
        "versioned_url": "https://arxiv.org/pdf/1906.02218v2",
        "filename": "1906.02218v2.pdf",
        "pdf_sha256": "737e157baf7081ff9a8c21becf726bfec6fd00de5696dab5faf52b529e949149",
        "pdf_byte_count": 374510,
        "pdf_page_count": 43,
        "pdftotext_layout_sha256": "24d23fef9c969e2cef75e98d0a2c9e23ed0978482c96769fe3274bdbcfdbb910",
        "required_text_fragments": [
            "The relation between the renormalised and the bare amplitude",
            "Graph with self-energy corrections on external lines are problematic",
            "our relevant set of",
            "The l-loop amplitude with n external legs is the sum over all contributing Feynman diagrams",
            "field renormalisation and mass renormalisation are performed in the on-shell scheme",
        ],
        "scoped_finding": (
            "equations_17_35_38_define_the_renormalized_loop_amplitude_"
            "on_the_amputated_no_tadpole_graph_set_but_do_not_give_a_"
            "Yang_Mills_delta_Z_coefficient"
        ),
    },
    "bern_dixon_kosower_1993": {
        "versioned_url": "https://arxiv.org/pdf/hep-ph/9302280v1",
        "filename": "hep-ph-9302280v1.pdf",
        "pdf_sha256": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
        "pdf_byte_count": 93608,
        "pdf_page_count": 7,
        "pdftotext_layout_sha256": "8cb26d7af52f3c9900a89c0bddf03cf511b91dbe78ba336994f841ffbc5af86f",
        "required_text_fragments": [
            "In terms of these functions, the MS renormalized amplitudes are",
            "The parameter δR controls the variant of dimensional regularization scheme",
        ],
        "scoped_finding": (
            "MSbar_renormalized_MHV_total_amplitudes_with_delta_R_zero_FDH_"
            "and_one_HV_but_no_field_residue_decomposition"
        ),
    },
}


class MHVExternalFieldDeltaZBridgeError(ValueError):
    """A pinned source, lineage boundary, or scoped authorization changed."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise MHVExternalFieldDeltaZBridgeError(f"{label} must be an object")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise MHVExternalFieldDeltaZBridgeError(f"{label} must be an array")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise MHVExternalFieldDeltaZBridgeError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise MHVExternalFieldDeltaZBridgeError(f"{label} is not a SHA-256")
    return value


def _source_sha256(relative_path: str) -> str:
    try:
        return sha256((ROOT / relative_path).read_bytes()).hexdigest()
    except OSError as exc:
        raise MHVExternalFieldDeltaZBridgeError(
            f"cannot read source pin {relative_path}: {exc}"
        ) from exc


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(dict(spec))


def _verify_yaml_stage_spec_pin(
    path: Any, raw_sha256: Any, canonical_sha256: Any, label: str
) -> None:
    _require_hash(raw_sha256, f"{label}.raw_sha256")
    _require_hash(canonical_sha256, f"{label}.canonical_sha256")
    source = ROOT / str(path)
    try:
        raw = source.read_bytes()
        parsed = yaml.safe_load(raw.decode("utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise MHVExternalFieldDeltaZBridgeError(
            f"cannot verify upstream StageSpec {source}: {exc}"
        ) from exc
    if sha256(raw).hexdigest() != raw_sha256:
        raise MHVExternalFieldDeltaZBridgeError(
            f"upstream StageSpec raw pin changed: {source}"
        )
    if canonical_json_hash(dict(_mapping(parsed, label))) != canonical_sha256:
        raise MHVExternalFieldDeltaZBridgeError(
            f"upstream StageSpec canonical pin changed: {source}"
        )


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "scope",
            "source_pins",
            "primary_source_retrieval",
            "primary_source_cache_contract",
            "upstream_conventions",
            "upstream_lsz",
            "upstream_mhv_lineage",
            "upstream_residual_projection",
            "observable_contract",
            "identifiability_audit",
            "minimal_missing_input_contract",
            "artifact_plan",
            "release_blocker",
            "claim_boundary",
        },
        "MHV delta-Z StageSpec",
    )
    pins = _mapping(spec["source_pins"], "source pins")
    retrieval = list(_sequence(spec["primary_source_retrieval"], "retrieval records"))
    cache = _mapping(
        spec["primary_source_cache_contract"], "primary-source cache contract"
    )
    conventions = _mapping(spec["upstream_conventions"], "conventions")
    lsz = _mapping(spec["upstream_lsz"], "LSZ lineage")
    mhv = _mapping(spec["upstream_mhv_lineage"], "MHV lineage")
    residual = _mapping(spec["upstream_residual_projection"], "residual projection")
    observable = _mapping(spec["observable_contract"], "observable contract")
    audit = _mapping(spec["identifiability_audit"], "identifiability audit")
    missing = _mapping(
        spec["minimal_missing_input_contract"], "minimal missing-input contract"
    )
    artifacts = _mapping(spec["artifact_plan"], "artifact plan")
    release = _mapping(spec["release_blocker"], "release blocker")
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
        cache,
        {
            "default_cache_root",
            "cache_role",
            "PDF_bytes_enter_content_addressed_artifacts",
            "automatic_network_fetch_during_build_or_replay",
            "strict_replay_missing_PDF_policy",
            "offline_primary_source_cache_bundled",
        },
        "primary-source cache contract",
    )
    _exact_keys(
        conventions,
        {
            "spec_path",
            "spec_raw_sha256",
            "spec_sha256",
        },
        "conventions",
    )
    _exact_keys(
        lsz,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "artifact_spec_sha256",
            "primary_source_evidence_path",
            "primary_source_evidence_sha256",
            "authorization_certificate_path",
            "authorization_certificate_sha256",
        },
        "LSZ lineage",
    )
    _exact_keys(
        mhv,
        {
            "pole_stage_spec_path",
            "pole_stage_spec_raw_sha256",
            "pole_artifact_spec_sha256",
            "pole_input_evidence_path",
            "pole_input_evidence_sha256",
            "pole_certificate_path",
            "pole_certificate_sha256",
            "adjacent_finite_stage_spec_path",
            "adjacent_finite_stage_spec_raw_sha256",
            "adjacent_finite_artifact_spec_sha256",
            "adjacent_finite_target_path",
            "adjacent_finite_target_sha256",
            "adjacent_finite_certificate_path",
            "adjacent_finite_certificate_sha256",
            "bubble_stage_spec_path",
            "bubble_stage_spec_raw_sha256",
            "bubble_artifact_spec_sha256",
            "bubble_certificate_path",
            "bubble_certificate_sha256",
            "finite_stage_spec_path",
            "finite_stage_spec_raw_sha256",
            "finite_artifact_spec_sha256",
            "finite_certificate_path",
            "finite_certificate_sha256",
        },
        "MHV lineage",
    )
    _exact_keys(
        residual,
        {
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_sha256",
            "artifact_root",
            "certificate_sha256",
            "clean_replay_sha256",
        },
        "residual projection",
    )
    for key in ("module", "script", "artifact_dag"):
        if _source_sha256(pins[f"{key}_path"]) != pins[f"{key}_sha256"]:
            raise MHVExternalFieldDeltaZBridgeError(
                f"source pin changed: {pins[f'{key}_path']}"
            )
    if len(retrieval) != 5:
        raise MHVExternalFieldDeltaZBridgeError("exactly five PDF records are required")
    source_ids = []
    for index, raw in enumerate(retrieval):
        record = _mapping(raw, f"retrieval[{index}]")
        _exact_keys(
            record,
            {
                "source_id",
                "versioned_url",
                "filename",
                "pdf_sha256",
                "pdf_byte_count",
                "pdf_page_count",
                "pdftotext_layout_sha256",
                "required_text_fragments",
                "scoped_finding",
                "explicit_Yang_Mills_delta_Z_coefficient_present",
            },
            f"retrieval[{index}]",
        )
        source_id = record["source_id"]
        source_ids.append(source_id)
        _require_hash(record["pdf_sha256"], "PDF hash")
        _require_hash(record["pdftotext_layout_sha256"], "text hash")
        expected_record = EXPECTED_PRIMARY_SOURCES.get(source_id)
        if (
            expected_record is None
            or any(record[key] != value for key, value in expected_record.items())
            or not str(record["versioned_url"]).startswith("https://arxiv.org/pdf/")
            or not str(record["filename"]).endswith(".pdf")
            or type(record["pdf_byte_count"]) is not int
            or record["pdf_byte_count"] <= 0
            or type(record["pdf_page_count"]) is not int
            or record["pdf_page_count"] <= 0
            or not record["required_text_fragments"]
            or record["explicit_Yang_Mills_delta_Z_coefficient_present"] is not False
        ):
            raise MHVExternalFieldDeltaZBridgeError(
                "primary-source retrieval contract changed"
            )
    if source_ids != [
        "giele_zanderighi_2008",
        "bern_davies_dennen_huang_nohle_2013",
        "nohle_2013",
        "runkel_szor_vesga_weinzierl_2020",
        "bern_dixon_kosower_1993",
    ]:
        raise MHVExternalFieldDeltaZBridgeError("primary-source order changed")

    for label, section in (
        ("conventions", conventions),
        ("LSZ", lsz),
        ("MHV", mhv),
        ("residual", residual),
    ):
        for key, value in section.items():
            if key.endswith("sha256"):
                _require_hash(value, f"{label}.{key}")
    _verify_yaml_stage_spec_pin(
        conventions["spec_path"],
        conventions["spec_raw_sha256"],
        conventions["spec_sha256"],
        "conventions",
    )
    _verify_yaml_stage_spec_pin(
        lsz["stage_spec_path"],
        lsz["stage_spec_raw_sha256"],
        lsz["artifact_spec_sha256"],
        "LSZ StageSpec",
    )
    for prefix in ("pole", "adjacent_finite", "bubble", "finite"):
        _verify_yaml_stage_spec_pin(
            mhv[f"{prefix}_stage_spec_path"],
            mhv[f"{prefix}_stage_spec_raw_sha256"],
            mhv[f"{prefix}_artifact_spec_sha256"],
            f"{prefix} StageSpec",
        )
    _verify_yaml_stage_spec_pin(
        residual["stage_spec_path"],
        residual["stage_spec_raw_sha256"],
        residual["stage_spec_sha256"],
        "residual StageSpec",
    )

    _exact_keys(
        observable,
        {
            "graph_object",
            "external_self_energy_graphs_omitted",
            "external_field_term_is_separate",
            "one_loop_identity",
            "five_identical_external_gluon_tree_multiplier",
            "Runkel_eq35_eq38_define_renormalized_amplitude_on_amputated_set",
            "BDK_benchmark_object",
            "additional_numeric_delta_Z_action",
            "delta_Z_g_numeric_value",
            "delta_Z_g_UV_part",
            "delta_Z_g_IR_part",
        },
        "observable contract",
    )
    _exact_keys(
        audit,
        {
            "bare_to_MSbar_total_tree_shift",
            "bare_to_MSbar_role",
            "FDH_to_HV_total_finite_shift",
            "FDH_to_HV_role",
            "massless_external_bubble_net_dimreg_statement",
            "UV_collinear_split_coefficient_frozen",
            "gauge_fixing_parameter_frozen",
            "Yang_Mills_two_point_residue_frozen",
            "field_renormalization_scheme_frozen",
            "delta_Z_normalization_to_cGamma_CA_frozen",
            "total_amplitude_shifts_uniquely_determine_delta_Z",
            "result",
        },
        "identifiability audit",
    )
    _exact_keys(
        missing,
        {
            "required_fields",
            "all_required_fields_present",
            "resolution_rule",
        },
        "minimal missing-input contract",
    )
    _exact_keys(
        artifacts,
        {
            "evidence_type",
            "authorization_type",
            "clean_replay_type",
            "content_addressed_create_once",
            "default_output_is_tmp_only",
        },
        "artifact plan",
    )
    _exact_keys(
        release,
        {
            "status",
            "offline_primary_source_cache_bundled",
            "offline_self_contained_release",
            "formal_promotion_authorized",
        },
        "release blocker",
    )
    _exact_keys(
        claim,
        {
            "status",
            "primary_source_hash_retrieval_complete",
            "scoped_MHV_amputated_observable_authorized",
            "additional_numeric_delta_Z_required_or_authorized",
            "residual_direction_difference_projection_complete",
            "explicit_MHV_external_field_delta_Z_decomposition_complete",
            "general_scheme_MHV_physical_amplitude_authorized",
            "external_self_energy_called_scaleless_zero",
            "UV_IR_split_guessed",
            "total_amplitude_scheme_shift_relabelled_as_delta_Z",
        },
        "claim boundary",
    )
    false_audit = {
        "UV_collinear_split_coefficient_frozen",
        "gauge_fixing_parameter_frozen",
        "Yang_Mills_two_point_residue_frozen",
        "field_renormalization_scheme_frozen",
        "delta_Z_normalization_to_cGamma_CA_frozen",
        "total_amplitude_shifts_uniquely_determine_delta_Z",
    }
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"] != STAGE_SCOPE
        or cache["default_cache_root"] != str(DEFAULT_SOURCE_ROOT)
        or cache["cache_role"] != "local_replay_input_only"
        or cache["PDF_bytes_enter_content_addressed_artifacts"] is not False
        or cache["automatic_network_fetch_during_build_or_replay"] is not False
        or cache["strict_replay_missing_PDF_policy"] != "FAIL_CLOSED"
        or cache["offline_primary_source_cache_bundled"] is not False
        or observable["graph_object"] != "31_regular_LSZ_amputated_graphs"
        or observable["external_self_energy_graphs_omitted"] is not True
        or observable["external_field_term_is_separate"] is not True
        or observable["one_loop_identity"] != LSZ_ONE_LOOP_IDENTITY
        or observable["five_identical_external_gluon_tree_multiplier"]
        != "(5/2)*delta_Z_g*A_tree^(0)"
        or observable[
            "Runkel_eq35_eq38_define_renormalized_amplitude_on_amputated_set"
        ]
        is not True
        or observable["BDK_benchmark_object"]
        != "MSbar_renormalized_LSZ_amputated_MHV_amplitude"
        or observable["additional_numeric_delta_Z_action"]
        != "FORBIDDEN_WITHIN_THIS_SCOPED_BENCHMARK_CONVENTION"
        or any(
            observable[key] is not None
            for key in ("delta_Z_g_numeric_value", "delta_Z_g_UV_part", "delta_Z_g_IR_part")
        )
        or audit["bare_to_MSbar_total_tree_shift"] != "-11/(2*epsilon)"
        or audit["bare_to_MSbar_role"] != "coupling_renormalization_not_field_residue"
        or audit["FDH_to_HV_total_finite_shift"] != "-1/3"
        or audit["FDH_to_HV_role"] != "total_amplitude_scheme_conversion_not_field_residue"
        or audit["massless_external_bubble_net_dimreg_statement"]
        != "UV_and_collinear_singularities_cancel_but_both_must_be_retained_for_UV_accounting"
        or any(audit[key] is not False for key in false_audit)
        or audit["result"] != DELTA_Z_BLOCKER_STATUS
        or missing["required_fields"] != MISSING_DELTA_Z_FIELDS
        or missing["all_required_fields_present"] is not False
        or missing["resolution_rule"] != DELTA_Z_RESOLUTION_RULE
        or artifacts["evidence_type"] != EVIDENCE_TYPE
        or artifacts["authorization_type"] != AUTHORIZATION_TYPE
        or artifacts["clean_replay_type"] != CLEAN_REPLAY_TYPE
        or artifacts["content_addressed_create_once"] is not True
        or artifacts["default_output_is_tmp_only"] is not True
        or release["status"] != OFFLINE_RELEASE_STATUS
        or release["offline_primary_source_cache_bundled"] is not False
        or release["offline_self_contained_release"] is not False
        or release["formal_promotion_authorized"] is not False
        or claim["status"] != STATUS
        or claim["primary_source_hash_retrieval_complete"] is not True
        or claim["scoped_MHV_amputated_observable_authorized"] is not True
        or claim["additional_numeric_delta_Z_required_or_authorized"] is not False
        or claim["residual_direction_difference_projection_complete"] is not True
        or any(
            claim[key] is not False
            for key in (
                "explicit_MHV_external_field_delta_Z_decomposition_complete",
                "general_scheme_MHV_physical_amplitude_authorized",
                "external_self_energy_called_scaleless_zero",
                "UV_IR_split_guessed",
                "total_amplitude_scheme_shift_relabelled_as_delta_Z",
            )
        )
    ):
        raise MHVExternalFieldDeltaZBridgeError(
            "MHV external-field delta-Z scoped authorization contract changed"
        )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise MHVExternalFieldDeltaZBridgeError(f"cannot load StageSpec: {exc}") from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_stage_spec(spec)
    return spec


def primary_source_fetch_commands(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    source_root: str | Path = DEFAULT_SOURCE_ROOT,
) -> list[str]:
    """Return explicit versioned fetch and per-file SHA-256 check commands.

    Build and replay never execute these commands.  The caller deliberately
    prepares a local cache which remains outside every emitted artifact.
    """

    spec = load_stage_spec(spec_path)
    root = Path(source_root)
    commands = [f"mkdir -p -- {shlex.quote(str(root))}"]
    for record in spec["primary_source_retrieval"]:
        target = root / record["filename"]
        commands.append(
            "curl --proto '=https' --tlsv1.2 --fail --location --retry 3 "
            f"--output {shlex.quote(str(target))} "
            f"{shlex.quote(record['versioned_url'])}"
        )
        checksum_line = f"{record['pdf_sha256']}  {target}"
        commands.append(
            f"printf '%s\\n' {shlex.quote(checksum_line)} | "
            "sha256sum --check --strict -"
        )
    return commands


def _read_typed(
    path: Path, artifact_type: str, content_hash: str, spec_hash: str | None = None
) -> dict[str, Any]:
    artifact = read_artifact(path, expected_content_hash=content_hash)
    _exact_keys(artifact, STRICT_ENVELOPE_KEYS, f"{artifact_type} envelope")
    if artifact["artifact_type"] != artifact_type:
        raise MHVExternalFieldDeltaZBridgeError(f"foreign artifact type at {path}")
    if spec_hash is not None and artifact["spec_hash"] != spec_hash:
        raise MHVExternalFieldDeltaZBridgeError(f"foreign StageSpec at {path}")
    return artifact


def _pdftotext_version() -> str:
    try:
        completed = subprocess.run(
            ["pdftotext", "-v"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise MHVExternalFieldDeltaZBridgeError(f"pdftotext unavailable: {exc}") from exc
    first = (completed.stderr or completed.stdout).splitlines()[0]
    match = re.search(r"version\s+([0-9.]+)", first)
    if match is None:
        raise MHVExternalFieldDeltaZBridgeError("cannot identify pdftotext version")
    return match.group(1)


def _pdf_page_count(path: Path) -> int:
    try:
        completed = subprocess.run(
            ["pdfinfo", str(path)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise MHVExternalFieldDeltaZBridgeError(
            f"cannot inspect pinned PDF {path}: {exc}"
        ) from exc
    match = re.search(r"^Pages:\s+([0-9]+)\s*$", completed.stdout, re.MULTILINE)
    if match is None:
        raise MHVExternalFieldDeltaZBridgeError(
            f"cannot identify page count for pinned PDF {path}"
        )
    return int(match.group(1))


def _retrieve_primary_source_evidence(
    spec: Mapping[str, Any], source_root: Path
) -> list[dict[str, Any]]:
    if _pdftotext_version() != "24.02.0":
        raise MHVExternalFieldDeltaZBridgeError(
            "pdftotext version changed; text commitments cannot be replayed"
        )
    records = []
    for raw in spec["primary_source_retrieval"]:
        expected = _mapping(raw, "primary-source record")
        pdf_path = source_root / expected["filename"]
        try:
            pdf_bytes = pdf_path.read_bytes()
        except OSError as exc:
            raise MHVExternalFieldDeltaZBridgeError(
                f"retrieved primary PDF missing: {pdf_path}: {exc}"
            ) from exc
        digest = sha256(pdf_bytes).hexdigest()
        page_count = _pdf_page_count(pdf_path)
        if (
            digest != expected["pdf_sha256"]
            or len(pdf_bytes) != expected["pdf_byte_count"]
            or page_count != expected["pdf_page_count"]
        ):
            raise MHVExternalFieldDeltaZBridgeError(
                f"retrieved PDF hash/size/page mismatch: {expected['source_id']}"
            )
        try:
            completed = subprocess.run(
                ["pdftotext", "-layout", str(pdf_path), "-"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except (OSError, subprocess.CalledProcessError) as exc:
            raise MHVExternalFieldDeltaZBridgeError(
                f"cannot extract pinned PDF {pdf_path}: {exc}"
            ) from exc
        text_bytes = completed.stdout
        text_hash = sha256(text_bytes).hexdigest()
        if text_hash != expected["pdftotext_layout_sha256"]:
            raise MHVExternalFieldDeltaZBridgeError(
                f"retrieved PDF text commitment changed: {expected['source_id']}"
            )
        text = text_bytes.decode("utf-8")
        missing_fragments = [
            fragment
            for fragment in expected["required_text_fragments"]
            if fragment not in text
        ]
        if missing_fragments:
            raise MHVExternalFieldDeltaZBridgeError(
                f"primary-source scoped evidence missing: {expected['source_id']}"
            )
        records.append(
            {
                "source_id": expected["source_id"],
                "versioned_url": expected["versioned_url"],
                "local_tmp_filename": expected["filename"],
                "expected_pdf_sha256": expected["pdf_sha256"],
                "retrieved_pdf_sha256": digest,
                "pdf_byte_count": len(pdf_bytes),
                "pdf_page_count": page_count,
                "pdftotext_version": "24.02.0",
                "pdftotext_layout_sha256": text_hash,
                "required_text_fragment_count": len(
                    expected["required_text_fragments"]
                ),
                "all_required_text_fragments_present": True,
                "scoped_finding": expected["scoped_finding"],
                "explicit_Yang_Mills_delta_Z_coefficient_present": False,
                "retrieval_status": "PINNED_PDF_HASH_MATCH",
            }
        )
    return records


def _load_upstream_evidence(spec: Mapping[str, Any]) -> dict[str, Any]:
    lsz = spec["upstream_lsz"]
    primary = _read_typed(
        ROOT / lsz["primary_source_evidence_path"],
        "external_bubble_lsz_primary_source_evidence",
        lsz["primary_source_evidence_sha256"],
        lsz["artifact_spec_sha256"],
    )
    lsz_certificate = _read_typed(
        ROOT / lsz["authorization_certificate_path"],
        "external_bubble_lsz_scoped_authorization",
        lsz["authorization_certificate_sha256"],
        lsz["artifact_spec_sha256"],
    )
    mhv = spec["upstream_mhv_lineage"]
    mhv_input = _read_typed(
        ROOT / mhv["pole_input_evidence_path"],
        "MHVTenPointPoleSchemeGateInputEvidence",
        mhv["pole_input_evidence_sha256"],
        mhv["pole_artifact_spec_sha256"],
    )
    mhv_certificate = _read_typed(
        ROOT / mhv["pole_certificate_path"],
        "MHVTenPointPoleSchemeGateCertificate",
        mhv["pole_certificate_sha256"],
        mhv["pole_artifact_spec_sha256"],
    )
    adjacent_finite_target = _read_typed(
        ROOT / mhv["adjacent_finite_target_path"],
        "Gate1bEuclideanFiniteSmokePostFreezeBDKTarget",
        mhv["adjacent_finite_target_sha256"],
        mhv["adjacent_finite_artifact_spec_sha256"],
    )
    adjacent_finite_certificate = _read_typed(
        ROOT / mhv["adjacent_finite_certificate_path"],
        "Gate1bEuclideanFiniteSmokeCertificate",
        mhv["adjacent_finite_certificate_sha256"],
        mhv["adjacent_finite_artifact_spec_sha256"],
    )
    bubble_certificate = _read_typed(
        ROOT / mhv["bubble_certificate_path"],
        "NonadjacentMHVBubbleEpsilonOneProjectionCertificate",
        mhv["bubble_certificate_sha256"],
        mhv["bubble_artifact_spec_sha256"],
    )
    finite_certificate = _read_typed(
        ROOT / mhv["finite_certificate_path"],
        "NonadjacentMHVEuclideanFiniteBenchmarkCertificate",
        mhv["finite_certificate_sha256"],
        mhv["finite_artifact_spec_sha256"],
    )
    residual = spec["upstream_residual_projection"]
    residual_certificate = _read_typed(
        ROOT
        / residual["artifact_root"]
        / "StageSLSZZeroTreeProjectionCertificate"
        / f"{residual['certificate_sha256']}.json",
        "StageSLSZZeroTreeProjectionCertificate",
        residual["certificate_sha256"],
        residual["stage_spec_sha256"],
    )
    residual_clean = _read_typed(
        ROOT
        / residual["artifact_root"]
        / "StageSLSZZeroTreeProjectionCleanReplay"
        / f"{residual['clean_replay_sha256']}.json",
        "StageSLSZZeroTreeProjectionCleanReplay",
        residual["clean_replay_sha256"],
        residual["stage_spec_sha256"],
    )
    findings = primary["payload"]["findings"]
    external = lsz_certificate["payload"]["external_field_factor"]
    if (
        findings["external_field_normalization_is_a_separate_tree_proportional_term"]
        is not True
        or findings["mhv_requires_explicit_external_field_renormalization"]
        is not True
        or findings["ordinary_external_bubble_zero_argument_applicable_to_current_residue"]
        is not False
        or external["renormalized_MHV_external_field_factor_supplied"] is not False
        or external["mhv_status"]
        != "MHV_EXTERNAL_FIELD_RENORMALIZATION_BRIDGE_REQUIRED"
        or mhv_input["payload"]["lsz_observable_definition"]
        ["external_field_factor_imported"]
        is not False
        or mhv_certificate["payload"]["lsz_and_color_boundary"]
        ["external_field_factor_imported"]
        is not False
        or adjacent_finite_target["payload"]["bdk_target"]["finite_target"]
        ["renormalization"]
        != "MSbar"
        or adjacent_finite_target["payload"]["bdk_target"]["finite_target"]
        ["scheme"]
        != "FDH"
        or adjacent_finite_target["payload"]["bdk_target"]["finite_target"]
        ["c_Gamma_stripped"]
        is not True
        or adjacent_finite_target["payload"]["bdk_target"]["finite_target"]
        ["global_i_stripped"]
        is not True
        or adjacent_finite_target["payload"]["bdk_target"]["finite_target"]
        ["delta_R"]
        != 0
        or adjacent_finite_target["payload"]["bdk_target"]["finite_target"]
        ["mu_squared"]
        != 1
        or adjacent_finite_certificate["payload"]["post_freeze_target_comparison"]
        ["passed"]
        is not True
        or adjacent_finite_certificate["payload"]["branch_and_normalization"]
        ["c_Gamma_stripped"]
        is not True
        or adjacent_finite_certificate["payload"]["branch_and_normalization"]
        ["global_i_stripped"]
        is not True
        or adjacent_finite_certificate["payload"]["branch_and_normalization"]
        ["sqrt2_power_5_bridge_applied"]
        is not True
        or bubble_certificate["payload"]["claim_boundary"]
        ["external_field_equivalence_complete"]
        is not False
        or mhv_certificate["payload"]["acceptance"]["all_ten_points_verified"]
        is not True
        or mhv_certificate["payload"]["acceptance"]["bare_to_MSbar_bridge_verified"]
        is not True
        or mhv_certificate["payload"]["acceptance"]
        ["direct_affine_FDH_to_HV_finite_shift_verified"]
        is not True
        or finite_certificate["payload"]["claim_boundary"]
        ["external_field_equivalence_complete"]
        is not False
        or finite_certificate["payload"]["finite_benchmark"]
        ["all_comparisons_passed"]
        is not True
        or finite_certificate["payload"]["finite_benchmark"]["schemes"]["FDH"]
        ["quadruple_passed"]
        is not True
        or finite_certificate["payload"]["finite_benchmark"]["schemes"]["HV"]
        ["quadruple_passed"]
        is not True
        or finite_certificate["payload"]["finite_benchmark"]["FDH_to_HV_bridge"]
        ["passed"]
        is not True
        or finite_certificate["payload"]["observable_boundary"]
        ["integrated_graph_set"]
        != "31_regular_LSZ_amputated_graphs"
        or finite_certificate["payload"]["branch_normalization_and_scheme"]
        ["c_Gamma_stripped"]
        is not True
        or finite_certificate["payload"]["branch_normalization_and_scheme"]
        ["global_i_stripped"]
        is not True
        or finite_certificate["payload"]["branch_normalization_and_scheme"]
        ["FDH_delta_R"]
        != 0
        or finite_certificate["payload"]["branch_normalization_and_scheme"]
        ["HV_delta_R"]
        != 1
        or finite_certificate["payload"]["branch_normalization_and_scheme"]
        ["sqrt2_power5_bridge_applied"]
        is not True
        or residual_certificate["payload"]["residual_direction_difference"]
        ["helicity_independent_zero_tree_projection_complete"]
        is not True
        or residual_certificate["payload"]["residual_direction_difference"]
        ["full_MHV_physical_amplitude_authorized"]
        is not False
        or residual_clean["payload"]["MHV_authorized"] is not False
    ):
        raise MHVExternalFieldDeltaZBridgeError(
            "LSZ, MHV, or residual-difference boundary changed"
        )
    conventions = yaml.safe_load(
        (ROOT / spec["upstream_conventions"]["spec_path"]).read_text(
            encoding="utf-8"
        )
    )
    bridge = conventions["dimensional_regularization"]["bridge"]
    if (
        bridge["bare_to_msbar"]
        != "A_n^(1,MSbar,FDH)=A_n^(1,bare,FDH)-((n-2)/2)*(b0/epsilon)*cGamma*A_n^(0)"
        or bridge["fdh_to_hv"]
        != "A_n^(1,HV)=A_n^(1,FDH)-(1/3)*cGamma*A_n^(0)"
        or bridge["pure_yang_mills_b0"] != "11/3"
    ):
        raise MHVExternalFieldDeltaZBridgeError(
            "total amplitude convention bridges changed"
        )
    return {
        "primary": primary,
        "lsz_certificate": lsz_certificate,
        "mhv_input": mhv_input,
        "mhv_certificate": mhv_certificate,
        "adjacent_finite_target": adjacent_finite_target,
        "adjacent_finite_certificate": adjacent_finite_certificate,
        "bubble_certificate": bubble_certificate,
        "finite_certificate": finite_certificate,
        "residual_certificate": residual_certificate,
        "residual_clean": residual_clean,
        "convention_bridge": bridge,
    }


def _build_evidence(
    spec: Mapping[str, Any], source_root: Path, spec_hash: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    retrieval = _retrieve_primary_source_evidence(spec, source_root)
    upstream = _load_upstream_evidence(spec)
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "default_retrieval_root": str(DEFAULT_SOURCE_ROOT),
        "primary_source_cache_role": "local_replay_input_only",
        "primary_PDF_bytes_embedded_in_artifact_or_CAS": False,
        "offline_primary_source_cache_bundled": False,
        "automatic_network_fetch_performed": False,
        "strict_replay_missing_PDF_policy": "FAIL_CLOSED",
        "retrieval_records": retrieval,
        "retrieval_records_sha256": canonical_json_hash(retrieval),
        "retrieved_pdf_count": len(retrieval),
        "all_retrieved_PDFs_match_frozen_SHA256": True,
        "all_scoped_text_fragments_reproduced": True,
        "source_findings": {
            "Runkel_general_LSZ_multiplier_and_on_shell_field_scheme_found": True,
            "Runkel_eq17_omits_external_line_self_energies": True,
            "Runkel_eq35_sets_loop_graphs_to_amputated_no_tadpoles": True,
            "Runkel_eq38_defines_the_renormalized_loop_amplitude_on_that_set": True,
            "Runkel_example_is_generic_phi3_not_a_Yang_Mills_delta_Z_value": True,
            "Nohle_net_dimreg_cancellation_is_explicitly_UV_plus_collinear": True,
            "Nohle_requires_the_integral_for_UV_accounting": True,
            "Giele_Zanderighi_supplies_unrenormalized_FDH_and_total_HV_conversion": True,
            "BDK_supplies_MSbar_total_amplitudes_and_delta_R_scheme_parameter": True,
            "pinned_sources_supply_explicit_Yang_Mills_delta_Z_coefficient": False,
            "pinned_sources_supply_gauge_specific_UV_IR_residue_split": False,
        },
        "frozen_lineage_findings": {
            "LSZ_external_field_term_is_separate": True,
            "LSZ_MHV_bridge_required": True,
            "adjacent_MHV_external_field_factor_imported": False,
            "nonadjacent_MHV_external_field_equivalence_complete": False,
            "adjacent_MHV_31graph_prediction_matches_MSbar_FDH_BDK_target": True,
            "nonadjacent_MHV_31graph_prediction_matches_FDH_and_HV_BDK_targets": True,
            "ten_point_MHV_poles_and_total_scheme_bridges_match": True,
            "residual_direction_difference_projection_complete": True,
            "residual_direction_delta_Z_cancels_without_its_value": True,
            "general_scheme_MHV_physical_amplitude_authorized": False,
            "scoped_BDK_amputated_observable_authorizable_without_extra_delta_Z": True,
            "scoped_authorization_is_an_inference_from_definition_and_exact_matches": True,
        },
        "known_total_amplitude_bridges": {
            "bare_to_MSbar": upstream["convention_bridge"]["bare_to_msbar"],
            "bare_to_MSbar_five_point_tree_coefficient": "-11/(2*epsilon)",
            "bare_to_MSbar_role": "coupling_renormalization_not_field_residue",
            "FDH_to_HV": upstream["convention_bridge"]["fdh_to_hv"],
            "FDH_to_HV_tree_coefficient": "-1/3",
            "FDH_to_HV_role": "total_amplitude_scheme_conversion_not_field_residue",
            "neither_total_shift_is_relabelled_as_delta_Z": True,
        },
        "benchmark_witnesses": {
            "adjacent_BDK_target_sha256": upstream["adjacent_finite_target"][
                "content_hash"
            ],
            "adjacent_certificate_sha256": upstream[
                "adjacent_finite_certificate"
            ]["content_hash"],
            "adjacent_scheme": "FDH",
            "adjacent_renormalization": "MSbar",
            "adjacent_quadruple_absolute_error": upstream[
                "adjacent_finite_certificate"
            ]["payload"]["post_freeze_target_comparison"][
                "quadruple_absolute_error"
            ],
            "adjacent_quadruple_absolute_error_limit": upstream[
                "adjacent_finite_certificate"
            ]["payload"]["post_freeze_target_comparison"][
                "quadruple_absolute_error_limit"
            ],
            "nonadjacent_certificate_sha256": upstream["finite_certificate"][
                "content_hash"
            ],
            "nonadjacent_FDH_quadruple_absolute_error": upstream[
                "finite_certificate"
            ]["payload"]["finite_benchmark"]["schemes"]["FDH"][
                "quadruple_absolute_error"
            ],
            "nonadjacent_HV_quadruple_absolute_error": upstream[
                "finite_certificate"
            ]["payload"]["finite_benchmark"]["schemes"]["HV"][
                "quadruple_absolute_error"
            ],
            "nonadjacent_quadruple_absolute_error_limit": upstream[
                "finite_certificate"
            ]["payload"]["finite_benchmark"]["schemes"]["FDH"][
                "quadruple_absolute_error_limit"
            ],
            "nonadjacent_FDH_to_HV_residual": upstream["finite_certificate"][
                "payload"
            ]["finite_benchmark"]["FDH_to_HV_bridge"]["residual"],
            "ten_point_pole_certificate_sha256": upstream["mhv_certificate"][
                "content_hash"
            ],
        },
        "external_self_energy_called_scaleless_zero": False,
        "UV_IR_split_or_gauge_value_guessed": False,
    }
    upstream_hashes = [
        upstream[key]["content_hash"]
        for key in (
            "primary",
            "lsz_certificate",
            "mhv_input",
            "mhv_certificate",
            "adjacent_finite_target",
            "adjacent_finite_certificate",
            "bubble_certificate",
            "finite_certificate",
            "residual_certificate",
            "residual_clean",
        )
    ]
    artifact = make_artifact(
        artifact_type=EVIDENCE_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=upstream_hashes,
    )
    return artifact, upstream


def _build_authorization(
    spec: Mapping[str, Any], evidence: Mapping[str, Any], spec_hash: str
) -> dict[str, Any]:
    missing = list(spec["minimal_missing_input_contract"]["required_fields"])
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": STATUS,
        "evidence_audit_sha256": evidence["content_hash"],
        "authorization": {
            "scope": SCOPED_AUTHORIZATION,
            "status": STATUS,
            "basis": "scoped_inference_from_Runkel_amplitude_definition_and_exact_BDK_comparisons",
            "Runkel_eq35_eq38_amputated_graph_definition_consumed": True,
            "adjacent_and_nonadjacent_BDK_normalizations_match": True,
            "adjacent_and_nonadjacent_finite_BDK_comparisons_pass": True,
            "ten_point_pole_and_total_scheme_bridge_comparisons_pass": True,
            "additional_numeric_delta_Z_must_be_appended": False,
            "additional_numeric_delta_Z_is_authorized": False,
        },
        "observable_treatment": {
            "graph_object": "31_regular_LSZ_amputated_graphs",
            "external_line_self_energy_graph_count_omitted_by_P_LSZ": 25,
            "abstract_LSZ_identity_places_field_term_after_graph_projection": True,
            "scoped_BDK_action_appends_external_field_term": False,
            "one_loop_identity": LSZ_ONE_LOOP_IDENTITY,
            "five_identical_external_gluon_form": "A_MHV_physical^(1)=A_31graph^(1)+(5/2)*delta_Z_g*A_tree^(0)",
            "renormalized_amputated_BDK_convention_action": "use_A_31graph_after_frozen_coupling_and_FDH_HV_bridges_without_an_additional_delta_Z_term",
            "delta_Z_g_numeric_value": None,
            "delta_Z_g_UV_part": None,
            "delta_Z_g_IR_part": None,
        },
        "explicit_delta_Z_decomposition_blocker": {
            "status": DELTA_Z_BLOCKER_STATUS,
            "known_compatible_Yang_Mills_delta_Z_coefficient_count": 0,
            "unknown_field_residue_components": [
                "delta_Z_g_UV",
                "delta_Z_g_IR",
                "delta_Z_g_finite_scheme",
            ],
            "coupling_MSbar_shift_is_separately_assigned": True,
            "total_FDH_HV_shift_has_no_frozen_field_vertex_coupling_decomposition": True,
            "massless_self_energy_net_zero_is_UV_IR_cancellation_not_a_zero_certificate": True,
            "delta_Z_g_not_uniquely_identifiable": True,
        },
        "minimal_missing_input_fields": missing,
        "minimal_missing_input_fields_sha256": canonical_json_hash(missing),
        "all_minimal_missing_inputs_present": False,
        "resolution_rule": spec["minimal_missing_input_contract"]["resolution_rule"],
        "residual_direction_boundary": {
            "projection_certificate_sha256": spec["upstream_residual_projection"][
                "certificate_sha256"
            ],
            "helicity_independent_residual_direction_projection_complete": True,
            "delta_Z_term_cancels_between_numerator_representatives": True,
            "explicit_decomposition_blocker_does_not_reopen_residual_direction_zero_tree_work": True,
        },
        "claim_boundary": {
            "scoped_MHV_amputated_observable_authorized": True,
            "additional_numeric_delta_Z_required_or_authorized": False,
            "explicit_MHV_external_field_delta_Z_decomposition_complete": False,
            "general_scheme_MHV_physical_amplitude_authorized": False,
            "external_self_energy_called_scaleless_zero": False,
            "UV_IR_split_guessed": False,
            "gauge_or_scheme_guessed": False,
            "total_amplitude_scheme_shift_relabelled_as_delta_Z": False,
        },
        "release_blocker": {
            "status": OFFLINE_RELEASE_STATUS,
            "offline_primary_source_cache_bundled": False,
            "offline_self_contained_release": False,
            "formal_promotion_authorized": False,
        },
    }
    return make_artifact(
        artifact_type=AUTHORIZATION_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[evidence["content_hash"]],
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
                raise MHVExternalFieldDeltaZBridgeError(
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


def build_mhv_external_field_delta_z_bridge(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    source_root: str | Path = DEFAULT_SOURCE_ROOT,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    evidence, _upstream = _build_evidence(spec, Path(source_root), spec_hash)
    authorization = _build_authorization(spec, evidence, spec_hash)
    root = Path(artifact_root)
    _store(root, evidence)
    _store(root, authorization)
    return {
        "ok": True,
        "status": STATUS,
        "spec_sha256": spec_hash,
        "evidence_audit_sha256": evidence["content_hash"],
        "authorization_sha256": authorization["content_hash"],
        "retrieved_pdf_count": 5,
        "offline_primary_source_cache_bundled": False,
        "offline_self_contained_release": False,
        "formal_CAS_promotion_authorized": False,
    }


def replay_mhv_external_field_delta_z_bridge(
    authorization_sha256: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    source_root: str | Path = DEFAULT_SOURCE_ROOT,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    _require_hash(authorization_sha256, "authorization_sha256")
    spec = load_stage_spec(spec_path)
    spec_hash = stage_spec_hash(spec)
    evidence, _upstream = _build_evidence(spec, Path(source_root), spec_hash)
    authorization = _build_authorization(spec, evidence, spec_hash)
    if authorization["content_hash"] != authorization_sha256:
        raise MHVExternalFieldDeltaZBridgeError(
            "requested authorization differs from live regeneration"
        )
    root = Path(artifact_root)
    for artifact in (evidence, authorization):
        existing = _read_typed(
            root / artifact["artifact_type"] / f"{artifact['content_hash']}.json",
            artifact["artifact_type"],
            artifact["content_hash"],
            spec_hash,
        )
        if canonical_json_bytes(existing) != canonical_json_bytes(dict(artifact)):
            raise MHVExternalFieldDeltaZBridgeError(
                "strict authorization replay differs from live regeneration"
            )
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": STATUS,
            "authorization_sha256": authorization_sha256,
            "all_five_PDF_hashes_and_text_commitments_live_replayed": True,
            "all_frozen_LSZ_MHV_and_residual_boundaries_live_replayed": True,
            "delta_Z_formula_or_UV_IR_split_injected": False,
            "scoped_MHV_amputated_observable_authorized": True,
            "additional_numeric_delta_Z_required_or_authorized": False,
            "explicit_delta_Z_decomposition_complete": False,
            "offline_primary_source_cache_bundled": False,
            "offline_self_contained_release": False,
        },
        upstream_hashes=[evidence["content_hash"], authorization_sha256],
    )
    _store(root, clean)
    return {
        "ok": True,
        "status": STATUS,
        "spec_sha256": spec_hash,
        "authorization_sha256": authorization_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "offline_primary_source_cache_bundled": False,
        "offline_self_contained_release": False,
        "formal_CAS_promotion_authorized": False,
    }


__all__ = [
    "AUTHORIZATION_TYPE",
    "CLEAN_REPLAY_TYPE",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SOURCE_ROOT",
    "DEFAULT_SPEC_PATH",
    "EVIDENCE_TYPE",
    "MHVExternalFieldDeltaZBridgeError",
    "OFFLINE_RELEASE_STATUS",
    "STATUS",
    "build_mhv_external_field_delta_z_bridge",
    "load_stage_spec",
    "primary_source_fetch_commands",
    "replay_mhv_external_field_delta_z_bridge",
    "stage_spec_hash",
    "validate_stage_spec",
]
