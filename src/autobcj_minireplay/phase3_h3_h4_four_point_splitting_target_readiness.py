"""Target-unread readiness for H3/H4 soft and adjacent factorization.

This stage freezes the exact obligations that a future four-point and
one-loop splitting target adapter must satisfy.  It is deliberately not that
adapter: no benchmark formula, target value, external paper payload, or H3/H4
candidate amplitude is imported or evaluated here.

The production StageSpec remains blocked.  The only write helpers in this
module are authorization-gated root-last primitives used by tests with a
temporary directory.  A future scientific adapter must remain a separate
post-freeze module and may only expose a content-addressed envelope after the
prediction has already been frozen.
"""

from __future__ import annotations

import ast
from collections import OrderedDict
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter, time_ns
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import canonical_json_hash, make_artifact, read_artifact, verify_artifact


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_four_point_splitting_target_readiness_5pt.yaml"
)
STAGE_ID = "5pt-phase3-h3-h4-four-point-splitting-target-readiness-v1"
READINESS_STATUS = (
    "PHASE3_H3_H4_FOUR_POINT_SPLITTING_TARGET_CONTRACT_VERIFIED_BLOCKED"
)
BLOCKER_STATUS = (
    "BLOCKED_ON_POSTFREEZE_TARGET_FUNCTIONAL_LIMIT_BRANCH_AND_CANDIDATE"
)
SYNTHETIC_ACCEPTED_STATUS = (
    "SYNTHETIC_POSTFREEZE_ENVELOPE_ACCEPTED_NO_SCIENTIFIC_CLAIM"
)

PROFILE_HELICITIES: OrderedDict[str, tuple[int, ...]] = OrderedDict(
    (
        ("H3_positive", (-1, -1, 1, 1, 1)),
        ("H3_parity_swap", (-1, -1, 1, 1, 1)),
        ("H4_positive", (-1, 1, -1, 1, 1)),
        ("H4_parity_swap", (-1, 1, -1, 1, 1)),
    )
)
ADJACENT_FACTORS: OrderedDict[str, tuple[int, int, str]] = OrderedDict(
    (
        ("f05", (0, 1, "s12")),
        ("f11", (1, 2, "s23")),
        ("f16", (2, 3, "s34")),
        ("f18", (3, 4, "s45")),
        ("f19", (4, 0, "s51")),
    )
)
EPSILON_ORDERS = (-2, -1, 0)
RHO = Fraction(2)
Z_FRACTION = Fraction(1, 5)
PRIMARY_PDF_SHA256S = (
    "225feb116b6a3f892737bed95e58acbe62ba85caf5c102fb9bbfae0b775d1338",
    "5c56c38fbf721f0e320c8ab0d7b5a5e5f1ed3caa5a64a7dea8545c50cffdae03",
    "2aa4f4d721b079afec9b9b9d0480731946cbe71932685a1cd92643fa619ab11d",
    "2877cd6547aed22228d44e6701a2505802ef6bcf0431e4ad35d782e186fbffc5",
)

FUTURE_TARGET_MODULE = (
    "autobcj_minireplay.phase3_h3_h4_four_point_splitting_postfreeze_target"
)
FUTURE_TARGET_PATH = (
    "src/autobcj_minireplay/phase3_h3_h4_four_point_splitting_postfreeze_target.py"
)
FORBIDDEN_TARGET_MODULES = (
    FUTURE_TARGET_MODULE,
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.mhv_universal_pole_target",
)
FORMAL_TYPES = (
    "Phase3H3H4FactorizationTargetContract",
    "Phase3H3H4FactorizationTargetReadiness",
    "Phase3H3H4FactorizationTargetReadinessCleanReplay",
)


class Phase3H3H4FactorizationTargetReadinessError(RuntimeError):
    """A source pin, scientific boundary, or replay invariant changed."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """YAML loader that rejects duplicate keys at every mapping depth."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise Phase3H3H4FactorizationTargetReadinessError(
                f"duplicate StageSpec YAML key rejected: {key!r}"
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _exact_keys(
    value: Any, expected: Sequence[str], label: str
) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4FactorizationTargetReadinessError(
            f"{label} keys changed"
        )
    return value


def _fraction_text(value: Fraction) -> str:
    return (
        str(value.numerator)
        if value.denominator == 1
        else f"{value.numerator}/{value.denominator}"
    )


def _load_unique_yaml(path: Path) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H3H4FactorizationTargetReadinessError(
            f"cannot load unique-key StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "StageSpec must be a mapping"
        )
    return value


def _validate_source_pins(pins: Mapping[str, Any]) -> None:
    expected = (
        "module_path",
        "module_sha256",
        "script_path",
        "script_sha256",
        "test_path",
        "test_sha256",
        "documentation_path",
        "documentation_sha256",
        "artifact_dag_path",
        "artifact_dag_sha256",
        "conventions_path",
        "conventions_raw_sha256",
        "kinematics_spec_path",
        "kinematics_spec_raw_sha256",
        "kinematics_module_path",
        "kinematics_module_sha256",
        "kinematics_certificate_path",
        "kinematics_certificate_file_sha256",
        "kinematics_bundle_path",
        "kinematics_bundle_file_sha256",
        "functional_residue_spec_path",
        "functional_residue_spec_raw_sha256",
        "functional_residue_module_path",
        "functional_residue_module_sha256",
        "forbidden_target_modules",
    )
    pins = _exact_keys(pins, expected, "source pins")
    if pins["forbidden_target_modules"] != list(FORBIDDEN_TARGET_MODULES):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "target import denylist changed"
        )
    pairs = (
        ("module_path", "module_sha256"),
        ("script_path", "script_sha256"),
        ("test_path", "test_sha256"),
        ("documentation_path", "documentation_sha256"),
        ("artifact_dag_path", "artifact_dag_sha256"),
        ("conventions_path", "conventions_raw_sha256"),
        ("kinematics_spec_path", "kinematics_spec_raw_sha256"),
        ("kinematics_module_path", "kinematics_module_sha256"),
        ("kinematics_certificate_path", "kinematics_certificate_file_sha256"),
        ("kinematics_bundle_path", "kinematics_bundle_file_sha256"),
        ("functional_residue_spec_path", "functional_residue_spec_raw_sha256"),
        ("functional_residue_module_path", "functional_residue_module_sha256"),
    )
    for path_key, hash_key in pairs:
        path = (ROOT / str(pins[path_key])).resolve(strict=True)
        expected_hash = pins[hash_key]
        if expected_hash != "DRAFT" and (
            not _is_sha256(expected_hash) or _sha256_file(path) != expected_hash
        ):
            raise Phase3H3H4FactorizationTargetReadinessError(
                f"source pin changed: {path_key}"
            )


def _validate_primary_sources(rows: Any) -> None:
    if not isinstance(rows, list) or [row.get("source_id") for row in rows] != [
        "bern-dixon-dunbar-kosower-collinear-9403226",
        "all-epsilon-soft-splitting-9810409",
        "independent-splitting-9903515",
        "four-point-one-minus-0810.2964",
    ]:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "primary source order changed"
        )
    if [row.get("pdf_sha256") for row in rows] != list(PRIMARY_PDF_SHA256S):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "primary PDF hash order changed"
        )
    for row in rows:
        source = _exact_keys(
            row,
            (
                "source_id",
                "title",
                "arxiv",
                "version",
                "pdf_url",
                "pdf_sha256",
                "equation_refs",
                "role",
                "local_cache_path",
                "local_cache_required_for_this_readiness",
            ),
            "primary source",
        )
        if (
            not str(source["pdf_url"]).startswith("https://arxiv.org/pdf/")
            or not _is_sha256(source["pdf_sha256"])
            or not isinstance(source["equation_refs"], list)
            or not source["equation_refs"]
            or source["local_cache_path"] is not None
            or source["local_cache_required_for_this_readiness"] is not False
        ):
            raise Phase3H3H4FactorizationTargetReadinessError(
                "primary PDF pin contract changed"
            )


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "primary_sources",
            "read_boundary",
            "registered_upstreams",
            "helicity_channel_contract",
            "soft_contract",
            "normalization_scheme_contract",
            "epsilon_limit_branch_contract",
            "postfreeze_target_contract",
            "formal_protocol",
            "registration",
            "claim_boundary",
        ),
        "top-level StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") != READINESS_STATUS
        or spec.get("scope")
        != "target_unread_freeze_first_H3_H4_factorization_readiness_only"
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "StageSpec identity changed"
        )
    _validate_source_pins(spec["source_pins"])
    _validate_primary_sources(spec["primary_sources"])

    if spec["read_boundary"] != {
        "external_target_module_imported": False,
        "external_target_value_or_artifact_read": False,
        "primary_pdf_opened_by_readiness": False,
        "candidate_amplitude_evaluated": False,
        "master_integral_evaluated": False,
        "formal_artifact_written_by_inspection": False,
        "upstream_artifacts_read_only": True,
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "target-unread boundary changed"
        )

    upstream = spec["registered_upstreams"]
    if upstream != {
        "kinematics_certificate_content_sha256": "a04781058cee0be42f4ec928b8cefa22f6640df1364d0ecb06ff5744f1d02df7",
        "kinematics_bundle_content_sha256": "7acfdf926ff02a9ca372228ffaf980dee8e19bcb0a0a2056b020c07588d7d5a6",
        "kinematics_family_count": 15,
        "kinematics_sample_count": 225,
        "one_loop_factorization_verified_upstream": False,
        "functional_residue_stage_id": "5pt-phase3-h3-h4-functional-affine-u-residue-spurious-v1",
        "functional_candidate_complete": False,
        "adjacent_factorization_gate_executed": False,
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "registered upstream contract changed"
        )

    channel = spec["helicity_channel_contract"]
    if channel != {
        "profiles": [
            {"profile_id": key, "helicities": list(value)}
            for key, value in PROFILE_HELICITIES.items()
        ],
        "adjacent_factor_order": list(ADJACENT_FACTORS),
        "branch": "angle_bracket_zero_with_square_bracket_fixed",
        "rho": "2",
        "z": "1/5",
        "one_minus_z": "4/5",
        "sqrt_z_one_minus_z_root_free": "2/5",
        "obligation_count": 20,
        "expected_nonzero_MHV_parent_count": 18,
        "expected_helicity_forced_zero_count": 2,
        "helicity_forced_zero_ids": [
            "H3_positive::f05",
            "H3_parity_swap::f05",
        ],
        "obligations": adjacent_obligation_audit()["records"],
        "full_subleading_collinear_target_requires_A4_one_minus": True,
        "leading_adjacent_residue_requires_A4_one_minus": False,
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "helicity channel contract changed"
        )

    if spec["soft_contract"] != {
        "family_branch": "holomorphic_lambda_soft",
        "obligation_count": 20,
        "positive_helicity_tau_minus_2_count": 12,
        "negative_helicity_current_branch_count": 8,
        "negative_helicity_required_family": "anti_holomorphic_tilde_lambda_soft",
        "negative_helicity_required_family_present": False,
        "obligations": soft_obligation_audit()["records"],
        "full_soft_gate_complete": False,
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "soft contract changed"
        )

    if spec["normalization_scheme_contract"] != {
        "amplitude_object": "global_i_stripped_leading_color_partial_amplitude",
        "loop_prefactor": "cGamma",
        "pure_YM_b0": "11/3",
        "A_n_bare_to_MSbar": "A_n_MSbar=A_n_bare-((n-2)/2)*(b0/epsilon)*cGamma*A_n_tree",
        "Split_bare_to_MSbar": "Split1_MSbar=Split1_bare-(b0/(2*epsilon))*cGamma*Split0",
        "Soft_bare_to_MSbar": "Soft1_MSbar=Soft1_bare-(b0/(2*epsilon))*cGamma*Soft0",
        "FDH_delta_R": 0,
        "HV_delta_R": 1,
        "FDH_to_HV_amplitude": "A_n_HV=A_n_FDH-(1/3)*cGamma*A_n_tree",
        "FDH_HV_split_soft_shift_through_epsilon0": "cancels_between_n_and_n_minus_1",
        "scheme_profiles": ["FDH", "HV"],
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "normalization/scheme contract changed"
        )

    if spec["epsilon_limit_branch_contract"] != {
        "epsilon_orders": [-2, -1, 0],
        "operation_order": "expand_epsilon_first_then_take_tau_to_zero_plus",
        "limit_coordinate": "tau_to_zero_plus",
        "residue_conversion": "lim_sab_A5_equals_sab_at_tau1_times_lim_tau_A5",
        "log_coordinate": "L_tau=principal_Log(tau)",
        "invariant_log_rule": "Log((-s_ab(tau)-i0)/mu_R^2)=L_tau+Log((-s_ab(1)-i0)/mu_R^2)",
        "feynman_prescription": "+i0",
        "branch_path_certificate_present": False,
        "finite_fields_validate_logs": False,
        "leading_log_polynomial_compared": True,
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "epsilon/limit/branch contract changed"
        )

    postfreeze = spec["postfreeze_target_contract"]
    if postfreeze != {
        "future_adapter_module": FUTURE_TARGET_MODULE,
        "future_adapter_path": FUTURE_TARGET_PATH,
        "future_adapter_present": False,
        "adapter_import_before_prediction_freeze": "forbidden",
        "target_value_embedded_in_readiness": False,
        "prediction_artifact_required": True,
        "prediction_root_last_required": True,
        "target_envelope_content_addressed_required": True,
        "primary_formula_transcription_complete": False,
        "scientific_target_evaluated": False,
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "post-freeze target boundary changed"
        )

    if spec["formal_protocol"] != {
        "artifact_types_root_last": list(FORMAL_TYPES),
        "build_prefix_length": 2,
        "clean_replay_appends_terminal_root": True,
        "create_once": True,
        "fresh_no_store_replay_before_clean": True,
        "production_formal_write_authorized": False,
        "synthetic_tests_may_write_tmp_only": True,
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "formal protocol changed"
        )

    if spec["registration"] != {
        "registration_state": "DRAFT_BLOCKED_READINESS",
        "no_store_registration_authorized": False,
        "registered_no_store_success_root_sha256": "UNREGISTERED",
        "formal_promotion_authorized": False,
        "formal_artifact_root": "FORBIDDEN_DRAFT",
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "registration boundary changed"
        )

    if spec["claim_boundary"] != {
        "status": READINESS_STATUS,
        "exact_contract_complete": True,
        "adjacent_obligation_inventory_complete": True,
        "soft_obligation_inventory_complete": True,
        "rho_z_projective_parent_contract_complete": True,
        "scheme_epsilon_limit_contract_complete": True,
        "primary_source_formula_availability_audited": True,
        "primary_target_transcription_complete": False,
        "branch_path_certificate_present": False,
        "functional_limit_family_bound_to_H3_H4_chart": False,
        "full_functional_candidate_present": False,
        "adjacent_factorization_gate_executed": False,
        "full_soft_gate_executed": False,
        "external_target_read": False,
        "scientific_factorization_theorem": False,
    }:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "claim boundary changed"
        )


def load_spec(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str]:
    spec = _load_unique_yaml(spec_path)
    _validate_spec(spec)
    return spec, _sha256_file(spec_path)


def _audit_static_imports(paths: Sequence[Path]) -> dict[str, Any]:
    records = []
    imported_modules: list[str] = []
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append(("." * node.level) + (node.module or ""))
        imports = sorted(imports)
        records.append({"path": str(path.relative_to(ROOT)), "imports": imports})
        imported_modules.extend(imports)
    forbidden = []
    for imported in imported_modules:
        normalized = imported.lstrip(".")
        for target in FORBIDDEN_TARGET_MODULES:
            if normalized == target or normalized.endswith(target.rsplit(".", 1)[-1]):
                forbidden.append(imported)
    if forbidden:
        raise Phase3H3H4FactorizationTargetReadinessError(
            f"target import present before prediction freeze: {sorted(set(forbidden))}"
        )
    return {
        "audited_module_count": len(records),
        "records": records,
        "forbidden_static_imports": [],
    }


def primary_source_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    records = []
    for source in spec["primary_sources"]:
        records.append(
            {
                "source_id": source["source_id"],
                "arxiv": source["arxiv"],
                "version": source["version"],
                "pdf_url": source["pdf_url"],
                "pdf_sha256": source["pdf_sha256"],
                "equation_refs": list(source["equation_refs"]),
                "role": source["role"],
                "local_pdf_read": False,
                "formula_transcribed_into_readiness": False,
            }
        )
    core = {
        "source_count": len(records),
        "records": records,
        "all_sources_are_primary_arxiv_papers": True,
        "all_pdf_hashes_pinned": True,
        "local_pdf_or_network_read_by_readiness": False,
        "formula_availability_audited_not_transcribed": True,
    }
    return {**core, "primary_source_root_sha256": canonical_json_hash(core)}


def registered_upstream_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    pins = spec["source_pins"]
    contract = spec["registered_upstreams"]
    certificate = read_artifact(
        ROOT / pins["kinematics_certificate_path"],
        expected_content_hash=contract["kinematics_certificate_content_sha256"],
    )
    bundle = read_artifact(
        ROOT / pins["kinematics_bundle_path"],
        expected_content_hash=contract["kinematics_bundle_content_sha256"],
    )
    payload = certificate["payload"]
    bundle_payload = bundle["payload"]
    if (
        certificate["artifact_type"] != "KinematicsFamilyCertificate"
        or payload.get("family_count") != 15
        or payload.get("sample_count") != 225
        or payload.get("claim_boundary", {}).get("one_loop_collinear_factorization_verified")
        is not False
        or payload.get("claim_boundary", {}).get("one_loop_soft_factorization_verified")
        is not False
        or bundle["artifact_type"] != "artifact_bundle_manifest"
        or bundle_payload.get("root_hashes")
        != [contract["kinematics_certificate_content_sha256"]]
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "live kinematics certificate boundary changed"
        )
    core = {
        "kinematics_certificate_content_sha256": certificate["content_hash"],
        "kinematics_bundle_content_sha256": bundle["content_hash"],
        "family_count": payload["family_count"],
        "sample_count": payload["sample_count"],
        "exact_limit_geometry_verified": True,
        "one_loop_collinear_factorization_verified": False,
        "one_loop_soft_factorization_verified": False,
        "functional_candidate_complete": False,
        "adjacent_factorization_gate_executed": False,
    }
    return {**core, "registered_upstream_root_sha256": canonical_json_hash(core)}


def projective_parent_audit() -> dict[str, Any]:
    # At the endpoint lambda_b=rho*lambda_a.  The root-free parent choice
    # lambda_P=lambda_a, tilde_lambda_P=tilde_a+rho*tilde_b gives P=a+b.
    la0, la1 = 2, 3
    ta0, ta1 = 5, 7
    tb0, tb1 = 11, 13
    lb0, lb1 = int(RHO) * la0, int(RHO) * la1
    momentum_a = (la0 * ta0, la0 * ta1, la1 * ta0, la1 * ta1)
    momentum_b = (lb0 * tb0, lb0 * tb1, lb1 * tb0, lb1 * tb1)
    parent_tilde = (ta0 + int(RHO) * tb0, ta1 + int(RHO) * tb1)
    momentum_parent = (
        la0 * parent_tilde[0],
        la0 * parent_tilde[1],
        la1 * parent_tilde[0],
        la1 * parent_tilde[1],
    )
    residual = [
        momentum_parent[index] - momentum_a[index] - momentum_b[index]
        for index in range(4)
    ]
    z = Fraction(1, 1 + int(RHO) ** 2)
    one_minus_z = 1 - z
    root_free_sqrt_product = Fraction(int(RHO), 1 + int(RHO) ** 2)
    if (
        any(residual)
        or z != Z_FRACTION
        or one_minus_z != Fraction(4, 5)
        or root_free_sqrt_product != Fraction(2, 5)
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "projective parent identity changed"
        )
    core = {
        "rho": _fraction_text(RHO),
        "z": _fraction_text(z),
        "one_minus_z": _fraction_text(one_minus_z),
        "sqrt_z_one_minus_z_root_free": _fraction_text(root_free_sqrt_product),
        "parent_choice": "lambda_P=lambda_a;tilde_lambda_P=tilde_a+rho*tilde_lambda_b",
        "parent_momentum_equals_a_plus_b_residual": residual,
        "standalone_split_without_parent_little_group_normalization_forbidden": True,
        "sqrt5_field_extension_required": False,
    }
    return {**core, "projective_parent_root_sha256": canonical_json_hash(core)}


def _angle_branch_leading_parent(child: tuple[int, int]) -> int | None:
    if child == (-1, -1):
        return None
    if child == (1, 1):
        return 1
    return -1


def adjacent_obligation_audit() -> dict[str, Any]:
    records = []
    for profile_id, helicities in PROFILE_HELICITIES.items():
        for factor_id, (left, right, invariant) in ADJACENT_FACTORS.items():
            child = (helicities[left], helicities[right])
            parent = _angle_branch_leading_parent(child)
            outside_negative_count = sum(
                helicity == -1
                for index, helicity in enumerate(helicities)
                if index not in {left, right}
            )
            hard_negative_count = (
                None
                if parent is None
                else outside_negative_count + int(parent == -1)
            )
            expected_kind = (
                "HELICITY_FORCED_ZERO_AT_TAU_MINUS_1"
                if parent is None
                else "NONZERO_MHV_PARENT_TARGET"
            )
            if parent is not None and hard_negative_count != 2:
                raise Phase3H3H4FactorizationTargetReadinessError(
                    "leading angle-branch parent is not MHV"
                )
            records.append(
                {
                    "obligation_id": f"{profile_id}::{factor_id}",
                    "profile_id": profile_id,
                    "factor_id": factor_id,
                    "invariant": invariant,
                    "ordered_pair": [left + 1, right + 1],
                    "child_helicities": list(child),
                    "leading_parent_helicity": parent,
                    "hard_A4_negative_helicity_count": hard_negative_count,
                    "expected_leading_target_kind": expected_kind,
                    "epsilon_orders": list(EPSILON_ORDERS),
                    "compare_leading_log_polynomial": True,
                }
            )
    zero_ids = [
        record["obligation_id"]
        for record in records
        if record["expected_leading_target_kind"]
        == "HELICITY_FORCED_ZERO_AT_TAU_MINUS_1"
    ]
    nonzero_count = sum(
        record["expected_leading_target_kind"] == "NONZERO_MHV_PARENT_TARGET"
        for record in records
    )
    if (
        len(records) != 20
        or nonzero_count != 18
        or zero_ids != ["H3_positive::f05", "H3_parity_swap::f05"]
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "adjacent obligation inventory changed"
        )
    core = {
        "obligation_count": len(records),
        "nonzero_MHV_parent_target_count": nonzero_count,
        "helicity_forced_zero_count": len(zero_ids),
        "helicity_forced_zero_ids": zero_ids,
        "records": records,
        "residue_normalization": "lim_sab_A5_equals_sab_at_tau1_times_lim_tau_A5",
        "A4_one_minus_required_for_leading_residue": False,
        "A4_one_minus_required_for_full_subleading_collinear_theorem": True,
    }
    return {**core, "adjacent_obligation_root_sha256": canonical_json_hash(core)}


def soft_obligation_audit() -> dict[str, Any]:
    records = []
    for profile_id, helicities in PROFILE_HELICITIES.items():
        for leg, helicity in enumerate(helicities, start=1):
            covered = helicity == 1
            records.append(
                {
                    "obligation_id": f"{profile_id}::soft_leg_{leg}",
                    "profile_id": profile_id,
                    "soft_leg": leg,
                    "helicity": helicity,
                    "current_family_branch": "holomorphic_lambda_soft",
                    "expected_tau_minus_2_nonzero": covered,
                    "required_family": (
                        "holomorphic_lambda_soft"
                        if covered
                        else "anti_holomorphic_tilde_lambda_soft"
                    ),
                    "required_family_present": covered,
                }
            )
    covered_count = sum(row["expected_tau_minus_2_nonzero"] for row in records)
    missing_count = len(records) - covered_count
    if len(records) != 20 or covered_count != 12 or missing_count != 8:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "soft obligation inventory changed"
        )
    core = {
        "obligation_count": len(records),
        "positive_helicity_tau_minus_2_count": covered_count,
        "negative_helicity_missing_anti_holomorphic_count": missing_count,
        "records": records,
        "full_soft_gate_complete": False,
    }
    return {**core, "soft_obligation_root_sha256": canonical_json_hash(core)}


def normalization_scheme_audit() -> dict[str, Any]:
    b0 = Fraction(11, 3)
    five_counterterm = Fraction(5 - 2, 2) * b0
    four_counterterm = Fraction(4 - 2, 2) * b0
    split_counterterm = five_counterterm - four_counterterm
    if (
        five_counterterm != Fraction(11, 2)
        or four_counterterm != Fraction(11, 3)
        or split_counterterm != Fraction(11, 6)
        or split_counterterm != b0 / 2
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "MSbar counterterm composition changed"
        )
    core = {
        "pure_YM_b0": _fraction_text(b0),
        "A5_counterterm_coefficient": _fraction_text(five_counterterm),
        "A4_counterterm_coefficient": _fraction_text(four_counterterm),
        "Split_and_Soft_counterterm_coefficient": _fraction_text(split_counterterm),
        "Split1_MSbar": "Split1_bare-(11/(6*epsilon))*cGamma*Split0",
        "Soft1_MSbar": "Soft1_bare-(11/(6*epsilon))*cGamma*Soft0",
        "FDH_delta_R": 0,
        "HV_delta_R": 1,
        "FDH_to_HV_n_independent_shift_cancels_in_factorization": True,
        "epsilon_orders": list(EPSILON_ORDERS),
    }
    return {**core, "normalization_scheme_root_sha256": canonical_json_hash(core)}


def branch_readiness_audit() -> dict[str, Any]:
    core = {
        "operation_order": "expand_epsilon_first_then_take_tau_to_zero_plus",
        "tau_direction": "positive_real",
        "log_coordinate": "principal_Log_tau",
        "feynman_prescription": "+i0",
        "invariant_log_decomposition": "Log((-s_ab(tau)-i0)/mu_R^2)=Log(tau)+Log((-s_ab(1)-i0)/mu_R^2)",
        "finite_field_log_validation_forbidden": True,
        "branch_path_certificate_present": False,
        "branch_gate_complete": False,
    }
    return {**core, "branch_readiness_root_sha256": canonical_json_hash(core)}


def _obligation_ids() -> list[str]:
    return [
        f"{profile_id}::{factor_id}"
        for profile_id in PROFILE_HELICITIES
        for factor_id in ADJACENT_FACTORS
    ]


def validate_postfreeze_adapter_envelope(
    *,
    frozen_prediction: Mapping[str, Any] | None,
    target_envelope: Mapping[str, Any] | None,
    synthetic_only: bool,
) -> dict[str, Any]:
    """Validate ordering and coverage without interpreting target values.

    The readiness stage accepts only synthetic envelopes.  A scientific
    envelope remains blocked until the separate adapter exists and this stage
    is explicitly promoted.  This function never imports that adapter.
    """

    if frozen_prediction is None:
        return {
            "status": "BLOCKED_ON_FROZEN_PREDICTION",
            "prediction_frozen": False,
            "target_envelope_read": False,
            "scientific_target_evaluated": False,
        }
    freeze = _exact_keys(
        frozen_prediction,
        (
            "artifact_type",
            "content_hash",
            "root_last",
            "prediction_frozen_before_target_access",
            "target_read_count_before_freeze",
            "adjacent_obligation_ids",
            "epsilon_orders",
        ),
        "frozen prediction",
    )
    if (
        freeze["artifact_type"] != "SyntheticFrozenH3H4FactorizationPrediction"
        or not _is_sha256(freeze["content_hash"])
        or freeze["root_last"] is not True
        or freeze["prediction_frozen_before_target_access"] is not True
        or freeze["target_read_count_before_freeze"] != 0
        or freeze["adjacent_obligation_ids"] != _obligation_ids()
        or freeze["epsilon_orders"] != list(EPSILON_ORDERS)
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "prediction was not frozen before target access"
        )
    if target_envelope is None:
        return {
            "status": "BLOCKED_ON_POSTFREEZE_TARGET_ENVELOPE",
            "prediction_frozen": True,
            "target_envelope_read": False,
            "scientific_target_evaluated": False,
        }
    if not synthetic_only:
        return {
            "status": "BLOCKED_ON_ABSENT_SCIENTIFIC_POSTFREEZE_ADAPTER",
            "prediction_frozen": True,
            "target_envelope_read": False,
            "scientific_target_evaluated": False,
        }
    envelope = _exact_keys(
        target_envelope,
        (
            "content_hash",
            "payload_kind",
            "adapter_id",
            "frozen_prediction_sha256",
            "source_pdf_sha256s",
            "normalization_contract_root_sha256",
            "adjacent_obligation_ids",
            "epsilon_orders",
            "target_values_root_sha256",
            "target_values_embedded_in_readiness",
        ),
        "post-freeze target envelope",
    )
    envelope_core = dict(envelope)
    envelope_content_hash = envelope_core.pop("content_hash")
    if (
        envelope_content_hash != canonical_json_hash(envelope_core)
        or envelope["payload_kind"] != "SYNTHETIC_NEGATIVE_CONTROL"
        or envelope["adapter_id"] != "synthetic-postfreeze-adapter-v1"
        or envelope["frozen_prediction_sha256"] != freeze["content_hash"]
        or envelope["source_pdf_sha256s"] != list(PRIMARY_PDF_SHA256S)
        or not _is_sha256(envelope["normalization_contract_root_sha256"])
        or envelope["adjacent_obligation_ids"] != _obligation_ids()
        or envelope["epsilon_orders"] != list(EPSILON_ORDERS)
        or not _is_sha256(envelope["target_values_root_sha256"])
        or envelope["target_values_embedded_in_readiness"] is not False
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "post-freeze target envelope coverage or commitment changed"
        )
    core = {
        "status": SYNTHETIC_ACCEPTED_STATUS,
        "prediction_frozen": True,
        "target_envelope_read": True,
        "obligation_count": 20,
        "epsilon_orders": list(EPSILON_ORDERS),
        "scientific_target_evaluated": False,
        "scientific_factorization_theorem": False,
    }
    return {**core, "synthetic_envelope_root_sha256": canonical_json_hash(core)}


def _snapshot_paths(paths: Sequence[Path]) -> list[dict[str, Any]]:
    records = []
    for path in sorted(set(path.resolve(strict=True) for path in paths)):
        stat = path.stat()
        try:
            label = str(path.relative_to(ROOT))
        except ValueError:
            label = str(path)
        records.append(
            {
                "path": label,
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "sha256": _sha256_file(path),
            }
        )
    return records


def run_no_store_readiness(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    started = perf_counter()
    spec, raw_spec_hash = load_spec(spec_path)
    pins = spec["source_pins"]
    tracked = [spec_path] + [
        ROOT / pins[key]
        for key in (
            "module_path",
            "script_path",
            "test_path",
            "documentation_path",
            "artifact_dag_path",
            "conventions_path",
            "kinematics_spec_path",
            "kinematics_module_path",
            "kinematics_certificate_path",
            "kinematics_bundle_path",
            "functional_residue_spec_path",
            "functional_residue_module_path",
        )
    ]
    before = _snapshot_paths(tracked)
    loaded_before = [name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules]
    if loaded_before:
        raise Phase3H3H4FactorizationTargetReadinessError(
            f"target module loaded before no-store inspection: {loaded_before}"
        )
    if (ROOT / FUTURE_TARGET_PATH).exists():
        raise Phase3H3H4FactorizationTargetReadinessError(
            "future scientific target adapter appeared before contract promotion"
        )

    import_audit = _audit_static_imports(
        [ROOT / pins["module_path"], ROOT / pins["script_path"]]
    )
    sources = primary_source_audit(spec)
    upstream = registered_upstream_audit(spec)
    parent = projective_parent_audit()
    adjacent = adjacent_obligation_audit()
    soft = soft_obligation_audit()
    normalization = normalization_scheme_audit()
    branch = branch_readiness_audit()
    postfreeze = validate_postfreeze_adapter_envelope(
        frozen_prediction=None,
        target_envelope=None,
        synthetic_only=True,
    )

    after = _snapshot_paths(tracked)
    if before != after:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "no-store input snapshot changed"
        )
    loaded_after = [name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules]
    if loaded_after:
        raise Phase3H3H4FactorizationTargetReadinessError(
            f"target module loaded during no-store inspection: {loaded_after}"
        )
    formal_root = ROOT / "artifacts/phase3-h3-h4-four-point-splitting-target-readiness"
    artifact_count = (
        len([path for path in formal_root.rglob("*") if path.is_file() or path.is_symlink()])
        if formal_root.exists()
        else 0
    )
    if artifact_count:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "forbidden draft formal artifact root is nonempty"
        )

    blockers = [
        "PRIMARY_TARGET_TRANSCRIPTION_NOT_IMPLEMENTED",
        "SCIENTIFIC_POSTFREEZE_TARGET_ADAPTER_ABSENT",
        "FUNCTIONAL_LIMIT_FAMILY_NOT_BOUND_TO_H3_H4_CHART",
        "LIMIT_LOG_BRANCH_PATH_CERTIFICATE_ABSENT",
        "NEGATIVE_HELICITY_ANTI_HOLOMORPHIC_SOFT_FAMILY_ABSENT",
        "FULL_FUNCTIONAL_H3_H4_CANDIDATE_ABSENT",
    ]
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": READINESS_STATUS,
        "scheduler_status": BLOCKER_STATUS,
        "raw_spec_sha256": raw_spec_hash,
        "primary_source_root_sha256": sources["primary_source_root_sha256"],
        "registered_upstream_root_sha256": upstream[
            "registered_upstream_root_sha256"
        ],
        "projective_parent_root_sha256": parent["projective_parent_root_sha256"],
        "adjacent_obligation_root_sha256": adjacent[
            "adjacent_obligation_root_sha256"
        ],
        "soft_obligation_root_sha256": soft["soft_obligation_root_sha256"],
        "normalization_scheme_root_sha256": normalization[
            "normalization_scheme_root_sha256"
        ],
        "branch_readiness_root_sha256": branch["branch_readiness_root_sha256"],
        "postfreeze_boundary_status": postfreeze["status"],
        "blockers": blockers,
        "input_snapshots_sha256": canonical_json_hash(before),
        "input_snapshots_unchanged": True,
        "forbidden_target_modules_loaded": [],
        "external_target_read": False,
        "persistent_artifact_count": 0,
        "formal_artifact_written": False,
        "scientific_factorization_theorem": False,
    }
    return {
        **core,
        "no_store_success_root_sha256": canonical_json_hash(core),
        "sources": sources,
        "upstream": upstream,
        "parent": parent,
        "adjacent": adjacent,
        "soft": soft,
        "normalization": normalization,
        "branch": branch,
        "import_audit": import_audit,
        "wall_seconds": round(perf_counter() - started, 6),
    }


@dataclass(frozen=True)
class FormalAuthorization:
    registered_no_store_success_root_sha256: str
    formal_promotion_authorized: bool


def _formal_artifacts(
    no_store_result: Mapping[str, Any], *, spec_hash: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    root = no_store_result.get("no_store_success_root_sha256")
    if (
        no_store_result.get("status") != READINESS_STATUS
        or no_store_result.get("scheduler_status") != BLOCKER_STATUS
        or not _is_sha256(root)
        or no_store_result.get("persistent_artifact_count") != 0
        or no_store_result.get("formal_artifact_written") is not False
        or no_store_result.get("scientific_factorization_theorem") is not False
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "formal protocol requires a valid blocked no-store result"
        )
    contract = make_artifact(
        artifact_type=FORMAL_TYPES[0],
        spec_hash=spec_hash,
        payload={
            "stage_id": STAGE_ID,
            "no_store_success_root_sha256": root,
            "projective_parent_root_sha256": no_store_result[
                "projective_parent_root_sha256"
            ],
            "adjacent_obligation_root_sha256": no_store_result[
                "adjacent_obligation_root_sha256"
            ],
            "soft_obligation_root_sha256": no_store_result[
                "soft_obligation_root_sha256"
            ],
        },
    )
    readiness = make_artifact(
        artifact_type=FORMAL_TYPES[1],
        spec_hash=spec_hash,
        payload={
            "status": READINESS_STATUS,
            "scheduler_status": BLOCKER_STATUS,
            "no_store_success_root_sha256": root,
            "normalization_scheme_root_sha256": no_store_result[
                "normalization_scheme_root_sha256"
            ],
            "branch_readiness_root_sha256": no_store_result[
                "branch_readiness_root_sha256"
            ],
            "scientific_factorization_theorem": False,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    clean = make_artifact(
        artifact_type=FORMAL_TYPES[2],
        spec_hash=spec_hash,
        payload={
            "contract_sha256": contract["content_hash"],
            "readiness_sha256": readiness["content_hash"],
            "fresh_no_store_success_root_sha256": root,
            "fresh_no_store_replay_before_clean": True,
            "root_last": True,
        },
        upstream_hashes=[contract["content_hash"], readiness["content_hash"]],
    )
    return contract, readiness, clean


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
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


def _create_once(path: Path, artifact: Mapping[str, Any], *, mtime_ns: int) -> None:
    if path.is_symlink() or path.parent.is_symlink():
        raise Phase3H3H4FactorizationTargetReadinessError(
            "formal create-once path is a symlink"
        )
    data = _artifact_bytes(artifact)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise Phase3H3H4FactorizationTargetReadinessError(
                f"formal create-once conflict at {path}"
            )
        return
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}-{time_ns()}")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise Phase3H3H4FactorizationTargetReadinessError(
                    f"formal create-once race conflict at {path}"
                )
        os.utime(path, ns=(mtime_ns, mtime_ns))
    finally:
        temporary.unlink(missing_ok=True)


def _formal_inventory(root: Path) -> list[dict[str, Any]]:
    if not root.exists():
        return []
    records = []
    for path in sorted(root.rglob("*.json")):
        if path.is_symlink():
            raise Phase3H3H4FactorizationTargetReadinessError(
                "formal inventory contains symlink"
            )
        records.append(
            {
                "path": str(path.relative_to(root)),
                "sha256": _sha256_file(path),
                "size": path.stat().st_size,
                "mtime_ns": path.stat().st_mtime_ns,
            }
        )
    return records


def _require_authorization(
    no_store_result: Mapping[str, Any], authorization: FormalAuthorization
) -> None:
    root = no_store_result.get("no_store_success_root_sha256")
    if (
        not authorization.formal_promotion_authorized
        or not _is_sha256(authorization.registered_no_store_success_root_sha256)
        or authorization.registered_no_store_success_root_sha256 != root
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "formal write is not authorized by the registered no-store root"
        )


def write_formal_prefix_root_last(
    root: Path,
    no_store_result: Mapping[str, Any],
    *,
    spec_hash: str,
    authorization: FormalAuthorization,
) -> dict[str, Any]:
    """Write only the two-object prefix; never write CleanReplay here."""

    _require_authorization(no_store_result, authorization)
    artifacts = _formal_artifacts(no_store_result, spec_hash=spec_hash)
    paths = [_artifact_path(root, artifact) for artifact in artifacts]
    existing_paths = [record["path"] for record in _formal_inventory(root)]
    allowed = [
        [],
        [str(paths[0].relative_to(root))],
        [str(path.relative_to(root)) for path in paths[:2]],
    ]
    if existing_paths not in allowed:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "formal root is not a build prefix"
        )
    base_time = time_ns()
    for index, (path, artifact) in enumerate(
        zip(paths[:2], artifacts[:2], strict=True)
    ):
        _create_once(path, artifact, mtime_ns=base_time + index)
    inventory = _formal_inventory(root)
    if [record["path"] for record in inventory] != [
        str(path.relative_to(root)) for path in paths[:2]
    ] or inventory[0]["mtime_ns"] >= inventory[1]["mtime_ns"]:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "formal prefix is not root-last"
        )
    return {
        "prefix_length": 2,
        "contract_sha256": artifacts[0]["content_hash"],
        "readiness_sha256": artifacts[1]["content_hash"],
        "clean_sha256": artifacts[2]["content_hash"],
        "root_last_prefix_verified": True,
    }


def replay_formal_clean_root_last(
    root: Path,
    fresh_no_store_result: Mapping[str, Any],
    *,
    spec_hash: str,
    authorization: FormalAuthorization,
) -> dict[str, Any]:
    """Rebuild the prefix without writes, then append CleanReplay last."""

    _require_authorization(fresh_no_store_result, authorization)
    artifacts = _formal_artifacts(fresh_no_store_result, spec_hash=spec_hash)
    paths = [_artifact_path(root, artifact) for artifact in artifacts]
    before = _formal_inventory(root)
    if [record["path"] for record in before] != [
        str(path.relative_to(root)) for path in paths[:2]
    ]:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "clean replay requires the exact two-object prefix"
        )
    for path, artifact in zip(paths[:2], artifacts[:2], strict=True):
        if path.read_bytes() != _artifact_bytes(artifact):
            raise Phase3H3H4FactorizationTargetReadinessError(
                "fresh zero-write replay differs from prefix"
            )
    if _formal_inventory(root) != before:
        raise Phase3H3H4FactorizationTargetReadinessError(
            "fresh replay wrote before terminal clean"
        )
    clean_mtime = max(record["mtime_ns"] for record in before) + 1
    _create_once(paths[2], artifacts[2], mtime_ns=clean_mtime)
    after = _formal_inventory(root)
    if [record["path"] for record in after] != [
        str(path.relative_to(root)) for path in paths
    ] or not (
        after[0]["mtime_ns"] < after[1]["mtime_ns"] < after[2]["mtime_ns"]
    ):
        raise Phase3H3H4FactorizationTargetReadinessError(
            "terminal clean is not root-last"
        )
    return {
        "artifact_count": 3,
        "clean_sha256": artifacts[2]["content_hash"],
        "fresh_zero_write_replay_verified": True,
        "root_last_order_verified": True,
    }


def synthetic_no_store_result() -> dict[str, Any]:
    """Return a deterministic blocked result for temp-only writer tests."""

    return {
        "status": READINESS_STATUS,
        "scheduler_status": BLOCKER_STATUS,
        "no_store_success_root_sha256": "1" * 64,
        "persistent_artifact_count": 0,
        "formal_artifact_written": False,
        "scientific_factorization_theorem": False,
        "projective_parent_root_sha256": "2" * 64,
        "adjacent_obligation_root_sha256": "3" * 64,
        "soft_obligation_root_sha256": "4" * 64,
        "normalization_scheme_root_sha256": "5" * 64,
        "branch_readiness_root_sha256": "6" * 64,
    }


__all__ = [
    "ADJACENT_FACTORS",
    "BLOCKER_STATUS",
    "DEFAULT_SPEC_PATH",
    "EPSILON_ORDERS",
    "FUTURE_TARGET_MODULE",
    "FUTURE_TARGET_PATH",
    "FormalAuthorization",
    "PRIMARY_PDF_SHA256S",
    "PROFILE_HELICITIES",
    "Phase3H3H4FactorizationTargetReadinessError",
    "READINESS_STATUS",
    "SYNTHETIC_ACCEPTED_STATUS",
    "adjacent_obligation_audit",
    "branch_readiness_audit",
    "load_spec",
    "normalization_scheme_audit",
    "primary_source_audit",
    "projective_parent_audit",
    "registered_upstream_audit",
    "replay_formal_clean_root_last",
    "run_no_store_readiness",
    "soft_obligation_audit",
    "synthetic_no_store_result",
    "validate_postfreeze_adapter_envelope",
    "write_formal_prefix_root_last",
]
