"""Fail-closed post-freeze external-target comparison for H3/H4.

The predecessor freezes 48 finite-candidate balls.  This successor reads only
its registered manifest and prediction chunks, writes an ordered comparison
request, and *then* crosses a spawn-process boundary to inspect the isolated
BDK targets.  The currently pinned targets cover none of the twelve endpoint
points: adjacent MHV has no HV formula, while every otherwise available
formula is restricted to an all-negative Euclidean sheet that none of the
registered endpoints occupies.  Consequently the evaluator call count and
the numeric target-value count are both exactly zero.

The module nevertheless implements the enclosure/tolerance comparison used
by a future target adapter.  It checks both 192- and 224-bit Acb rectangles,
absolute and relative tolerances, the branch/sheet declaration, and the full
normalization contract.  A capability blocker can therefore never be silently
converted into a synthetic target value or a midpoint-only comparison.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import importlib
import inspect
import json
import multiprocessing as mp
import os
from pathlib import Path, PurePosixPath
import sys
import tempfile
from typing import Any, Callable, Mapping, Sequence

from flint import acb, arb, ctx
import yaml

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
    ROOT / "specs/phase3_h3_h4_postfreeze_external_target_comparison_5pt.yaml"
)
DEFAULT_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-h3-h4-postfreeze-external-target-comparison"
)
DEFAULT_FINITE_ARTIFACT_ROOT = (
    ROOT / "artifacts/phase3-h3-h4-finite-candidate-assembly"
)

STAGE_ID = "5pt-phase3-h3-h4-postfreeze-external-target-comparison-v1"
DRAFT_STATUS = "DRAFT_PHASE3_H3_H4_POSTFREEZE_TARGET_BLOCKER_UNREGISTERED"
REGISTERED_STATUS = "PHASE3_H3_H4_POSTFREEZE_TARGET_BLOCKER_REGISTERED"
BLOCKED_STATUS = "PHASE3_H3_H4_EXTERNAL_TARGET_COMPARISON_BLOCKED"
BUILD_STATUS = "PHASE3_H3_H4_POSTFREEZE_TARGET_BLOCKER_FORMAL_BUILT"

FINITE_PREDICTION_TYPE = "Phase3H3H4FinitePredictionChunk"
CONTRACT_TYPE = "Phase3H3H4PostfreezeTargetComparisonContract"
INPUT_TYPE = "Phase3H3H4PostfreezeFiniteManifestEvidence"
REQUEST_TYPE = "Phase3H3H4ExternalTargetComparisonRequest"
REQUEST_READY_TYPE = "Phase3H3H4ExternalTargetRequestReady"
TARGET_AUDIT_TYPE = "Phase3H3H4ExternalTargetCapabilityAudit"
OUTCOME_TYPE = "Phase3H3H4ExternalTargetComparisonOutcome"
BLOCKER_READY_TYPE = "Phase3H3H4ExternalTargetComparisonBlockerReady"
CLEAN_TYPE = "Phase3H3H4ExternalTargetComparisonBlockerCleanReplay"

POINT_COUNT = 12
HELICITY_ORDER = ("H3_adjacent_MHV", "H4_nonadjacent_MHV")
SCHEME_ORDER = ("FDH", "HV")
REQUEST_COUNT = POINT_COUNT * len(HELICITY_ORDER) * len(SCHEME_ORDER)
FORMULA_BLOCKER = "FORMULA_CAPABILITY_MISSING"
BRANCH_BLOCKER = "BRANCH_SHEET_DOMAIN_UNSUPPORTED"
EXPECTED_BLOCKER_COUNTS = {FORMULA_BLOCKER: 12, BRANCH_BLOCKER: 36}

TARGET_MODULES = (
    "autobcj_minireplay.bdk_adjacent_mhv_target",
    "autobcj_minireplay.bdk_nonadjacent_mhv_target",
)


class Phase3H3H4PostfreezeTargetComparisonError(RuntimeError):
    """A request order, source pin, target boundary, or formal root changed."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    output: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in output:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"duplicate YAML key at line {key_node.start_mark.line + 1}: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _load_yaml_unique(path: Path) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"cannot read StageSpec {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise Phase3H3H4PostfreezeTargetComparisonError("StageSpec must be a mapping")
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"cannot hash pinned file {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(f"invalid {label} hash")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3H3H4PostfreezeTargetComparisonError(f"{label} keys changed")
    return value


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for key in (
        "module_sha256",
        "script_sha256",
        "test_sha256",
        "documentation_sha256",
    ):
        view["source_pins"][key] = "SUCCESSOR_SOURCE_HASH_NORMALIZED"
    finite = view["registered_finite_candidate"]
    for key in (
        "manifest_sha256",
        "ready_sha256",
        "ordered_prediction_chunks_sha256",
        "clean_replay_sha256",
    ):
        finite[key] = "FINITE_FORMAL_REGISTRATION_NORMALIZED"
    registry = view["formal_blocker_registry"]
    registry.update(
        {
            "formal_blocker_build_authorized": False,
            "formal_blocker_replay_authorized": False,
            "contract_sha256": "REGISTRATION_NORMALIZED",
            "input_evidence_sha256": "REGISTRATION_NORMALIZED",
            "ordered_request_chunks_sha256": "REGISTRATION_NORMALIZED",
            "request_ready_sha256": "REGISTRATION_NORMALIZED",
            "request_manifest_sha256": "REGISTRATION_NORMALIZED",
            "target_audit_sha256": "REGISTRATION_NORMALIZED",
            "ordered_outcome_chunks_sha256": "REGISTRATION_NORMALIZED",
            "blocker_ready_sha256": "REGISTRATION_NORMALIZED",
            "final_manifest_sha256": "REGISTRATION_NORMALIZED",
            "clean_replay_sha256": "REGISTRATION_NORMALIZED",
        }
    )
    claim = view["claim_boundary"]
    claim["status"] = "REGISTRATION_STATE_NORMALIZED"
    claim["formal_blocker_evidence_registered"] = False
    return view


def _validate_endpoint_contract(contract: Mapping[str, Any]) -> None:
    _exact_keys(
        contract,
        (
            "request_order",
            "helicity_order",
            "scheme_order",
            "point_count",
            "request_count",
            "ordered_endpoints",
        ),
        "endpoint contract",
    )
    if (
        contract["request_order"] != "endpoint_then_helicity_then_scheme"
        or contract["helicity_order"] != list(HELICITY_ORDER)
        or contract["scheme_order"] != list(SCHEME_ORDER)
        or contract["point_count"] != POINT_COUNT
        or contract["request_count"] != REQUEST_COUNT
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "endpoint request-order contract changed"
        )
    endpoints = contract["ordered_endpoints"]
    if not isinstance(endpoints, list) or len(endpoints) != POINT_COUNT:
        raise Phase3H3H4PostfreezeTargetComparisonError("endpoint coverage changed")
    seen: set[str] = set()
    for ordinal, endpoint in enumerate(endpoints):
        _exact_keys(
            endpoint,
            (
                "point_ordinal",
                "point_id",
                "point_class",
                "adjacent_invariant_signs",
                "requested_sheet",
                "all_adjacent_invariants_negative",
            ),
            f"endpoint {ordinal}",
        )
        if (
            endpoint["point_ordinal"] != ordinal
            or not isinstance(endpoint["point_id"], str)
            or endpoint["point_id"] in seen
            or endpoint["point_class"]
            not in {"complex_base", "complex_parity", "physical_2to3"}
            or endpoint["adjacent_invariant_signs"]
            not in {"+-++-", "-+--+", "--+-+"}
            or endpoint["requested_sheet"]
            not in {"complex_mixed_sign_Feynman_+i0", "physical_2to3_Feynman_+i0"}
            or endpoint["all_adjacent_invariants_negative"] is not False
        ):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"endpoint {ordinal} registry changed"
            )
        seen.add(endpoint["point_id"])


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "registered_finite_candidate",
            "endpoint_contract",
            "external_target_contract",
            "comparison_contract",
            "historical_benchmarks",
            "execution_contract",
            "formal_artifact_contract",
            "formal_blocker_registry",
            "claim_boundary",
        ),
        "top-level StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["status"] not in {DRAFT_STATUS, REGISTERED_STATUS}
        or spec["scope"]
        != "postfreeze_branch_aware_external_target_capability_and_ball_comparison"
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError("StageSpec identity changed")
    pins = _exact_keys(
        spec["source_pins"],
        (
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
            "adjacent_target_path",
            "adjacent_target_sha256",
            "nonadjacent_target_path",
            "nonadjacent_target_sha256",
            "adjacent_historical_certificate_path",
            "adjacent_historical_certificate_file_sha256",
            "adjacent_historical_certificate_content_sha256",
            "nonadjacent_historical_certificate_path",
            "nonadjacent_historical_certificate_file_sha256",
            "nonadjacent_historical_certificate_content_sha256",
        ),
        "source pins",
    )
    expected_paths = {
        "module_path": "src/autobcj_minireplay/phase3_h3_h4_postfreeze_external_target_comparison.py",
        "script_path": "scripts/build_phase3_h3_h4_postfreeze_external_target_comparison.py",
        "test_path": "tests/test_phase3_h3_h4_postfreeze_external_target_comparison.py",
        "documentation_path": "docs/PHASE3_H3_H4_POSTFREEZE_EXTERNAL_TARGET_COMPARISON.md",
        "artifact_dag_path": "src/autobcj_minireplay/artifact_dag.py",
        "adjacent_target_path": "src/autobcj_minireplay/bdk_adjacent_mhv_target.py",
        "nonadjacent_target_path": "src/autobcj_minireplay/bdk_nonadjacent_mhv_target.py",
        "adjacent_historical_certificate_path": "artifacts/gate1b-euclidean-finite-smoke/certificates/Gate1bEuclideanFiniteSmokeCertificate.json",
        "nonadjacent_historical_certificate_path": "artifacts/nonadjacent-mhv-euclidean-finite-benchmark/certificates/NonadjacentMHVEuclideanFiniteBenchmarkCertificate.json",
    }
    if any(pins.get(key) != value for key, value in expected_paths.items()):
        raise Phase3H3H4PostfreezeTargetComparisonError("source path registry changed")
    for key in pins:
        if key.endswith("_sha256"):
            _require_hash(pins[key], key)
    finite = _exact_keys(
        spec["registered_finite_candidate"],
        (
            "stage_id",
            "scientific_spec_sha256",
            "manifest_sha256",
            "ready_sha256",
            "ordered_prediction_chunks_sha256",
            "clean_replay_sha256",
            "prediction_artifact_type",
            "prediction_count",
            "formal_registration_required_before_execution",
        ),
        "registered finite candidate",
    )
    if (
        finite["stage_id"] != "5pt-phase3-h3-h4-finite-candidate-assembly-v1"
        or finite["scientific_spec_sha256"]
        != "9dba272472867fa4d324916831288bbbb9dffcbfeb8f19a79e1b06c1ef1446da"
        or finite["prediction_artifact_type"] != FINITE_PREDICTION_TYPE
        or finite["prediction_count"] != REQUEST_COUNT
        or finite["formal_registration_required_before_execution"] is not True
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "finite-candidate science contract changed"
        )
    for key in (
        "manifest_sha256",
        "ready_sha256",
        "ordered_prediction_chunks_sha256",
        "clean_replay_sha256",
    ):
        value = finite[key]
        if value != "PENDING_FINITE_FORMAL_REGISTRATION":
            _require_hash(value, f"finite {key}")
    _validate_endpoint_contract(spec["endpoint_contract"])
    targets = _exact_keys(
        spec["external_target_contract"],
        (
            "read_boundary",
            "target_modules",
            "adjacent_H3",
            "nonadjacent_H4",
            "unsupported_priority",
            "evaluator_call_policy",
            "registered_target_modules_only",
            "unregistered_future_target_policy",
        ),
        "external target contract",
    )
    if (
        targets["read_boundary"]
        != "spawn_child_only_after_request_manifest_is_frozen_and_verified"
        or targets["target_modules"] != list(TARGET_MODULES)
        or targets["unsupported_priority"]
        != [FORMULA_BLOCKER, BRANCH_BLOCKER]
        or targets["evaluator_call_policy"] != "call_only_when_capability_is_SUPPORTED"
        or targets["registered_target_modules_only"] is not True
        or targets["unregistered_future_target_policy"]
        != "ignore_without_pin_import_or_capability_credit"
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError("target boundary changed")
    adjacent = _exact_keys(
        targets["adjacent_H3"],
        ("helicity_id", "schemes", "sheet", "prescription", "mu_squared"),
        "adjacent target capability",
    )
    nonadjacent = _exact_keys(
        targets["nonadjacent_H4"],
        ("helicity_id", "schemes", "sheet", "prescription", "mu_squared"),
        "nonadjacent target capability",
    )
    if (
        adjacent
        != {
            "helicity_id": HELICITY_ORDER[0],
            "schemes": ["FDH"],
            "sheet": "all_adjacent_invariants_negative_Euclidean",
            "prescription": "+i0",
            "mu_squared": 1,
        }
        or nonadjacent
        != {
            "helicity_id": HELICITY_ORDER[1],
            "schemes": ["FDH", "HV"],
            "sheet": "all_adjacent_invariants_negative_Euclidean",
            "prescription": "+i0",
            "mu_squared": 1,
        }
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "pinned target capability changed"
        )
    comparison = _exact_keys(
        spec["comparison_contract"],
        (
            "precision_bits",
            "absolute_tolerance_by_bits",
            "relative_tolerance_by_bits",
            "both_absolute_and_relative_required",
            "prediction_ball_not_midpoint_required",
            "target_normalization",
            "branch_and_sheet_exact_match_required",
            "scheme_exact_match_required",
        ),
        "comparison contract",
    )
    normalization = _exact_keys(
        comparison["target_normalization"],
        (
            "global_i_stripped",
            "c_Gamma_stripped",
            "leading_color",
            "renormalization",
            "mu_squared",
        ),
        "target normalization",
    )
    if (
        comparison["precision_bits"] != [192, 224]
        or comparison["absolute_tolerance_by_bits"]
        != {"192": "1e-24", "224": "1e-32"}
        or comparison["relative_tolerance_by_bits"]
        != {"192": "1e-24", "224": "1e-32"}
        or comparison["both_absolute_and_relative_required"] is not True
        or comparison["prediction_ball_not_midpoint_required"] is not True
        or comparison["branch_and_sheet_exact_match_required"] is not True
        or comparison["scheme_exact_match_required"] is not True
        or normalization
        != {
            "global_i_stripped": True,
            "c_Gamma_stripped": True,
            "leading_color": "pure_gluon_A^[1]_{5;1}",
            "renormalization": "MSbar",
            "mu_squared": 1,
        }
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "ball/tolerance/normalization contract changed"
        )
    historical = _exact_keys(
        spec["historical_benchmarks"],
        ("adjacent", "nonadjacent", "counted_toward_endpoint_coverage"),
        "historical benchmarks",
    )
    if historical["counted_toward_endpoint_coverage"] is not False:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "historical benchmarks cannot count as endpoint coverage"
        )
    for label, expected in (
        ("adjacent", ("bdk-adjacent-mhv-euclidean-q1", ["FDH"])),
        ("nonadjacent", ("bdk-nonadjacent-mhv-euclidean-q5", ["FDH", "HV"])),
    ):
        row = _exact_keys(
            historical[label],
            ("point_id", "schemes", "sheet", "role", "endpoint_point_id_match"),
            f"historical {label}",
        )
        if (
            row["point_id"] != expected[0]
            or row["schemes"] != expected[1]
            or row["sheet"] != "all_adjacent_invariants_negative_Euclidean"
            or row["role"] != "historical_independent_benchmark_only"
            or row["endpoint_point_id_match"] is not False
        ):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"historical {label} scope changed"
            )
    execution = _exact_keys(
        spec["execution_contract"],
        (
            "pretarget_reads",
            "postfreeze_process_start_method",
            "expected_formula_blocker_count",
            "expected_branch_blocker_count",
            "expected_comparable_count",
            "expected_evaluator_call_count",
            "expected_numeric_target_value_count",
        ),
        "execution contract",
    )
    if execution != {
        "pretarget_reads": ["finite_manifest", "48_finite_prediction_chunks"],
        "postfreeze_process_start_method": "spawn",
        "expected_formula_blocker_count": 12,
        "expected_branch_blocker_count": 36,
        "expected_comparable_count": 0,
        "expected_evaluator_call_count": 0,
        "expected_numeric_target_value_count": 0,
    }:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "fail-closed execution contract changed"
        )
    formal = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root",
            "request_manifest_root_last_before_target_access",
            "final_manifest_root_last",
            "clean_replay_separate_fresh_invocation",
            "registered_replay_zero_write",
            "recursive_inventory_exact",
            "content_addressed_create_once",
        ),
        "formal artifact contract",
    )
    if (
        formal["artifact_root"]
        != "artifacts/phase3-h3-h4-postfreeze-external-target-comparison"
        or any(formal[key] is not True for key in formal if key != "artifact_root")
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal writer contract changed"
        )
    registry = _exact_keys(
        spec["formal_blocker_registry"],
        (
            "formal_blocker_build_authorized",
            "formal_blocker_replay_authorized",
            "contract_sha256",
            "input_evidence_sha256",
            "ordered_request_chunks_sha256",
            "request_ready_sha256",
            "request_manifest_sha256",
            "target_audit_sha256",
            "ordered_outcome_chunks_sha256",
            "blocker_ready_sha256",
            "final_manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal blocker registry",
    )
    for key in registry:
        if key.endswith("_sha256") and not str(registry[key]).startswith("PENDING_"):
            _require_hash(registry[key], key)
    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "formal_blocker_evidence_registered",
            "request_content_frozen",
            "target_capability_audit_complete",
            "numeric_target_values_read",
            "comparable_endpoint_scheme_count",
            "external_target_comparison_complete",
            "formal_external_target_comparison",
            "target_comparison_promotion",
            "H3_H4_amplitude_finite_gate",
            "old_benchmarks_substitute_for_48_endpoints",
        ),
        "claim boundary",
    )
    if (
        claim["status"] != spec["status"]
        or claim["request_content_frozen"] is not False
        or claim["target_capability_audit_complete"] is not False
        or claim["numeric_target_values_read"] is not False
        or claim["comparable_endpoint_scheme_count"] != 0
        or claim["external_target_comparison_complete"] is not False
        or claim["formal_external_target_comparison"] is not False
        or claim["target_comparison_promotion"] is not False
        or claim["H3_H4_amplitude_finite_gate"] is not False
        or claim["old_benchmarks_substitute_for_48_endpoints"] is not False
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError("claim boundary changed")


def load_spec(
    path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    spec = _load_yaml_unique(path)
    _validate_spec(spec)
    raw_hash = _sha256_file(path)
    scientific_hash = canonical_json_hash(_scientific_spec_view(spec))
    return spec, raw_hash, scientific_hash


def _audit_successor_sources(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    """Audit local successor sources without touching either target source."""

    pins = spec["source_pins"]
    pairs = (
        ("module_path", "module_sha256"),
        ("script_path", "script_sha256"),
        ("test_path", "test_sha256"),
        ("documentation_path", "documentation_sha256"),
        ("artifact_dag_path", "artifact_dag_sha256"),
    )
    records = []
    for path_key, hash_key in pairs:
        path = ROOT / pins[path_key]
        actual = _sha256_file(path)
        if actual != pins[hash_key]:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"pinned successor source changed: {pins[path_key]}"
            )
        records.append({"path": pins[path_key], "sha256": actual})
    return records


def _finite_registry_ready(spec: Mapping[str, Any]) -> bool:
    finite = spec["registered_finite_candidate"]
    return all(
        finite[key] != "PENDING_FINITE_FORMAL_REGISTRATION"
        for key in (
            "manifest_sha256",
            "ready_sha256",
            "ordered_prediction_chunks_sha256",
            "clean_replay_sha256",
        )
    )


def read_registered_finite_predictions(
    spec: Mapping[str, Any], finite_root: Path
) -> tuple[str, list[dict[str, Any]]]:
    """Read only the pinned finite manifest and its 48 prediction chunks."""

    if not _finite_registry_ready(spec):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "UPSTREAM_FINITE_FORMAL_REGISTRATION_PENDING"
        )
    finite = spec["registered_finite_candidate"]
    root = finite_root.resolve(strict=True)
    manifest_path = (
        root / BUNDLE_MANIFEST_TYPE / f"{finite['manifest_sha256']}.json"
    )
    manifest = read_artifact(
        manifest_path, expected_content_hash=finite["manifest_sha256"]
    )
    if manifest["spec_hash"] != finite["scientific_spec_sha256"]:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "finite manifest science hash changed"
        )
    payload = _exact_keys(
        manifest["payload"],
        ("bundle_schema_version", "members", "root_hashes"),
        "finite manifest payload",
    )
    if payload["bundle_schema_version"] != 1 or payload["root_hashes"] != [
        finite["ready_sha256"]
    ]:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "finite manifest READY root changed"
        )
    members = payload["members"]
    if not isinstance(members, list):
        raise Phase3H3H4PostfreezeTargetComparisonError("finite manifest members changed")
    prediction_members = [
        member
        for member in members
        if isinstance(member, Mapping)
        and member.get("artifact_type") == FINITE_PREDICTION_TYPE
    ]
    if len(prediction_members) != REQUEST_COUNT:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "finite prediction member coverage changed"
        )
    predictions = []
    for member in prediction_members:
        logical = member.get("path")
        if not isinstance(logical, str):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "finite prediction member path changed"
            )
        candidate = (root / PurePosixPath(logical)).resolve(strict=True)
        if not candidate.is_relative_to(root):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "finite prediction path escapes artifact root"
            )
        artifact = read_artifact(candidate, expected_content_hash=member["content_hash"])
        for key in ("artifact_type", "spec_hash", "content_hash", "upstream_hashes"):
            if artifact[key] != member[key]:
                raise Phase3H3H4PostfreezeTargetComparisonError(
                    "finite prediction manifest binding changed"
                )
        predictions.append(artifact)
    predictions.sort(key=lambda artifact: artifact["payload"].get("prediction_ordinal", -1))
    ordered = canonical_json_hash([artifact["content_hash"] for artifact in predictions])
    if ordered != finite["ordered_prediction_chunks_sha256"]:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "ordered finite prediction roots changed"
        )
    return manifest["content_hash"], predictions


def _component_ball(component: Any, *, label: str) -> tuple[str, str]:
    row = _exact_keys(
        component,
        ("ball", "midpoint", "radius", "relative_accuracy_bits"),
        label,
    )
    if (
        not isinstance(row["ball"], str)
        or not isinstance(row["midpoint"], str)
        or not isinstance(row["radius"], str)
        or not isinstance(row["relative_accuracy_bits"], int)
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(f"{label} encoding changed")
    try:
        radius = arb(row["radius"])
        arb(row["midpoint"])
    except (ValueError, TypeError) as exc:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"invalid {label} decimal"
        ) from exc
    if radius < 0:
        raise Phase3H3H4PostfreezeTargetComparisonError(f"negative {label} radius")
    return row["midpoint"], row["radius"]


def _rehydrate_ball(payload: Any, *, bits: int) -> acb:
    row = _exact_keys(
        payload,
        ("encoding", "working_bits", "real", "imag", "relative_accuracy_bits"),
        f"{bits}-bit Acb ball",
    )
    if (
        row["encoding"] != "python_flint_acb_real_imag_arb_v1"
        or row["working_bits"] != bits
        or not isinstance(row["relative_accuracy_bits"], int)
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"{bits}-bit Acb encoding changed"
        )
    real_mid, real_rad = _component_ball(row["real"], label=f"{bits}-bit real")
    imag_mid, imag_rad = _component_ball(row["imag"], label=f"{bits}-bit imag")
    with ctx.workprec(bits):
        return acb(arb(real_mid, real_rad), arb(imag_mid, imag_rad))


def _expected_request_identity(
    spec: Mapping[str, Any], ordinal: int
) -> tuple[Mapping[str, Any], str, str]:
    if not 0 <= ordinal < REQUEST_COUNT:
        raise Phase3H3H4PostfreezeTargetComparisonError("request ordinal out of range")
    endpoint_ordinal, remainder = divmod(ordinal, 4)
    helicity_ordinal, scheme_ordinal = divmod(remainder, 2)
    endpoint = spec["endpoint_contract"]["ordered_endpoints"][endpoint_ordinal]
    return endpoint, HELICITY_ORDER[helicity_ordinal], SCHEME_ORDER[scheme_ordinal]


def build_comparison_requests(
    spec: Mapping[str, Any], finite_predictions: Sequence[Mapping[str, Any]]
) -> tuple[dict[str, Any], ...]:
    if len(finite_predictions) != REQUEST_COUNT:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "finite prediction count is not 48"
        )
    comparison = spec["comparison_contract"]
    requests = []
    for ordinal, artifact in enumerate(finite_predictions):
        verify_artifact(artifact)
        if artifact["artifact_type"] != FINITE_PREDICTION_TYPE:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "finite prediction artifact type changed"
            )
        payload = artifact["payload"]
        endpoint, helicity, scheme = _expected_request_identity(spec, ordinal)
        if (
            payload.get("prediction_ordinal") != ordinal
            or payload.get("profile_ordinal") != ordinal // 2
            or payload.get("point_id") != endpoint["point_id"]
            or payload.get("helicity_id") != helicity
            or payload.get("scheme") != scheme
            or payload.get("external_target_read") is not False
            or payload.get("target_read_authorized") is not False
        ):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"finite prediction order/identity changed at ordinal {ordinal}"
            )
        primary = payload.get("primary_192", {}).get("finite_prediction_ball")
        repeat = payload.get("repeat_224", {}).get("finite_prediction_ball")
        _rehydrate_ball(primary, bits=192)
        _rehydrate_ball(repeat, bits=224)
        core = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "request_ordinal": ordinal,
            "endpoint_ordinal": endpoint["point_ordinal"],
            "point_id": endpoint["point_id"],
            "point_class": endpoint["point_class"],
            "adjacent_invariant_signs": endpoint["adjacent_invariant_signs"],
            "all_adjacent_invariants_negative": False,
            "requested_sheet": endpoint["requested_sheet"],
            "prescription": "+i0",
            "helicity_id": helicity,
            "scheme": scheme,
            "finite_prediction_chunk_sha256": artifact["content_hash"],
            "primary_192_prediction_ball": deepcopy(primary),
            "repeat_224_prediction_ball": deepcopy(repeat),
            "absolute_tolerance_by_bits": deepcopy(
                comparison["absolute_tolerance_by_bits"]
            ),
            "relative_tolerance_by_bits": deepcopy(
                comparison["relative_tolerance_by_bits"]
            ),
            "required_target_normalization": deepcopy(
                comparison["target_normalization"]
            ),
            "target_module_unread": True,
            "target_value_unread": True,
        }
        requests.append({**core, "request_sha256": canonical_json_hash(core)})
    return tuple(requests)


@dataclass(frozen=True)
class PretargetScience:
    finite_manifest_sha256: str
    source_pin_records: tuple[Mapping[str, str], ...]
    requests: tuple[Mapping[str, Any], ...]


def build_pretarget_artifacts(
    spec: Mapping[str, Any], scientific_hash: str, science: PretargetScience
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if len(science.requests) != REQUEST_COUNT:
        raise Phase3H3H4PostfreezeTargetComparisonError("request coverage changed")
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": BUILD_STATUS,
            "request_count": REQUEST_COUNT,
            "request_order": "endpoint_then_helicity_then_scheme",
            "target_read_boundary": spec["external_target_contract"]["read_boundary"],
            "comparison_contract": spec["comparison_contract"],
            "historical_benchmarks_count_as_coverage": False,
        },
    )
    input_evidence = make_artifact(
        artifact_type=INPUT_TYPE,
        spec_hash=scientific_hash,
        payload={
            "finite_scientific_spec_sha256": spec["registered_finite_candidate"][
                "scientific_spec_sha256"
            ],
            "finite_manifest_sha256": science.finite_manifest_sha256,
            "ordered_finite_prediction_chunks_sha256": canonical_json_hash(
                [request["finite_prediction_chunk_sha256"] for request in science.requests]
            ),
            "source_pin_records_sha256": canonical_json_hash(
                list(science.source_pin_records)
            ),
            "pretarget_reads": ["finite_manifest", "48_finite_prediction_chunks"],
            "external_target_source_read": False,
            "external_target_module_imported": False,
            "numeric_target_values_read": False,
        },
        upstream_hashes=[contract["content_hash"]],
    )
    chunks = [
        make_artifact(
            artifact_type=REQUEST_TYPE,
            spec_hash=scientific_hash,
            payload=dict(request),
            upstream_hashes=[input_evidence["content_hash"]],
        )
        for request in science.requests
    ]
    ready = make_artifact(
        artifact_type=REQUEST_READY_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "request_count": REQUEST_COUNT,
            "ordered_request_chunk_sha256s": [chunk["content_hash"] for chunk in chunks],
            "ordered_request_chunks_sha256": canonical_json_hash(
                [chunk["content_hash"] for chunk in chunks]
            ),
            "request_content_frozen": True,
            "target_modules_unread": True,
            "target_values_unread": True,
        },
        upstream_hashes=[chunk["content_hash"] for chunk in chunks],
    )
    build = [contract, input_evidence, *chunks, ready]
    mapping = {_logical_path(artifact): artifact for artifact in build}
    manifest = make_bundle_manifest(
        mapping,
        spec_hash=scientific_hash,
        root_hashes=[ready["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "pretarget_request_frozen"},
    )
    verify_bundle_manifest(manifest, mapping)
    return build, manifest


def _read_request_bundle(
    request_manifest_path: Path, request_root: Path, expected_hash: str
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    verify_bundle_manifest(
        request_manifest_path,
        bundle_root=request_root,
        expected_manifest_hash=expected_hash,
    )
    manifest = read_artifact(request_manifest_path, expected_content_hash=expected_hash)
    requests = []
    for member in manifest["payload"]["members"]:
        if member["artifact_type"] != REQUEST_TYPE:
            continue
        artifact = read_artifact(
            request_root / PurePosixPath(member["path"]),
            expected_content_hash=member["content_hash"],
        )
        requests.append(artifact)
    requests.sort(key=lambda artifact: artifact["payload"].get("request_ordinal", -1))
    if len(requests) != REQUEST_COUNT:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "frozen request coverage changed"
        )
    return manifest, requests


def classify_request_capability(
    spec: Mapping[str, Any], request: Mapping[str, Any]
) -> dict[str, Any]:
    ordinal = request.get("request_ordinal")
    endpoint, helicity, scheme = _expected_request_identity(spec, ordinal)
    if (
        request.get("point_id") != endpoint["point_id"]
        or request.get("helicity_id") != helicity
        or request.get("scheme") != scheme
        or request.get("request_sha256")
        != canonical_json_hash({key: value for key, value in request.items() if key != "request_sha256"})
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"frozen target request order changed at ordinal {ordinal}"
        )
    if helicity == HELICITY_ORDER[0] and scheme == "HV":
        blocker = FORMULA_BLOCKER
        detail = "adjacent_H3_target_supports_FDH_only_no_HV_delta_R_formula"
    else:
        blocker = BRANCH_BLOCKER
        detail = (
            "target_restricted_to_all_adjacent_invariants_negative_Euclidean_"
            "but_registered_endpoint_is_mixed_sign"
        )
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "request_ordinal": ordinal,
        "request_sha256": request["request_sha256"],
        "point_id": request["point_id"],
        "helicity_id": helicity,
        "scheme": scheme,
        "classification": blocker,
        "classification_detail": detail,
        "comparable": False,
        "target_evaluator_called": False,
        "numeric_target_value_read": False,
        "primary_192_comparison_executed": False,
        "repeat_224_comparison_executed": False,
        "absolute_tolerance_applied": False,
        "relative_tolerance_applied": False,
        "branch_sheet_match": False,
        "scheme_normalization_match": False,
        "historical_benchmark_reused": False,
    }
    return {**core, "outcome_sha256": canonical_json_hash(core)}


def classify_all_requests(
    spec: Mapping[str, Any], requests: Sequence[Mapping[str, Any]]
) -> tuple[dict[str, Any], ...]:
    if len(requests) != REQUEST_COUNT:
        raise Phase3H3H4PostfreezeTargetComparisonError("target request count changed")
    outcomes = tuple(
        classify_request_capability(spec, request)
        for request in requests
    )
    counts = {
        label: sum(outcome["classification"] == label for outcome in outcomes)
        for label in EXPECTED_BLOCKER_COUNTS
    }
    if counts != EXPECTED_BLOCKER_COUNTS:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"target blocker partition changed: {counts}"
        )
    return outcomes


def _target_module_audit(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    pins = spec["source_pins"]
    definitions = (
        (
            TARGET_MODULES[0],
            "adjacent_target_path",
            "adjacent_target_sha256",
            "evaluate_bdk_adjacent_mhv_target",
            "A^[1]_{5;1}(1-,2-,3+,4+,5+)",
        ),
        (
            TARGET_MODULES[1],
            "nonadjacent_target_path",
            "nonadjacent_target_sha256",
            "evaluate_bdk_nonadjacent_mhv_target",
            "A^[1]_{5;1}(1-,2+,3-,4+,5+)",
        ),
    )
    records = []
    for module_name, path_key, hash_key, function_name, amplitude in definitions:
        path = ROOT / pins[path_key]
        actual = _sha256_file(path)
        if actual != pins[hash_key]:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"target source pin changed: {pins[path_key]}"
            )
        loaded_before = module_name in sys.modules
        module = importlib.import_module(module_name)
        function = getattr(module, function_name, None)
        if not callable(function):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"target evaluator missing: {function_name}"
            )
        signature = inspect.signature(function)
        if list(signature.parameters) != ["point", "mu_squared", "delta_R", "dps"]:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"target evaluator signature changed: {function_name}"
            )
        source = getattr(module, "SOURCE", None)
        if not isinstance(source, Mapping) or source.get("amplitude") != amplitude:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"target SOURCE identity changed: {module_name}"
            )
        records.append(
            {
                "module": module_name,
                "source_path": pins[path_key],
                "source_sha256": actual,
                "loaded_before_postfreeze_import": loaded_before,
                "loaded_after_postfreeze_import": module_name in sys.modules,
                "evaluator": function_name,
                "evaluator_called": False,
                "numeric_target_values_read": 0,
            }
        )
    return records


def _historical_evidence_audit(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    pins = spec["source_pins"]
    rows = []
    for label in ("adjacent", "nonadjacent"):
        path_key = f"{label}_historical_certificate_path"
        file_key = f"{label}_historical_certificate_file_sha256"
        content_key = f"{label}_historical_certificate_content_sha256"
        path = ROOT / pins[path_key]
        if _sha256_file(path) != pins[file_key]:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"historical {label} certificate file changed"
            )
        point_id = spec["historical_benchmarks"][label]["point_id"]
        endpoint_ids = {
            row["point_id"] for row in spec["endpoint_contract"]["ordered_endpoints"]
        }
        if point_id in endpoint_ids:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "historical benchmark point unexpectedly matches an endpoint"
            )
        rows.append(
            {
                "label": label,
                "certificate_content_sha256": pins[content_key],
                "point_id": point_id,
                "endpoint_point_id_match": False,
                "counted_toward_endpoint_coverage": False,
                "certificate_payload_parsed": False,
                "historical_numeric_target_fields_read": False,
            }
        )
    return rows


def postfreeze_target_capability_audit(
    spec_path: Path,
    request_manifest_path: Path,
    request_root: Path,
    expected_request_manifest_sha256: str,
) -> dict[str, Any]:
    """Verify the frozen request first; only then read/import target sources."""

    spec, _raw, scientific = load_spec(spec_path)
    loaded_at_entry = sorted(set(sys.modules).intersection(TARGET_MODULES))
    if loaded_at_entry:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"spawn child inherited target modules: {loaded_at_entry}"
        )
    manifest, request_artifacts = _read_request_bundle(
        request_manifest_path,
        request_root,
        _require_hash(expected_request_manifest_sha256, "request manifest"),
    )
    if manifest["spec_hash"] != scientific:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "request manifest scientific spec changed"
        )
    requests = [artifact["payload"] for artifact in request_artifacts]
    # This is the first target-source read/import boundary.
    target_records = _target_module_audit(spec)
    historical = _historical_evidence_audit(spec)
    outcomes = classify_all_requests(spec, requests)
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": BLOCKED_STATUS,
        "request_manifest_sha256": manifest["content_hash"],
        "request_manifest_verified_before_target_source_read": True,
        "postfreeze_process_start_method": "spawn",
        "target_module_records": target_records,
        "historical_benchmark_records": historical,
        "historical_benchmarks_counted_toward_endpoint_coverage": False,
        "registered_target_module_count": len(TARGET_MODULES),
        "unregistered_future_target_ignored": True,
        "request_count": len(outcomes),
        "formula_capability_missing_count": sum(
            outcome["classification"] == FORMULA_BLOCKER for outcome in outcomes
        ),
        "branch_sheet_domain_unsupported_count": sum(
            outcome["classification"] == BRANCH_BLOCKER for outcome in outcomes
        ),
        "comparable_count": 0,
        "target_evaluator_call_count": 0,
        "numeric_target_value_count": 0,
        "ordered_outcome_roots_sha256": canonical_json_hash(
            [outcome["outcome_sha256"] for outcome in outcomes]
        ),
        "external_target_comparison_complete": False,
        "formal_external_target_comparison": False,
        "target_comparison_promotion": False,
        "H3_H4_amplitude_finite_gate": False,
    }
    return {
        "audit": {**core, "target_audit_sha256": canonical_json_hash(core)},
        "outcomes": list(outcomes),
    }


def _spawn_worker(connection: Any, arguments: tuple[str, str, str, str]) -> None:
    try:
        spec_path, manifest_path, request_root, expected = arguments
        result = postfreeze_target_capability_audit(
            Path(spec_path), Path(manifest_path), Path(request_root), expected
        )
        connection.send({"ok": True, "result": result})
    except BaseException as exc:  # child must return a precise blocker to parent
        connection.send({"ok": False, "error_type": type(exc).__name__, "error": str(exc)})
    finally:
        connection.close()


def spawn_postfreeze_target_capability_audit(
    spec_path: Path,
    request_manifest_path: Path,
    request_root: Path,
    expected_request_manifest_sha256: str,
) -> dict[str, Any]:
    if set(sys.modules).intersection(TARGET_MODULES):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "target module already loaded in pretarget parent"
        )
    context = mp.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(
        target=_spawn_worker,
        args=(
            child,
            (
                str(spec_path),
                str(request_manifest_path),
                str(request_root),
                expected_request_manifest_sha256,
            ),
        ),
    )
    process.start()
    child.close()
    try:
        message = parent.recv()
    except EOFError as exc:
        process.join()
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "postfreeze target child exited without an audit"
        ) from exc
    finally:
        parent.close()
    process.join()
    if process.exitcode != 0 or message.get("ok") is not True:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "postfreeze target child failed: "
            f"{message.get('error_type', 'ProcessError')}: {message.get('error', '')}"
        )
    if set(sys.modules).intersection(TARGET_MODULES):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "target import leaked into pretarget parent"
        )
    return message["result"]


def _arb_upper_text(value: arb) -> str:
    return str(value.upper())


def compare_prediction_balls_to_target(
    request: Mapping[str, Any], target: Mapping[str, Any]
) -> dict[str, Any]:
    """Compare a supported target against both certified prediction balls.

    This pure comparison helper never evaluates a target formula.  The caller
    must supply an already authorized target payload.  It is intentionally not
    called by the current 0/48 capability-audit path.
    """

    finite = _exact_keys(
        target.get("finite_target"),
        (
            "real",
            "imag",
            "global_i_stripped",
            "c_Gamma_stripped",
            "leading_color",
            "renormalization",
            "scheme",
            "delta_R",
            "mu_squared",
        ),
        "external finite target",
    )
    analytic = _exact_keys(
        target.get("analytic_continuation"),
        ("prescription", "sheet"),
        "external target branch",
    )
    required = request["required_target_normalization"]
    if any(finite[key] != required[key] for key in required):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "external target normalization changed"
        )
    if finite["scheme"] != request["scheme"]:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "external target scheme changed"
        )
    if (
        analytic["prescription"] != request["prescription"]
        or analytic["sheet"] != request["requested_sheet"]
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "external target branch/sheet changed"
        )
    rows = {}
    for bits, key in (
        (192, "primary_192_prediction_ball"),
        (224, "repeat_224_prediction_ball"),
    ):
        with ctx.workprec(bits):
            prediction = _rehydrate_ball(request[key], bits=bits)
            target_ball = acb(arb(str(finite["real"])), arb(str(finite["imag"])))
            absolute_error = abs(prediction - target_ball)
            target_magnitude = abs(target_ball)
            if target_magnitude.contains(0):
                relative_error = absolute_error
                relative_denominator_rule = "absolute_fallback_for_target_ball_containing_zero"
            else:
                relative_error = absolute_error / target_magnitude
                relative_denominator_rule = "divide_by_target_magnitude"
            absolute_limit = arb(request["absolute_tolerance_by_bits"][str(bits)])
            relative_limit = arb(request["relative_tolerance_by_bits"][str(bits)])
            absolute_pass = absolute_error.upper() <= absolute_limit
            relative_pass = relative_error.upper() <= relative_limit
            rows[str(bits)] = {
                "working_bits": bits,
                "absolute_error_upper": _arb_upper_text(absolute_error),
                "absolute_tolerance": str(absolute_limit),
                "absolute_pass": bool(absolute_pass),
                "relative_error_upper": _arb_upper_text(relative_error),
                "relative_tolerance": str(relative_limit),
                "relative_pass": bool(relative_pass),
                "relative_denominator_rule": relative_denominator_rule,
                "passed": bool(absolute_pass and relative_pass),
                "midpoint_only_comparison": False,
            }
    return {
        "schema_version": 1,
        "request_ordinal": request["request_ordinal"],
        "branch_sheet_match": True,
        "scheme_normalization_match": True,
        "comparisons": rows,
        "both_precisions_passed": all(row["passed"] for row in rows.values()),
        "midpoint_only_comparison": False,
    }


def _validate_audit_and_outcomes(
    audit: Mapping[str, Any], outcomes: Sequence[Mapping[str, Any]]
) -> None:
    if (
        audit.get("request_count") != REQUEST_COUNT
        or audit.get("formula_capability_missing_count") != 12
        or audit.get("branch_sheet_domain_unsupported_count") != 36
        or audit.get("comparable_count") != 0
        or audit.get("target_evaluator_call_count") != 0
        or audit.get("numeric_target_value_count") != 0
        or audit.get("registered_target_module_count") != 2
        or audit.get("unregistered_future_target_ignored") is not True
        or audit.get("external_target_comparison_complete") is not False
        or audit.get("formal_external_target_comparison") is not False
        or audit.get("target_comparison_promotion") is not False
        or audit.get("H3_H4_amplitude_finite_gate") is not False
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "postfreeze target audit boundary changed"
        )
    if audit.get("target_audit_sha256") != canonical_json_hash(
        {key: value for key, value in audit.items() if key != "target_audit_sha256"}
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "postfreeze target audit root changed"
        )
    target_records = audit.get("target_module_records")
    if (
        not isinstance(target_records, list)
        or [row.get("module") for row in target_records] != list(TARGET_MODULES)
        or any(row.get("loaded_before_postfreeze_import") is not False for row in target_records)
        or any(row.get("loaded_after_postfreeze_import") is not True for row in target_records)
        or any(row.get("evaluator_called") is not False for row in target_records)
        or any(row.get("numeric_target_values_read") != 0 for row in target_records)
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "postfreeze target module audit changed"
        )
    historical = audit.get("historical_benchmark_records")
    if (
        not isinstance(historical, list)
        or [row.get("label") for row in historical] != ["adjacent", "nonadjacent"]
        or any(row.get("counted_toward_endpoint_coverage") is not False for row in historical)
        or any(row.get("certificate_payload_parsed") is not False for row in historical)
        or any(row.get("historical_numeric_target_fields_read") is not False for row in historical)
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "historical benchmark non-consumption boundary changed"
        )
    if len(outcomes) != REQUEST_COUNT:
        raise Phase3H3H4PostfreezeTargetComparisonError("target outcome count changed")
    for ordinal, outcome in enumerate(outcomes):
        if (
            outcome.get("request_ordinal") != ordinal
            or outcome.get("target_evaluator_called") is not False
            or outcome.get("numeric_target_value_read") is not False
            or outcome.get("outcome_sha256")
            != canonical_json_hash(
                {key: value for key, value in outcome.items() if key != "outcome_sha256"}
            )
        ):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"target outcome order/content changed at ordinal {ordinal}"
            )
    root = canonical_json_hash([outcome["outcome_sha256"] for outcome in outcomes])
    if audit.get("ordered_outcome_roots_sha256") != root:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "ordered target outcome root changed"
        )


def build_posttarget_artifacts(
    spec: Mapping[str, Any],
    scientific_hash: str,
    request_chunks: Sequence[Mapping[str, Any]],
    request_manifest: Mapping[str, Any],
    target_result: Mapping[str, Any],
) -> list[dict[str, Any]]:
    audit = target_result.get("audit")
    outcomes = target_result.get("outcomes")
    if not isinstance(audit, Mapping) or not isinstance(outcomes, list):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "postfreeze target result shape changed"
        )
    _validate_audit_and_outcomes(audit, outcomes)
    if [chunk["payload"]["request_ordinal"] for chunk in request_chunks] != list(
        range(REQUEST_COUNT)
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal request chunk order changed"
        )
    target_audit = make_artifact(
        artifact_type=TARGET_AUDIT_TYPE,
        spec_hash=scientific_hash,
        payload=dict(audit),
        upstream_hashes=[request_manifest["content_hash"]],
    )
    outcome_chunks = []
    for ordinal, outcome in enumerate(outcomes):
        if outcome["request_sha256"] != request_chunks[ordinal]["payload"]["request_sha256"]:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"target outcome/request binding changed at ordinal {ordinal}"
            )
        outcome_chunks.append(
            make_artifact(
                artifact_type=OUTCOME_TYPE,
                spec_hash=scientific_hash,
                payload=dict(outcome),
                upstream_hashes=[
                    request_chunks[ordinal]["content_hash"],
                    target_audit["content_hash"],
                ],
            )
        )
    ready = make_artifact(
        artifact_type=BLOCKER_READY_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": BLOCKED_STATUS,
            "request_count": REQUEST_COUNT,
            "formula_capability_missing_count": 12,
            "branch_sheet_domain_unsupported_count": 36,
            "comparable_count": 0,
            "target_evaluator_call_count": 0,
            "numeric_target_value_count": 0,
            "ordered_outcome_chunk_sha256s": [
                chunk["content_hash"] for chunk in outcome_chunks
            ],
            "ordered_outcome_chunks_sha256": canonical_json_hash(
                [chunk["content_hash"] for chunk in outcome_chunks]
            ),
            "external_target_comparison_complete": False,
            "formal_external_target_comparison": False,
            "target_comparison_promotion": False,
            "H3_H4_amplitude_finite_gate": False,
        },
        upstream_hashes=[chunk["content_hash"] for chunk in outcome_chunks],
    )
    return [target_audit, *outcome_chunks, ready]


def build_final_manifest(
    scientific_hash: str,
    pretarget_build: Sequence[Mapping[str, Any]],
    request_manifest: Mapping[str, Any],
    posttarget_build: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    mapping = {
        _logical_path(artifact): artifact
        for artifact in (*pretarget_build, request_manifest, *posttarget_build)
    }
    manifest = make_bundle_manifest(
        mapping,
        spec_hash=scientific_hash,
        root_hashes=[posttarget_build[-1]["content_hash"]],
        metadata={"stage_id": STAGE_ID, "phase": "capability_blocker_complete"},
    )
    verify_bundle_manifest(manifest, mapping)
    return manifest


def _logical_path(artifact: Mapping[str, Any]) -> str:
    return f"{artifact['artifact_type']}/{artifact['content_hash']}.json"


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / _logical_path(artifact)


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(dict(artifact)) + b"\n"


def _atomic_create_once(path: Path, encoded: bytes) -> bool:
    if path.is_symlink():
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"artifact path is symlink: {path}"
        )
    if path.exists():
        if not path.is_file() or path.read_bytes() != encoded:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"create-once conflict at {path}"
            )
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink():
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"artifact parent is symlink: {path.parent}"
        )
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
            return True
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != encoded:
                raise Phase3H3H4PostfreezeTargetComparisonError(
                    f"create-once conflict at {path}"
                )
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _allowed_types() -> set[str]:
    return {
        CONTRACT_TYPE,
        INPUT_TYPE,
        REQUEST_TYPE,
        REQUEST_READY_TYPE,
        TARGET_AUDIT_TYPE,
        OUTCOME_TYPE,
        BLOCKER_READY_TYPE,
        BUNDLE_MANIFEST_TYPE,
        CLEAN_TYPE,
    }


def _formal_inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal root is not a real directory"
        )
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "formal tree contains symlink"
            )
        relative = path.relative_to(root)
        if path.is_dir():
            if len(relative.parts) != 1 or path.name not in _allowed_types():
                raise Phase3H3H4PostfreezeTargetComparisonError(
                    f"unexpected formal directory: {relative.as_posix()}"
                )
        elif path.is_file():
            if len(relative.parts) != 2 or relative.parts[0] not in _allowed_types():
                raise Phase3H3H4PostfreezeTargetComparisonError(
                    f"unexpected formal file: {relative.as_posix()}"
                )
            files.append(relative.as_posix())
        else:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "unexpected formal tree entry"
            )
    return tuple(files)


def _tree_snapshot(root: Path) -> tuple[tuple[Any, ...], ...]:
    if not root.exists():
        return ()
    _formal_inventory(root)
    rows = []
    for path in sorted(root.rglob("*")):
        stat = path.stat()
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            rows.append(("dir", relative, stat.st_mode, stat.st_mtime_ns))
        else:
            rows.append(
                (
                    "file",
                    relative,
                    stat.st_mode,
                    stat.st_size,
                    stat.st_mtime_ns,
                    _sha256_file(path),
                )
            )
    return tuple(rows)


def _expected_paths(root: Path, objects: Sequence[Mapping[str, Any]]) -> list[Path]:
    return [_artifact_path(root, artifact) for artifact in objects]


def _validate_prefix(
    root: Path, paths: Sequence[Path], *, required: int | None = None
) -> int:
    expected = [path.relative_to(root).as_posix() for path in paths]
    inventory = _formal_inventory(root)
    unexpected = sorted(set(inventory) - set(expected))
    if unexpected:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"formal inventory has unexpected files: {unexpected}"
        )
    present = [relative in inventory for relative in expected]
    prefix = 0
    while prefix < len(present) and present[prefix]:
        prefix += 1
    if any(present[prefix:]):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal artifact tree is not a root-last prefix"
        )
    if required is not None and prefix != required:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            f"formal prefix changed: expected {required}, found {prefix}"
        )
    return prefix


def _write_objects_root_last(
    root: Path,
    all_paths: Sequence[Path],
    objects: Sequence[Mapping[str, Any]],
    *,
    start: int,
) -> bool:
    prefix = _validate_prefix(root, all_paths)
    if prefix < start:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal predecessor prefix is incomplete"
        )
    wrote = False
    for index in range(prefix, start + len(objects)):
        wrote = _atomic_create_once(
            all_paths[index], _artifact_bytes(objects[index - start])
        ) or wrote
        _validate_prefix(root, all_paths, required=index + 1)
    return wrote


def _freeze_pretarget_prefix(
    root: Path,
    pretarget_objects: Sequence[Mapping[str, Any]],
) -> bool:
    """Freeze/reopen the request root while permitting a later valid suffix.

    A resumed or idempotent build may already contain post-target objects.  At
    this boundary their expected hashes are intentionally still unknown: the
    target child has not been launched in the current invocation.  We therefore
    either write a pure pretarget prefix, or require every pretarget object to
    be present and byte-identical before allowing the child to run.  The full
    recursive inventory is checked against the freshly rebuilt suffix after
    the child returns.
    """

    paths = _expected_paths(root, pretarget_objects)
    inventory = set(_formal_inventory(root))
    expected = {_logical_path(artifact) for artifact in pretarget_objects}
    suffix_present = bool(inventory - expected)
    if not suffix_present:
        return _write_objects_root_last(root, paths, pretarget_objects, start=0)
    missing = expected - inventory
    if missing:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "post-target suffix exists before the request prefix is complete"
        )
    for artifact in pretarget_objects:
        stored = read_artifact(
            _artifact_path(root, artifact), expected_content_hash=artifact["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "stored pretarget request is not byte-identical"
            )
    return False


def _registry_roots(
    pretarget_build: Sequence[Mapping[str, Any]],
    request_manifest: Mapping[str, Any],
    posttarget_build: Sequence[Mapping[str, Any]],
    final_manifest: Mapping[str, Any],
) -> dict[str, str]:
    request_chunks = [
        artifact for artifact in pretarget_build if artifact["artifact_type"] == REQUEST_TYPE
    ]
    outcome_chunks = [
        artifact for artifact in posttarget_build if artifact["artifact_type"] == OUTCOME_TYPE
    ]
    return {
        "contract_sha256": pretarget_build[0]["content_hash"],
        "input_evidence_sha256": pretarget_build[1]["content_hash"],
        "ordered_request_chunks_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in request_chunks]
        ),
        "request_ready_sha256": pretarget_build[-1]["content_hash"],
        "request_manifest_sha256": request_manifest["content_hash"],
        "target_audit_sha256": posttarget_build[0]["content_hash"],
        "ordered_outcome_chunks_sha256": canonical_json_hash(
            [artifact["content_hash"] for artifact in outcome_chunks]
        ),
        "blocker_ready_sha256": posttarget_build[-1]["content_hash"],
        "final_manifest_sha256": final_manifest["content_hash"],
    }


def _check_registered_roots(
    spec: Mapping[str, Any], roots: Mapping[str, str], *, required: bool
) -> None:
    registry = spec["formal_blocker_registry"]
    for key, actual in roots.items():
        expected = registry[key]
        if str(expected).startswith("PENDING_") and not required:
            continue
        if _require_hash(expected, key) != actual:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                f"registered blocker root changed: {key}"
            )


def _make_clean(
    scientific_hash: str,
    request_manifest: Mapping[str, Any],
    final_manifest: Mapping[str, Any],
    posttarget_build: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=scientific_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            "request_manifest_sha256": request_manifest["content_hash"],
            "final_manifest_sha256": final_manifest["content_hash"],
            "blocker_ready_sha256": posttarget_build[-1]["content_hash"],
            "fresh_finite_prediction_reopen_complete": True,
            "fresh_spawn_target_capability_reaudit_complete": True,
            "all_build_objects_rebuilt_byte_identical": True,
            "target_evaluator_call_count": 0,
            "numeric_target_value_count": 0,
            "external_target_comparison_complete": False,
            "formal_external_target_comparison": False,
            "target_comparison_promotion": False,
            "H3_H4_amplitude_finite_gate": False,
        },
        upstream_hashes=[final_manifest["content_hash"]],
    )


def _prepare_pretarget(
    spec_path: Path, finite_root: Path
) -> tuple[dict[str, Any], str, PretargetScience, list[dict[str, Any]], dict[str, Any]]:
    spec, _raw, scientific = load_spec(spec_path)
    source_records = _audit_successor_sources(spec)
    if set(sys.modules).intersection(TARGET_MODULES):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "target module loaded before comparison request freeze"
        )
    finite_manifest, predictions = read_registered_finite_predictions(spec, finite_root)
    requests = build_comparison_requests(spec, predictions)
    science = PretargetScience(
        finite_manifest_sha256=finite_manifest,
        source_pin_records=tuple(source_records),
        requests=requests,
    )
    pretarget_build, request_manifest = build_pretarget_artifacts(
        spec, scientific, science
    )
    return spec, scientific, science, pretarget_build, request_manifest


def run_postfreeze_external_target_comparison_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    finite_artifact_root: Path = DEFAULT_FINITE_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec, scientific, science, pretarget_build, request_manifest = _prepare_pretarget(
        spec_path, finite_artifact_root
    )
    with tempfile.TemporaryDirectory(prefix="h3-h4-postfreeze-target-") as directory:
        root = Path(directory).resolve()
        pre_objects = [*pretarget_build, request_manifest]
        all_paths = _expected_paths(root, pre_objects)
        _write_objects_root_last(root, all_paths, pre_objects, start=0)
        _validate_prefix(root, all_paths, required=len(pre_objects))
        target_result = spawn_postfreeze_target_capability_audit(
            spec_path,
            _artifact_path(root, request_manifest),
            root,
            request_manifest["content_hash"],
        )
        request_chunks = [
            artifact for artifact in pretarget_build if artifact["artifact_type"] == REQUEST_TYPE
        ]
        posttarget_build = build_posttarget_artifacts(
            spec, scientific, request_chunks, request_manifest, target_result
        )
        final_manifest = build_final_manifest(
            scientific, pretarget_build, request_manifest, posttarget_build
        )
        all_objects = [*pre_objects, *posttarget_build, final_manifest]
        all_paths = _expected_paths(root, all_objects)
        _write_objects_root_last(
            root,
            all_paths,
            [*posttarget_build, final_manifest],
            start=len(pre_objects),
        )
        _validate_prefix(root, all_paths, required=len(all_objects))
        verify_bundle_manifest(
            _artifact_path(root, final_manifest), bundle_root=root
        )
        audit = target_result["audit"]
        proof_core = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": BLOCKED_STATUS,
            "scientific_spec_sha256": scientific,
            "finite_manifest_sha256": science.finite_manifest_sha256,
            "request_manifest_sha256": request_manifest["content_hash"],
            "final_manifest_sha256": final_manifest["content_hash"],
            "request_count": REQUEST_COUNT,
            "formula_capability_missing_count": 12,
            "branch_sheet_domain_unsupported_count": 36,
            "comparable_count": 0,
            "target_evaluator_call_count": audit["target_evaluator_call_count"],
            "numeric_target_value_count": audit["numeric_target_value_count"],
            "temporary_request_freeze_removed_on_return": True,
            "persistent_artifact_count": 0,
            "external_target_comparison_complete": False,
            "formal_external_target_comparison": False,
            "target_comparison_promotion": False,
            "H3_H4_amplitude_finite_gate": False,
        }
        return {**proof_core, "no_store_total_root_sha256": canonical_json_hash(proof_core)}


def promote_postfreeze_target_blocker(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    finite_artifact_root: Path = DEFAULT_FINITE_ARTIFACT_ROOT,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    formal_write_authorized: bool = False,
) -> dict[str, Any]:
    if formal_write_authorized is not True:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal blocker build requires explicit write authorization"
        )
    spec, scientific, _science, pretarget_build, request_manifest = _prepare_pretarget(
        spec_path, finite_artifact_root
    )
    if spec["formal_blocker_registry"]["formal_blocker_build_authorized"] is not True:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal blocker build is not registered as authorized"
        )
    root = artifact_root.resolve(strict=False)
    pre_objects = [*pretarget_build, request_manifest]
    before = _tree_snapshot(root)
    wrote_pre = _freeze_pretarget_prefix(root, pre_objects)
    if set(sys.modules).intersection(TARGET_MODULES):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "target module loaded before formal request manifest root"
        )
    target_result = spawn_postfreeze_target_capability_audit(
        spec_path,
        _artifact_path(root, request_manifest),
        root,
        request_manifest["content_hash"],
    )
    request_chunks = [
        artifact for artifact in pretarget_build if artifact["artifact_type"] == REQUEST_TYPE
    ]
    posttarget_build = build_posttarget_artifacts(
        spec, scientific, request_chunks, request_manifest, target_result
    )
    final_manifest = build_final_manifest(
        scientific, pretarget_build, request_manifest, posttarget_build
    )
    roots = _registry_roots(
        pretarget_build, request_manifest, posttarget_build, final_manifest
    )
    _check_registered_roots(spec, roots, required=False)
    all_objects = [*pre_objects, *posttarget_build, final_manifest]
    all_paths = _expected_paths(root, all_objects)
    wrote_post = _write_objects_root_last(
        root,
        all_paths,
        [*posttarget_build, final_manifest],
        start=len(pre_objects),
    )
    _validate_prefix(root, all_paths, required=len(all_objects))
    verify_bundle_manifest(_artifact_path(root, final_manifest), bundle_root=root)
    after = _tree_snapshot(root)
    return {
        "ok": True,
        "status": BLOCKED_STATUS,
        **roots,
        "formal_artifact_count": len(all_objects),
        "request_manifest_root_last_before_target_access": True,
        "final_manifest_root_last": True,
        "formal_CAS_written": wrote_pre or wrote_post,
        "idempotent_zero_write": before == after,
        "target_evaluator_call_count": 0,
        "numeric_target_value_count": 0,
        "external_target_comparison_complete": False,
        "formal_external_target_comparison": False,
        "target_comparison_promotion": False,
        "H3_H4_amplitude_finite_gate": False,
    }


def _reopen_exact(
    root: Path, objects: Sequence[Mapping[str, Any]]
) -> None:
    expected = {_logical_path(artifact) for artifact in objects}
    if set(_formal_inventory(root)) != expected:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal blocker inventory changed"
        )
    for artifact in objects:
        stored = read_artifact(
            _artifact_path(root, artifact),
            expected_content_hash=artifact["content_hash"],
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "stored formal blocker object is not byte-identical"
            )


def replay_and_register_postfreeze_target_blocker(
    final_manifest_sha256: str,
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    finite_artifact_root: Path = DEFAULT_FINITE_ARTIFACT_ROOT,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
    formal_write_authorized: bool = False,
) -> dict[str, Any]:
    if formal_write_authorized is not True:
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal blocker replay requires explicit write authorization"
        )
    final_manifest_sha256 = _require_hash(final_manifest_sha256, "final manifest")
    spec, scientific, _science, pretarget_build, request_manifest = _prepare_pretarget(
        spec_path, finite_artifact_root
    )
    registry = spec["formal_blocker_registry"]
    if (
        registry["formal_blocker_replay_authorized"] is not True
        or registry["final_manifest_sha256"] != final_manifest_sha256
    ):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "formal blocker replay root is not authorized"
        )
    root = artifact_root.resolve(strict=True)
    before = _tree_snapshot(root)
    pre_objects = [*pretarget_build, request_manifest]
    # Reopen the frozen request before the fresh spawn re-audit.
    for artifact in pre_objects:
        stored = read_artifact(
            _artifact_path(root, artifact), expected_content_hash=artifact["content_hash"]
        )
        if canonical_json_bytes(stored) != canonical_json_bytes(dict(artifact)):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "stored pretarget request changed"
            )
    target_result = spawn_postfreeze_target_capability_audit(
        spec_path,
        _artifact_path(root, request_manifest),
        root,
        request_manifest["content_hash"],
    )
    request_chunks = [
        artifact for artifact in pretarget_build if artifact["artifact_type"] == REQUEST_TYPE
    ]
    posttarget_build = build_posttarget_artifacts(
        spec, scientific, request_chunks, request_manifest, target_result
    )
    final_manifest = build_final_manifest(
        scientific, pretarget_build, request_manifest, posttarget_build
    )
    roots = _registry_roots(
        pretarget_build, request_manifest, posttarget_build, final_manifest
    )
    _check_registered_roots(spec, roots, required=True)
    clean = _make_clean(scientific, request_manifest, final_manifest, posttarget_build)
    clean_registered = not str(registry["clean_replay_sha256"]).startswith("PENDING_")
    build_objects = [*pre_objects, *posttarget_build, final_manifest]
    expected_before = [*build_objects]
    if clean_registered:
        expected_before.append(clean)
    _reopen_exact(root, expected_before)
    verify_bundle_manifest(_artifact_path(root, final_manifest), bundle_root=root)
    if before != _tree_snapshot(root):
        raise Phase3H3H4PostfreezeTargetComparisonError(
            "fresh replay changed formal tree before clean append"
        )
    clean_path = _artifact_path(root, clean)
    if clean_registered:
        if _require_hash(registry["clean_replay_sha256"], "clean replay") != clean[
            "content_hash"
        ]:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "registered clean replay root changed"
            )
        wrote = False
        if before != _tree_snapshot(root):
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "registered blocker replay was not zero-write"
            )
    else:
        wrote = _atomic_create_once(clean_path, _artifact_bytes(clean))
        expected_inventory = {_logical_path(artifact) for artifact in (*build_objects, clean)}
        if set(_formal_inventory(root)) != expected_inventory:
            raise Phase3H3H4PostfreezeTargetComparisonError(
                "clean replay was not appended root-last"
            )
    return {
        "ok": True,
        "status": REGISTERED_STATUS,
        **roots,
        "clean_replay_sha256": clean["content_hash"],
        "registered_replay_zero_write": clean_registered,
        "formal_CAS_written": wrote,
        "target_evaluator_call_count": 0,
        "numeric_target_value_count": 0,
        "external_target_comparison_complete": False,
        "formal_external_target_comparison": False,
        "target_comparison_promotion": False,
        "H3_H4_amplitude_finite_gate": False,
    }


def inspect_readiness(spec_path: Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec, raw, scientific = load_spec(spec_path)
    source_records = _audit_successor_sources(spec)
    finite_ready = _finite_registry_ready(spec)
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "stage_spec_raw_sha256": raw,
        "stage_spec_scientific_sha256": scientific,
        "successor_source_pin_count": len(source_records),
        "finite_candidate_scientific_spec_sha256": spec[
            "registered_finite_candidate"
        ]["scientific_spec_sha256"],
        "finite_formal_registration_ready": finite_ready,
        "readiness_blocker": (
            None if finite_ready else "UPSTREAM_FINITE_FORMAL_REGISTRATION_PENDING"
        ),
        "request_count": REQUEST_COUNT,
        "expected_formula_capability_missing_count": 12,
        "expected_branch_sheet_domain_unsupported_count": 36,
        "expected_comparable_count": 0,
        "target_modules_read": False,
        "target_modules_imported": False,
        "numeric_target_values_read": False,
        "unregistered_future_target_ignored": True,
        "formal_blocker_build_authorized": spec["formal_blocker_registry"][
            "formal_blocker_build_authorized"
        ],
        "formal_blocker_replay_authorized": spec["formal_blocker_registry"][
            "formal_blocker_replay_authorized"
        ],
        "formal_external_target_comparison": False,
        "target_comparison_promotion": False,
        "H3_H4_amplitude_finite_gate": False,
    }


__all__ = [
    "BLOCKED_STATUS",
    "BRANCH_BLOCKER",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_FINITE_ARTIFACT_ROOT",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "FORMULA_BLOCKER",
    "Phase3H3H4PostfreezeTargetComparisonError",
    "REGISTERED_STATUS",
    "REQUEST_COUNT",
    "build_comparison_requests",
    "build_final_manifest",
    "build_posttarget_artifacts",
    "build_pretarget_artifacts",
    "classify_all_requests",
    "classify_request_capability",
    "compare_prediction_balls_to_target",
    "inspect_readiness",
    "load_spec",
    "postfreeze_target_capability_audit",
    "promote_postfreeze_target_blocker",
    "read_registered_finite_predictions",
    "replay_and_register_postfreeze_target_blocker",
    "run_postfreeze_external_target_comparison_no_store",
    "spawn_postfreeze_target_capability_audit",
]
