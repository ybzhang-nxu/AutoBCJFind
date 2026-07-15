"""Freeze-first H3/H4 candidate versus mixed-sign target comparison v2.

This successor never evaluates an external target formula.  It consumes two
already frozen, content-addressed trees: the 48-cell finite-candidate assembly
and the 48-cell mixed-sign BDK target.  Both complete CAS trees, their terminal
manifests, ordered READY/certificate roots, and independent clean-replay roots
are verified before any prediction or target value field is consumed.

Each cell compares the certified 192- and 224-bit Acb rectangles.  Containment
or rectangle overlap passes directly; otherwise an explicitly serialized
absolute-plus-relative ball certificate may pass.  Midpoint-only comparison is
impossible.  Point, helicity, scheme, spinor sheet, transported path, +i0
prescription, and amplitude normalization are bound before numerical work.

Both upstream trees are final-pinned in the checked-in spec.  The comparison
build itself remains unregistered and every formal write is unauthorized.
Synthetic helpers exercise the later state machine without promoting a
scientific claim.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from flint import acb, arb, ctx
import yaml

from . import phase3_h3_h4_bdk_mixed_sign_path_target as target_stage
from . import phase3_h3_h4_finite_candidate_assembly as candidate_stage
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
    ROOT / "specs/phase3_h3_h4_postfreeze_external_target_comparison_v2_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = (
    ROOT / "artifacts/phase3-h3-h4-postfreeze-external-target-comparison-v2"
)

STAGE_ID = "5pt-phase3-h3-h4-postfreeze-external-target-comparison-v2"
PENDING_STATUS = "PENDING_POSTFREEZE_COMPARISON_BUILD"
VERIFIED_STATUS = "PHASE3_H3_H4_POSTFREEZE_MIXED_SIGN_COMPARISON_V2_VERIFIED"

CONTRACT_TYPE = "Phase3H3H4PostfreezeComparisonV2Contract"
FREEZE_TYPE = "Phase3H3H4PostfreezeComparisonV2FreezeEvidence"
OUTCOME_TYPE = "Phase3H3H4PostfreezeComparisonV2OutcomeChunk"
READY_TYPE = "Phase3H3H4PostfreezeComparisonV2Ready"
CLEAN_TYPE = "Phase3H3H4PostfreezeComparisonV2CleanReplay"

CANDIDATE_PREDICTION_TYPE = "Phase3H3H4FinitePredictionChunk"
CANDIDATE_READY_TYPE = "Phase3H3H4FiniteCandidateAssemblyReady"
CANDIDATE_CLEAN_TYPE = "Phase3H3H4FiniteCandidateAssemblyCleanReplay"
TARGET_CHUNK_TYPE = "Phase3H3H4BDKMixedSignTargetChunk"
TARGET_CERTIFICATE_TYPE = "Phase3H3H4BDKMixedSignTargetCertificate"
TARGET_CLEAN_TYPE = "Phase3H3H4BDKMixedSignTargetCleanReplay"

POINT_ORDER = (
    "complex_generic_0",
    "complex_generic_1",
    "complex_generic_2",
    "complex_generic_3",
    "complex_generic_4",
    "complex_generic_0_parity_conjugate",
    "complex_generic_1_parity_conjugate",
    "physical_2to3_request_0",
    "physical_2to3_request_1",
    "physical_2to3_request_2",
    "physical_2to3_request_3",
    "physical_2to3_request_4",
)
TARGET_HELICITY_ORDER = ("H3", "H4")
CANDIDATE_HELICITY = {
    "H3": "H3_adjacent_MHV",
    "H4": "H4_nonadjacent_MHV",
}
SCHEME_ORDER = ("FDH", "HV")
CELL_ORDER = tuple(
    (point_id, helicity_id, scheme)
    for point_id in POINT_ORDER
    for helicity_id in TARGET_HELICITY_ORDER
    for scheme in SCHEME_ORDER
)
CELL_COUNT = 48
PRECISIONS = (192, 224)
MINIMUM_RELATIVE_ACCURACY_BITS = {192: 120, 224: 140}

POINT_CLASSES = (
    *("complex_base" for _ in range(5)),
    *("complex_parity" for _ in range(2)),
    *("physical_2to3" for _ in range(5)),
)
SPINOR_SHEETS = (
    *("positive_complex_sheet" for _ in range(5)),
    *("parity_conjugate_complex_sheet" for _ in range(2)),
    *("frozen_physical_spinor_sheet" for _ in range(5)),
)
PATH_IDS = (
    *POINT_ORDER[:5],
    POINT_ORDER[0],
    POINT_ORDER[1],
    *POINT_ORDER[7:],
)

NORMALIZATION = {
    "global_i_stripped": True,
    "c_Gamma_stripped": True,
    "leading_color": "pure_gluon_A^[1]_{5;1}",
    "renormalization": "MSbar",
    "mu_squared": 1,
}
ANALYTIC_CONTINUATION = {
    "prescription": "+i0",
    "continuous_path_transport": True,
    "endpoint_principal_log_or_polylog_fallback": False,
    "log_method": "Euclidean_anchor_plus_integral_dlog",
    "dilog_method": "public_complex_scalar_transport_dilog",
}

FORBIDDEN_OLD_TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
    "autobcj_minireplay.all_plus_benchmark",
)


class Phase3H3H4PostfreezeComparisonV2Error(RuntimeError):
    """A pin, freeze, identity, ball, formal, or replay invariant changed."""


class UpstreamFreezePending(Phase3H3H4PostfreezeComparisonV2Error):
    """One or both independently replayed input trees are not registered."""


@dataclass(frozen=True, slots=True)
class ReplayResult:
    status: str
    ordered_outcomes_sha256: str
    ready_sha256: str
    manifest_sha256: str
    clean_replay_sha256: str | None
    file_count: int
    write_count: int
    target_comparison_gate: bool
    H3_H4_amplitude_finite_gate: bool


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader rejecting duplicate keys recursively."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    output: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in output
        except TypeError as exc:
            raise Phase3H3H4PostfreezeComparisonV2Error(
                "unhashable StageSpec key"
            ) from exc
        if duplicate:
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"duplicate StageSpec YAML key rejected: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    if set(value) != expected:
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"{label} keys changed: missing={sorted(expected-set(value))}, "
            f"extra={sorted(set(value)-expected)}"
        )


def _is_hash(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and value == value.lower()
        and all(character in "0123456789abcdef" for character in value)
    )


def _require_hash(value: Any, label: str) -> str:
    if not _is_hash(value):
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"{label} is not a lowercase SHA-256"
        )
    return str(value)


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"cannot read pinned path: {path}"
        ) from exc
    return digest.hexdigest()


def _pending_input(side: str) -> dict[str, Any]:
    prefix = side.upper()
    if side == "candidate":
        return {
            "registration_state": "PENDING",
            "artifact_root": "artifacts/phase3-h3-h4-finite-candidate-assembly",
            "stage_id": "5pt-phase3-h3-h4-finite-candidate-assembly-v1",
            "scientific_spec_sha256": (
                "9dba272472867fa4d324916831288bbbb9dffcbfeb8f19a79e1b06c1ef1446da"
            ),
            "manifest_sha256": f"PENDING_{prefix}_FINAL_MANIFEST",
            "ready_sha256": f"PENDING_{prefix}_READY",
            "ordered_chunks_sha256": f"PENDING_{prefix}_ORDERED_CHUNKS",
            "clean_replay_sha256": f"PENDING_{prefix}_CLEAN_REPLAY",
            "chunk_artifact_type": CANDIDATE_PREDICTION_TYPE,
            "terminal_artifact_type": CANDIDATE_READY_TYPE,
            "clean_artifact_type": CANDIDATE_CLEAN_TYPE,
            "chunk_count": CELL_COUNT,
        }
    return {
        "registration_state": "PENDING",
        "artifact_root": "artifacts/phase3-h3-h4-bdk-mixed-sign-path-target",
        "stage_id": "5pt-phase3-h3-h4-bdk-mixed-sign-path-target-v1",
        "scientific_spec_sha256": (
            "419c7d4ed8221c403eb224754c11984cc5241c90170f9e701dc214fc5f3179f6"
        ),
        "contract_sha256": f"PENDING_{prefix}_CONTRACT",
        "exact_audit_sha256": f"PENDING_{prefix}_EXACT_AUDIT",
        "manifest_sha256": f"PENDING_{prefix}_FINAL_MANIFEST",
        "certificate_sha256": f"PENDING_{prefix}_CERTIFICATE",
        "ordered_chunks_sha256": f"PENDING_{prefix}_ORDERED_CHUNKS",
        "clean_replay_sha256": f"PENDING_{prefix}_CLEAN_REPLAY",
        "chunk_artifact_type": TARGET_CHUNK_TYPE,
        "terminal_artifact_type": TARGET_CERTIFICATE_TYPE,
        "clean_artifact_type": TARGET_CLEAN_TYPE,
        "chunk_count": CELL_COUNT,
    }


def _pending_formal_registry() -> dict[str, Any]:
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


def _pending_claim() -> dict[str, Any]:
    return {
        "status": PENDING_STATUS,
        "both_complete_CAS_trees_and_clean_roots_verified": False,
        "ordered_candidate_target_cell_count": 0,
        "required_cell_count": CELL_COUNT,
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


def _registered_claim() -> dict[str, Any]:
    return {
        "status": VERIFIED_STATUS,
        "both_complete_CAS_trees_and_clean_roots_verified": True,
        "ordered_candidate_target_cell_count": CELL_COUNT,
        "required_cell_count": CELL_COUNT,
        "all_192_224_ball_comparisons_passed": True,
        "midpoint_only_comparison_used": False,
        "target_comparison_gate": True,
        "residue_gate_executed": False,
        "spurious_pole_cancellation_verified": False,
        "H3_H4_amplitude_finite_gate": False,
        "old_Euclidean_target_read": False,
        "formal_artifacts_written": True,
        "scientific_full_numerator_certificate": False,
    }


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    view["status"] = PENDING_STATUS
    view["formal_registry"] = _pending_formal_registry()
    view["claim_boundary"] = _pending_claim()
    return view


def scientific_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def _validate_source_pins(pins: Mapping[str, Any]) -> None:
    expected = {
        "module",
        "script",
        "test",
        "documentation",
        "artifact_dag",
        "finite_module",
        "finite_spec_science",
        "mixed_sign_target_module",
        "mixed_sign_target_spec_science",
        "forbidden_old_target_modules",
    }
    _exact_keys(pins, expected, "source_pins")
    for pin_id in sorted(
        expected
        - {
            "finite_spec_science",
            "mixed_sign_target_spec_science",
            "forbidden_old_target_modules",
        }
    ):
        record = _mapping(pins[pin_id], f"source_pins.{pin_id}")
        _exact_keys(record, {"path", "raw_sha256"}, f"source_pins.{pin_id}")
        logical = record["path"]
        if not isinstance(logical, str) or not logical or Path(logical).is_absolute():
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"invalid source path: {pin_id}"
            )
        observed = _sha256_file((ROOT / logical).resolve(strict=True))
        if observed != _require_hash(record["raw_sha256"], f"{pin_id}.raw_sha256"):
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"stale source pin: {pin_id}"
            )
    for pin_id, loader, hasher in (
        ("finite_spec_science", candidate_stage.load_spec, lambda value: value[2]),
        (
            "mixed_sign_target_spec_science",
            target_stage.load_stage_spec,
            lambda value: target_stage.stage_spec_scientific_hash(value),
        ),
    ):
        record = _mapping(pins[pin_id], f"source_pins.{pin_id}")
        _exact_keys(
            record,
            {"path", "raw_sha256", "scientific_sha256"},
            f"source_pins.{pin_id}",
        )
        source_path = ROOT / record["path"]
        observed_raw = _sha256_file(source_path.resolve(strict=True))
        if observed_raw != _require_hash(
            record["raw_sha256"], f"{pin_id}.raw_sha256"
        ):
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"stale registered StageSpec raw pin: {pin_id}"
            )
        loaded = loader(source_path)
        observed = hasher(loaded)
        if observed != _require_hash(
            record["scientific_sha256"], f"{pin_id}.scientific_sha256"
        ):
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"stale scientific source pin: {pin_id}"
            )
    forbidden = list(
        _sequence(pins["forbidden_old_target_modules"], "old target denylist")
    )
    if forbidden != list(FORBIDDEN_OLD_TARGET_MODULES):
        raise Phase3H3H4PostfreezeComparisonV2Error("old target denylist changed")


def _validate_endpoint_registry(rows: Sequence[Any]) -> None:
    if len(rows) != len(POINT_ORDER):
        raise Phase3H3H4PostfreezeComparisonV2Error("endpoint count changed")
    for ordinal, (raw, point_id, point_class, sheet, path_id) in enumerate(
        zip(
            rows,
            POINT_ORDER,
            POINT_CLASSES,
            SPINOR_SHEETS,
            PATH_IDS,
            strict=True,
        )
    ):
        row = _mapping(raw, f"endpoint {ordinal}")
        _exact_keys(
            row,
            {"point_ordinal", "point_id", "point_class", "spinor_sheet", "path_id"},
            f"endpoint {ordinal}",
        )
        if row != {
            "point_ordinal": ordinal,
            "point_id": point_id,
            "point_class": point_class,
            "spinor_sheet": sheet,
            "path_id": path_id,
        }:
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"endpoint registry changed: {ordinal}"
            )


def _input_ready(record: Mapping[str, Any]) -> bool:
    root_keys = (
        ("manifest_sha256", "ready_sha256", "ordered_chunks_sha256", "clean_replay_sha256")
        if "ready_sha256" in record
        else (
            "contract_sha256",
            "exact_audit_sha256",
            "manifest_sha256",
            "certificate_sha256",
            "ordered_chunks_sha256",
            "clean_replay_sha256",
        )
    )
    return record["registration_state"] == "REGISTERED" and all(
        _is_hash(record[key]) for key in root_keys
    )


def _validate_input_record(
    record: Mapping[str, Any], *, side: str
) -> None:
    pending = _pending_input(side)
    _exact_keys(record, set(pending), f"{side} input")
    if record["registration_state"] == "PENDING":
        if dict(record) != pending:
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"pending {side} boundary changed"
            )
        return
    if record["registration_state"] != "REGISTERED":
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"unknown {side} registration state"
        )
    for key, value in pending.items():
        if key in {
            "registration_state",
            "contract_sha256",
            "exact_audit_sha256",
            "manifest_sha256",
            "ready_sha256",
            "certificate_sha256",
            "ordered_chunks_sha256",
            "clean_replay_sha256",
        }:
            continue
        if record[key] != value:
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"registered {side} contract changed: {key}"
            )
    root_keys = [
        key
        for key in (
            "contract_sha256",
            "exact_audit_sha256",
            "manifest_sha256",
            "ready_sha256",
            "certificate_sha256",
            "ordered_chunks_sha256",
            "clean_replay_sha256",
        )
        if key in record
    ]
    for key in root_keys:
        _require_hash(record[key], f"{side}.{key}")


def validate_spec(spec: Mapping[str, Any]) -> None:
    root = _mapping(spec, "StageSpec")
    _exact_keys(
        root,
        {
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "candidate_input",
            "target_input",
            "freeze_first_contract",
            "endpoint_registry",
            "identity_contract",
            "comparison_contract",
            "formal_contract",
            "formal_registry",
            "claim_boundary",
        },
        "StageSpec",
    )
    if (
        root["schema_version"] != 1
        or root["stage_id"] != STAGE_ID
        or root["scope"]
        != "freeze_first_48_cell_candidate_vs_mixed_sign_target_Acb_ball_comparison"
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error("StageSpec identity changed")
    _validate_source_pins(_mapping(root["source_pins"], "source_pins"))
    candidate = _mapping(root["candidate_input"], "candidate input")
    target = _mapping(root["target_input"], "target input")
    _validate_input_record(candidate, side="candidate")
    _validate_input_record(target, side="target")
    if root["freeze_first_contract"] != {
        "verify_both_complete_CAS_trees_before_value_field_access": True,
        "verify_manifest_member_dependency_closure": True,
        "verify_exact_recursive_inventory_no_symlinks": True,
        "verify_manifest_root_last_and_clean_terminal_root_last": True,
        "verify_candidate_READY_order_before_prediction_ball_access": True,
        "verify_target_certificate_order_before_target_chunk_access": True,
        "freeze_phase_prediction_or_target_value_field_access_count": 0,
        "reread_ordered_chunks_only_after_both_freezes_pass": True,
    }:
        raise Phase3H3H4PostfreezeComparisonV2Error("freeze-first contract changed")
    endpoints = list(_sequence(root["endpoint_registry"], "endpoint registry"))
    _validate_endpoint_registry(endpoints)
    if root["identity_contract"] != {
        "cell_order": "point_then_helicity_then_scheme",
        "point_order": list(POINT_ORDER),
        "target_helicity_order": list(TARGET_HELICITY_ORDER),
        "candidate_helicity_by_target": dict(CANDIDATE_HELICITY),
        "scheme_order": list(SCHEME_ORDER),
        "prescription": "+i0",
        "analytic_continuation": ANALYTIC_CONTINUATION,
        "normalization": NORMALIZATION,
        "point_helicity_scheme_branch_i0_normalization_exact_match_required": True,
    }:
        raise Phase3H3H4PostfreezeComparisonV2Error("identity contract changed")
    if root["comparison_contract"] != {
        "backend": "python-flint-acb",
        "precision_bits": [192, 224],
        "direct_acceptance": [
            "candidate_contains_target",
            "target_contains_candidate",
            "closed_rectangle_overlap",
        ],
        "certified_fallback": "absolute_plus_relative_ball_upper_bound",
        "absolute_tolerance_by_bits": {"192": "1e-24", "224": "1e-32"},
        "relative_tolerance_by_bits": {"192": "1e-24", "224": "1e-32"},
        "minimum_relative_accuracy_bits_by_bits": {"192": 120, "224": 140},
        "relative_scale_rule": "max_one_candidate_upper_target_upper",
        "both_precisions_required": True,
        "midpoint_only_acceptance_forbidden": True,
        "outcome_count": CELL_COUNT,
    }:
        raise Phase3H3H4PostfreezeComparisonV2Error("comparison contract changed")
    if root["formal_contract"] != {
        "artifact_root": "artifacts/phase3-h3-h4-postfreeze-external-target-comparison-v2",
        "ordered_artifact_types": [
            CONTRACT_TYPE,
            FREEZE_TYPE,
            f"48x{OUTCOME_TYPE}",
            READY_TYPE,
            BUNDLE_MANIFEST_TYPE,
            CLEAN_TYPE,
        ],
        "build_contract_freeze_48_outcomes_ready_manifest_root_last": True,
        "fresh_recompute_before_clean_append": True,
        "registered_public_replay_zero_write": True,
        "content_addressed_create_once": True,
        "recursive_inventory_exact_no_symlinks": True,
    }:
        raise Phase3H3H4PostfreezeComparisonV2Error("formal contract changed")
    registry = _mapping(root["formal_registry"], "formal registry")
    _exact_keys(registry, set(_pending_formal_registry()), "formal registry")
    state = registry["registration_state"]
    if state == "PENDING_INPUT_REGISTRATION":
        if dict(registry) != _pending_formal_registry():
            raise Phase3H3H4PostfreezeComparisonV2Error("pending formal registry changed")
    elif state in {"INPUTS_REGISTERED", "BUILD_REGISTERED", "FULLY_REGISTERED"}:
        if not (_input_ready(candidate) and _input_ready(target)):
            raise Phase3H3H4PostfreezeComparisonV2Error(
                "formal state precedes both input registrations"
            )
        if state == "INPUTS_REGISTERED":
            expected = {
                **_pending_formal_registry(),
                "registration_state": "INPUTS_REGISTERED",
            }
            if dict(registry) != expected:
                raise Phase3H3H4PostfreezeComparisonV2Error(
                    "inputs-registered formal boundary changed"
                )
        else:
            for key in (
                "contract_sha256",
                "freeze_evidence_sha256",
                "ordered_outcomes_sha256",
                "ready_sha256",
                "manifest_sha256",
            ):
                _require_hash(registry[key], f"formal_registry.{key}")
            if state == "BUILD_REGISTERED":
                if (
                    registry["build_authorized"] is not True
                    or registry["fresh_replay_authorized"] is not False
                    or registry["public_zero_write_replay_authorized"] is not False
                    or registry["clean_replay_sha256"] != "PENDING_COMPARISON_REPLAY"
                ):
                    raise Phase3H3H4PostfreezeComparisonV2Error(
                        "build registry changed"
                    )
            elif (
                registry["build_authorized"] is not False
                or registry["fresh_replay_authorized"] is not True
                or registry["public_zero_write_replay_authorized"] is not True
                or not _is_hash(registry["clean_replay_sha256"])
            ):
                raise Phase3H3H4PostfreezeComparisonV2Error(
                    "fully registered formal boundary changed"
                )
    else:
        raise Phase3H3H4PostfreezeComparisonV2Error("formal state changed")
    claim = _mapping(root["claim_boundary"], "claim boundary")
    _exact_keys(claim, set(_pending_claim()), "claim boundary")
    if root["status"] == PENDING_STATUS:
        if dict(claim) != _pending_claim() or state == "FULLY_REGISTERED":
            raise Phase3H3H4PostfreezeComparisonV2Error("pending claim changed")
    elif root["status"] == VERIFIED_STATUS:
        if dict(claim) != _registered_claim() or state != "FULLY_REGISTERED":
            raise Phase3H3H4PostfreezeComparisonV2Error("registered claim changed")
    else:
        raise Phase3H3H4PostfreezeComparisonV2Error("StageSpec status changed")


def load_spec(path: str | Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    spec_path = Path(path)
    try:
        raw = spec_path.read_bytes()
        parsed = yaml.load(raw.decode("utf-8"), Loader=_UniqueKeyLoader)
    except Phase3H3H4PostfreezeComparisonV2Error:
        raise
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"cannot load StageSpec: {exc}"
        ) from exc
    spec = dict(_mapping(parsed, "StageSpec"))
    validate_spec(spec)
    return spec, sha256(raw).hexdigest(), scientific_spec_hash(spec)


def _audit_no_old_target_imports(spec: Mapping[str, Any]) -> None:
    imports: set[str] = set()
    for pin_id in ("module", "script"):
        path = ROOT / spec["source_pins"][pin_id]["path"]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
    forbidden = []
    for imported in imports:
        normalized = imported.lstrip(".")
        for target in FORBIDDEN_OLD_TARGET_MODULES:
            if normalized == target or normalized.endswith(target.rsplit(".", 1)[-1]):
                forbidden.append(imported)
    if forbidden:
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"old Euclidean target import forbidden: {sorted(set(forbidden))}"
        )


def inspect_readiness(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH
) -> dict[str, Any]:
    spec, raw, science = load_spec(spec_path)
    _audit_no_old_target_imports(spec)
    candidate_ready = _input_ready(spec["candidate_input"])
    target_ready = _input_ready(spec["target_input"])
    blockers = []
    if not candidate_ready:
        blockers.append("FINAL_CANDIDATE_MANIFEST_READY_CHUNKS_CLEAN_ROOTS_PENDING")
    if not target_ready:
        blockers.append("FINAL_MIXED_SIGN_TARGET_MANIFEST_CHUNKS_CERT_CLEAN_ROOTS_PENDING")
    comparison_registered = (
        spec["status"] == VERIFIED_STATUS
        and spec["formal_registry"]["registration_state"] == "FULLY_REGISTERED"
        and spec["claim_boundary"]["target_comparison_gate"] is True
    )
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "stage_spec_raw_sha256": raw,
        "stage_spec_scientific_sha256": science,
        "candidate_input_registered": candidate_ready,
        "target_input_registered": target_ready,
        "ordered_blockers": blockers,
        "cell_count": CELL_COUNT,
        "precision_bits": list(PRECISIONS),
        "build_authorized": spec["formal_registry"]["build_authorized"],
        "prediction_or_target_value_fields_read": 0,
        "old_Euclidean_target_read": False,
        "persistent_write_count": 0,
        "target_comparison_gate": comparison_registered,
        "H3_H4_amplitude_finite_gate": False,
    }


def _safe_member_path(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise Phase3H3H4PostfreezeComparisonV2Error("unsafe manifest member path")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != value:
        raise Phase3H3H4PostfreezeComparisonV2Error("unsafe manifest member path")
    return value


def _tree_snapshot(root: Path) -> tuple[tuple[Any, ...], ...]:
    if not root.is_dir() or root.is_symlink():
        raise Phase3H3H4PostfreezeComparisonV2Error("formal CAS root is not a directory")
    rows = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise Phase3H3H4PostfreezeComparisonV2Error("formal CAS contains symlink")
        stat = path.stat()
        if path.is_dir():
            rows.append(("dir", relative, stat.st_mode, stat.st_ino, stat.st_mtime_ns))
        elif path.is_file():
            rows.append(
                (
                    "file",
                    relative,
                    stat.st_mode,
                    stat.st_ino,
                    stat.st_size,
                    stat.st_mtime_ns,
                    _sha256_file(path),
                )
            )
        else:
            raise Phase3H3H4PostfreezeComparisonV2Error(
                "unexpected CAS filesystem entry"
            )
    return tuple(rows)


def _verify_manifest_tree(
    record: Mapping[str, Any], *, side: str, artifact_root: Path
) -> dict[str, Any]:
    """Verify a complete CAS tree without consuming numerical value fields."""

    root = artifact_root.resolve(strict=True)
    manifest_root = _require_hash(record["manifest_sha256"], f"{side} manifest")
    clean_root = _require_hash(record["clean_replay_sha256"], f"{side} clean")
    manifest_path = root / BUNDLE_MANIFEST_TYPE / f"{manifest_root}.json"
    clean_path = root / record["clean_artifact_type"] / f"{clean_root}.json"
    manifest = read_artifact(manifest_path, expected_content_hash=manifest_root)
    if (
        manifest["artifact_type"] != BUNDLE_MANIFEST_TYPE
        or manifest["spec_hash"] != record["scientific_spec_sha256"]
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{side} manifest identity changed")
    payload = _mapping(manifest["payload"], f"{side} manifest payload")
    _exact_keys(payload, {"bundle_schema_version", "members", "root_hashes"}, f"{side} manifest")
    members = list(_sequence(payload["members"], f"{side} members"))
    expected_member_count = 54 if side == "candidate" else 51
    if len(members) != expected_member_count:
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{side} member count changed")
    member_paths: list[str] = []
    member_by_hash: dict[str, Mapping[str, Any]] = {}
    type_counts: dict[str, int] = {}
    latest_member_mtime = 0
    for raw_member in members:
        member = _mapping(raw_member, f"{side} manifest member")
        _exact_keys(
            member,
            {"artifact_type", "content_hash", "path", "spec_hash", "upstream_hashes"},
            f"{side} manifest member",
        )
        relative = _safe_member_path(member["path"])
        content_hash = _require_hash(member["content_hash"], f"{side} member hash")
        if relative != f"{member['artifact_type']}/{content_hash}.json":
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"{side} member logical path changed"
            )
        if member["spec_hash"] != record["scientific_spec_sha256"]:
            raise Phase3H3H4PostfreezeComparisonV2Error(f"{side} member science changed")
        path = root / relative
        if path.is_symlink() or not path.is_file():
            raise Phase3H3H4PostfreezeComparisonV2Error(f"{side} member file missing")
        # Full CAS verification occurs here.  The payload is parsed only by the
        # generic verifier and discarded; no numerical value field is accessed.
        artifact = read_artifact(path, expected_content_hash=content_hash)
        if (
            artifact["artifact_type"] != member["artifact_type"]
            or artifact["spec_hash"] != member["spec_hash"]
            or artifact["upstream_hashes"] != member["upstream_hashes"]
        ):
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"{side} member envelope changed"
            )
        member_paths.append(relative)
        if content_hash in member_by_hash:
            raise Phase3H3H4PostfreezeComparisonV2Error(f"duplicate {side} member hash")
        member_by_hash[content_hash] = member
        type_counts[member["artifact_type"]] = type_counts.get(member["artifact_type"], 0) + 1
        latest_member_mtime = max(latest_member_mtime, path.stat().st_mtime_ns)
    if len(set(member_paths)) != len(member_paths):
        raise Phase3H3H4PostfreezeComparisonV2Error(f"duplicate {side} member path")
    if side == "target":
        for artifact_type, root_key in (
            ("Phase3H3H4BDKMixedSignTargetContract", "contract_sha256"),
            ("Phase3H3H4BDKMixedSignTargetExactAudit", "exact_audit_sha256"),
        ):
            observed_roots = [
                content_hash
                for content_hash, member in member_by_hash.items()
                if member["artifact_type"] == artifact_type
            ]
            if observed_roots != [record[root_key]]:
                raise Phase3H3H4PostfreezeComparisonV2Error(
                    f"target {root_key} member pin changed"
                )
    verify_bundle_manifest(manifest_path, bundle_root=root)
    clean = read_artifact(clean_path, expected_content_hash=clean_root)
    clean_payload = _mapping(clean["payload"], f"{side} clean payload")
    expected_clean_payload = (
        {
            "schema_version": 1,
            "stage_id": record["stage_id"],
            "status": "PHASE3_H3_H4_FINITE_CANDIDATE_ASSEMBLY_FORMAL_REGISTERED",
            "manifest_sha256": manifest_root,
            "ready_sha256": record["ready_sha256"],
            "ordered_prediction_chunks_sha256": record["ordered_chunks_sha256"],
            "fresh_live_Laurent_scalar_and_P5_replays_complete": True,
            "all_build_objects_rebuilt_byte_identical": True,
            "formal_CAS_root_written_last": True,
            "residue_gate_executed": False,
            "spurious_pole_cancellation_verified": False,
            "post_freeze_target_read_authorized": False,
            "external_target_read": False,
            "H3_H4_amplitude_finite_gate": False,
        }
        if side == "candidate"
        else {
            "schema_version": 1,
            "stage_id": record["stage_id"],
            "status": "PHASE3_H3_H4_BDK_TARGET_FORMAL_REGISTERED",
            "contract_sha256": record["contract_sha256"],
            "exact_audit_sha256": record["exact_audit_sha256"],
            "ordered_target_chunks_sha256": record["ordered_chunks_sha256"],
            "certificate_sha256": record["certificate_sha256"],
            "target_manifest_sha256": manifest_root,
            "fresh_process_recomputed_all_48_target_cells": True,
            "all_build_objects_rebuilt_byte_identical": True,
            "finite_prediction_payload_values_read": False,
            "clean_replay_root_last": True,
            "H3_H4_amplitude_finite_gate": False,
        }
    )
    if (
        clean["artifact_type"] != record["clean_artifact_type"]
        or clean["spec_hash"] != record["scientific_spec_sha256"]
        or clean["upstream_hashes"] != [manifest_root]
        or dict(clean_payload) != expected_clean_payload
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{side} clean replay changed")
    expected_files = set(member_paths) | {
        f"{BUNDLE_MANIFEST_TYPE}/{manifest_root}.json",
        f"{record['clean_artifact_type']}/{clean_root}.json",
    }
    expected_dirs = {Path(relative).parent.as_posix() for relative in expected_files}
    observed_files: set[str] = set()
    observed_dirs: set[str] = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"{side} recursive inventory contains a symlink"
            )
        relative = path.relative_to(root).as_posix()
        if path.is_file():
            observed_files.add(relative)
        elif path.is_dir():
            observed_dirs.add(relative)
        else:
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"{side} recursive inventory contains an unexpected entry"
            )
    if observed_files != expected_files or observed_dirs != expected_dirs:
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"{side} recursive inventory is not exact"
        )
    if (
        manifest_path.stat().st_mtime_ns < latest_member_mtime
        or clean_path.stat().st_mtime_ns < manifest_path.stat().st_mtime_ns
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"{side} manifest/clean is not root-last"
        )
    terminal_root_key = "ready_sha256" if side == "candidate" else "certificate_sha256"
    terminal_root = _require_hash(record[terminal_root_key], f"{side} terminal root")
    if payload["root_hashes"] != [terminal_root] or manifest["upstream_hashes"] != [terminal_root]:
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{side} manifest roots changed")
    terminal_path = root / record["terminal_artifact_type"] / f"{terminal_root}.json"
    terminal = read_artifact(terminal_path, expected_content_hash=terminal_root)
    if terminal["artifact_type"] != record["terminal_artifact_type"]:
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{side} terminal type changed")
    if side == "candidate":
        ordered = terminal["payload"].get("ordered_prediction_chunk_sha256s")
        aggregate = terminal["payload"].get("ordered_prediction_chunks_sha256")
        if (
            terminal["payload"].get("prediction_count") != CELL_COUNT
            or terminal["payload"].get("Acb_primary_192_and_repeat_224_assembled") is not True
            or terminal["payload"].get("post_freeze_target_read_authorized") is not False
        ):
            raise Phase3H3H4PostfreezeComparisonV2Error("candidate READY changed")
    else:
        ordered = terminal["payload"].get("ordered_target_chunk_sha256s")
        aggregate = terminal["payload"].get("ordered_target_chunks_sha256")
        if (
            terminal["payload"].get("target_chunk_count") != CELL_COUNT
            or terminal["payload"].get("cell_order") != [list(row) for row in CELL_ORDER]
            or terminal["payload"].get("all_48_primary_repeat_Acb_rectangles_overlap")
            is not True
        ):
            raise Phase3H3H4PostfreezeComparisonV2Error("target certificate changed")
    if (
        not isinstance(ordered, list)
        or len(ordered) != CELL_COUNT
        or len(set(ordered)) != CELL_COUNT
        or any(not _is_hash(value) for value in ordered)
        or canonical_json_hash(ordered) != aggregate
        or aggregate != record["ordered_chunks_sha256"]
        or set(ordered)
        != {
            content_hash
            for content_hash, member in member_by_hash.items()
            if member["artifact_type"] == record["chunk_artifact_type"]
        }
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{side} ordered chunks changed")
    expected_counts = (
        {
            "Phase3H3H4FiniteAssemblyContract": 1,
            "Phase3H3H4FiniteAssemblyInputEvidence": 1,
            "Phase3H3H4ExactCoefficientLaurentCapture": 1,
            "Phase3H3H4ComplexScalarInventoryCapture": 1,
            "Phase3H3H4P5EndpointOmissionComposition": 1,
            CANDIDATE_PREDICTION_TYPE: 48,
            CANDIDATE_READY_TYPE: 1,
        }
        if side == "candidate"
        else {
            "Phase3H3H4BDKMixedSignTargetContract": 1,
            "Phase3H3H4BDKMixedSignTargetExactAudit": 1,
            TARGET_CHUNK_TYPE: 48,
            TARGET_CERTIFICATE_TYPE: 1,
        }
    )
    if type_counts != expected_counts:
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{side} artifact types changed")
    evidence = {
        "side": side,
        "manifest_sha256": manifest_root,
        "terminal_sha256": terminal_root,
        "ordered_chunks_sha256": aggregate,
        "clean_replay_sha256": clean_root,
        "member_count": len(members),
        "chunk_count": CELL_COUNT,
        "complete_CAS_verified": True,
        "dependency_closure_verified": True,
        "exact_recursive_inventory_verified": True,
        "manifest_then_clean_root_last_verified": True,
        "ordered_chunks_verified_before_value_access": True,
        "numerical_value_fields_accessed": 0,
    }
    if side == "target":
        evidence["contract_sha256"] = record["contract_sha256"]
        evidence["exact_audit_sha256"] = record["exact_audit_sha256"]
    return {
        "root": root,
        "ordered_chunks": list(ordered),
        "evidence": {**evidence, "evidence_sha256": canonical_json_hash(evidence)},
    }


def freeze_both_inputs(
    spec: Mapping[str, Any],
    *,
    candidate_root: Path | None = None,
    target_root: Path | None = None,
) -> dict[str, Any]:
    if not (_input_ready(spec["candidate_input"]) and _input_ready(spec["target_input"])):
        raise UpstreamFreezePending(
            "both final manifest/chunk/terminal/clean root sets must be registered"
        )
    candidate_path = candidate_root or ROOT / spec["candidate_input"]["artifact_root"]
    target_path = target_root or ROOT / spec["target_input"]["artifact_root"]
    candidate = _verify_manifest_tree(
        spec["candidate_input"], side="candidate", artifact_root=Path(candidate_path)
    )
    target = _verify_manifest_tree(
        spec["target_input"], side="target", artifact_root=Path(target_path)
    )
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "candidate": candidate["evidence"],
        "target": target["evidence"],
        "both_complete_CAS_trees_verified": True,
        "both_clean_replay_roots_verified": True,
        "both_48_cell_orders_verified": True,
        "prediction_or_target_value_fields_accessed_during_freeze": 0,
    }
    return {
        **core,
        "freeze_evidence_sha256": canonical_json_hash(core),
        "candidate_root": candidate["root"],
        "target_root": target["root"],
        "candidate_chunks": candidate["ordered_chunks"],
        "target_chunks": target["ordered_chunks"],
    }


def _component_payload(value: Any, *, label: str) -> Mapping[str, Any]:
    component = _mapping(value, label)
    _exact_keys(
        component,
        {"ball", "midpoint", "radius", "relative_accuracy_bits"},
        label,
    )
    if (
        not isinstance(component["ball"], str)
        or not isinstance(component["midpoint"], str)
        or not isinstance(component["radius"], str)
        or type(component["relative_accuracy_bits"]) is not int
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{label} encoding changed")
    try:
        midpoint = arb(component["midpoint"])
        radius = arb(component["radius"])
    except (TypeError, ValueError) as exc:
        raise Phase3H3H4PostfreezeComparisonV2Error(f"invalid {label} decimal") from exc
    if radius < 0:
        raise Phase3H3H4PostfreezeComparisonV2Error(f"negative {label} radius")
    reconstructed = arb(component["midpoint"], component["radius"])
    # The human display string is evidence too; it must enclose the same
    # midpoint and radius rectangle, but it is never used as a midpoint value.
    try:
        display = arb(component["ball"])
    except (TypeError, ValueError) as exc:
        raise Phase3H3H4PostfreezeComparisonV2Error(f"invalid {label} ball") from exc
    if not display.contains(midpoint) or not display.overlaps(reconstructed):
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{label} display ball changed")
    return component


def _rehydrate_acb(value: Any, *, bits: int, label: str) -> acb:
    if bits not in MINIMUM_RELATIVE_ACCURACY_BITS:
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"unsupported {label} working precision"
        )
    payload = _mapping(value, label)
    _exact_keys(
        payload,
        {"encoding", "working_bits", "real", "imag", "relative_accuracy_bits"},
        label,
    )
    if (
        payload["encoding"] != "python_flint_acb_real_imag_arb_v1"
        or payload["working_bits"] != bits
        or type(payload["relative_accuracy_bits"]) is not int
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(f"{label} Acb encoding changed")
    real = _component_payload(payload["real"], label=f"{label}.real")
    imag = _component_payload(payload["imag"], label=f"{label}.imag")
    minimum_accuracy = MINIMUM_RELATIVE_ACCURACY_BITS[bits]
    if any(
        accuracy < minimum_accuracy
        for accuracy in (
            payload["relative_accuracy_bits"],
            real["relative_accuracy_bits"],
            imag["relative_accuracy_bits"],
        )
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"{label} relative accuracy is below {minimum_accuracy} bits"
        )
    with ctx.workprec(bits):
        return acb(
            arb(real["midpoint"], real["radius"]),
            arb(imag["midpoint"], imag["radius"]),
        )


def _canonical_cell_identity(ordinal: int) -> dict[str, Any]:
    if not 0 <= ordinal < CELL_COUNT:
        raise Phase3H3H4PostfreezeComparisonV2Error("cell ordinal out of range")
    point_id, target_helicity, scheme = CELL_ORDER[ordinal]
    point_ordinal = POINT_ORDER.index(point_id)
    return {
        "cell_ordinal": ordinal,
        "point_id": point_id,
        "point_ordinal": point_ordinal,
        "point_class": POINT_CLASSES[point_ordinal],
        "candidate_helicity_id": CANDIDATE_HELICITY[target_helicity],
        "target_helicity_id": target_helicity,
        "scheme": scheme,
        "delta_R": 0 if scheme == "FDH" else 1,
        "spinor_sheet": SPINOR_SHEETS[point_ordinal],
        "path_id": PATH_IDS[point_ordinal],
        "analytic_continuation": deepcopy(ANALYTIC_CONTINUATION),
        "normalization": deepcopy(NORMALIZATION),
    }


def expected_cell_identity(spec: Mapping[str, Any], ordinal: int) -> dict[str, Any]:
    identity = _canonical_cell_identity(ordinal)
    endpoint = _mapping(
        spec["endpoint_registry"][identity["point_ordinal"]],
        f"endpoint {identity['point_ordinal']}",
    )
    if endpoint != {
        "point_ordinal": identity["point_ordinal"],
        "point_id": identity["point_id"],
        "point_class": identity["point_class"],
        "spinor_sheet": identity["spinor_sheet"],
        "path_id": identity["path_id"],
    }:
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"endpoint identity changed for cell {ordinal}"
        )
    return identity


def _target_value(
    target_chunk: Mapping[str, Any], *, label: str, bits: int, identity: Mapping[str, Any]
) -> Mapping[str, Any]:
    target = _mapping(target_chunk[label], f"target {label}")
    finite = _mapping(target.get("finite_target"), f"target {label}.finite_target")
    analytic = _mapping(
        target.get("analytic_continuation"), f"target {label}.analytic_continuation"
    )
    scope = _mapping(target.get("scope_boundary"), f"target {label}.scope_boundary")
    _exact_keys(
        finite,
        {
            "value",
            "scheme",
            "delta_R",
            "minimum_relative_accuracy_bits",
            *NORMALIZATION,
        },
        f"target {label}.finite_target",
    )
    _exact_keys(
        analytic,
        set(ANALYTIC_CONTINUATION),
        f"target {label}.analytic_continuation",
    )
    if (
        target.get("point_id") != identity["point_id"]
        or target.get("path_id") != identity["path_id"]
        or target.get("helicity_id") != identity["target_helicity_id"]
        or finite.get("scheme") != identity["scheme"]
        or finite.get("delta_R") != identity["delta_R"]
        or type(finite.get("minimum_relative_accuracy_bits")) is not int
        or finite.get("minimum_relative_accuracy_bits")
        < MINIMUM_RELATIVE_ACCURACY_BITS[bits]
        or any(finite.get(key) != value for key, value in NORMALIZATION.items())
        or dict(analytic) != ANALYTIC_CONTINUATION
        or dict(scope)
        != {
            "candidate_read": False,
            "finite_candidate_read": False,
            "reduction_read": False,
            "formal_artifact_write": False,
        }
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"target typed identity changed at {identity['cell_ordinal']}/{label}"
        )
    value = _mapping(finite.get("value"), f"target {label}.value")
    _rehydrate_acb(value, bits=bits, label=f"target {label}.value")
    return value


def _candidate_value(
    candidate_chunk: Mapping[str, Any], *, label: str, bits: int
) -> Mapping[str, Any]:
    endpoint = _mapping(candidate_chunk[label], f"candidate {label}")
    if endpoint.get("working_bits") != bits or endpoint.get("midpoint_only_contraction") is not False:
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"candidate {label} contraction boundary changed"
        )
    value = _mapping(endpoint.get("finite_prediction_ball"), f"candidate {label}.ball")
    _rehydrate_acb(value, bits=bits, label=f"candidate {label}.ball")
    return value


def _upper_text(value: arb) -> str:
    return str(value.upper())


def compare_acb_payloads(
    candidate_payload: Mapping[str, Any],
    target_payload: Mapping[str, Any],
    *,
    bits: int,
    absolute_tolerance: str,
    relative_tolerance: str,
) -> dict[str, Any]:
    """Certified containment/overlap or abs+rel comparison, never midpoints."""

    candidate = _rehydrate_acb(candidate_payload, bits=bits, label="candidate")
    target = _rehydrate_acb(target_payload, bits=bits, label="target")
    with ctx.workprec(bits):
        candidate_contains = bool(candidate.contains(target))
        target_contains = bool(target.contains(candidate))
        overlaps = bool(candidate.overlaps(target))
        error = abs(candidate - target)
        candidate_magnitude = abs(candidate)
        target_magnitude = abs(target)
        scale_upper = max(
            arb(1), candidate_magnitude.upper(), target_magnitude.upper()
        )
        absolute = arb(absolute_tolerance)
        relative = arb(relative_tolerance)
        limit = absolute + relative * scale_upper
        tolerance_pass = bool(error.upper() <= limit.lower())
    direct = candidate_contains or target_contains or overlaps
    if candidate_contains:
        method = "candidate_contains_target"
    elif target_contains:
        method = "target_contains_candidate"
    elif overlaps:
        method = "closed_rectangle_overlap"
    elif tolerance_pass:
        method = "certified_absolute_plus_relative_ball_upper_bound"
    else:
        method = "certified_ball_comparison_failed"
    certificate = {
        "working_bits": bits,
        "candidate_contains_target": candidate_contains,
        "target_contains_candidate": target_contains,
        "closed_rectangle_overlap": overlaps,
        "absolute_error_ball_upper": _upper_text(error),
        "absolute_tolerance": absolute_tolerance,
        "relative_tolerance": relative_tolerance,
        "relative_scale_rule": "max_one_candidate_upper_target_upper",
        "relative_scale_upper": _upper_text(scale_upper),
        "combined_tolerance_ball_lower": str(limit.lower()),
        "certified_abs_plus_rel_pass": tolerance_pass,
        "acceptance_method": method,
        "passed": bool(direct or tolerance_pass),
        "midpoint_only_comparison": False,
    }
    return {**certificate, "certificate_sha256": canonical_json_hash(certificate)}


def compare_cell_payloads(
    spec: Mapping[str, Any],
    candidate_artifact: Mapping[str, Any],
    target_artifact: Mapping[str, Any],
    *,
    ordinal: int,
) -> dict[str, Any]:
    identity = expected_cell_identity(spec, ordinal)
    candidate = _mapping(candidate_artifact["payload"], "candidate payload")
    target = _mapping(target_artifact["payload"], "target payload")
    if (
        candidate_artifact.get("artifact_type") != CANDIDATE_PREDICTION_TYPE
        or target_artifact.get("artifact_type") != TARGET_CHUNK_TYPE
        or candidate.get("prediction_ordinal") != ordinal
        or target.get("cell_ordinal") != ordinal
        or candidate.get("point_id") != identity["point_id"]
        or target.get("point_id") != identity["point_id"]
        or candidate.get("helicity_id") != identity["candidate_helicity_id"]
        or target.get("helicity_id") != identity["target_helicity_id"]
        or candidate.get("scheme") != identity["scheme"]
        or target.get("scheme") != identity["scheme"]
        or target.get("delta_R") != identity["delta_R"]
        or target.get("sheet") != identity["spinor_sheet"]
        or target.get("path_id") != identity["path_id"]
        or candidate.get("external_target_read") is not False
        or candidate.get("target_read_authorized") is not False
        or target.get("finite_prediction_value_read") is not False
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"cell typed identity mismatch at ordinal {ordinal}"
        )
    comparisons = {}
    for bits, candidate_label, target_label in (
        (192, "primary_192", "primary_target"),
        (224, "repeat_224", "repeat_target"),
    ):
        candidate_value = _candidate_value(
            candidate, label=candidate_label, bits=bits
        )
        target_value = _target_value(
            target, label=target_label, bits=bits, identity=identity
        )
        comparisons[str(bits)] = compare_acb_payloads(
            candidate_value,
            target_value,
            bits=bits,
            absolute_tolerance=spec["comparison_contract"][
                "absolute_tolerance_by_bits"
            ][str(bits)],
            relative_tolerance=spec["comparison_contract"][
                "relative_tolerance_by_bits"
            ][str(bits)],
        )
    cell_passed = all(row["passed"] for row in comparisons.values())
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": "PASS" if cell_passed else "FAIL",
        "cell_ordinal": ordinal,
        "identity": identity,
        "candidate_chunk_sha256": candidate_artifact["content_hash"],
        "target_chunk_sha256": target_artifact["content_hash"],
        "comparisons": comparisons,
        "both_precisions_passed": cell_passed,
        "midpoint_only_comparison": False,
    }
    return {**core, "outcome_sha256": canonical_json_hash(core)}


def validate_outcomes(outcomes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if len(outcomes) != CELL_COUNT:
        raise Phase3H3H4PostfreezeComparisonV2Error("outcome count changed")
    outcome_keys = {
        "schema_version",
        "stage_id",
        "status",
        "cell_ordinal",
        "identity",
        "candidate_chunk_sha256",
        "target_chunk_sha256",
        "comparisons",
        "both_precisions_passed",
        "midpoint_only_comparison",
        "outcome_sha256",
    }
    comparison_keys = {
        "working_bits",
        "candidate_contains_target",
        "target_contains_candidate",
        "closed_rectangle_overlap",
        "absolute_error_ball_upper",
        "absolute_tolerance",
        "relative_tolerance",
        "relative_scale_rule",
        "relative_scale_upper",
        "combined_tolerance_ball_lower",
        "certified_abs_plus_rel_pass",
        "acceptance_method",
        "passed",
        "midpoint_only_comparison",
        "certificate_sha256",
    }
    passed = 0
    for ordinal, raw in enumerate(outcomes):
        outcome = _mapping(raw, f"outcome {ordinal}")
        _exact_keys(outcome, outcome_keys, f"outcome {ordinal}")
        core = {key: value for key, value in outcome.items() if key != "outcome_sha256"}
        if (
            outcome.get("schema_version") != 1
            or outcome.get("stage_id") != STAGE_ID
            or outcome.get("cell_ordinal") != ordinal
            or outcome.get("identity") != _canonical_cell_identity(ordinal)
            or not _is_hash(outcome.get("candidate_chunk_sha256"))
            or not _is_hash(outcome.get("target_chunk_sha256"))
            or outcome.get("midpoint_only_comparison") is not False
            or outcome.get("outcome_sha256") != canonical_json_hash(core)
        ):
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"outcome schema changed at {ordinal}"
            )
        comparisons = _mapping(outcome["comparisons"], f"outcome {ordinal} comparisons")
        if set(comparisons) != {"192", "224"}:
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"outcome precisions changed at {ordinal}"
            )
        for bits_text, raw_comparison in comparisons.items():
            row = _mapping(
                raw_comparison, f"outcome {ordinal} comparison {bits_text}"
            )
            _exact_keys(
                row, comparison_keys, f"outcome {ordinal} comparison {bits_text}"
            )
            if row.get("candidate_contains_target"):
                expected_method = "candidate_contains_target"
            elif row.get("target_contains_candidate"):
                expected_method = "target_contains_candidate"
            elif row.get("closed_rectangle_overlap"):
                expected_method = "closed_rectangle_overlap"
            elif row.get("certified_abs_plus_rel_pass"):
                expected_method = "certified_absolute_plus_relative_ball_upper_bound"
            else:
                expected_method = "certified_ball_comparison_failed"
            expected_row_pass = expected_method != "certified_ball_comparison_failed"
            comparison_core = {
                key: value for key, value in row.items() if key != "certificate_sha256"
            }
            if (
                row.get("working_bits") != int(bits_text)
                or row.get("relative_scale_rule")
                != "max_one_candidate_upper_target_upper"
                or row.get("acceptance_method") != expected_method
                or row.get("passed") is not expected_row_pass
                or row.get("midpoint_only_comparison") is not False
                or row.get("certificate_sha256")
                != canonical_json_hash(comparison_core)
            ):
                raise Phase3H3H4PostfreezeComparisonV2Error(
                    f"outcome comparison changed at {ordinal}/{bits_text}"
                )
        expected_pass = all(row["passed"] for row in comparisons.values())
        if outcome.get("both_precisions_passed") != expected_pass or outcome.get(
            "status"
        ) != ("PASS" if expected_pass else "FAIL"):
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"outcome pass state changed at {ordinal}"
            )
        passed += int(expected_pass)
    return {
        "outcome_count": CELL_COUNT,
        "passed_outcome_count": passed,
        "failed_outcome_count": CELL_COUNT - passed,
        "all_48_outcomes_passed": passed == CELL_COUNT,
        "target_comparison_gate": passed == CELL_COUNT,
        "H3_H4_amplitude_finite_gate": False,
        "residue_gate_executed": False,
        "spurious_pole_cancellation_verified": False,
    }


def run_comparison_no_store(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    candidate_root: Path | None = None,
    target_root: Path | None = None,
) -> dict[str, Any]:
    spec, _raw, science = load_spec(spec_path)
    _audit_no_old_target_imports(spec)
    frozen = freeze_both_inputs(
        spec, candidate_root=candidate_root, target_root=target_root
    )
    candidate_before = _tree_snapshot(frozen["candidate_root"])
    target_before = _tree_snapshot(frozen["target_root"])
    outcomes = []
    for ordinal, (candidate_hash, target_hash) in enumerate(
        zip(frozen["candidate_chunks"], frozen["target_chunks"], strict=True)
    ):
        candidate_artifact = read_artifact(
            frozen["candidate_root"]
            / CANDIDATE_PREDICTION_TYPE
            / f"{candidate_hash}.json",
            expected_content_hash=candidate_hash,
        )
        target_artifact = read_artifact(
            frozen["target_root"] / TARGET_CHUNK_TYPE / f"{target_hash}.json",
            expected_content_hash=target_hash,
        )
        outcomes.append(
            compare_cell_payloads(
                spec, candidate_artifact, target_artifact, ordinal=ordinal
            )
        )
    if (
        candidate_before != _tree_snapshot(frozen["candidate_root"])
        or target_before != _tree_snapshot(frozen["target_root"])
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error(
            "frozen input tree changed during comparison"
        )
    audit = validate_outcomes(outcomes)
    freeze_payload = {
        key: value
        for key, value in frozen.items()
        if key
        not in {"candidate_root", "target_root", "candidate_chunks", "target_chunks"}
    }
    artifacts = _artifacts_from_outcomes(
        spec, freeze_payload, outcomes, synthetic_only=False
    )
    return {
        "ok": audit["all_48_outcomes_passed"],
        "status": VERIFIED_STATUS if audit["all_48_outcomes_passed"] else "COMPARISON_FAILED",
        "stage_spec_scientific_sha256": science,
        "freeze_evidence_sha256": frozen["freeze_evidence_sha256"],
        "freeze_payload": freeze_payload,
        **audit,
        "outcomes": outcomes,
        "contract_sha256": artifacts["contract"]["content_hash"],
        "formal_freeze_evidence_sha256": artifacts["freeze"]["content_hash"],
        "ordered_outcomes_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in artifacts["outcomes"]]
        ),
        "ready_sha256": artifacts["ready"]["content_hash"],
        "manifest_sha256": artifacts["manifest"]["content_hash"],
        "prospective_clean_replay_sha256": _clean_artifact(spec, artifacts)[
            "content_hash"
        ],
        "persistent_write_count": 0,
        "old_Euclidean_target_read": False,
    }


def _artifacts_from_outcomes(
    spec: Mapping[str, Any],
    freeze_evidence: Mapping[str, Any],
    outcomes: Sequence[Mapping[str, Any]],
    *,
    synthetic_only: bool,
) -> dict[str, Any]:
    audit = validate_outcomes(outcomes)
    science = scientific_spec_hash(spec)
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": VERIFIED_STATUS if audit["target_comparison_gate"] else "COMPARISON_FAILED",
            "synthetic_only": synthetic_only,
            "cell_order": [list(row) for row in CELL_ORDER],
            "precision_bits": list(PRECISIONS),
            "freeze_first": True,
            "midpoint_only_acceptance_forbidden": True,
            "H3_H4_amplitude_still_requires_residue_and_spurious": True,
        },
    )
    freeze = make_artifact(
        artifact_type=FREEZE_TYPE,
        spec_hash=science,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "synthetic_only": synthetic_only,
            "freeze_evidence": dict(freeze_evidence),
            "both_input_trees_frozen_before_value_access": True,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    outcome_artifacts = [
        make_artifact(
            artifact_type=OUTCOME_TYPE,
            spec_hash=science,
            payload={**dict(outcome), "synthetic_only": synthetic_only},
            upstream_hashes=[freeze["content_hash"]],
        )
        for outcome in outcomes
    ]
    roots = [artifact["content_hash"] for artifact in outcome_artifacts]
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=science,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": VERIFIED_STATUS if audit["target_comparison_gate"] else "COMPARISON_FAILED",
            "synthetic_only": synthetic_only,
            "outcome_count": CELL_COUNT,
            "ordered_outcome_sha256s": roots,
            "ordered_outcomes_sha256": canonical_json_hash(roots),
            **audit,
            "midpoint_only_comparison_used": False,
        },
        upstream_hashes=roots,
    )
    build = [contract, freeze, *outcome_artifacts, ready]
    mapping = {
        f"{artifact['artifact_type']}/{artifact['content_hash']}.json": artifact
        for artifact in build
    }
    manifest = make_bundle_manifest(
        mapping,
        spec_hash=science,
        root_hashes=[ready["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "freeze_first_comparison_v2"},
    )
    verify_bundle_manifest(manifest, mapping)
    return {
        "contract": contract,
        "freeze": freeze,
        "outcomes": outcome_artifacts,
        "ready": ready,
        "manifest": manifest,
    }


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(dict(artifact)) + b"\n"


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _snapshot(root: Path) -> dict[str, tuple[str, int, int, int]]:
    if not root.exists():
        return {}
    output = {}
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        if path.is_symlink():
            raise Phase3H3H4PostfreezeComparisonV2Error("formal root contains symlink")
        raw = path.read_bytes()
        stat = path.stat()
        output[path.relative_to(root).as_posix()] = (
            sha256(raw).hexdigest(), len(raw), stat.st_mtime_ns, stat.st_ino
        )
    return output


def _create_once(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = path.open("xb")
    except FileExistsError as exc:
        raise Phase3H3H4PostfreezeComparisonV2Error(
            f"create-once collision: {path}"
        ) from exc
    with handle:
        handle.write(raw)
        handle.flush()


def _build_objects(artifacts: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [
        artifacts["contract"],
        artifacts["freeze"],
        *artifacts["outcomes"],
        artifacts["ready"],
        artifacts["manifest"],
    ]


def _verify_prefix(root: Path, artifacts: Mapping[str, Any]) -> dict[str, tuple[str, int, int, int]]:
    objects = _build_objects(artifacts)
    expected = {
        _artifact_path(root, artifact).relative_to(root).as_posix(): _artifact_bytes(artifact)
        for artifact in objects
    }
    observed = _snapshot(root)
    if set(observed) != set(expected):
        raise Phase3H3H4PostfreezeComparisonV2Error("comparison prefix inventory changed")
    for relative, raw in expected.items():
        if (root / relative).read_bytes() != raw:
            raise Phase3H3H4PostfreezeComparisonV2Error("comparison prefix bytes changed")
    terminal = _artifact_path(root, artifacts["manifest"]).relative_to(root).as_posix()
    if any(
        row[2] > observed[terminal][2]
        for relative, row in observed.items()
        if relative != terminal
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error("comparison manifest is not root-last")
    verify_bundle_manifest(_artifact_path(root, artifacts["manifest"]), bundle_root=root)
    return observed


def _clean_artifact(spec: Mapping[str, Any], artifacts: Mapping[str, Any]) -> dict[str, Any]:
    roots = [artifact["content_hash"] for artifact in artifacts["outcomes"]]
    gate = artifacts["ready"]["payload"]["target_comparison_gate"]
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=scientific_spec_hash(spec),
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": VERIFIED_STATUS if gate else "COMPARISON_FAILED",
            "synthetic_only": artifacts["ready"]["payload"]["synthetic_only"],
            "manifest_sha256": artifacts["manifest"]["content_hash"],
            "ready_sha256": artifacts["ready"]["content_hash"],
            "ordered_outcomes_sha256": canonical_json_hash(roots),
            "fresh_both_CAS_freezes_and_48_comparisons_recomputed": True,
            "all_build_objects_rebuilt_byte_identical": True,
            "clean_replay_terminal_root_last": True,
            "target_comparison_gate": gate,
            "residue_gate_executed": False,
            "spurious_pole_cancellation_verified": False,
            "H3_H4_amplitude_finite_gate": False,
            "old_Euclidean_target_read": False,
        },
        upstream_hashes=[artifacts["manifest"]["content_hash"]],
    )


def _formal_roots(artifacts: Mapping[str, Any]) -> dict[str, str]:
    roots = [artifact["content_hash"] for artifact in artifacts["outcomes"]]
    return {
        "contract_sha256": artifacts["contract"]["content_hash"],
        "freeze_evidence_sha256": artifacts["freeze"]["content_hash"],
        "ordered_outcomes_sha256": canonical_json_hash(roots),
        "ready_sha256": artifacts["ready"]["content_hash"],
        "manifest_sha256": artifacts["manifest"]["content_hash"],
    }


def _check_registered_roots(
    spec: Mapping[str, Any], artifacts: Mapping[str, Any], *, include_clean: bool
) -> None:
    expected = _formal_roots(artifacts)
    if include_clean:
        expected["clean_replay_sha256"] = artifacts["clean"]["content_hash"]
    for key, value in expected.items():
        if spec["formal_registry"][key] != value:
            raise Phase3H3H4PostfreezeComparisonV2Error(
                f"registered comparison root changed: {key}"
            )


def build_registered(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    candidate_root: Path | None = None,
    target_root: Path | None = None,
) -> ReplayResult:
    spec, _raw, _science = load_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        registry["registration_state"] not in {"BUILD_REGISTERED", "FULLY_REGISTERED"}
        or registry["build_authorized"] is not True
    ):
        if not (_input_ready(spec["candidate_input"]) and _input_ready(spec["target_input"])):
            raise UpstreamFreezePending(
                "candidate and target final clean root sets are pending"
            )
        raise Phase3H3H4PostfreezeComparisonV2Error("formal build is unauthorized")
    root = Path(output_root)
    if _snapshot(root):
        raise Phase3H3H4PostfreezeComparisonV2Error("formal build requires empty root")
    result = run_comparison_no_store(
        spec_path=spec_path, candidate_root=candidate_root, target_root=target_root
    )
    artifacts = _artifacts_from_outcomes(
        spec,
        result["freeze_payload"],
        result["outcomes"],
        synthetic_only=False,
    )
    _check_registered_roots(spec, artifacts, include_clean=False)
    for artifact in _build_objects(artifacts):
        _create_once(_artifact_path(root, artifact), _artifact_bytes(artifact))
    _verify_prefix(root, artifacts)
    roots = _formal_roots(artifacts)
    return ReplayResult(
        VERIFIED_STATUS,
        roots["ordered_outcomes_sha256"],
        roots["ready_sha256"],
        roots["manifest_sha256"],
        None,
        52,
        52,
        result["target_comparison_gate"],
        False,
    )


def append_fresh_clean_replay(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    candidate_root: Path | None = None,
    target_root: Path | None = None,
) -> ReplayResult:
    spec, _raw, _science = load_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        registry["registration_state"] != "FULLY_REGISTERED"
        or registry["fresh_replay_authorized"] is not True
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error("fresh replay is unauthorized")
    root = Path(output_root)
    before = _snapshot(root)
    result = run_comparison_no_store(
        spec_path=spec_path, candidate_root=candidate_root, target_root=target_root
    )
    artifacts = _artifacts_from_outcomes(
        spec,
        result["freeze_payload"],
        result["outcomes"],
        synthetic_only=False,
    )
    verified = _verify_prefix(root, artifacts)
    if before != verified:
        raise Phase3H3H4PostfreezeComparisonV2Error("fresh replay changed prefix")
    artifacts["clean"] = _clean_artifact(spec, artifacts)
    _check_registered_roots(spec, artifacts, include_clean=True)
    clean = artifacts["clean"]
    _create_once(_artifact_path(root, clean), _artifact_bytes(clean))
    after = _snapshot(root)
    relative = _artifact_path(root, clean).relative_to(root).as_posix()
    if set(after) != set(before) | {relative}:
        raise Phase3H3H4PostfreezeComparisonV2Error("clean replay is not terminal")
    roots = _formal_roots(artifacts)
    return ReplayResult(
        VERIFIED_STATUS,
        roots["ordered_outcomes_sha256"],
        roots["ready_sha256"],
        roots["manifest_sha256"],
        clean["content_hash"],
        53,
        1,
        result["target_comparison_gate"],
        False,
    )


def public_zero_write_replay(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
) -> ReplayResult:
    spec, _raw, science = load_spec(spec_path)
    registry = spec["formal_registry"]
    if (
        registry["registration_state"] != "FULLY_REGISTERED"
        or registry["public_zero_write_replay_authorized"] is not True
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error("public replay is unauthorized")
    root = Path(output_root)
    before = _snapshot(root)
    if len(before) != 53:
        raise Phase3H3H4PostfreezeComparisonV2Error("registered inventory count changed")
    artifacts = [read_artifact(root / relative) for relative in sorted(before)]
    if any(artifact["spec_hash"] != science for artifact in artifacts):
        raise Phase3H3H4PostfreezeComparisonV2Error("registered science hash changed")
    outcomes = [artifact for artifact in artifacts if artifact["artifact_type"] == OUTCOME_TYPE]
    ready = [artifact for artifact in artifacts if artifact["artifact_type"] == READY_TYPE]
    manifests = [artifact for artifact in artifacts if artifact["artifact_type"] == BUNDLE_MANIFEST_TYPE]
    clean = [artifact for artifact in artifacts if artifact["artifact_type"] == CLEAN_TYPE]
    if len(outcomes) != 48 or len(ready) != 1 or len(manifests) != 1 or len(clean) != 1:
        raise Phase3H3H4PostfreezeComparisonV2Error("registered artifact types changed")
    if any(artifact["payload"].get("synthetic_only") is not False for artifact in [*outcomes, *ready, *clean]):
        raise Phase3H3H4PostfreezeComparisonV2Error("synthetic artifacts cannot be promoted")
    ordered = sorted(outcomes, key=lambda artifact: artifact["payload"]["cell_ordinal"])
    roots = [artifact["content_hash"] for artifact in ordered]
    if (
        canonical_json_hash(roots) != registry["ordered_outcomes_sha256"]
        or ready[0]["content_hash"] != registry["ready_sha256"]
        or manifests[0]["content_hash"] != registry["manifest_sha256"]
        or clean[0]["content_hash"] != registry["clean_replay_sha256"]
        or ready[0]["payload"].get("target_comparison_gate") is not True
        or ready[0]["payload"].get("H3_H4_amplitude_finite_gate") is not False
    ):
        raise Phase3H3H4PostfreezeComparisonV2Error("registered roots/gates changed")
    after = _snapshot(root)
    if before != after:
        raise Phase3H3H4PostfreezeComparisonV2Error("public replay was not zero-write")
    return ReplayResult(
        VERIFIED_STATUS,
        registry["ordered_outcomes_sha256"],
        registry["ready_sha256"],
        registry["manifest_sha256"],
        registry["clean_replay_sha256"],
        53,
        0,
        True,
        False,
    )


__all__ = [
    "ANALYTIC_CONTINUATION",
    "BUNDLE_MANIFEST_TYPE",
    "CELL_COUNT",
    "CELL_ORDER",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FREEZE_TYPE",
    "NORMALIZATION",
    "OUTCOME_TYPE",
    "PENDING_STATUS",
    "Phase3H3H4PostfreezeComparisonV2Error",
    "READY_TYPE",
    "ReplayResult",
    "UpstreamFreezePending",
    "VERIFIED_STATUS",
    "append_fresh_clean_replay",
    "build_registered",
    "compare_acb_payloads",
    "compare_cell_payloads",
    "expected_cell_identity",
    "freeze_both_inputs",
    "inspect_readiness",
    "load_spec",
    "public_zero_write_replay",
    "run_comparison_no_store",
    "scientific_spec_hash",
    "validate_outcomes",
]
