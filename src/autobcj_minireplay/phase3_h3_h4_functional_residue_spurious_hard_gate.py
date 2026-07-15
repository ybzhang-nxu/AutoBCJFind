"""Exact H3/H4 functional-residue and 19-factor spurious-pole hard gate.

The stage consumes the *registered* four-profile full-functional 522-source
stream.  It never regenerates that expensive stream and never imports an
external target module.  The already registered 48-cell post-freeze
comparison is verified as an independent endpoint gate; it is deliberately
not used as evidence for any functional residue.

The exact functional gate works in a localized symbolic basis.  For every
H3/H4 positive/parity profile and every frozen denominator factor it applies
an exact, source-bound basis transformation and then computes valuations and
principal parts carrier by carrier.  ``f04=d-4`` may have a double regulator
pole and the five adjacent color-ordered factors may have simple physical
poles.  ``f01--f03``, the five nonadjacent non-color-ordered factors, and the
five kinematic-reduction candidates must be regular.  Thus "spurious-pole
cancellation" never means deleting physical or dimensional singularities.

The production writer is content addressed, create once, manifest last, and
requires a fresh recomputation with zero prefix writes before appending a
clean root.  A registered public replay is strictly zero write.  In the
checked-in state the upstream four function roots are absent, so every formal
write remains unauthorized.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import sys
from time import perf_counter, time_ns
from typing import Any, Mapping, Sequence

import sympy as sp
import yaml

from . import phase3_h3_h4_functional_affine_u_residue_spurious as readiness
from .artifact_dag import (
    BUNDLE_MANIFEST_TYPE,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h3_h4_functional_residue_spurious_hard_gate_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-h3-h4-functional-residue-spurious-hard-gate"
)

STAGE_ID = "5pt-phase3-h3-h4-functional-residue-spurious-hard-gate-v1"
BLOCKED_STATUS = (
    "PHASE3_H3_H4_FUNCTIONAL_RESIDUE_SPURIOUS_CODE_READY_"
    "BLOCKED_ON_FOUR_FUNCTION_ROOTS"
)
DRAFT_STATUS = "PHASE3_H3_H4_FUNCTIONAL_RESIDUE_SPURIOUS_DRAFT_PENDING_BUILD"
BUILT_STATUS = "PHASE3_H3_H4_FUNCTIONAL_RESIDUE_SPURIOUS_BUILT_REPLAY_PENDING"
PUBLIC_REPLAY_PENDING_STATUS = (
    "PHASE3_H3_H4_FUNCTIONAL_RESIDUE_SPURIOUS_"
    "REGISTERED_PUBLIC_REPLAY_PENDING"
)
REGISTERED_STATUS = "PHASE3_H3_H4_FUNCTIONAL_RESIDUE_SPURIOUS_REGISTERED"

PROFILE_ORDER = (
    "H3_positive",
    "H3_parity_swap",
    "H4_positive",
    "H4_parity_swap",
)
PROFILE_BRANCH_NAMESPACE = {
    "H3_positive": "positive_spinor_sheet_plus_i0",
    "H3_parity_swap": "parity_swap_spinor_sheet_plus_i0",
    "H4_positive": "positive_spinor_sheet_plus_i0",
    "H4_parity_swap": "parity_swap_spinor_sheet_plus_i0",
}

FACTOR_ORDER = tuple(f"f{index:02d}" for index in range(1, 20))
DIMENSION_FACTORS = ("f01", "f02", "f03", "f04")
ADJACENT_FACTORS = ("f05", "f11", "f16", "f18", "f19")
NONADJACENT_FACTORS = ("f06", "f08", "f09", "f12", "f14")
KINEMATIC_REDUCTION_FACTORS = ("f07", "f10", "f13", "f15", "f17")
FACTOR_CLASS = {
    **{factor: "dimension" for factor in DIMENSION_FACTORS},
    **{factor: "adjacent_physical" for factor in ADJACENT_FACTORS},
    **{factor: "nonadjacent_physical" for factor in NONADJACENT_FACTORS},
    **{
        factor: "kinematic_reduction_candidate"
        for factor in KINEMATIC_REDUCTION_FACTORS
    },
}
MAX_POLE_ORDER = {
    **{factor: 0 for factor in ("f01", "f02", "f03")},
    "f04": 2,
    **{factor: 1 for factor in ADJACENT_FACTORS},
    **{factor: 0 for factor in NONADJACENT_FACTORS},
    **{factor: 0 for factor in KINEMATIC_REDUCTION_FACTORS},
}

CONTRACT_TYPE = "Phase3H3H4FunctionalResidueSpuriousContract"
FREEZE_TYPE = "Phase3H3H4FunctionalResidueSpuriousInputFreeze"
PROFILE_TYPE = "Phase3H3H4FunctionalResidueSpuriousProfile"
FACTOR_TYPE = "Phase3H3H4FunctionalResidueSpuriousFactor"
READY_TYPE = "Phase3H3H4FunctionalResidueSpuriousReady"
CLEAN_TYPE = "Phase3H3H4FunctionalResidueSpuriousCleanReplay"

FULL_STREAM_MANIFEST_TYPE = "Phase3H3H4FullFunctional522Manifest"
FULL_STREAM_PROFILE_MI_TYPE = "Phase3H3H4FullFunctionalProfileMI"
FULL_STREAM_CLEAN_TYPE = "Phase3H3H4FullFunctional522CleanReplay"

MIN_AVAILABLE_MEMORY_BYTES = 96 * 1024**3
MAX_SWAP_USED_BYTES = 1024**2

FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.phase3_h3_h4_bdk_mixed_sign_path_target",
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.mhv_universal_pole_target",
    # Importing the v2 comparison module would import its target producer.
    "autobcj_minireplay.phase3_h3_h4_postfreeze_external_target_comparison_v2",
)


class Phase3H3H4FunctionalResidueSpuriousError(RuntimeError):
    """A source pin, function, residue, namespace, or formal invariant failed."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """YAML loader rejecting duplicate keys recursively."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise Phase3H3H4FunctionalResidueSpuriousError(
                f"duplicate StageSpec YAML key rejected: {key!r}"
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes, bytearray)) or not isinstance(value, Sequence):
        raise Phase3H3H4FunctionalResidueSpuriousError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    mapping = _mapping(value, label)
    if set(mapping) != set(expected):
        raise Phase3H3H4FunctionalResidueSpuriousError(f"{label} keys changed")
    return mapping


def _raw_sha256(path: Path) -> str:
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


def _require_sha256(value: Any, label: str) -> str:
    if not _is_sha256(value):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"{label} is not a lowercase SHA-256"
        )
    return str(value)


def _load_unique_yaml(path: Path) -> dict[str, Any]:
    try:
        parsed = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except Phase3H3H4FunctionalResidueSpuriousError:
        raise
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"cannot load unique-key YAML {path}: {exc}"
        ) from exc
    return dict(_mapping(parsed, f"YAML {path}"))


def _normalise_full_stream_science(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    registry = view["formal_registry"]
    registry.update(
        {
            "registration_state": "REGISTRATION_STATE_NORMALIZED",
            "build_authorized": False,
            "replay_authorized": False,
            "registered_manifest_sha256": "REGISTRATION_NORMALIZED",
            "registered_clean_sha256": "REGISTRATION_NORMALIZED",
            "registered_total_root_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    claim = view["claim_boundary"]
    claim.update(
        {
            "status": "REGISTRATION_STATE_NORMALIZED",
            "full_four_profile_stream_built": False,
            "fresh_replay_complete": False,
            "registered_for_residue_and_gauge_consumers": False,
        }
    )
    for consumer_id in (
        "functional_residue_stage",
        "gauge_hard_gate_stage",
        "adjacent_factorization_stage",
    ):
        view["consumer_contract"][consumer_id][
            "full_normal_polarization_stream_root_sha256"
        ] = "REGISTRATION_NORMALIZED"
    return view


def _pending_comparison_registry() -> dict[str, Any]:
    return {
        "registration_state": "PENDING_INPUT_REGISTRATION",
        "build_authorized": False,
        "fresh_replay_authorized": False,
        "public_zero_write_replay_authorized": False,
        "contract_sha256": "PENDING_COMPARISON_BUILD",
        "freeze_evidence_sha256": "PENDING_COMPARISON_BUILD",
        "ordered_outcomes_sha256": "PENDING_COMPARISON_BUILD",
        "ready_sha256": "PENDING_COMPARISON_BUILD",
        "manifest_sha256": "PENDING_COMPARISON_BUILD",
        "clean_replay_sha256": "PENDING_COMPARISON_REPLAY",
    }


def _pending_comparison_claim() -> dict[str, Any]:
    return {
        "status": "PENDING_POSTFREEZE_COMPARISON_BUILD",
        "both_complete_CAS_trees_and_clean_roots_verified": False,
        "ordered_candidate_target_cell_count": 0,
        "required_cell_count": 48,
        "all_192_224_ball_comparisons_passed": False,
        "midpoint_only_comparison_used": False,
        "target_comparison_gate": False,
        "residue_gate_executed": False,
        "spurious_pole_cancellation_verified": False,
        "H3_H4_amplitude_finite_gate": False,
        "old_Euclidean_target_read": False,
        "formal_artifacts_written": False,
        "scientific_full_numerator_certificate": False,
    }


def _normalise_comparison_science(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    view["status"] = "PENDING_POSTFREEZE_COMPARISON_BUILD"
    view["formal_registry"] = _pending_comparison_registry()
    view["claim_boundary"] = _pending_comparison_claim()
    return view


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    view["source_pins"]["full_functional_spec"]["raw_sha256"] = (
        "REGISTRATION_NORMALIZED"
    )
    full = view["upstream_contract"]["full_functional_stream"]
    full["registration_state"] = "REGISTRATION_STATE_NORMALIZED"
    full["registered_manifest_sha256"] = "REGISTRATION_NORMALIZED"
    full["registered_clean_sha256"] = "REGISTRATION_NORMALIZED"
    full["registered_total_root_sha256"] = "REGISTRATION_NORMALIZED"
    registry = view["formal_registry"]
    registry.update(
        {
            "registration_state": "REGISTRATION_STATE_NORMALIZED",
            "build_authorized": False,
            "fresh_replay_authorized": False,
            "public_zero_write_replay_authorized": False,
            "registered_manifest_sha256": "REGISTRATION_NORMALIZED",
            "registered_clean_sha256": "REGISTRATION_NORMALIZED",
            "registered_total_root_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    claim = view["claim_boundary"]
    claim.update(
        {
            "status": "REGISTRATION_STATE_NORMALIZED",
            "four_function_roots_registered": False,
            "functional_residue_gate_verified": False,
            "spurious_pole_cancellation_verified": False,
            "formal_artifacts_written": False,
            "fresh_replay_complete": False,
            "public_zero_write_replay_verified": False,
        }
    )
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def _validate_source_pins(pins: Mapping[str, Any]) -> None:
    expected = (
        "module",
        "script",
        "test",
        "documentation",
        "artifact_dag",
        "functional_readiness_module",
        "functional_readiness_spec",
        "full_functional_spec",
        "postfreeze_comparison_spec",
        "factor_taxonomy_spec",
        "physical_path_spec",
        "physical_path_certificate",
        "physical_path_clean",
    )
    pins = _exact_keys(pins, expected, "source pins")
    artifact_ids = {"physical_path_certificate", "physical_path_clean"}
    for pin_id in expected:
        pin = _mapping(pins[pin_id], f"source pin {pin_id}")
        required = {"path", "raw_sha256"}
        if pin_id in artifact_ids:
            required |= {"artifact_type", "content_sha256"}
        if set(pin) != required:
            raise Phase3H3H4FunctionalResidueSpuriousError(
                f"source pin schema changed: {pin_id}"
            )
        path_text = pin.get("path")
        if not isinstance(path_text, str) or not path_text or "superseded" in path_text:
            raise Phase3H3H4FunctionalResidueSpuriousError(
                f"source pin path is unsafe or superseded: {pin_id}"
            )
        path = (ROOT / path_text).resolve(strict=True)
        if not path.is_relative_to(ROOT.resolve()):
            raise Phase3H3H4FunctionalResidueSpuriousError(
                f"source pin escaped repository: {pin_id}"
            )
        if _raw_sha256(path) != pin.get("raw_sha256"):
            raise Phase3H3H4FunctionalResidueSpuriousError(
                f"source pin changed: {pin_id}"
            )
        if pin_id in artifact_ids:
            artifact = read_artifact(path, expected_content_hash=pin["content_sha256"])
            if artifact.get("artifact_type") != pin["artifact_type"]:
                raise Phase3H3H4FunctionalResidueSpuriousError(
                    f"artifact source pin type changed: {pin_id}"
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
            "upstream_contract",
            "factor_contract",
            "function_contract",
            "comparison_contract",
            "resource_gate",
            "formal_protocol",
            "formal_registry",
            "claim_boundary",
        ),
        "top-level StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status")
        not in {
            BLOCKED_STATUS,
            DRAFT_STATUS,
            BUILT_STATUS,
            PUBLIC_REPLAY_PENDING_STATUS,
            REGISTERED_STATUS,
        }
        or spec.get("scope")
        != "exact_four_function_residue_and_19_factor_spurious_gate"
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError("StageSpec identity changed")
    _validate_source_pins(_mapping(spec["source_pins"], "source pins"))

    upstream = _exact_keys(
        spec["upstream_contract"],
        ("full_functional_stream", "postfreeze_comparison_v2", "physical_path"),
        "upstream contract",
    )
    full = _mapping(upstream["full_functional_stream"], "full stream contract")
    common_full_ok = (
        full.get("stage_id")
        != "5pt-phase3-h3-h4-full-functional-522-source-mi-stream-v1"
        or full.get("scientific_spec_sha256")
        != "177d625447a1ad95fa3f0107ca8a3837899275d90a8d73017f703489aaf547a7"
        or full.get("artifact_root")
        != "artifacts/phase3-h3-h4-full-functional-522-source-mi-stream"
        or full.get("profile_count") != 4
        or full.get("profile_MI_artifact_type") != FULL_STREAM_PROFILE_MI_TYPE
    )
    blocked_full_ok = (
        full.get("registration_state") == "DRAFT_PENDING_BUILD"
        and full.get("registered_manifest_sha256") == "DRAFT_PENDING_BUILD"
        and full.get("registered_clean_sha256") == "DRAFT_PENDING_REPLAY"
        and full.get("registered_total_root_sha256") == "DRAFT_PENDING_REPLAY"
    )
    registered_full_ok = (
        full.get("registration_state") == "REGISTERED"
        and all(
            _is_sha256(full.get(key))
            for key in (
                "registered_manifest_sha256",
                "registered_clean_sha256",
                "registered_total_root_sha256",
            )
        )
    )
    if common_full_ok or not (
        blocked_full_ok if spec.get("status") == BLOCKED_STATUS else registered_full_ok
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "full-functional upstream contract changed"
        )
    comparison = _mapping(
        upstream["postfreeze_comparison_v2"], "comparison upstream contract"
    )
    expected_comparison = {
        "stage_id": "5pt-phase3-h3-h4-postfreeze-external-target-comparison-v2",
        "registration_state": "FULLY_REGISTERED",
        "scientific_spec_sha256": (
            "5446931345d48144852aa8e7bfbc90f0b761879a297e1198dc2b919f6d2a193e"
        ),
        "ready_sha256": (
            "9482dbcddc315cdadee1ab6bde7c534d36b3fb2295586fcbfbae67b351f9651b"
        ),
        "manifest_sha256": (
            "f8f7e968a4dfd2927b890c66a388689cb15ae6f48ba7c970aca5ce66959ffe4e"
        ),
        "clean_replay_sha256": (
            "7e13aee4fc21c277267b40b3bb55fac3863f382dcafce8bb094cae7372449bc0"
        ),
        "artifact_root": (
            "artifacts/phase3-h3-h4-postfreeze-external-target-comparison-v2"
        ),
        "target_comparison_gate": True,
    }
    if dict(comparison) != expected_comparison:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "registered comparison contract changed"
        )
    physical = _mapping(upstream["physical_path"], "physical path contract")
    if (
        physical.get("certificate_sha256")
        != "f57b6bb78cb70ea382ffdb8c4ba777be2c10d8a061c980fa46ff56af227e9465"
        or physical.get("clean_replay_sha256")
        != "3a88b053aae27a0d3b2fe358275619ce0d337cc617a36d633925750b658db65c"
        or physical.get("kinematic_factor_order") != list(FACTOR_ORDER[4:])
        or physical.get("dimension_factor_order") != list(DIMENSION_FACTORS)
        or physical.get("plus_i0_path_gate") is not True
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "registered physical-path taxonomy changed"
        )

    factor = _mapping(spec["factor_contract"], "factor contract")
    if (
        factor.get("frozen_alphabet_sha256")
        != "e22da45ee5df357beaa0111d88bac82e5bfdce4c655dc513b3fecc2e7ffc43fb"
        or factor.get("factor_order") != list(FACTOR_ORDER)
        or factor.get("dimension") != list(DIMENSION_FACTORS)
        or factor.get("adjacent_physical") != list(ADJACENT_FACTORS)
        or factor.get("nonadjacent_physical") != list(NONADJACENT_FACTORS)
        or factor.get("kinematic_reduction_candidate")
        != list(KINEMATIC_REDUCTION_FACTORS)
        or factor.get("maximum_pole_order") != MAX_POLE_ORDER
        or factor.get("chart_localization")
        != "invert_Jacobian_carriers_before_factor_carrier_checks"
        or factor.get("nonadjacent_and_kinematic_residues_must_be_exact_zero")
        is not True
        or factor.get("adjacent_residue_extraction_is_not_factorization_target_match")
        is not True
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError("factor contract changed")

    functions = _mapping(spec["function_contract"], "function contract")
    if (
        functions.get("ordered_profiles") != list(PROFILE_ORDER)
        or functions.get("profile_count") != 4
        or functions.get("canonical_MI_component_count") != 11
        or functions.get("formal_u_degree_cap") != 1
        or functions.get("exact_limit_basis_transform_required_per_factor") is not True
        or functions.get("pointwise_comparison_may_prove_function_identity") is not False
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError("function contract changed")
    if functions.get("branch_namespace_by_profile") != PROFILE_BRANCH_NAMESPACE:
        raise Phase3H3H4FunctionalResidueSpuriousError("branch namespaces changed")

    comparison_contract = _mapping(
        spec["comparison_contract"], "comparison contract"
    )
    if comparison_contract != {
        "registered_48_cell_gate_is_independent": True,
        "target_comparison_gate": True,
        "comparison_point_count": 12,
        "comparison_cell_count": 48,
        "comparison_used_as_functional_residue_proof": False,
        "external_target_module_imported_by_this_stage": False,
    }:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "comparison/function separation changed"
        )

    resources = _mapping(spec["resource_gate"], "resource gate")
    if resources != {
        "minimum_MemAvailable_bytes": MIN_AVAILABLE_MEMORY_BYTES,
        "maximum_SwapUsed_bytes": MAX_SWAP_USED_BYTES,
        "maximum_workers": 4,
        "exclusive_against_H1_StageS_and_full_functional_builds": True,
    }:
        raise Phase3H3H4FunctionalResidueSpuriousError("resource gate changed")

    formal = _mapping(spec["formal_protocol"], "formal protocol")
    if formal != {
        "artifact_root": "artifacts/phase3-h3-h4-functional-residue-spurious-hard-gate",
        "ordered_artifact_types": [
            CONTRACT_TYPE,
            FREEZE_TYPE,
            f"4x{PROFILE_TYPE}",
            f"76x{FACTOR_TYPE}",
            READY_TYPE,
            BUNDLE_MANIFEST_TYPE,
            CLEAN_TYPE,
        ],
        "content_addressed_create_once": True,
        "manifest_root_last": True,
        "fresh_recompute_zero_prefix_write_before_clean": True,
        "clean_replay_root_last": True,
        "registered_public_replay_zero_write": True,
        "recursive_inventory_exact_no_symlinks": True,
    }:
        raise Phase3H3H4FunctionalResidueSpuriousError("formal protocol changed")

    registry = _mapping(spec["formal_registry"], "formal registry")
    blocked_registry = {
        "registration_state": "BLOCKED_ON_FULL_FUNCTIONAL_ROOTS",
        "build_authorized": False,
        "fresh_replay_authorized": False,
        "public_zero_write_replay_authorized": False,
        "registered_manifest_sha256": "PENDING_FUNCTIONAL_GATE_BUILD",
        "registered_clean_sha256": "PENDING_FUNCTIONAL_GATE_REPLAY",
        "registered_total_root_sha256": "PENDING_FUNCTIONAL_GATE_REPLAY",
    }
    draft_registry = {
        "registration_state": "DRAFT_PENDING_BUILD",
        "build_authorized": True,
        "fresh_replay_authorized": False,
        "public_zero_write_replay_authorized": False,
        "registered_manifest_sha256": "PENDING_FUNCTIONAL_GATE_BUILD",
        "registered_clean_sha256": "PENDING_FUNCTIONAL_GATE_REPLAY",
        "registered_total_root_sha256": "PENDING_FUNCTIONAL_GATE_REPLAY",
    }
    registry_state = registry.get("registration_state")
    built_registry_ok = (
        registry_state == "BUILT_REPLAY_PENDING"
        and registry.get("build_authorized") is False
        and registry.get("fresh_replay_authorized") is True
        and registry.get("public_zero_write_replay_authorized") is False
        and _is_sha256(registry.get("registered_manifest_sha256"))
        and registry.get("registered_clean_sha256") == "PENDING_FUNCTIONAL_GATE_REPLAY"
        and registry.get("registered_total_root_sha256") == "PENDING_FUNCTIONAL_GATE_REPLAY"
        and set(registry) == set(blocked_registry)
    )
    registered_registry_ok = (
        registry_state == "REGISTERED"
        and registry.get("build_authorized") is False
        and registry.get("fresh_replay_authorized") is False
        and registry.get("public_zero_write_replay_authorized") is True
        and all(
            _is_sha256(registry.get(key))
            for key in (
                "registered_manifest_sha256",
                "registered_clean_sha256",
                "registered_total_root_sha256",
            )
        )
        and set(registry) == set(blocked_registry)
    )
    public_pending_registry_ok = (
        registry_state == "REGISTERED_PUBLIC_REPLAY_PENDING"
        and registry.get("build_authorized") is False
        and registry.get("fresh_replay_authorized") is False
        and registry.get("public_zero_write_replay_authorized") is True
        and all(
            _is_sha256(registry.get(key))
            for key in (
                "registered_manifest_sha256",
                "registered_clean_sha256",
                "registered_total_root_sha256",
            )
        )
        and set(registry) == set(blocked_registry)
    )
    expected_registry_ok = {
        BLOCKED_STATUS: dict(registry) == blocked_registry,
        DRAFT_STATUS: dict(registry) == draft_registry,
        BUILT_STATUS: built_registry_ok,
        PUBLIC_REPLAY_PENDING_STATUS: public_pending_registry_ok,
        REGISTERED_STATUS: registered_registry_ok,
    }[str(spec["status"])]
    if not expected_registry_ok:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "formal registry/state transition changed"
        )
    claim = _mapping(spec["claim_boundary"], "claim boundary")
    expected_claim_base = {
        "code_ready": True,
        "postfreeze_target_comparison_gate": True,
        "adjacent_factorization_target_verified": False,
        "H3_H4_amplitude_finite_gate": False,
        "external_target_module_read": False,
        "superseded_root_read": False,
        "scientific_full_numerator_certificate": False,
    }
    state_claims = {
        BLOCKED_STATUS: (False, False, False, False, False, False),
        DRAFT_STATUS: (True, False, False, False, False, False),
        BUILT_STATUS: (True, True, True, True, False, False),
        PUBLIC_REPLAY_PENDING_STATUS: (True, True, True, True, True, False),
        REGISTERED_STATUS: (True, True, True, True, True, True),
    }
    (
        roots_registered,
        residue_verified,
        spurious_verified,
        artifacts_written,
        fresh_complete,
        public_verified,
    ) = state_claims[str(spec["status"])]
    expected_claim = {
        **expected_claim_base,
        "status": spec["status"],
        "four_function_roots_registered": roots_registered,
        "functional_residue_gate_verified": residue_verified,
        "spurious_pole_cancellation_verified": spurious_verified,
        "formal_artifacts_written": artifacts_written,
        "fresh_replay_complete": fresh_complete,
        "public_zero_write_replay_verified": public_verified,
    }
    if dict(claim) != expected_claim:
        raise Phase3H3H4FunctionalResidueSpuriousError("claim boundary changed")


def load_stage_spec(path: Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = _load_unique_yaml(path)
    _validate_spec(spec)
    return spec


def _audit_static_imports() -> dict[str, Any]:
    spec = _load_unique_yaml(DEFAULT_SPEC_PATH)
    records = []
    all_imports: list[str] = []
    for pin_id in ("module", "script"):
        path = ROOT / spec["source_pins"][pin_id]["path"]
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append(("." * node.level) + (node.module or ""))
        records.append({"path": str(path.relative_to(ROOT)), "imports": sorted(imports)})
        all_imports.extend(imports)
    forbidden = []
    for imported in all_imports:
        normalized = imported.lstrip(".")
        for target in FORBIDDEN_TARGET_MODULES:
            if normalized == target or normalized.endswith(target.rsplit(".", 1)[-1]):
                forbidden.append(imported)
    if forbidden:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"forbidden target import present: {sorted(set(forbidden))}"
        )
    return {
        "audited_module_count": len(records),
        "records": records,
        "forbidden_target_imports": [],
    }


def _validate_factor_taxonomy(spec: Mapping[str, Any]) -> dict[str, Any]:
    path = ROOT / spec["source_pins"]["factor_taxonomy_spec"]["path"]
    taxonomy = _load_unique_yaml(path)
    registry = _mapping(taxonomy.get("denominator_factor_registry"), "factor registry")
    factors = list(_sequence(registry.get("factors"), "factor records"))
    if (
        registry.get("frozen_alphabet_sha256")
        != spec["factor_contract"]["frozen_alphabet_sha256"]
        or [record.get("factor_id") for record in factors] != list(FACTOR_ORDER)
        or [record.get("factor_class") for record in factors]
        != [FACTOR_CLASS[factor] for factor in FACTOR_ORDER]
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "live frozen 19-factor taxonomy changed"
        )
    core = {
        "factor_order": list(FACTOR_ORDER),
        "factor_classes": [FACTOR_CLASS[factor] for factor in FACTOR_ORDER],
        "factor_polynomials": [str(record["polynomial"]) for record in factors],
        "frozen_alphabet_sha256": registry["frozen_alphabet_sha256"],
    }
    return {**core, "factor_taxonomy_audit_sha256": canonical_json_hash(core)}


def _validate_physical_path_taxonomy(spec: Mapping[str, Any]) -> dict[str, Any]:
    path = ROOT / spec["source_pins"]["physical_path_spec"]["path"]
    stage = _load_unique_yaml(path)
    contract = _mapping(stage.get("path_contract"), "physical path contract")
    claim = _mapping(stage.get("claim_boundary"), "physical path claim")
    if (
        contract.get("kinematic_factor_ids") != list(FACTOR_ORDER[4:])
        or contract.get("dimension_only_factor_ids") != list(DIMENSION_FACTORS)
        or contract.get("dimension_only_factors_are_not_path_polynomials") is not True
        or contract.get("positive_i0_endpoint_approach_for_each_adjacent_invariant")
        is not True
        or claim.get("plus_i0_path_gate_complete") is not True
        or claim.get("parity_sqrt_sheet_pair_transport_complete") is not True
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "live physical-path taxonomy changed"
        )
    certificate = read_artifact(
        ROOT / spec["source_pins"]["physical_path_certificate"]["path"],
        expected_content_hash=spec["upstream_contract"]["physical_path"][
            "certificate_sha256"
        ],
    )
    clean = read_artifact(
        ROOT / spec["source_pins"]["physical_path_clean"]["path"],
        expected_content_hash=spec["upstream_contract"]["physical_path"][
            "clean_replay_sha256"
        ],
    )
    if (
        certificate["content_hash"] not in clean.get("upstream_hashes", [])
        or clean.get("payload", {}).get("certificate_sha256")
        != certificate["content_hash"]
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "physical-path clean replay no longer closes certificate"
        )
    core = {
        "kinematic_factor_order": list(FACTOR_ORDER[4:]),
        "dimension_factor_order": list(DIMENSION_FACTORS),
        "certificate_sha256": certificate["content_hash"],
        "clean_replay_sha256": clean["content_hash"],
        "plus_i0_path_gate": True,
        "parity_sheet_transport_gate": True,
    }
    return {**core, "physical_path_audit_sha256": canonical_json_hash(core)}


def _validate_comparison_lineage(spec: Mapping[str, Any]) -> dict[str, Any]:
    pin = spec["source_pins"]["postfreeze_comparison_spec"]
    path = ROOT / pin["path"]
    comparison = _load_unique_yaml(path)
    science = canonical_json_hash(_normalise_comparison_science(comparison))
    expected = spec["upstream_contract"]["postfreeze_comparison_v2"]
    registry = _mapping(comparison.get("formal_registry"), "comparison registry")
    claim = _mapping(comparison.get("claim_boundary"), "comparison claim")
    if (
        science != expected["scientific_spec_sha256"]
        or comparison.get("stage_id") != expected["stage_id"]
        or registry.get("registration_state") != expected["registration_state"]
        or registry.get("ready_sha256") != expected["ready_sha256"]
        or registry.get("manifest_sha256") != expected["manifest_sha256"]
        or registry.get("clean_replay_sha256") != expected["clean_replay_sha256"]
        or claim.get("target_comparison_gate") is not True
        or claim.get("all_192_224_ball_comparisons_passed") is not True
        or claim.get("ordered_candidate_target_cell_count") != 48
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "registered postfreeze comparison lineage changed"
        )
    root = (ROOT / expected["artifact_root"]).resolve(strict=True)
    if root.is_symlink() or any(path.is_symlink() for path in root.rglob("*")):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "comparison formal tree contains a symlink"
        )
    manifest_path = (
        root / BUNDLE_MANIFEST_TYPE / f"{expected['manifest_sha256']}.json"
    )
    verification = verify_bundle_manifest(
        manifest_path,
        bundle_root=root,
        expected_manifest_hash=expected["manifest_sha256"],
    )
    clean_path = root / (
        "Phase3H3H4PostfreezeComparisonV2CleanReplay/"
        f"{expected['clean_replay_sha256']}.json"
    )
    clean = read_artifact(clean_path, expected_content_hash=expected["clean_replay_sha256"])
    ready_path = root / (
        "Phase3H3H4PostfreezeComparisonV2Ready/"
        f"{expected['ready_sha256']}.json"
    )
    ready = read_artifact(ready_path, expected_content_hash=expected["ready_sha256"])
    file_count = sum(path.is_file() for path in root.rglob("*"))
    if (
        verification.artifact_count != 51
        or verification.root_hashes != (expected["ready_sha256"],)
        or clean.get("upstream_hashes") != [expected["manifest_sha256"]]
        or clean["payload"].get("target_comparison_gate") is not True
        or clean["payload"].get("residue_gate_executed") is not False
        or ready["payload"].get("target_comparison_gate") is not True
        or file_count != 53
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "comparison formal DAG/clean boundary changed"
        )
    core = {
        "scientific_spec_sha256": science,
        "manifest_sha256": expected["manifest_sha256"],
        "ready_sha256": expected["ready_sha256"],
        "clean_replay_sha256": expected["clean_replay_sha256"],
        "build_artifact_count": verification.artifact_count + 1,
        "total_file_count": file_count,
        "target_comparison_gate": True,
        "used_as_functional_residue_proof": False,
        "external_target_module_imported": False,
    }
    return {**core, "comparison_lineage_audit_sha256": canonical_json_hash(core)}


def _full_stream_state(spec: Mapping[str, Any]) -> dict[str, Any]:
    pin = spec["source_pins"]["full_functional_spec"]
    full = _load_unique_yaml(ROOT / pin["path"])
    science = canonical_json_hash(_normalise_full_stream_science(full))
    expected = spec["upstream_contract"]["full_functional_stream"]
    registry = _mapping(full.get("formal_registry"), "full stream registry")
    if (
        full.get("stage_id") != expected["stage_id"]
        or science != expected["scientific_spec_sha256"]
        or registry.get("registration_state") != expected["registration_state"]
        or registry.get("registered_manifest_sha256")
        != expected["registered_manifest_sha256"]
        or registry.get("registered_clean_sha256")
        != expected["registered_clean_sha256"]
        or registry.get("registered_total_root_sha256")
        != expected["registered_total_root_sha256"]
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "current full-functional state no longer matches blocked contract"
        )
    roots_registered = all(
        _is_sha256(expected[key])
        for key in (
            "registered_manifest_sha256",
            "registered_clean_sha256",
            "registered_total_root_sha256",
        )
    )
    return {
        "stage_id": expected["stage_id"],
        "scientific_spec_sha256": science,
        "registration_state": registry["registration_state"],
        "four_function_roots_registered": roots_registered,
        "build_authorized": roots_registered,
    }


def run_readiness_audit(spec_path: Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    """Verify every light prerequisite without opening any target producer."""

    started = perf_counter()
    forbidden_before = {
        name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules
    }
    spec = load_stage_spec(spec_path)
    taxonomy = _validate_factor_taxonomy(spec)
    physical = _validate_physical_path_taxonomy(spec)
    comparison = _validate_comparison_lineage(spec)
    full = _full_stream_state(spec)
    imports = _audit_static_imports()
    forbidden_after = {
        name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules
    }
    newly_loaded = sorted(forbidden_after - forbidden_before)
    if newly_loaded:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"target module loaded during readiness audit: {newly_loaded}"
        )
    core = {
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
        "factor_taxonomy_audit_sha256": taxonomy["factor_taxonomy_audit_sha256"],
        "physical_path_audit_sha256": physical["physical_path_audit_sha256"],
        "comparison_lineage_audit_sha256": comparison[
            "comparison_lineage_audit_sha256"
        ],
        "full_stream_scientific_spec_sha256": full["scientific_spec_sha256"],
        "postfreeze_target_comparison_gate": True,
        "comparison_used_as_functional_residue_proof": False,
        "four_function_roots_registered": full["four_function_roots_registered"],
        "build_authorized": spec["formal_registry"]["build_authorized"],
        "functional_residue_gate_verified": spec["claim_boundary"][
            "functional_residue_gate_verified"
        ],
        "spurious_pole_cancellation_verified": spec["claim_boundary"][
            "spurious_pole_cancellation_verified"
        ],
        "H3_H4_amplitude_finite_gate": False,
        "external_target_module_imported": False,
        "superseded_root_read": False,
        "formal_artifact_written": False,
    }
    return {
        **core,
        "readiness_audit_sha256": canonical_json_hash(core),
        "taxonomy": taxonomy,
        "physical_path": physical,
        "comparison": comparison,
        "full_functional_stream": full,
        "import_audit": imports,
        "preexisting_forbidden_target_modules": sorted(forbidden_before),
        "newly_loaded_forbidden_target_modules": [],
        "wall_seconds": round(perf_counter() - started, 6),
    }


@dataclass(frozen=True)
class LimitBasisTransform:
    """An exact source-to-local basis matrix for one factor and branch."""

    factor_id: str
    branch_namespace: str
    path_namespace: str
    source_basis_ids: tuple[str, ...]
    local_basis_ids: tuple[str, ...]
    matrix: tuple[tuple[sp.Expr, ...], ...]
    determinant_carrier_valuations: tuple[int, ...]


@dataclass(frozen=True)
class ExactFunctionProfile:
    """One exact affine-u function vector before local limit transforms."""

    profile_id: str
    branch_namespace: str
    variable_namespace: str
    factor_order: tuple[str, ...]
    basis_ids: tuple[str, ...]
    coefficients: Mapping[str, sp.Expr]
    limit_bases: Mapping[str, LimitBasisTransform]


@dataclass(frozen=True)
class ExactFunctionalBundle:
    """The four ordered exact functions and their registered stream roots."""

    stream_manifest_sha256: str
    stream_clean_sha256: str
    stream_total_root_sha256: str
    profiles: tuple[ExactFunctionProfile, ...]
    synthetic_only: bool = False


@dataclass(frozen=True)
class FormalAuthorization:
    """Explicit authorization coupled to one exact full-stream total root."""

    full_stream_total_root_sha256: str
    build_authorized: bool
    fresh_replay_authorized: bool
    public_zero_write_replay_authorized: bool
    synthetic_only: bool = False


def _sympy_text(expression: sp.Expr) -> str:
    return sp.sstr(sp.cancel(expression), order="lex")


def _invariant_factor_expressions() -> dict[str, sp.Expr]:
    d, s12, s23, s34, s45, s51 = sp.symbols("d s12 s23 s34 s45 s51")
    return {
        "f01": d - 1,
        "f02": d - 2,
        "f03": d - 3,
        "f04": d - 4,
        "f05": s12,
        "f06": s12 + s23 - s45,
        "f07": s12 - s34,
        "f08": s12 - s34 + s51,
        "f09": s12 - s34 - s45,
        "f10": s12 - s45,
        "f11": s23,
        "f12": s23 + s34 - s51,
        "f13": s23 - s45,
        "f14": s23 - s45 - s51,
        "f15": s23 - s51,
        "f16": s34,
        "f17": s34 - s51,
        "f18": s45,
        "f19": s51,
    }


def _chart_factor_expressions(profile_id: str) -> dict[str, sp.Expr]:
    if profile_id not in PROFILE_ORDER:
        raise Phase3H3H4FunctionalResidueSpuriousError("unknown profile")
    d, x, y, z, a, b = sp.symbols("d x y z a b")
    local = {symbol.name: symbol for symbol in (d, x, y, z, a, b)}
    context = readiness._build_profile_context(profile_id)
    invariant_values = [
        sp.sympify(str(value).replace("^", "**"), locals=local)
        for value in readiness._adjacent_invariants(context)
    ]
    s12, s23, s34, s45, s51 = invariant_values
    return {
        "f01": d - 1,
        "f02": d - 2,
        "f03": d - 3,
        "f04": d - 4,
        "f05": s12,
        "f06": s12 + s23 - s45,
        "f07": s12 - s34,
        "f08": s12 - s34 + s51,
        "f09": s12 - s34 - s45,
        "f10": s12 - s45,
        "f11": s23,
        "f12": s23 + s34 - s51,
        "f13": s23 - s45,
        "f14": s23 - s45 - s51,
        "f15": s23 - s51,
        "f16": s34,
        "f17": s34 - s51,
        "f18": s45,
        "f19": s51,
    }


def _variables(namespace: str) -> tuple[sp.Symbol, ...]:
    if namespace == "invariant_quotient":
        return sp.symbols("d s12 s23 s34 s45 s51")
    if namespace == "spinor_chart_localized":
        return sp.symbols("d x y z a b")
    raise Phase3H3H4FunctionalResidueSpuriousError(
        f"unknown variable namespace: {namespace}"
    )


def _factor_expressions(profile: ExactFunctionProfile) -> dict[str, sp.Expr]:
    if profile.variable_namespace == "invariant_quotient":
        return _invariant_factor_expressions()
    if profile.variable_namespace == "spinor_chart_localized":
        return _chart_factor_expressions(profile.profile_id)
    raise Phase3H3H4FunctionalResidueSpuriousError("factor namespace changed")


def _monic(expression: sp.Expr, variables: Sequence[sp.Symbol]) -> sp.Expr:
    polynomial = sp.Poly(sp.expand(expression), *variables, domain=sp.QQ)
    if polynomial.is_zero:
        raise Phase3H3H4FunctionalResidueSpuriousError("zero carrier")
    return sp.expand(polynomial.monic().as_expr())


def _carrier_list(expression: sp.Expr, variables: Sequence[sp.Symbol]) -> list[sp.Expr]:
    try:
        _constant, factors = sp.Poly(
            sp.expand(expression), *variables, domain=sp.QQ
        ).factor_list()
    except sp.PolynomialError as exc:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"factor is not a rational polynomial: {expression}"
        ) from exc
    return [_monic(factor.as_expr(), variables) for factor, _power in factors]


def _chart_localization_carriers(profile_id: str) -> tuple[sp.Expr, ...]:
    _d, x, y, z, a, b = _variables("spinor_chart_localized")
    local = {symbol.name: symbol for symbol in (x, y, z, a, b)}
    audit = readiness.functional_chart_audit()
    jacobian = sp.sympify(audit["jacobian"].replace("^", "**"), locals=local)
    carriers = _carrier_list(jacobian, (x, y, z, a, b))
    return tuple(carriers)


def _associate(left: sp.Expr, right: sp.Expr, variables: Sequence[sp.Symbol]) -> bool:
    return _monic(left, variables) == _monic(right, variables)


def factor_carriers(profile: ExactFunctionProfile, factor_id: str) -> tuple[sp.Expr, ...]:
    if factor_id not in FACTOR_ORDER:
        raise Phase3H3H4FunctionalResidueSpuriousError("factor namespace changed")
    variables = _variables(profile.variable_namespace)
    carriers = _carrier_list(_factor_expressions(profile)[factor_id], variables)
    if profile.variable_namespace == "spinor_chart_localized" and factor_id not in DIMENSION_FACTORS:
        localization = _chart_localization_carriers(profile.profile_id)
        carriers = [
            carrier
            for carrier in carriers
            if not any(_associate(carrier, item, variables) for item in localization)
        ]
    if not carriers:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"factor {factor_id} vanished after chart localization"
        )
    return tuple(carriers)


def _poly_multiplicity(
    expression: sp.Expr, factor: sp.Expr, variables: Sequence[sp.Symbol]
) -> int:
    polynomial = sp.Poly(sp.expand(expression), *variables, domain=sp.EX)
    divisor = sp.Poly(sp.expand(factor), *variables, domain=sp.EX)
    if polynomial.is_zero:
        return 10**9
    count = 0
    while True:
        quotient, remainder = sp.div(polynomial, divisor)
        if not remainder.is_zero:
            return count
        count += 1
        polynomial = quotient


def exact_valuation(
    expression: sp.Expr, factor: sp.Expr, variables: Sequence[sp.Symbol]
) -> int:
    """Exact valuation in the localized rational-function coefficient field."""

    cancelled = sp.cancel(expression)
    numerator, denominator = sp.fraction(cancelled)
    if sp.expand(numerator) == 0:
        return 10**9
    return _poly_multiplicity(numerator, factor, variables) - _poly_multiplicity(
        denominator, factor, variables
    )


def _canonical_restriction(
    expression: sp.Expr, carrier: sp.Expr, variables: Sequence[sp.Symbol]
) -> sp.Expr:
    """Choose a deterministic linear pivot and restrict exactly to carrier=0."""

    for pivot in reversed(tuple(variables)):
        polynomial = sp.Poly(carrier, pivot, domain=sp.EX)
        if polynomial.degree() != 1:
            continue
        leading = polynomial.coeff_monomial(pivot)
        constant = polynomial.coeff_monomial(1)
        if pivot in leading.free_symbols or pivot in constant.free_symbols:
            continue
        replacement = sp.cancel(-constant / leading)
        restricted = sp.cancel(expression.subs(pivot, replacement))
        numerator, denominator = sp.fraction(restricted)
        if sp.expand(denominator) == 0:
            continue
        return sp.cancel(numerator / denominator)
    raise Phase3H3H4FunctionalResidueSpuriousError(
        f"no deterministic linear pivot for carrier {_sympy_text(carrier)}"
    )


def exact_principal_part(
    expression: sp.Expr,
    carrier: sp.Expr,
    variables: Sequence[sp.Symbol],
    maximum_order: int,
) -> tuple[dict[int, sp.Expr], sp.Expr]:
    """Return canonical Laurent principal coefficients and a regular remainder."""

    if maximum_order < 0:
        raise Phase3H3H4FunctionalResidueSpuriousError("negative maximum pole order")
    remaining = sp.cancel(expression)
    coefficients: dict[int, sp.Expr] = {}
    for order in range(maximum_order, 0, -1):
        coefficient = _canonical_restriction(
            sp.cancel(carrier**order * remaining), carrier, variables
        )
        coefficient = sp.cancel(coefficient)
        coefficients[-order] = coefficient
        if coefficient != 0:
            remaining = sp.cancel(remaining - coefficient / carrier**order)
    if exact_valuation(remaining, carrier, variables) < 0:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "principal-part subtraction left a pole"
        )
    return coefficients, remaining


def _path_namespace(factor_id: str) -> str:
    if factor_id in DIMENSION_FACTORS:
        return f"dimensional_regulator/{factor_id}"
    return f"frozen_19_factor_plus_i0/{factor_id}"


def identity_limit_bases(
    profile_id: str,
    basis_ids: Sequence[str],
    *,
    variable_namespace: str = "invariant_quotient",
) -> dict[str, LimitBasisTransform]:
    """Construct explicit identity transforms; never infer missing namespaces."""

    basis = tuple(str(item) for item in basis_ids)
    branch = PROFILE_BRANCH_NAMESPACE[profile_id]
    temporary = ExactFunctionProfile(
        profile_id=profile_id,
        branch_namespace=branch,
        variable_namespace=variable_namespace,
        factor_order=FACTOR_ORDER,
        basis_ids=basis,
        coefficients={item: sp.Integer(0) for item in basis},
        limit_bases={},
    )
    result = {}
    for factor_id in FACTOR_ORDER:
        carriers = factor_carriers(temporary, factor_id)
        matrix = tuple(
            tuple(sp.Integer(row == column) for column in range(len(basis)))
            for row in range(len(basis))
        )
        result[factor_id] = LimitBasisTransform(
            factor_id=factor_id,
            branch_namespace=branch,
            path_namespace=_path_namespace(factor_id),
            source_basis_ids=basis,
            local_basis_ids=basis,
            matrix=matrix,
            determinant_carrier_valuations=tuple(0 for _ in carriers),
        )
    return result


def _validate_affine_u(expression: sp.Expr, variables: Sequence[sp.Symbol]) -> None:
    u = sp.Symbol("u")
    cancelled = sp.cancel(expression)
    numerator, denominator = sp.fraction(cancelled)
    try:
        denominator_degree = sp.Poly(denominator, u, domain=sp.EX).degree()
        numerator_degree = sp.Poly(numerator, u, domain=sp.EX).degree()
    except sp.PolynomialError as exc:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "functional coefficient is not rational affine-u data"
        ) from exc
    if denominator_degree > 0 or numerator_degree > 1:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "functional coefficient exceeded exact affine-u degree one"
        )
    if any(symbol not in set(variables) | {u} for symbol in cancelled.free_symbols):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "functional coefficient left its variable namespace"
        )


def _transform_profile_factor(
    profile: ExactFunctionProfile, factor_id: str
) -> tuple[dict[str, sp.Expr], dict[str, Any]]:
    transform = profile.limit_bases.get(factor_id)
    if not isinstance(transform, LimitBasisTransform):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"missing exact limit basis: {profile.profile_id}/{factor_id}"
        )
    if (
        transform.factor_id != factor_id
        or transform.branch_namespace != profile.branch_namespace
        or transform.path_namespace != _path_namespace(factor_id)
        or transform.source_basis_ids != profile.basis_ids
        or len(transform.local_basis_ids) != len(profile.basis_ids)
        or len(set(transform.local_basis_ids)) != len(transform.local_basis_ids)
        or len(transform.matrix) != len(profile.basis_ids)
        or any(len(row) != len(profile.basis_ids) for row in transform.matrix)
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"factor/order/branch namespace changed: {profile.profile_id}/{factor_id}"
        )
    variables = _variables(profile.variable_namespace)
    matrix = sp.Matrix(transform.matrix)
    determinant = sp.cancel(matrix.det())
    if determinant == 0:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"singular limit-basis transform: {profile.profile_id}/{factor_id}"
        )
    carriers = factor_carriers(profile, factor_id)
    valuations = tuple(
        exact_valuation(determinant, carrier, variables) for carrier in carriers
    )
    if valuations != transform.determinant_carrier_valuations:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"limit-basis determinant valuation changed: {profile.profile_id}/{factor_id}"
        )
    source = sp.Matrix([profile.coefficients[item] for item in profile.basis_ids])
    local = matrix * source
    coefficients = {
        basis_id: sp.cancel(local[index])
        for index, basis_id in enumerate(transform.local_basis_ids)
    }
    for expression in coefficients.values():
        _validate_affine_u(expression, variables)
    core = {
        "factor_id": factor_id,
        "branch_namespace": transform.branch_namespace,
        "path_namespace": transform.path_namespace,
        "source_basis_ids": list(transform.source_basis_ids),
        "local_basis_ids": list(transform.local_basis_ids),
        "matrix_sha256": canonical_json_hash(
            [[_sympy_text(value) for value in row] for row in transform.matrix]
        ),
        "determinant": _sympy_text(determinant),
        "determinant_carrier_valuations": list(valuations),
        "exact_transform_applied_before_limit": True,
    }
    return coefficients, {**core, "limit_basis_root_sha256": canonical_json_hash(core)}


def _known_denominator_carriers(profile: ExactFunctionProfile) -> dict[str, set[str]]:
    variables = _variables(profile.variable_namespace)
    result: dict[str, set[str]] = {}
    for factor_id in FACTOR_ORDER:
        for carrier in factor_carriers(profile, factor_id):
            result.setdefault(_sympy_text(_monic(carrier, variables)), set()).add(factor_id)
    if profile.variable_namespace == "spinor_chart_localized":
        for carrier in _chart_localization_carriers(profile.profile_id):
            result.setdefault(_sympy_text(_monic(carrier, variables)), set()).add(
                "CHART_LOCALIZATION"
            )
    return result


def _audit_denominator_alphabet(
    profile: ExactFunctionProfile, expressions: Mapping[str, sp.Expr]
) -> dict[str, Any]:
    variables = _variables(profile.variable_namespace)
    known = _known_denominator_carriers(profile)
    records = []
    for basis_id in sorted(expressions):
        _numerator, denominator = sp.fraction(sp.cancel(expressions[basis_id]))
        try:
            _constant, factors = sp.Poly(
                sp.expand(denominator), *variables, domain=sp.QQ
            ).factor_list()
        except (sp.PolynomialError, sp.CoercionFailed) as exc:
            raise Phase3H3H4FunctionalResidueSpuriousError(
                f"denominator left Q[variables]: {profile.profile_id}/{basis_id}"
            ) from exc
        for raw_factor, power in factors:
            factor = _monic(raw_factor.as_expr(), variables)
            key = _sympy_text(factor)
            if key not in known:
                raise Phase3H3H4FunctionalResidueSpuriousError(
                    f"unregistered denominator carrier: {profile.profile_id}/"
                    f"{basis_id}/{key}"
                )
            records.append(
                {
                    "basis_id": basis_id,
                    "carrier": key,
                    "power": int(power),
                    "registered_factor_ids": sorted(known[key]),
                }
            )
    core = {
        "profile_id": profile.profile_id,
        "record_count": len(records),
        "records_sha256": canonical_json_hash(records),
        "all_denominator_carriers_registered_or_chart_localized": True,
    }
    return {**core, "denominator_audit_sha256": canonical_json_hash(core)}


def _check_profile_factor(
    profile: ExactFunctionProfile, factor_id: str
) -> dict[str, Any]:
    coefficients, basis_audit = _transform_profile_factor(profile, factor_id)
    local_denominator_audit = _audit_denominator_alphabet(profile, coefficients)
    variables = _variables(profile.variable_namespace)
    maximum_order = MAX_POLE_ORDER[factor_id]
    carrier_records = []
    for carrier_ordinal, carrier in enumerate(factor_carriers(profile, factor_id)):
        component_records = []
        for basis_id in sorted(coefficients):
            expression = coefficients[basis_id]
            valuation = exact_valuation(expression, carrier, variables)
            if valuation < -maximum_order:
                raise Phase3H3H4FunctionalResidueSpuriousError(
                    f"forbidden pole order: {profile.profile_id}/{factor_id}/"
                    f"carrier{carrier_ordinal}/{basis_id}/valuation={valuation}"
                )
            principal, remainder = exact_principal_part(
                expression, carrier, variables, maximum_order
            )
            if maximum_order == 0 and valuation < 0:
                raise Phase3H3H4FunctionalResidueSpuriousError(
                    f"nonzero forbidden residue: {profile.profile_id}/{factor_id}/"
                    f"carrier{carrier_ordinal}/{basis_id}"
                )
            component_records.append(
                {
                    "basis_id": basis_id,
                    "valuation": "INFINITY" if valuation >= 10**9 else valuation,
                    "principal_coefficients": {
                        str(order): _sympy_text(principal[order])
                        for order in sorted(principal)
                    },
                    "regular_remainder_sha256": canonical_json_hash(
                        _sympy_text(remainder)
                    ),
                }
            )
        carrier_core = {
            "carrier_ordinal": carrier_ordinal,
            "carrier": _sympy_text(carrier),
            "component_count": len(component_records),
            "components": component_records,
            "maximum_pole_order": maximum_order,
            "all_components_within_allowed_order": True,
        }
        carrier_records.append(
            {**carrier_core, "carrier_root_sha256": canonical_json_hash(carrier_core)}
        )
    core = {
        "profile_id": profile.profile_id,
        "factor_id": factor_id,
        "factor_class": FACTOR_CLASS[factor_id],
        "factor_ordinal": FACTOR_ORDER.index(factor_id),
        "branch_namespace": profile.branch_namespace,
        "path_namespace": _path_namespace(factor_id),
        "maximum_pole_order": maximum_order,
        "limit_basis_root_sha256": basis_audit["limit_basis_root_sha256"],
        "local_denominator_audit_sha256": local_denominator_audit[
            "denominator_audit_sha256"
        ],
        "carrier_count": len(carrier_records),
        "carriers": carrier_records,
        "dimension_principal_part_exactly_extracted": factor_id in DIMENSION_FACTORS,
        "adjacent_residue_exactly_extracted": factor_id in ADJACENT_FACTORS,
        "adjacent_factorization_target_compared": False,
        "forbidden_residue_exact_zero": maximum_order == 0,
    }
    return {**core, "factor_gate_sha256": canonical_json_hash(core)}


def execute_exact_functional_gate(bundle: ExactFunctionalBundle) -> dict[str, Any]:
    """Execute all 4 x 19 exact function gates; point samples are never read."""

    started = perf_counter()
    if not all(
        _is_sha256(value)
        for value in (
            bundle.stream_manifest_sha256,
            bundle.stream_clean_sha256,
            bundle.stream_total_root_sha256,
        )
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError("bundle stream roots invalid")
    if tuple(profile.profile_id for profile in bundle.profiles) != PROFILE_ORDER:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "four-function profile order/coverage changed"
        )
    profile_results = []
    factor_results = []
    for profile in bundle.profiles:
        if (
            profile.branch_namespace != PROFILE_BRANCH_NAMESPACE[profile.profile_id]
            or profile.factor_order != FACTOR_ORDER
            or len(profile.basis_ids) == 0
            or len(set(profile.basis_ids)) != len(profile.basis_ids)
            or set(profile.coefficients) != set(profile.basis_ids)
            or tuple(profile.limit_bases) != FACTOR_ORDER
        ):
            raise Phase3H3H4FunctionalResidueSpuriousError(
                f"profile factor/order/branch namespace changed: {profile.profile_id}"
            )
        variables = _variables(profile.variable_namespace)
        for expression in profile.coefficients.values():
            _validate_affine_u(expression, variables)
        denominator = _audit_denominator_alphabet(profile, profile.coefficients)
        profile_factor_results = [
            _check_profile_factor(profile, factor_id) for factor_id in FACTOR_ORDER
        ]
        factor_results.extend(profile_factor_results)
        profile_core = {
            "profile_id": profile.profile_id,
            "branch_namespace": profile.branch_namespace,
            "variable_namespace": profile.variable_namespace,
            "basis_ids": list(profile.basis_ids),
            "basis_count": len(profile.basis_ids),
            "factor_order": list(FACTOR_ORDER),
            "factor_gate_roots": [
                result["factor_gate_sha256"] for result in profile_factor_results
            ],
            "denominator_audit_sha256": denominator["denominator_audit_sha256"],
            "all_19_factor_gates_passed": True,
        }
        profile_results.append(
            {**profile_core, "profile_gate_sha256": canonical_json_hash(profile_core)}
        )
    dimension_count = 4 * len(DIMENSION_FACTORS)
    adjacent_count = 4 * len(ADJACENT_FACTORS)
    nonadjacent_count = 4 * len(NONADJACENT_FACTORS)
    kinematic_count = 4 * len(KINEMATIC_REDUCTION_FACTORS)
    if len(factor_results) != 76:
        raise Phase3H3H4FunctionalResidueSpuriousError("4x19 factor coverage changed")
    core = {
        "stage_id": STAGE_ID,
        "status": "EXACT_FOUR_FUNCTION_RESIDUE_SPURIOUS_GATE_PASS",
        "stream_manifest_sha256": bundle.stream_manifest_sha256,
        "stream_clean_sha256": bundle.stream_clean_sha256,
        "stream_total_root_sha256": bundle.stream_total_root_sha256,
        "synthetic_only": bundle.synthetic_only,
        "ordered_profiles": list(PROFILE_ORDER),
        "profile_count": 4,
        "factor_count_per_profile": 19,
        "factor_gate_count": 76,
        "dimension_gate_count": dimension_count,
        "adjacent_residue_extraction_count": adjacent_count,
        "nonadjacent_zero_residue_gate_count": nonadjacent_count,
        "kinematic_reduction_zero_residue_gate_count": kinematic_count,
        "profile_gate_roots": [result["profile_gate_sha256"] for result in profile_results],
        "ordered_factor_gate_roots_sha256": canonical_json_hash(
            [result["factor_gate_sha256"] for result in factor_results]
        ),
        "functional_residue_gate_verified": True,
        "spurious_pole_cancellation_verified": True,
        "dimension_f04_double_pole_only": True,
        "adjacent_simple_poles_only": True,
        "f01_f03_nonadjacent_kinematic_regular": True,
        "adjacent_factorization_target_verified": False,
        "postfreeze_target_comparison_used_as_functional_proof": False,
        "H3_H4_amplitude_finite_gate": False,
        "scientific_full_numerator_certificate": False,
    }
    return {
        **core,
        "functional_gate_sha256": canonical_json_hash(core),
        "profiles": profile_results,
        "factors": factor_results,
        "wall_seconds": round(perf_counter() - started, 6),
    }


def _read_meminfo(path: Path = Path("/proc/meminfo")) -> tuple[int, int]:
    values: dict[str, int] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.strip().split()[0]) * 1024
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"cannot read memory gate: {exc}"
        ) from exc
    required = {"MemAvailable", "SwapTotal", "SwapFree"}
    if not required <= values.keys():
        raise Phase3H3H4FunctionalResidueSpuriousError("meminfo fields missing")
    return values["MemAvailable"], values["SwapTotal"] - values["SwapFree"]


def production_runtime_gate(
    *,
    meminfo_path: Path = Path("/proc/meminfo"),
    proc_root: Path = Path("/proc"),
) -> dict[str, Any]:
    available, swap_used = _read_meminfo(meminfo_path)
    conflicts = []
    ancestors = {os.getpid()}
    cursor = os.getpid()
    while True:
        try:
            stat_text = (proc_root / str(cursor) / "stat").read_text(
                encoding="utf-8"
            )
            tail = stat_text[stat_text.rfind(")") + 2 :].split()
            parent = int(tail[1])
        except (OSError, UnicodeError, ValueError, IndexError):
            break
        if parent <= 0 or parent in ancestors:
            break
        ancestors.add(parent)
        cursor = parent
    markers = (
        "current_formula_rational_function_theorem.py",
        "stage_s_all207",
        "full_functional_522_source_mi_stream.py --build",
    )
    for child in proc_root.iterdir():
        if not child.name.isdigit() or int(child.name) in ancestors:
            continue
        try:
            command = (child / "cmdline").read_bytes().replace(b"\x00", b" ").decode()
        except (OSError, UnicodeError):
            continue
        if any(marker in command for marker in markers):
            conflicts.append({"pid": int(child.name), "command": command[:512]})
    if available < MIN_AVAILABLE_MEMORY_BYTES:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"96-GiB memory gate failed: MemAvailable={available}"
        )
    if swap_used > MAX_SWAP_USED_BYTES:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"swap gate failed: SwapUsed={swap_used}"
        )
    if conflicts:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            f"exclusive heavy-process gate failed: {conflicts}"
        )
    core = {
        "MemAvailable_bytes": available,
        "SwapUsed_bytes": swap_used,
        "minimum_MemAvailable_bytes": MIN_AVAILABLE_MEMORY_BYTES,
        "maximum_SwapUsed_bytes": MAX_SWAP_USED_BYTES,
        "conflicting_processes": [],
        "maximum_workers": 4,
        "gate_passed": True,
    }
    return {**core, "resource_gate_sha256": canonical_json_hash(core)}


def _verify_full_stream_tree(spec: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Freeze the complete registered tree before reading any MI payload field."""

    upstream = spec["upstream_contract"]["full_functional_stream"]
    if upstream["registration_state"] != "REGISTERED" or not all(
        _is_sha256(upstream[key])
        for key in (
            "registered_manifest_sha256",
            "registered_clean_sha256",
            "registered_total_root_sha256",
        )
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "full-functional four-function roots are not registered"
        )
    root = (ROOT / upstream["artifact_root"]).resolve(strict=True)
    if "superseded" in str(root) or root.is_symlink() or any(
        path.is_symlink() for path in root.rglob("*")
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "full-functional tree is superseded or contains a symlink"
        )
    manifest_path = root / FULL_STREAM_MANIFEST_TYPE / (
        f"{upstream['registered_manifest_sha256']}.json"
    )
    manifest = read_artifact(
        manifest_path,
        expected_content_hash=upstream["registered_manifest_sha256"],
    )
    members = manifest.get("payload", {}).get("members")
    if manifest.get("artifact_type") != FULL_STREAM_MANIFEST_TYPE or not isinstance(
        members, list
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError("full stream manifest changed")
    expected_paths = {manifest_path.relative_to(root).as_posix()}
    known: set[str] = set()
    profile_records: list[dict[str, Any]] = []
    for record in members:
        logical = str(record.get("path", ""))
        candidate = (root / PurePosixPath(logical)).resolve(strict=True)
        if not candidate.is_relative_to(root) or candidate.is_symlink():
            raise Phase3H3H4FunctionalResidueSpuriousError(
                "full stream member escaped root"
            )
        artifact = read_artifact(candidate, expected_content_hash=record.get("content_hash"))
        if (
            artifact.get("artifact_type") != record.get("artifact_type")
            or artifact.get("spec_hash") != manifest.get("spec_hash")
            or artifact.get("upstream_hashes") != record.get("upstream_hashes")
        ):
            raise Phase3H3H4FunctionalResidueSpuriousError(
                "full stream member envelope changed"
            )
        expected_paths.add(logical)
        known.add(artifact["content_hash"])
        if artifact["artifact_type"] == FULL_STREAM_PROFILE_MI_TYPE:
            # The envelope is frozen here; payload use is deferred until every
            # member, dependency, clean root, and inventory has passed.
            profile_records.append({"path": candidate, "content_hash": artifact["content_hash"]})
    missing = {
        upstream_hash
        for record in members
        for upstream_hash in record["upstream_hashes"]
        if upstream_hash not in known
    }
    if missing or any(value not in known for value in manifest.get("upstream_hashes", [])):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "full stream dependency closure changed"
        )
    clean_path = root / FULL_STREAM_CLEAN_TYPE / (
        f"{upstream['registered_clean_sha256']}.json"
    )
    clean = read_artifact(clean_path, expected_content_hash=upstream["registered_clean_sha256"])
    expected_paths.add(clean_path.relative_to(root).as_posix())
    actual_paths = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
    }
    total = canonical_json_hash(
        {
            "manifest_sha256": manifest["content_hash"],
            "clean_sha256": clean["content_hash"],
        }
    )
    if (
        actual_paths != expected_paths
        or clean.get("artifact_type") != FULL_STREAM_CLEAN_TYPE
        or clean.get("upstream_hashes") != [manifest["content_hash"]]
        or clean.get("payload", {}).get("zero_write_rebuild_before_clean") is not True
        or total != upstream["registered_total_root_sha256"]
        or len(profile_records) != 4
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "registered full stream tree/clean/inventory changed"
        )
    freeze = {
        "artifact_root": str(root.relative_to(ROOT)),
        "manifest_sha256": manifest["content_hash"],
        "clean_sha256": clean["content_hash"],
        "total_root_sha256": total,
        "member_count": len(members),
        "profile_MI_count": len(profile_records),
        "value_payload_fields_read_during_freeze": 0,
        "recursive_inventory_exact": True,
        "no_symlinks": True,
    }
    return freeze, profile_records


def _parse_full_stream_bundle(spec: Mapping[str, Any]) -> ExactFunctionalBundle:
    freeze, records = _verify_full_stream_tree(spec)
    u = sp.Symbol("u")
    symbols = sp.symbols("d x y z a b")
    local = {symbol.name: symbol for symbol in (*symbols, u)}
    parsed: dict[str, ExactFunctionProfile] = {}
    for record in records:
        artifact = read_artifact(record["path"], expected_content_hash=record["content_hash"])
        payload = _mapping(artifact.get("payload"), "profile MI payload")
        profile_id = str(payload.get("profile_id"))
        if profile_id not in PROFILE_ORDER or profile_id in parsed:
            raise Phase3H3H4FunctionalResidueSpuriousError(
                "profile MI identity/coverage changed"
            )
        components = list(_sequence(payload.get("master_components"), "master components"))
        if len(components) != 11:
            raise Phase3H3H4FunctionalResidueSpuriousError(
                "canonical MI component count changed"
            )
        basis_ids = tuple(str(component["master_id"]) for component in components)
        coefficients: dict[str, sp.Expr] = {}
        for component in components:
            value = sp.Integer(0)
            for bucket in component["factored_affine_buckets"]:
                numerator0 = sp.sympify(bucket["numerator_intercept"], locals=local)
                numerator1 = sp.sympify(bucket["numerator_slope"], locals=local)
                source_denominator = sp.sympify(bucket["source_denominator"], locals=local)
                kira_denominator = sp.sympify(bucket["Kira_denominator"], locals=local)
                value += (numerator0 + u * numerator1) / (
                    source_denominator * kira_denominator
                )
            coefficients[str(component["master_id"])] = sp.cancel(value)
        parsed[profile_id] = ExactFunctionProfile(
            profile_id=profile_id,
            branch_namespace=PROFILE_BRANCH_NAMESPACE[profile_id],
            variable_namespace="spinor_chart_localized",
            factor_order=FACTOR_ORDER,
            basis_ids=basis_ids,
            coefficients=coefficients,
            limit_bases=identity_limit_bases(
                profile_id, basis_ids, variable_namespace="spinor_chart_localized"
            ),
        )
    return ExactFunctionalBundle(
        stream_manifest_sha256=freeze["manifest_sha256"],
        stream_clean_sha256=freeze["clean_sha256"],
        stream_total_root_sha256=freeze["total_root_sha256"],
        profiles=tuple(parsed[profile_id] for profile_id in PROFILE_ORDER),
        synthetic_only=False,
    )


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(artifact) + b"\n"


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / str(artifact["artifact_type"]) / f"{artifact['content_hash']}.json"


def _create_once(root: Path, artifact: Mapping[str, Any]) -> tuple[Path, bool]:
    root = root.resolve()
    path = _artifact_path(root, artifact)
    if not path.parent.resolve().is_relative_to(root) or path.is_symlink():
        raise Phase3H3H4FunctionalResidueSpuriousError("artifact path escaped root")
    data = _artifact_bytes(artifact)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise Phase3H3H4FunctionalResidueSpuriousError(
                f"create-once conflict at {path}"
            )
        return path, False
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}-{time_ns()}")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        offset = 0
        while offset < len(data):
            offset += os.write(descriptor, data[offset:])
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    try:
        os.link(temporary, path)
    except FileExistsError:
        if path.read_bytes() != data:
            raise Phase3H3H4FunctionalResidueSpuriousError(
                f"concurrent create-once conflict at {path}"
            )
        return path, False
    finally:
        temporary.unlink(missing_ok=True)
    return path, True


def _inventory(root: Path) -> tuple[tuple[str, int, int, str], ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or any(path.is_symlink() for path in root.rglob("*")):
        raise Phase3H3H4FunctionalResidueSpuriousError("formal tree contains symlink")
    return tuple(
        (
            path.relative_to(root).as_posix(),
            path.stat().st_size,
            path.stat().st_mtime_ns,
            _raw_sha256(path),
        )
        for path in sorted(item for item in root.rglob("*") if item.is_file())
    )


def _formal_objects(
    *,
    result: Mapping[str, Any],
    spec_hash: str,
    comparison: Mapping[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "ordered_profiles": list(PROFILE_ORDER),
            "factor_order": list(FACTOR_ORDER),
            "maximum_pole_order": MAX_POLE_ORDER,
            "exact_limit_basis_transform_required": True,
            "comparison_used_as_functional_residue_proof": False,
            "synthetic_only": bool(result["synthetic_only"]),
        },
    )
    freeze = make_artifact(
        artifact_type=FREEZE_TYPE,
        spec_hash=spec_hash,
        upstream_hashes=[contract["content_hash"]],
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "stream_manifest_sha256": result["stream_manifest_sha256"],
            "stream_clean_sha256": result["stream_clean_sha256"],
            "stream_total_root_sha256": result["stream_total_root_sha256"],
            "comparison_scientific_spec_sha256": comparison[
                "scientific_spec_sha256"
            ],
            "comparison_manifest_sha256": comparison["manifest_sha256"],
            "comparison_clean_replay_sha256": comparison["clean_replay_sha256"],
            "target_comparison_gate": True,
            "comparison_used_as_functional_residue_proof": False,
            "external_target_module_imported": False,
            "superseded_root_read": False,
            "synthetic_only": bool(result["synthetic_only"]),
        },
    )
    artifacts: dict[str, dict[str, Any]] = {
        f"{CONTRACT_TYPE}/{contract['content_hash']}.json": contract,
        f"{FREEZE_TYPE}/{freeze['content_hash']}.json": freeze,
    }
    profile_by_id = {record["profile_id"]: record for record in result["profiles"]}
    factor_by_key = {
        (record["profile_id"], record["factor_id"]): record
        for record in result["factors"]
    }
    profile_artifacts: dict[str, dict[str, Any]] = {}
    factor_artifacts: list[dict[str, Any]] = []
    for profile_id in PROFILE_ORDER:
        record = profile_by_id[profile_id]
        artifact = make_artifact(
            artifact_type=PROFILE_TYPE,
            spec_hash=spec_hash,
            upstream_hashes=[freeze["content_hash"]],
            payload={"schema_version": 1, "stage_id": STAGE_ID, **record},
        )
        profile_artifacts[profile_id] = artifact
        artifacts[f"{PROFILE_TYPE}/{artifact['content_hash']}.json"] = artifact
        for factor_id in FACTOR_ORDER:
            factor_record = factor_by_key[(profile_id, factor_id)]
            factor_artifact = make_artifact(
                artifact_type=FACTOR_TYPE,
                spec_hash=spec_hash,
                upstream_hashes=[artifact["content_hash"]],
                payload={"schema_version": 1, "stage_id": STAGE_ID, **factor_record},
            )
            factor_artifacts.append(factor_artifact)
            artifacts[f"{FACTOR_TYPE}/{factor_artifact['content_hash']}.json"] = (
                factor_artifact
            )
    ready_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": "EXACT_FOUR_FUNCTION_RESIDUE_SPURIOUS_GATE_PASS",
        "functional_gate_sha256": result["functional_gate_sha256"],
        "profile_count": 4,
        "factor_gate_count": 76,
        "ordered_profile_artifact_roots": [
            profile_artifacts[profile_id]["content_hash"] for profile_id in PROFILE_ORDER
        ],
        "ordered_factor_artifact_roots_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in factor_artifacts]
        ),
        "postfreeze_target_comparison_gate": True,
        "comparison_used_as_functional_residue_proof": False,
        "functional_residue_gate_verified": True,
        "spurious_pole_cancellation_verified": True,
        "adjacent_factorization_target_verified": False,
        "H3_H4_amplitude_finite_gate": False,
        "synthetic_only": bool(result["synthetic_only"]),
        "scientific_full_numerator_certificate": False,
    }
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=spec_hash,
        upstream_hashes=[artifact["content_hash"] for artifact in factor_artifacts],
        payload={**ready_core, "ready_evidence_sha256": canonical_json_hash(ready_core)},
    )
    artifacts[f"{READY_TYPE}/{ready['content_hash']}.json"] = ready
    if len(artifacts) != 83:
        raise Phase3H3H4FunctionalResidueSpuriousError("formal prefix count changed")
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec_hash,
        root_hashes=[ready["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "exact_functional_residue_spurious"},
    )
    return artifacts, manifest


def _write_prefix(
    root: Path,
    artifacts: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
) -> tuple[int, int]:
    writes = 0
    for logical in sorted(artifacts):
        path, created = _create_once(root, artifacts[logical])
        if path.relative_to(root).as_posix() != logical:
            raise Phase3H3H4FunctionalResidueSpuriousError(
                "formal logical path changed"
            )
        writes += int(created)
    _path, created = _create_once(root, manifest)
    writes += int(created)
    return writes, len(artifacts) + 1


def _verify_formal_prefix(
    root: Path, manifest_sha256: str, *, allow_clean: bool
) -> dict[str, Any]:
    root = root.resolve(strict=True)
    manifest_path = root / BUNDLE_MANIFEST_TYPE / f"{manifest_sha256}.json"
    verification = verify_bundle_manifest(
        manifest_path,
        bundle_root=root,
        expected_manifest_hash=manifest_sha256,
    )
    if verification.artifact_count != 83 or len(verification.root_hashes) != 1:
        raise Phase3H3H4FunctionalResidueSpuriousError("formal bundle shape changed")
    clean_paths = sorted((root / CLEAN_TYPE).glob("*.json")) if (root / CLEAN_TYPE).exists() else []
    if (not allow_clean and clean_paths) or len(clean_paths) > 1:
        raise Phase3H3H4FunctionalResidueSpuriousError("formal clean-root count changed")
    expected_count = 84 + (1 if clean_paths else 0)
    inventory = _inventory(root)
    if len(inventory) != expected_count:
        raise Phase3H3H4FunctionalResidueSpuriousError("formal inventory changed")
    manifest_mtime = manifest_path.stat().st_mtime_ns
    member_mtimes = [
        (root / record["path"]).stat().st_mtime_ns
        for record in read_artifact(manifest_path)["payload"]["members"]
    ]
    if any(value > manifest_mtime for value in member_mtimes):
        raise Phase3H3H4FunctionalResidueSpuriousError("manifest is not root-last")
    if clean_paths and clean_paths[0].stat().st_mtime_ns < manifest_mtime:
        raise Phase3H3H4FunctionalResidueSpuriousError("clean replay is not root-last")
    return {
        "manifest_sha256": manifest_sha256,
        "artifact_count": verification.artifact_count,
        "ready_sha256": verification.root_hashes[0],
        "clean_path": clean_paths[0] if clean_paths else None,
        "inventory": inventory,
    }


def build_formal_from_bundle(
    bundle: ExactFunctionalBundle,
    *,
    artifact_root: Path,
    spec_hash: str,
    comparison_audit: Mapping[str, Any],
    authorization: FormalAuthorization,
) -> dict[str, Any]:
    """Write a deterministic 83-member prefix and manifest, never a clean root."""

    _require_sha256(spec_hash, "scientific StageSpec hash")
    if (
        authorization.build_authorized is not True
        or authorization.full_stream_total_root_sha256
        != bundle.stream_total_root_sha256
        or authorization.synthetic_only != bundle.synthetic_only
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError("formal build is not authorized")
    if artifact_root.is_symlink():
        raise Phase3H3H4FunctionalResidueSpuriousError("artifact root is a symlink")
    result = execute_exact_functional_gate(bundle)
    artifacts, manifest = _formal_objects(
        result=result, spec_hash=spec_hash, comparison=comparison_audit
    )
    root = artifact_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any((root / BUNDLE_MANIFEST_TYPE).glob("*.json")):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "a manifest already closes this formal root"
        )
    writes, count = _write_prefix(root, artifacts, manifest)
    if writes != count:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "new formal build did not create the whole prefix"
        )
    verified = _verify_formal_prefix(root, manifest["content_hash"], allow_clean=False)
    return {
        "status": BUILT_STATUS,
        "manifest_sha256": manifest["content_hash"],
        "ready_sha256": verified["ready_sha256"],
        "formal_prefix_artifact_count": 83,
        "formal_build_file_count": 84,
        "manifest_root_last": True,
        "fresh_replay_complete": False,
        "synthetic_only": bundle.synthetic_only,
    }


def replay_formal_from_bundle(
    bundle: ExactFunctionalBundle,
    manifest_sha256: str,
    *,
    artifact_root: Path,
    spec_hash: str,
    comparison_audit: Mapping[str, Any],
    authorization: FormalAuthorization,
) -> dict[str, Any]:
    """Fresh exact recomputation, zero prefix writes, then append one clean root."""

    manifest_sha256 = _require_sha256(manifest_sha256, "manifest hash")
    if (
        authorization.fresh_replay_authorized is not True
        or authorization.full_stream_total_root_sha256
        != bundle.stream_total_root_sha256
        or authorization.synthetic_only != bundle.synthetic_only
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError("fresh replay is not authorized")
    root = artifact_root.resolve(strict=True)
    before = _inventory(root)
    _verify_formal_prefix(root, manifest_sha256, allow_clean=False)
    result = execute_exact_functional_gate(bundle)
    artifacts, rebuilt_manifest = _formal_objects(
        result=result, spec_hash=spec_hash, comparison=comparison_audit
    )
    if rebuilt_manifest["content_hash"] != manifest_sha256:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "fresh exact replay changed manifest root"
        )
    writes, _count = _write_prefix(root, artifacts, rebuilt_manifest)
    if writes != 0 or _inventory(root) != before:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "fresh replay changed formal prefix before clean"
        )
    clean_core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": PUBLIC_REPLAY_PENDING_STATUS,
        "manifest_sha256": manifest_sha256,
        "ready_sha256": _verify_formal_prefix(
            root, manifest_sha256, allow_clean=False
        )["ready_sha256"],
        "full_stream_total_root_sha256": bundle.stream_total_root_sha256,
        "fresh_four_function_gate_recomputed": True,
        "zero_write_prefix_rebuild_before_clean": True,
        "clean_replay_root_last": True,
        "functional_residue_gate_verified": True,
        "spurious_pole_cancellation_verified": True,
        "comparison_used_as_functional_residue_proof": False,
        "H3_H4_amplitude_finite_gate": False,
        "synthetic_only": bundle.synthetic_only,
    }
    clean = make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=spec_hash,
        upstream_hashes=[manifest_sha256],
        payload={**clean_core, "clean_evidence_sha256": canonical_json_hash(clean_core)},
    )
    _path, created = _create_once(root, clean)
    if not created:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "fresh replay clean root already existed"
        )
    verified = _verify_formal_prefix(root, manifest_sha256, allow_clean=True)
    total = canonical_json_hash(
        {"manifest_sha256": manifest_sha256, "clean_sha256": clean["content_hash"]}
    )
    return {
        "status": PUBLIC_REPLAY_PENDING_STATUS,
        "manifest_sha256": manifest_sha256,
        "ready_sha256": verified["ready_sha256"],
        "clean_sha256": clean["content_hash"],
        "registered_total_root_sha256": total,
        "zero_write_prefix_rebuild_before_clean": True,
        "clean_replay_root_last": True,
        "synthetic_only": bundle.synthetic_only,
    }


def public_zero_write_replay_from_bundle(
    bundle: ExactFunctionalBundle,
    manifest_sha256: str,
    clean_sha256: str,
    *,
    artifact_root: Path,
    spec_hash: str,
    comparison_audit: Mapping[str, Any],
    authorization: FormalAuthorization,
) -> dict[str, Any]:
    """Registered public replay; every byte and timestamp must remain unchanged."""

    manifest_sha256 = _require_sha256(manifest_sha256, "manifest hash")
    clean_sha256 = _require_sha256(clean_sha256, "clean hash")
    if (
        authorization.public_zero_write_replay_authorized is not True
        or authorization.full_stream_total_root_sha256
        != bundle.stream_total_root_sha256
        or authorization.synthetic_only != bundle.synthetic_only
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "public zero-write replay is not authorized"
        )
    root = artifact_root.resolve(strict=True)
    before = _inventory(root)
    verified = _verify_formal_prefix(root, manifest_sha256, allow_clean=True)
    clean_path = verified["clean_path"]
    if clean_path is None:
        raise Phase3H3H4FunctionalResidueSpuriousError("registered clean root missing")
    read_artifact(clean_path, expected_content_hash=clean_sha256)
    result = execute_exact_functional_gate(bundle)
    artifacts, manifest = _formal_objects(
        result=result, spec_hash=spec_hash, comparison=comparison_audit
    )
    if manifest["content_hash"] != manifest_sha256:
        raise Phase3H3H4FunctionalResidueSpuriousError("public replay changed manifest")
    writes, _count = _write_prefix(root, artifacts, manifest)
    if writes != 0 or _inventory(root) != before:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "registered public replay was not zero-write"
        )
    return {
        "status": REGISTERED_STATUS,
        "manifest_sha256": manifest_sha256,
        "clean_sha256": clean_sha256,
        "registered_public_replay_zero_write": True,
        "inventory_file_count": len(before),
        "synthetic_only": bundle.synthetic_only,
    }


def build_registered_formal_gate(
    *,
    spec_path: Path = DEFAULT_SPEC_PATH,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Production entry point; currently fails before opening function payloads."""

    spec = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    if registry["registration_state"] != "DRAFT_PENDING_BUILD" or registry[
        "build_authorized"
    ] is not True:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "production formal build is blocked on four function roots"
        )
    resource = production_runtime_gate()
    comparison = _validate_comparison_lineage(spec)
    bundle = _parse_full_stream_bundle(spec)
    authorization = FormalAuthorization(
        bundle.stream_total_root_sha256, True, False, False, False
    )
    result = build_formal_from_bundle(
        bundle,
        artifact_root=artifact_root,
        spec_hash=scientific_stage_spec_hash(spec),
        comparison_audit=comparison,
        authorization=authorization,
    )
    return {**result, "resource_gate": resource}


def replay_registered_formal_gate(
    manifest_sha256: str,
    *,
    spec_path: Path = DEFAULT_SPEC_PATH,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Production fresh replay after a manifest has been source-pinned."""

    spec = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        registry["registration_state"] != "BUILT_REPLAY_PENDING"
        or registry["fresh_replay_authorized"] is not True
        or registry["registered_manifest_sha256"] != manifest_sha256
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "production fresh replay is not authorized"
        )
    resource = production_runtime_gate()
    comparison = _validate_comparison_lineage(spec)
    bundle = _parse_full_stream_bundle(spec)
    authorization = FormalAuthorization(
        bundle.stream_total_root_sha256, False, True, False, False
    )
    result = replay_formal_from_bundle(
        bundle,
        manifest_sha256,
        artifact_root=artifact_root,
        spec_hash=scientific_stage_spec_hash(spec),
        comparison_audit=comparison,
        authorization=authorization,
    )
    return {**result, "resource_gate": resource}


def public_registered_formal_gate(
    *,
    spec_path: Path = DEFAULT_SPEC_PATH,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Production registered replay with a strict zero-write inventory check."""

    spec = load_stage_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        registry["registration_state"]
        not in {"REGISTERED_PUBLIC_REPLAY_PENDING", "REGISTERED"}
        or registry["public_zero_write_replay_authorized"] is not True
    ):
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "production public replay is not authorized"
        )
    resource = production_runtime_gate()
    comparison = _validate_comparison_lineage(spec)
    bundle = _parse_full_stream_bundle(spec)
    if bundle.stream_total_root_sha256 != spec["upstream_contract"][
        "full_functional_stream"
    ]["registered_total_root_sha256"]:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "registered public replay full-stream root changed"
        )
    authorization = FormalAuthorization(
        bundle.stream_total_root_sha256, False, False, True, False
    )
    result = public_zero_write_replay_from_bundle(
        bundle,
        registry["registered_manifest_sha256"],
        registry["registered_clean_sha256"],
        artifact_root=artifact_root,
        spec_hash=scientific_stage_spec_hash(spec),
        comparison_audit=comparison,
        authorization=authorization,
    )
    total = canonical_json_hash(
        {
            "manifest_sha256": registry["registered_manifest_sha256"],
            "clean_sha256": registry["registered_clean_sha256"],
        }
    )
    if total != registry["registered_total_root_sha256"]:
        raise Phase3H3H4FunctionalResidueSpuriousError(
            "registered formal total root changed"
        )
    return {**result, "registered_total_root_sha256": total, "resource_gate": resource}


__all__ = [
    "ADJACENT_FACTORS",
    "BLOCKED_STATUS",
    "DRAFT_STATUS",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DIMENSION_FACTORS",
    "ExactFunctionProfile",
    "ExactFunctionalBundle",
    "FACTOR_ORDER",
    "FormalAuthorization",
    "KINEMATIC_REDUCTION_FACTORS",
    "LimitBasisTransform",
    "MAX_POLE_ORDER",
    "NONADJACENT_FACTORS",
    "PROFILE_BRANCH_NAMESPACE",
    "PROFILE_ORDER",
    "PUBLIC_REPLAY_PENDING_STATUS",
    "Phase3H3H4FunctionalResidueSpuriousError",
    "build_formal_from_bundle",
    "build_registered_formal_gate",
    "exact_principal_part",
    "exact_valuation",
    "execute_exact_functional_gate",
    "factor_carriers",
    "identity_limit_bases",
    "load_stage_spec",
    "production_runtime_gate",
    "public_registered_formal_gate",
    "public_zero_write_replay_from_bundle",
    "replay_formal_from_bundle",
    "replay_registered_formal_gate",
    "run_readiness_audit",
    "scientific_stage_spec_hash",
]
