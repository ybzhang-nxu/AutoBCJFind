"""Final A -> B -> C join for physical ``+i0`` factorization lineage.

This producer is intentionally downstream of both the target-independent
limit-input family (A) and the freeze-first target family (B).  It accepts only
structured, canonical artifacts and verifies each producer's manifest/clean
closure before constructing the consumer-facing physical lineage.  Bare SHA
declarations are never accepted as substitutes for artifacts.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping, Sequence

import yaml

from . import phase3_adjacent_factorization_hard_gate_production as gate
from . import phase3_branch_aware_factorization_target_family_production as target_stage
from .artifact_dag import canonical_json_bytes, canonical_json_hash, make_artifact, read_artifact


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_factorization_physical_plus_i0_lineage_production_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts/phase3-factorization-physical-plus-i0-lineage-production"

STAGE_ID = "5pt-phase3-factorization-physical-plus-i0-lineage-production-v1"
BLOCKED_STATUS = "BLOCKED_ON_REGISTERED_LIMIT_INPUT_AND_TARGET_CLOSURES"
BUILD_STATUS = "PHASE3_FACTORIZATION_PHYSICAL_PLUS_I0_LINEAGE_BUILD_AUTHORIZED"
REGISTERED_STATUS = "PHASE3_FACTORIZATION_PHYSICAL_PLUS_I0_LINEAGE_REGISTERED"
NO_STORE_STATUS = "PHASE3_FACTORIZATION_PHYSICAL_PLUS_I0_LINEAGE_NO_STORE_VERIFIED"

LIMIT_CHART_TYPE = gate.LIMIT_CHART_TYPE
BRANCH_WITNESS_TYPE = "Phase3FactorizationPhysicalBranchWitnessFamily"
LIMIT_INPUT_READY_TYPE = "Phase3FactorizationLimitInputFamilyReady"
LIMIT_INPUT_MANIFEST_TYPE = "Phase3FactorizationLimitInputFamilyManifest"
LIMIT_INPUT_CLEAN_TYPE = "Phase3FactorizationLimitInputFamilyCleanReplay"
FREEZE_TYPE = target_stage.FREEZE_TYPE
TARGET_FAMILY_TYPE = gate.TARGET_FAMILY_TYPE
TARGET_READY_TYPE = target_stage.READY_TYPE
TARGET_MANIFEST_TYPE = "artifact_bundle_manifest"
TARGET_CLEAN_TYPE = target_stage.CLEAN_TYPE
BRANCH_LINEAGE_TYPE = gate.BRANCH_LINEAGE_TYPE
READY_TYPE = "Phase3FactorizationPhysicalPlusI0LineageReady"
MANIFEST_TYPE = "Phase3FactorizationPhysicalPlusI0LineageManifest"
CLEAN_TYPE = "Phase3FactorizationPhysicalPlusI0LineageCleanReplay"

PHYSICAL_CERTIFICATE_TYPE = "Phase3H1H4Physical2to3PlusI0Path"
PHYSICAL_CLEAN_TYPE = "Phase3H1H4Physical2to3PlusI0PathCleanReplay"
PHYSICAL_COMPOSITION_TYPE = "Phase3H1H4ValidationPhysicalGateComposition"
REQUEST_COUNT = 40

INPUT_TYPES = {
    "limit_chart_basis": LIMIT_CHART_TYPE,
    "physical_branch_witness_family": BRANCH_WITNESS_TYPE,
    "limit_input_ready": LIMIT_INPUT_READY_TYPE,
    "limit_input_manifest": LIMIT_INPUT_MANIFEST_TYPE,
    "limit_input_clean_replay": LIMIT_INPUT_CLEAN_TYPE,
    "prediction_freeze": FREEZE_TYPE,
    "target_family": TARGET_FAMILY_TYPE,
    "target_ready": TARGET_READY_TYPE,
    "target_manifest": TARGET_MANIFEST_TYPE,
    "target_clean_replay": TARGET_CLEAN_TYPE,
    "physical_path_certificate": PHYSICAL_CERTIFICATE_TYPE,
    "physical_path_clean_replay": PHYSICAL_CLEAN_TYPE,
    "physical_gate_composition": PHYSICAL_COMPOSITION_TYPE,
}

EXPECTED_SOURCE_PATHS = {
    "module": "src/autobcj_minireplay/phase3_factorization_physical_plus_i0_lineage_production.py",
    "script": "scripts/build_phase3_factorization_physical_plus_i0_lineage_production.py",
    "test": "tests/test_phase3_factorization_physical_plus_i0_lineage_production.py",
    "documentation": "docs/PHASE3_FACTORIZATION_PHYSICAL_PLUS_I0_LINEAGE_PRODUCTION.md",
    "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
    "limit_input_module": "src/autobcj_minireplay/phase3_factorization_limit_input_family_production.py",
    "limit_input_spec": "specs/phase3_factorization_limit_input_family_production_5pt.yaml",
    "target_module": "src/autobcj_minireplay/phase3_branch_aware_factorization_target_family_production.py",
    "target_spec": "specs/phase3_branch_aware_factorization_target_family_production_5pt.yaml",
    "adjacent_consumer_module": "src/autobcj_minireplay/phase3_adjacent_factorization_hard_gate_production.py",
}


class Phase3FactorizationPhysicalLineageError(RuntimeError):
    """A structured closure, sheet binding, or formal invariant failed."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(loader: _UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise Phase3FactorizationPhysicalLineageError(
                f"duplicate YAML key at line {key_node.start_mark.line + 1}: {key!r}"
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _load_yaml_unique(path: Path) -> dict[str, Any]:
    try:
        value = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3FactorizationPhysicalLineageError(f"cannot read StageSpec {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise Phase3FactorizationPhysicalLineageError("StageSpec must be a mapping")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    if len(expected) != len(set(expected)):
        raise Phase3FactorizationPhysicalLineageError(f"{label} validator declares duplicate keys")
    if not isinstance(value, Mapping) or set(value) != set(expected):
        raise Phase3FactorizationPhysicalLineageError(f"{label} keys changed")
    return value


def _require_hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(char not in "0123456789abcdef" for char in value)
    ):
        raise Phase3FactorizationPhysicalLineageError(f"invalid {label} hash")
    return value


def _raw_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_repo_relative(value: Any, expected: str, label: str) -> Path:
    if not isinstance(value, str) or value != expected:
        raise Phase3FactorizationPhysicalLineageError(f"{label} path is not the canonical repo-relative path")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
        raise Phase3FactorizationPhysicalLineageError(f"forbidden {label} path")
    resolved = (ROOT / path).resolve(strict=True)
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise Phase3FactorizationPhysicalLineageError(f"{label} escaped repository") from exc
    return resolved


def _audit_python(path: Path, label: str) -> None:
    if path.suffix != ".py" or "__pycache__" in path.parts:
        raise Phase3FactorizationPhysicalLineageError(f"{label} code pin must be canonical .py source")
    try:
        ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3FactorizationPhysicalLineageError(f"{label} source AST audit failed") from exc


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for name, row in view["source_pins"].items():
        row["raw_sha256"] = "SOURCE_PIN_NORMALIZED"
        if name in {"limit_input_spec", "target_spec"}:
            row["path"] = "PRODUCER_SPEC_PATH_NORMALIZED"
    for row in view["future_input_registry"].values():
        row["ready"] = False
        row["artifact_path"] = "INPUT_PATH_NORMALIZED"
    view["formal_promotion_registry"].update(
        promotion_authorized=False,
        formal_replay_authorized=False,
        physical_plus_i0_lineage_sha256="REGISTRATION_NORMALIZED",
        ready_sha256="REGISTRATION_NORMALIZED",
        manifest_sha256="REGISTRATION_NORMALIZED",
        clean_replay_sha256="REGISTRATION_NORMALIZED",
    )
    view["claim_boundary"].update(
        status="REGISTRATION_STATE_NORMALIZED",
        limit_input_registered_closure_ready=False,
        target_registered_closure_ready=False,
        physical_path_registered_closure_ready=False,
        ordered_branch_record_count=0,
        registered_formal_lineage=False,
        persistent_artifact_count=0,
    )
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def _validate_source_pins(value: Any) -> None:
    pins = _exact_keys(value, tuple(EXPECTED_SOURCE_PATHS), "source pins")
    for name, expected in EXPECTED_SOURCE_PATHS.items():
        row = _exact_keys(pins[name], ("path", "raw_sha256"), f"source pin {name}")
        path = _resolve_repo_relative(row["path"], expected, f"source pin {name}")
        if _raw_sha256(path) != _require_hash(row["raw_sha256"], f"source pin {name}"):
            raise Phase3FactorizationPhysicalLineageError(f"source pin changed: {name}")
        if name in {"module", "script", "test", "artifact_dag", "limit_input_module", "target_module", "adjacent_consumer_module"}:
            _audit_python(path, f"source pin {name}")


def _validate_input_row(value: Any, expected_type: str, label: str) -> None:
    row = _exact_keys(value, ("ready", "artifact_path", "artifact_sha256", "artifact_type"), label)
    if not isinstance(row["ready"], bool) or row["artifact_type"] != expected_type:
        raise Phase3FactorizationPhysicalLineageError(f"{label} registry contract changed")
    if row["ready"]:
        _require_hash(row["artifact_sha256"], label)
        path = Path(str(row["artifact_path"]))
        if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
            raise Phase3FactorizationPhysicalLineageError(f"forbidden {label} artifact path")


def _validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version", "stage_id", "status", "scope", "source_pins",
            "frozen_readiness_contract", "future_input_registry", "lineage_contract",
            "formal_artifact_contract", "formal_promotion_registry", "claim_boundary",
        ),
        "top-level lineage StageSpec",
    )
    status = spec["status"]
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or status not in {BLOCKED_STATUS, BUILD_STATUS, REGISTERED_STATUS}
        or spec["scope"] != "join_registered_chart_witness_and_target_closures_into_physical_plus_i0_lineage"
    ):
        raise Phase3FactorizationPhysicalLineageError("stage identity changed")
    _validate_source_pins(spec["source_pins"])
    frozen = _exact_keys(
        spec["frozen_readiness_contract"],
        (
            "readiness_no_store_sha256", "adjacent_obligation_root_sha256",
            "soft_obligation_root_sha256", "normalization_scheme_root_sha256",
        ),
        "frozen readiness contract",
    )
    for key, value in frozen.items():
        _require_hash(value, key)
    registry = _exact_keys(spec["future_input_registry"], tuple(INPUT_TYPES), "future input registry")
    for key, expected_type in INPUT_TYPES.items():
        _validate_input_row(registry[key], expected_type, key)
    contract = _exact_keys(
        spec["lineage_contract"],
        (
            "request_count", "tau_direction", "feynman_prescription", "log_coordinate",
            "epsilon_then_limit_operation_order", "branch_crossing_count",
            "structured_artifacts_only", "bare_sha_inputs_forbidden",
            "target_must_be_registered_before_lineage", "manifest_and_clean_closure_required",
            "finite_field_log_comparison_forbidden",
        ),
        "lineage contract",
    )
    if (
        contract["request_count"] != REQUEST_COUNT
        or contract["tau_direction"] != "positive_real"
        or contract["feynman_prescription"] != "+i0"
        or contract["log_coordinate"] != "principal_Log_tau"
        or contract["epsilon_then_limit_operation_order"] != "expand_epsilon_first_then_tau_to_zero_plus"
        or contract["branch_crossing_count"] != 0
        or any(
            contract[key] is not True
            for key in (
                "structured_artifacts_only", "bare_sha_inputs_forbidden",
                "target_must_be_registered_before_lineage", "manifest_and_clean_closure_required",
                "finite_field_log_comparison_forbidden",
            )
        )
    ):
        raise Phase3FactorizationPhysicalLineageError("lineage contract changed")
    formal = _exact_keys(
        spec["formal_artifact_contract"],
        (
            "artifact_root", "ordered_artifact_types", "build_file_count",
            "registered_file_count", "content_addressed_create_once", "manifest_written_last",
            "fresh_clean_replay_appended_last", "registered_public_replay_zero_write",
            "recursive_inventory_exact_no_symlinks",
        ),
        "formal artifact contract",
    )
    if (
        formal["artifact_root"] != "artifacts/phase3-factorization-physical-plus-i0-lineage-production"
        or formal["ordered_artifact_types"] != [BRANCH_LINEAGE_TYPE, READY_TYPE, MANIFEST_TYPE, CLEAN_TYPE]
        or formal["build_file_count"] != 3
        or formal["registered_file_count"] != 4
        or any(
            formal[key] is not True
            for key in (
                "content_addressed_create_once", "manifest_written_last",
                "fresh_clean_replay_appended_last", "registered_public_replay_zero_write",
                "recursive_inventory_exact_no_symlinks",
            )
        )
    ):
        raise Phase3FactorizationPhysicalLineageError("formal contract changed")
    promotion = _exact_keys(
        spec["formal_promotion_registry"],
        (
            "promotion_authorized", "formal_replay_authorized",
            "physical_plus_i0_lineage_sha256", "ready_sha256", "manifest_sha256",
            "clean_replay_sha256",
        ),
        "formal promotion registry",
    )
    if not isinstance(promotion["promotion_authorized"], bool) or not isinstance(promotion["formal_replay_authorized"], bool):
        raise Phase3FactorizationPhysicalLineageError("formal authorization changed")
    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status", "limit_input_registered_closure_ready", "target_registered_closure_ready",
            "physical_path_registered_closure_ready", "ordered_branch_record_count",
            "target_registered_before_lineage", "structured_upstream_closure_verified",
            "finite_field_log_comparison_used", "registered_formal_lineage",
            "factorization_theorem_claimed", "scientific_full_numerator_certificate",
            "persistent_artifact_count",
        ),
        "claim boundary",
    )
    a_ready = all(registry[key]["ready"] for key in (
        "limit_chart_basis", "physical_branch_witness_family", "limit_input_ready",
        "limit_input_manifest", "limit_input_clean_replay",
    ))
    b_ready = all(registry[key]["ready"] for key in (
        "prediction_freeze", "target_family", "target_ready", "target_manifest", "target_clean_replay",
    ))
    physical_ready = all(registry[key]["ready"] for key in (
        "physical_path_certificate", "physical_path_clean_replay", "physical_gate_composition",
    ))
    complete = a_ready and b_ready and physical_ready
    if (
        claim["status"] != status
        or claim["limit_input_registered_closure_ready"] is not a_ready
        or claim["target_registered_closure_ready"] is not b_ready
        or claim["physical_path_registered_closure_ready"] is not physical_ready
        or claim["finite_field_log_comparison_used"] is not False
        or claim["factorization_theorem_claimed"] is not False
        or claim["scientific_full_numerator_certificate"] is not False
    ):
        raise Phase3FactorizationPhysicalLineageError("claim boundary changed")
    if status == BLOCKED_STATUS:
        if (
            complete or claim["ordered_branch_record_count"] != 0
            or claim["target_registered_before_lineage"] or claim["structured_upstream_closure_verified"]
            or claim["registered_formal_lineage"] or promotion["promotion_authorized"]
            or promotion["formal_replay_authorized"] or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3FactorizationPhysicalLineageError("blocked claim overreaches")
    elif status == BUILD_STATUS:
        if (
            not complete or claim["ordered_branch_record_count"] != REQUEST_COUNT
            or claim["target_registered_before_lineage"] is not True
            or claim["structured_upstream_closure_verified"] is not True
            or claim["registered_formal_lineage"] or promotion["promotion_authorized"] is not True
            or promotion["formal_replay_authorized"] or claim["persistent_artifact_count"] != 0
        ):
            raise Phase3FactorizationPhysicalLineageError("build authorization incomplete")
    else:
        if (
            not complete or claim["ordered_branch_record_count"] != REQUEST_COUNT
            or claim["target_registered_before_lineage"] is not True
            or claim["structured_upstream_closure_verified"] is not True
            or claim["registered_formal_lineage"] is not True
            or promotion["promotion_authorized"] is not True
            or promotion["formal_replay_authorized"] is not True
            or claim["persistent_artifact_count"] != 4
        ):
            raise Phase3FactorizationPhysicalLineageError("registered claim incomplete")
        for key in ("physical_plus_i0_lineage_sha256", "ready_sha256", "manifest_sha256"):
            _require_hash(promotion[key], key)
        if promotion["clean_replay_sha256"] != "DRAFT_PENDING_REPLAY":
            _require_hash(promotion["clean_replay_sha256"], "clean replay")


def load_spec(spec_path: Path = DEFAULT_SPEC_PATH) -> tuple[dict[str, Any], str, str]:
    path = spec_path.resolve(strict=True)
    spec = _load_yaml_unique(path)
    _validate_spec(spec)
    return spec, _raw_sha256(path), scientific_stage_spec_hash(spec)


def _resolve_artifact_path(value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else ROOT / path


def _read_input(
    row: Mapping[str, Any],
    expected_type: str,
    label: str,
    *,
    require_canonical_bytes: bool = True,
) -> tuple[dict[str, Any], Path]:
    if not isinstance(row, Mapping):
        raise Phase3FactorizationPhysicalLineageError(f"{label} must be a structured artifact record")
    raw = _resolve_artifact_path(row["artifact_path"])
    if raw.is_symlink():
        raise Phase3FactorizationPhysicalLineageError(f"{label} path is a symlink")
    path = raw.resolve(strict=True)
    artifact = read_artifact(path, expected_content_hash=row["artifact_sha256"])
    if artifact["artifact_type"] != expected_type:
        raise Phase3FactorizationPhysicalLineageError(f"{label} artifact type changed")
    if require_canonical_bytes and path.read_bytes() != canonical_json_bytes(artifact) + b"\n":
        raise Phase3FactorizationPhysicalLineageError(f"{label} bytes are noncanonical")
    return artifact, path


def _read_ready_inputs(spec: Mapping[str, Any]) -> dict[str, tuple[dict[str, Any], Path]]:
    return {
        key: _read_input(
            spec["future_input_registry"][key],
            artifact_type,
            key,
            require_canonical_bytes=not key.startswith("physical_"),
        )
        for key, artifact_type in INPUT_TYPES.items()
    }


def _validate_a_closure(spec: Mapping[str, Any], inputs: Mapping[str, tuple[dict[str, Any], Path]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    chart = inputs["limit_chart_basis"][0]
    chart_hashes = target_stage._validate_chart(spec, chart)
    witness = inputs["physical_branch_witness_family"][0]
    wp = _exact_keys(
        witness["payload"],
        (
            "schema_version", "status", "limit_chart_basis_sha256",
            "ordered_physical_branch_witness_records", "request_count", "feynman_prescription",
            "tau_direction", "log_coordinate", "epsilon_then_limit_operation_order",
            "target_independent", "all_records_recomputable_from_structured_upstreams",
            "branch_crossing_count", "finite_field_log_comparison_used", "benchmark_target_read",
            "known_answer_provenance_consumed", "superseded_root_consumed",
        ),
        "physical branch witness payload",
    )
    records = wp["ordered_physical_branch_witness_records"]
    if (
        wp["schema_version"] != 1
        or wp["status"] != "PHASE3_FACTORIZATION_PHYSICAL_BRANCH_WITNESS_FAMILY_REGISTERED"
        or wp["limit_chart_basis_sha256"] != chart["content_hash"]
        or wp["request_count"] != REQUEST_COUNT
        or not isinstance(records, list) or len(records) != REQUEST_COUNT
        or wp["feynman_prescription"] != "+i0" or wp["tau_direction"] != "positive_real"
        or wp["log_coordinate"] != "principal_Log_tau"
        or wp["epsilon_then_limit_operation_order"] != "expand_epsilon_first_then_tau_to_zero_plus"
        or wp["target_independent"] is not True
        or wp["all_records_recomputable_from_structured_upstreams"] is not True
        or wp["branch_crossing_count"] != 0
        or any(wp[key] is not False for key in (
            "finite_field_log_comparison_used", "benchmark_target_read",
            "known_answer_provenance_consumed", "superseded_root_consumed",
        ))
        or chart["content_hash"] not in witness["upstream_hashes"]
    ):
        raise Phase3FactorizationPhysicalLineageError("physical branch witness family contract failed")
    validated = []
    expected_rows = target_stage._expected_requests()
    for expected, chart_hash, row in zip(expected_rows, chart_hashes, records):
        core = dict(row)
        recorded = core.pop("physical_branch_witness_record_sha256", None)
        if (
            row.get("request_ordinal") != expected["request_ordinal"]
            or row.get("request_id") != expected["request_id"]
            or row.get("request_kind") != expected["request_kind"]
            or row.get("profile_id") != expected["profile_id"]
            or row.get("branch_family") != expected["branch_family"]
            or row.get("limit_chart_sha256") != chart_hash
            or row.get("feynman_prescription") != "+i0"
            or row.get("tau_direction") != "positive_real"
            or row.get("log_coordinate") != "principal_Log_tau"
            or row.get("principal_log_transport_complete") is not True
            or row.get("exact_Q_i_polynomial_nonvanishing_proof") is not True
            or row.get("branch_crossing_count") != 0
            or row.get("finite_field_log_comparison_used") is not False
            or recorded != canonical_json_hash(core)
        ):
            raise Phase3FactorizationPhysicalLineageError(
                f"physical branch witness recomputation failed at {expected['request_id']}"
            )
        validated.append(dict(row))
    closure_spec = {
        "future_input_registry": {
            "limit_input_ready": spec["future_input_registry"]["limit_input_ready"],
            "limit_input_manifest": spec["future_input_registry"]["limit_input_manifest"],
            "limit_input_clean_replay": spec["future_input_registry"]["limit_input_clean_replay"],
        }
    }
    closure = target_stage._validate_limit_input_closure(closure_spec, chart)
    ready = closure["ready"]
    if ready["payload"].get("physical_branch_witness_family_sha256") != witness["content_hash"]:
        raise Phase3FactorizationPhysicalLineageError("A ready/witness root mismatch")
    if closure["manifest"]["content_hash"] != inputs["limit_input_manifest"][0]["content_hash"] or closure["clean"]["content_hash"] != inputs["limit_input_clean_replay"][0]["content_hash"]:
        raise Phase3FactorizationPhysicalLineageError("A closure artifact mismatch")
    return chart["payload"]["ordered_extractions"], validated


def _validate_b_closure(inputs: Mapping[str, tuple[dict[str, Any], Path]], chart: Mapping[str, Any]) -> list[dict[str, Any]]:
    freeze, target = inputs["prediction_freeze"][0], inputs["target_family"][0]
    ready, manifest, clean = (inputs[key][0] for key in ("target_ready", "target_manifest", "target_clean_replay"))
    fp = freeze["payload"]
    tp = target["payload"]
    rp = ready["payload"]
    if (
        fp.get("status") != "PHASE3_FACTORIZATION_PREDICTION_FROZEN_BEFORE_TARGET_ACCESS"
        or fp.get("limit_chart_basis_sha256") != chart["content_hash"]
        or fp.get("prediction_frozen_before_target_access") is not True
        or fp.get("target_read_count_before_freeze") != 0
        or tp.get("status") != "PHASE3_BRANCH_AWARE_FACTORIZATION_TARGET_FAMILY_REGISTERED"
        or tp.get("prediction_freeze_sha256") != freeze["content_hash"]
        or tp.get("prediction_frozen_before_target_access") is not True
        or tp.get("target_read_count_before_prediction_freeze") != 0
        or tp.get("request_count") != REQUEST_COUNT
        or tp.get("physical_plus_i0_branch_aware") is not False
        or tp.get("branch_lineage_deferred_to_physical_lineage_stage") is not True
        or freeze["content_hash"] not in target["upstream_hashes"]
        or rp.get("target_family_sha256") != target["content_hash"]
        or rp.get("prediction_freeze_sha256") != freeze["content_hash"]
        or rp.get("limit_chart_basis_sha256") != chart["content_hash"]
        or rp.get("all_branch_sheet_scheme_normalization_bindings_verified") is not False
        or rp.get("branch_lineage_deferred_to_physical_lineage_stage") is not True
        or target["content_hash"] not in ready["upstream_hashes"]
    ):
        raise Phase3FactorizationPhysicalLineageError("B freeze/target/ready contract failed")
    targets = tp.get("ordered_targets")
    if not isinstance(targets, list) or len(targets) != REQUEST_COUNT:
        raise Phase3FactorizationPhysicalLineageError("target record inventory changed")
    root = inputs["target_manifest"][1].parent
    members = manifest.get("payload", {}).get("members")
    roots = manifest.get("payload", {}).get("root_hashes")
    if not isinstance(members, list) or roots != [ready["content_hash"]]:
        raise Phase3FactorizationPhysicalLineageError("B manifest roots changed")
    member_hashes = {row.get("content_hash") for row in members}
    if not {freeze["content_hash"], target["content_hash"], ready["content_hash"]}.issubset(member_hashes):
        raise Phase3FactorizationPhysicalLineageError("B manifest closure incomplete")
    for row in members:
        relative = Path(str(row.get("path")))
        if relative.is_absolute() or ".." in relative.parts:
            raise Phase3FactorizationPhysicalLineageError("unsafe B manifest member path")
        member_path = root / relative
        member = read_artifact(member_path, expected_content_hash=row.get("content_hash"))
        if (
            member.get("artifact_type") != row.get("artifact_type")
            or member_path.read_bytes() != canonical_json_bytes(member) + b"\n"
        ):
            raise Phase3FactorizationPhysicalLineageError("B manifest member type changed")
    cp = clean["payload"]
    if (
        cp.get("manifest_sha256") != manifest["content_hash"]
        or cp.get("ready_sha256") != ready["content_hash"]
        or cp.get("target_family_sha256") != target["content_hash"]
        or manifest["content_hash"] not in clean["upstream_hashes"]
        or ready["content_hash"] not in clean["upstream_hashes"]
    ):
        raise Phase3FactorizationPhysicalLineageError("B clean replay closure failed")
    for expected, row in zip(target_stage._expected_requests(), targets):
        if (
            row.get("request_ordinal") != expected["request_ordinal"]
            or row.get("request_id") != expected["request_id"]
            or row.get("branch_family") != expected["branch_family"]
            or row.get("physical_plus_i0_branch_aware") is not False
            or row.get("branch_lineage_deferred") is not True
        ):
            raise Phase3FactorizationPhysicalLineageError(f"target order changed at {expected['request_id']}")
    return [dict(row) for row in targets]


def _validate_physical_closure(inputs: Mapping[str, tuple[dict[str, Any], Path]]) -> dict[str, str]:
    certificate, clean, composition = (inputs[key][0] for key in (
        "physical_path_certificate", "physical_path_clean_replay", "physical_gate_composition",
    ))
    cp, rp, gp = certificate["payload"], clean["payload"], composition["payload"]
    if (
        cp.get("status") != "PHASE3_H1_H4_PHYSICAL_2TO3_PLUS_I0_PATH_CERTIFIED"
        or cp.get("physical_requests") != 5 or cp.get("physical_materialized") != 5
        or cp.get("kinematic_factor_path_count") != 75 or cp.get("Gram_path_count") != 5
        or cp.get("continuous_parity_sqrt_sheet_pair_transport_certified") is not True
        or rp.get("certificate_sha256") != certificate["content_hash"]
        or rp.get("byte_identical_live_scientific_rebuild") is not True
        or gp.get("gate_decision", {}).get("physical_point_branch_gate") is not True
        or gp.get("upstream_roots", {}).get("physical_certificate_sha256") != certificate["content_hash"]
        or gp.get("upstream_roots", {}).get("physical_clean_replay_sha256") != clean["content_hash"]
    ):
        raise Phase3FactorizationPhysicalLineageError("physical path structured closure failed")
    return {
        "physical_path_certificate_sha256": certificate["content_hash"],
        "physical_path_clean_replay_sha256": clean["content_hash"],
        "physical_gate_composition_sha256": composition["content_hash"],
    }


def _blockers(spec: Mapping[str, Any]) -> list[str]:
    return [f"{key.upper()}_STRUCTURED_ARTIFACT_PENDING" for key, row in spec["future_input_registry"].items() if not row["ready"]]


def run_phase3_factorization_physical_lineage_no_store(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path | None = None,
) -> dict[str, Any]:
    spec, raw_hash, science_hash = load_spec(spec_path)
    blockers = _blockers(spec)
    complete = not blockers
    expected_status = BLOCKED_STATUS if not complete else (REGISTERED_STATUS if spec["status"] == REGISTERED_STATUS else BUILD_STATUS)
    if spec["status"] != expected_status:
        raise Phase3FactorizationPhysicalLineageError("StageSpec status disagrees with live readiness")
    inputs = None
    extractions = witnesses = targets = None
    physical_roots = None
    branch_records = None
    if complete:
        inputs = _read_ready_inputs(spec)
        chart = inputs["limit_chart_basis"][0]
        extractions, witnesses = _validate_a_closure(spec, inputs)
        targets = _validate_b_closure(inputs, chart)
        physical_roots = _validate_physical_closure(inputs)
        branch_records = []
        for expected, extraction, witness, target in zip(
            target_stage._expected_requests(), extractions, witnesses, targets
        ):
            target_record_hash = canonical_json_hash(target)
            sheet_core = {
                "request_ordinal": expected["request_ordinal"],
                "request_id": expected["request_id"],
                "branch_family": expected["branch_family"],
                "limit_chart_sha256": extraction["limit_chart_sha256"],
                "physical_branch_witness_record_sha256": witness["physical_branch_witness_record_sha256"],
                "target_record_sha256": target_record_hash,
                "prediction_freeze_sha256": inputs["prediction_freeze"][0]["content_hash"],
                **physical_roots,
                "feynman_prescription": "+i0",
                "tau_direction": "positive_real",
                "principal_log_transport_rule": "Log(tau)+physical_sheet_anchor",
                "branch_crossing_count": 0,
            }
            branch_records.append(
                {
                    "request_ordinal": expected["request_ordinal"],
                    "request_id": expected["request_id"],
                    "branch_family": expected["branch_family"],
                    "sheet_id": canonical_json_hash(sheet_core),
                    "physical_region_root_sha256": physical_roots["physical_gate_composition_sha256"],
                    "physical_branch_witness_record_sha256": witness["physical_branch_witness_record_sha256"],
                    "target_record_sha256": target_record_hash,
                    "feynman_prescription": "+i0",
                    "tau_direction": "positive_real",
                    "principal_log_transport_complete": True,
                    "branch_crossing_count": 0,
                }
            )
    root = artifact_root or Path(spec["formal_artifact_contract"]["artifact_root"])
    if not root.is_absolute():
        root = ROOT / root
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": NO_STORE_STATUS if complete else BLOCKED_STATUS,
        "stage_spec_raw_sha256": raw_hash,
        "stage_spec_scientific_sha256": science_hash,
        "ordered_blockers": blockers,
        "blocker_count": len(blockers),
        "complete": complete,
        "ordered_branch_records": branch_records,
        "ordered_branch_record_count": len(branch_records or []),
        "limit_chart_basis_sha256": inputs["limit_chart_basis"][0]["content_hash"] if inputs else None,
        "physical_branch_witness_family_sha256": inputs["physical_branch_witness_family"][0]["content_hash"] if inputs else None,
        "prediction_freeze_sha256": inputs["prediction_freeze"][0]["content_hash"] if inputs else None,
        "target_family_sha256": inputs["target_family"][0]["content_hash"] if inputs else None,
        "target_ready_sha256": inputs["target_ready"][0]["content_hash"] if inputs else None,
        "physical_roots": physical_roots,
        "structured_upstream_closure_verified": complete,
        "target_registered_before_lineage": complete,
        "bare_sha_input_consumed": False,
        "finite_field_log_comparison_used": False,
        "formal_write_count": 0,
        "persistent_artifact_count": 0,
        "artifact_root_absent": not root.exists(),
        "factorization_theorem_claimed": False,
        "scientific_full_numerator_certificate": False,
    }
    return {"ok": True, **core, "no_store_total_root_sha256": canonical_json_hash(core)}


def _make_formal_objects(spec: Mapping[str, Any], science_hash: str, run: Mapping[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if run.get("complete") is not True or run.get("blocker_count") != 0:
        raise Phase3FactorizationPhysicalLineageError("blocked run cannot build lineage")
    upstream = [
        spec["future_input_registry"][key]["artifact_sha256"] for key in INPUT_TYPES
    ]
    lineage = make_artifact(
        artifact_type=BRANCH_LINEAGE_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "status": "PHASE3_FACTORIZATION_PHYSICAL_PLUS_I0_LINEAGE_REGISTERED",
            "limit_chart_basis_sha256": run["limit_chart_basis_sha256"],
            "physical_branch_witness_family_sha256": run["physical_branch_witness_family_sha256"],
            "target_family_sha256": run["target_family_sha256"],
            "target_ready_sha256": run["target_ready_sha256"],
            "prediction_freeze_sha256": run["prediction_freeze_sha256"],
            "ordered_branch_records": run["ordered_branch_records"],
            "request_count": REQUEST_COUNT,
            "feynman_prescription": "+i0",
            "tau_direction": "positive_real",
            "log_coordinate": "principal_Log_tau",
            "epsilon_then_limit_operation_order": "expand_epsilon_first_then_tau_to_zero_plus",
            "physical_region_lineage_complete": True,
            "all_sheet_transports_complete": True,
            "structured_upstream_closure_verified": True,
            "target_registered_before_lineage": True,
            "branch_crossing_count": 0,
            "finite_field_log_comparison_used": False,
            "benchmark_target_read": False,
            "known_answer_provenance_consumed": False,
            "superseded_root_consumed": False,
        },
        upstream_hashes=upstream,
    )
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            "physical_plus_i0_lineage_sha256": lineage["content_hash"],
            "limit_chart_basis_sha256": run["limit_chart_basis_sha256"],
            "physical_branch_witness_family_sha256": run["physical_branch_witness_family_sha256"],
            "prediction_freeze_sha256": run["prediction_freeze_sha256"],
            "target_family_sha256": run["target_family_sha256"],
            "ordered_branch_record_count": REQUEST_COUNT,
            "all_structured_upstream_closures_verified": True,
            "target_registered_before_lineage": True,
        },
        upstream_hashes=[lineage["content_hash"], *upstream],
    )
    objects = [lineage, ready]
    manifest = make_artifact(
        artifact_type=MANIFEST_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "status": REGISTERED_STATUS,
            "ordered_members": [
                {
                    "artifact_type": item["artifact_type"],
                    "content_hash": item["content_hash"],
                    "path": f"{item['artifact_type']}/{item['content_hash']}.json",
                }
                for item in objects
            ],
            "root_sha256": ready["content_hash"],
            "production_artifact_count": 2,
            "manifest_written_last": True,
        },
        upstream_hashes=[item["content_hash"] for item in objects],
    )
    return objects, manifest


def _formal_roots(objects: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any]) -> dict[str, str]:
    return {
        "physical_plus_i0_lineage_sha256": objects[0]["content_hash"],
        "ready_sha256": objects[1]["content_hash"],
        "manifest_sha256": manifest["content_hash"],
    }


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _atomic_create_once(path: Path, artifact: Mapping[str, Any]) -> bool:
    data = canonical_json_bytes(artifact) + b"\n"
    if path.is_symlink():
        raise Phase3FactorizationPhysicalLineageError(f"artifact path is a symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != data:
            raise Phase3FactorizationPhysicalLineageError(f"create-once conflict: {path}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
            return True
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
                raise Phase3FactorizationPhysicalLineageError(f"create-once conflict: {path}")
            return False
    finally:
        temporary.unlink(missing_ok=True)


def _inventory(root: Path) -> tuple[str, ...]:
    if not root.exists():
        return ()
    if root.is_symlink() or not root.is_dir():
        raise Phase3FactorizationPhysicalLineageError("artifact root is not a directory")
    allowed = {BRANCH_LINEAGE_TYPE, READY_TYPE, MANIFEST_TYPE, CLEAN_TYPE}
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Phase3FactorizationPhysicalLineageError("artifact tree contains a symlink")
        if path.is_file():
            if path.parent.name not in allowed or path.suffix != ".json":
                raise Phase3FactorizationPhysicalLineageError("unexpected artifact path")
            files.append(path.relative_to(root).as_posix())
    return tuple(files)


def build_phase3_factorization_physical_lineage(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    if spec["status"] != BUILD_STATUS or spec["formal_promotion_registry"]["promotion_authorized"] is not True:
        raise Phase3FactorizationPhysicalLineageError("formal build is not authorized")
    if _inventory(artifact_root):
        raise Phase3FactorizationPhysicalLineageError("formal build requires an empty artifact root")
    run = run_phase3_factorization_physical_lineage_no_store(spec_path, artifact_root=artifact_root)
    objects, manifest = _make_formal_objects(spec, science_hash, run)
    writes = 0
    written = []
    for artifact in [*objects, manifest]:
        writes += int(_atomic_create_once(_artifact_path(artifact_root, artifact), artifact))
        written.append(_artifact_path(artifact_root, artifact).relative_to(artifact_root).as_posix())
    if writes != 3 or _inventory(artifact_root) != tuple(sorted(written)):
        raise Phase3FactorizationPhysicalLineageError("formal build inventory changed")
    return {
        "ok": True, "status": BUILD_STATUS, **_formal_roots(objects, manifest),
        "formal_write_count": writes, "persistent_artifact_count": 3,
        "manifest_written_last": True,
    }


def replay_phase3_factorization_physical_lineage(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    artifact_root: Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, Any]:
    spec, _raw, science_hash = load_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if spec["status"] != REGISTERED_STATUS or registry["formal_replay_authorized"] is not True:
        raise Phase3FactorizationPhysicalLineageError("formal replay is not authorized")
    run = run_phase3_factorization_physical_lineage_no_store(spec_path, artifact_root=artifact_root)
    objects, manifest = _make_formal_objects(spec, science_hash, run)
    roots = _formal_roots(objects, manifest)
    if any(registry[key] != value for key, value in roots.items()):
        raise Phase3FactorizationPhysicalLineageError("registered formal root changed")
    for artifact in [*objects, manifest]:
        path = _artifact_path(artifact_root, artifact)
        if path.is_symlink() or not path.is_file() or path.read_bytes() != canonical_json_bytes(artifact) + b"\n":
            raise Phase3FactorizationPhysicalLineageError(f"registered artifact changed: {path}")
    clean = make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=science_hash,
        payload={
            "schema_version": 1, "stage_id": STAGE_ID, "status": REGISTERED_STATUS,
            **roots, "byte_identical_live_scientific_rebuild": True,
            "all_structured_upstream_closures_reopened": True,
            "manifest_was_already_present": True, "formal_write_count_before_clean": 0,
        },
        upstream_hashes=[manifest["content_hash"], objects[1]["content_hash"]],
    )
    registered_clean = registry["clean_replay_sha256"]
    if registered_clean not in {"DRAFT_PENDING_REPLAY", clean["content_hash"]}:
        raise Phase3FactorizationPhysicalLineageError("registered clean replay root changed")
    wrote = _atomic_create_once(_artifact_path(artifact_root, clean), clean)
    expected = tuple(sorted([
        _artifact_path(artifact_root, item).relative_to(artifact_root).as_posix()
        for item in [*objects, manifest, clean]
    ]))
    if _inventory(artifact_root) != expected:
        raise Phase3FactorizationPhysicalLineageError("replay inventory changed")
    if registered_clean == clean["content_hash"] and wrote:
        raise Phase3FactorizationPhysicalLineageError("registered public replay wrote unexpectedly")
    return {
        "ok": True, "status": REGISTERED_STATUS, **roots,
        "clean_replay_sha256": clean["content_hash"], "formal_write_count": int(wrote),
        "persistent_artifact_count": 4,
        "registered_public_replay_zero_write": registered_clean == clean["content_hash"] and not wrote,
    }


def main(argv: Sequence[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--build-formal", action="store_true")
    mode.add_argument("--replay-formal", action="store_true")
    arguments = parser.parse_args(argv)
    if arguments.build_formal:
        result = build_phase3_factorization_physical_lineage(arguments.spec, artifact_root=arguments.artifact_root)
    elif arguments.replay_formal:
        result = replay_phase3_factorization_physical_lineage(arguments.spec, artifact_root=arguments.artifact_root)
    else:
        result = run_phase3_factorization_physical_lineage_no_store(arguments.spec, artifact_root=arguments.artifact_root)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
