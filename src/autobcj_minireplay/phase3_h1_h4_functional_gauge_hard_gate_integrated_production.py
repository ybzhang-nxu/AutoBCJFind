"""Integrated production successor for the Phase-3 H1--H4 gauge hard gate.

The older :mod:`phase3_h1_h4_gauge_hard_gate_successor` freezes the forty
``epsilon_i -> k_i`` obligations.  This module is its production consumer.  It
accepts only the two registered twenty-job functional-stream bundles and four
registered family-level final-candidate roots.  It then revalidates every
lossless 522-source payload, the independent 296/226 split, the separate
25-graph ``P_LSZ`` namespace, and all 880 affine-u canonical-MI zero slots.

The checked-in StageSpec is deliberately blocked.  No production artifact may
be written until all seven input records and the deterministic output roots have
been registered.  A future run uses four or eight fork workers over a warmed,
read-only Kira inventory, a 96-GiB / at-most-1-MiB-swap / conflict gate, a
create-once manifest-last build, a different-process clean replay, and a
strictly zero-write public replay.
"""

from __future__ import annotations

import ast
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path, PurePosixPath
import stat as stat_module
import sys
from types import MappingProxyType
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    BUNDLE_MANIFEST_TYPE,
    ArtifactValidationError,
    BundleValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
)
from . import phase3_h1_h4_gauge_hard_gate_successor as gauge_contract
from . import phase3_h1_h2_functional_gauge_replacement_stream as H1_H2_stream
from . import phase3_h3_h4_functional_gauge_replacement_stream as H3_H4_stream


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/phase3_h1_h4_functional_gauge_hard_gate_integrated_production_5pt.yaml"
)
DEFAULT_OUTPUT_ROOT = (
    ROOT / "artifacts/phase3-h1-h4-functional-gauge-hard-gate-integrated-production"
)

STAGE_ID = "5pt-phase3-h1-h4-functional-gauge-hard-gate-integrated-production-v1"
BLOCKED_STATUS = (
    "BLOCKED_ON_TWO_REGISTERED_FUNCTIONAL_GAUGE_STREAMS_REGISTERED_"
    "CANDIDATE_PROMOTION_AND_FOUR_FINAL_EXACT_CANDIDATE_ROOTS"
)
INPUT_READY_STATUS = "PHASE3_H1_H4_FUNCTIONAL_GAUGE_INPUTS_READY_FOR_NO_STORE_AUDIT"
BUILD_READY_STATUS = "PHASE3_H1_H4_FUNCTIONAL_GAUGE_BUILD_ROOTS_REGISTERED"
BUILD_WRITTEN_STATUS = (
    "PHASE3_H1_H4_FUNCTIONAL_GAUGE_BUILD_WRITTEN_REPLAY_REGISTERED"
)
CLEAN_WRITTEN_STATUS = (
    "PHASE3_H1_H4_FUNCTIONAL_GAUGE_FRESH_CLEAN_WRITTEN_PENDING_REGISTRATION"
)
REGISTERED_STATUS = "PHASE3_H1_H4_FUNCTIONAL_GAUGE_HARD_GATE_REGISTERED"

STREAM_ORDER = ("H1_H2", "H3_H4")
FAMILY_ORDER = gauge_contract.FAMILY_ORDER
JOB_IDS = H1_H2_stream.JOB_IDS + H3_H4_stream.JOB_IDS
JOB_COUNT = gauge_contract.JOB_COUNT
SOURCE_COUNT = gauge_contract.SOURCE_COUNT
SCALELESS_SOURCE_COUNT = gauge_contract.SCALELESS_SOURCE_COUNT
ORDINARY_SOURCE_COUNT = gauge_contract.ORDINARY_SOURCE_COUNT
MASTER_COUNT = gauge_contract.MASTER_COUNT
FORMAL_GRAPH_COUNT = gauge_contract.FORMAL_GRAPH_COUNT
REGULAR_GRAPH_COUNT = gauge_contract.REGULAR_GRAPH_COUNT
EXACT_ZERO_SLOT_COUNT = gauge_contract.EXACT_FUNCTIONAL_COEFFICIENT_COUNT

FINAL_CANDIDATE_TYPE = "Phase3H1H4FunctionalGaugeFinalExactCandidateRoot"
CONTRACT_TYPE = "Phase3H1H4IntegratedFunctionalGaugeContract"
INPUT_AUDIT_TYPE = "Phase3H1H4IntegratedFunctionalGaugeInputAudit"
PROMOTION_BUNDLE_INPUT_BINDING_TYPE = (
    "Phase3H1H4FunctionalGaugePromotionBundleInputBinding"
)
JOB_AUDIT_TYPE = "Phase3H1H4IntegratedFunctionalGaugeJobAudit"
READY_TYPE = "Phase3H1H4IntegratedFunctionalGaugeReady"
BUILD_EXECUTION_IDENTITY_TYPE = (
    "Phase3H1H4IntegratedFunctionalGaugeBuildExecutionIdentity"
)
CLEAN_TYPE = "Phase3H1H4IntegratedFunctionalGaugeCleanReplay"

SCIENCE_MEMBER_COUNT = 44  # contract + promotion binding + input audit + 40 jobs + ready
BUILD_MEMBER_COUNT = 45  # scientific members plus the process-bound build identity
BUILD_OBJECT_COUNT = 46  # members plus the root-last byte-bound manifest
TOTAL_REGISTERED_OBJECT_COUNT = 47  # build prefix plus terminal clean replay

MIN_AVAILABLE_MEMORY_BYTES = 96 * 1024**3
MAX_SWAP_USED_BYTES = 1024**2
ALLOWED_WORKERS = (4, 8)
CONFLICT_PROCESS_TOKENS = (
    "build_stage_s",
    "build_phase3_h1_h2_current_formula_rational_function_theorem.py",
    "build_phase3_h1_h2_rational_function_formal_successor.py",
    "build_phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
    "build_phase3_h1_h2_functional_gauge_replacement_stream.py",
    "build_phase3_h3_h4_full_functional_522_source_mi_stream.py",
    "build_phase3_h3_h4_functional_gauge_replacement_stream.py",
)
FORBIDDEN_IMPORT_FRAGMENTS = (
    "_target",
    ".target",
    "known_answer",
    "benchmark",
    "superseded",
)
FORBIDDEN_PROVENANCE_FRAGMENTS = (
    "bdk_adjacent_mhv_target",
    "bdk_nonadjacent_mhv_target",
    "all_plus_benchmark",
    "single_minus_bdk_target",
    "known_answer",
    "superseded",
)
FORBIDDEN_SUPERSEDED_PREFIXES = ("7e431c",)
EXPECTED_SOURCE_PIN_PATHS = {
    "module": "src/autobcj_minireplay/phase3_h1_h4_functional_gauge_hard_gate_integrated_production.py",
    "script": "scripts/build_phase3_h1_h4_functional_gauge_hard_gate_integrated_production.py",
    "test": "tests/test_phase3_h1_h4_functional_gauge_hard_gate_integrated_production.py",
    "documentation": "docs/PHASE3_H1_H4_FUNCTIONAL_GAUGE_HARD_GATE_INTEGRATED_PRODUCTION.md",
    "gauge_contract_module": "src/autobcj_minireplay/phase3_h1_h4_gauge_hard_gate_successor.py",
    "gauge_contract_spec": "specs/phase3_h1_h4_gauge_hard_gate_successor_5pt.yaml",
    "H1_H2_stream_module": "src/autobcj_minireplay/phase3_h1_h2_functional_gauge_replacement_stream.py",
    "H1_H2_stream_spec": "specs/phase3_h1_h2_functional_gauge_replacement_stream_5pt.yaml",
    "H3_H4_stream_module": "src/autobcj_minireplay/phase3_h3_h4_functional_gauge_replacement_stream.py",
    "H3_H4_stream_spec": "specs/phase3_h3_h4_functional_gauge_replacement_stream_5pt.yaml",
    "artifact_dag_module": "src/autobcj_minireplay/artifact_dag.py",
    "candidate_promotion_module": (
        "src/autobcj_minireplay/"
        "phase3_h1_h4_functional_gauge_final_candidate_promotion.py"
    ),
    "promoted_Kira_522_table": (
        "artifacts/phase4-symbolic-dynamic-kira-522-inventory-extension-promotion/"
        "Phase4SymbolicDynamicKira522ReductionTable/"
        "ef730c49c5371cd1f20d44e4f7a0ae2349a3b3d999a3c65d437c2c644798ab40.json"
    ),
}
PYTHON_SOURCE_PIN_IDS = frozenset(
    {
        "module",
        "script",
        "test",
        "gauge_contract_module",
        "H1_H2_stream_module",
        "H3_H4_stream_module",
        "artifact_dag_module",
        "candidate_promotion_module",
    }
)
AST_IMPORT_AUDIT_PIN_IDS = frozenset(
    {
        "module",
        "script",
        "gauge_contract_module",
        "H1_H2_stream_module",
        "H3_H4_stream_module",
        "candidate_promotion_module",
    }
)
FINAL_CANDIDATE_PRODUCERS = {
    "H1": {
        (
            "5pt-phase3-h1-h2-cached-rational-function-formal-successor-r2-v1",
            "CACHED_FORMAL_SUCCESSOR_R2_PUBLIC_ZERO_WRITE_READY",
        ),
    },
    "H2": {
        (
            "5pt-phase3-h1-h2-cached-rational-function-formal-successor-r2-v1",
            "CACHED_FORMAL_SUCCESSOR_R2_PUBLIC_ZERO_WRITE_READY",
        ),
    },
    "H3": {
        (
            "5pt-phase3-h3-h4-full-functional-522-source-mi-stream-v1",
            "PHASE3_H3_H4_FULL_FUNCTIONAL_522_STREAM_REGISTERED",
        )
    },
    "H4": {
        (
            "5pt-phase3-h3-h4-full-functional-522-source-mi-stream-v1",
            "PHASE3_H3_H4_FULL_FUNCTIONAL_522_STREAM_REGISTERED",
        )
    },
}
FAMILY_PAYLOAD_TYPE = "Phase3H1H4FunctionalGaugeFamilyExactCandidatePayload"
PROMOTION_STAGE_ID = "5pt-phase3-h1-h4-functional-gauge-final-candidate-promotion-v1"
PROMOTION_STATUS = "PHASE3_H1_H4_FUNCTIONAL_GAUGE_CANDIDATES_REGISTERED"
PROMOTION_MANIFEST_TYPE = "Phase3H1H4FunctionalGaugeFinalCandidatePromotionManifest"
PROMOTION_CLEAN_TYPE = "Phase3H1H4FunctionalGaugeFinalCandidatePromotionCleanReplay"
PROMOTION_INPUT_BINDING_TYPE = "Phase3H1H4FunctionalGaugeCandidateInputBinding"
PROMOTION_H3_H4_LINEAGE_TYPE = "Phase3FinalCandidateFunctionalGraphLineage"
PROMOTION_H1_ATTESTATION_CLOSURE_ROOT_SEMANTICS = (
    "canonical_evidence_root_not_artifact_content_hash"
)
PROMOTION_MEMBER_COUNT = 11
PROMOTION_OBJECT_COUNT = 13
PROMOTION_ARTIFACT_ROOT = (
    "artifacts/phase3-h1-h4-functional-gauge-final-candidate-promotion"
)
FAMILY_PROFILE_ORDER = {
    "H1": ("H1_positive", "H1_parity_swap"),
    "H2": ("H2_positive", "H2_parity_swap"),
    "H3": ("H3_positive", "H3_parity_swap"),
    "H4": ("H4_positive", "H4_parity_swap"),
}


class Phase3H1H4IntegratedGaugeError(RuntimeError):
    """An input, exact-audit, resource, registration, or replay invariant failed."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader with recursive duplicate-key rejection."""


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
            raise Phase3H1H4IntegratedGaugeError("unhashable YAML mapping key") from exc
        if duplicate:
            raise Phase3H1H4IntegratedGaugeError(
                f"duplicate StageSpec YAML key rejected recursively: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


@dataclass(frozen=True, slots=True)
class JobAuditResult:
    job_id: str
    family_id: str
    stream_id: str
    job_chunk_sha256: str
    final_candidate_sha256: str
    source_candidate_lineage_sha256: str
    source_records_sha256: str
    canonical_11MI_affine_coefficients_sha256: str
    source_slot_count: int
    route_scaleless_binding_count: int
    ordinary_reduction_binding_count: int
    P_LSZ_formal_graph_binding_count: int
    regular_graph_binding_count: int
    exact_affine_MI_zero_slot_count: int
    exact_zero: bool
    tree_or_point_Ward_consumed: bool
    target_known_or_superseded_consumed: bool


@dataclass(frozen=True, slots=True)
class ProductionAuditResult:
    job_audits: tuple[JobAuditResult, ...]
    stream_build_identity_roots: tuple[str, str]
    stream_manifest_roots: tuple[str, str]
    stream_clean_roots: tuple[str, str]
    promotion_manifest_root: str | None
    promotion_clean_root: str | None
    promotion_stage_spec_path: str | None
    promotion_stage_spec_raw_sha256: str | None
    promotion_stage_spec_scientific_sha256: str | None
    promotion_artifact_root: str | None
    promotion_manifest_path: str | None
    promotion_manifest_file_sha256: str | None
    promotion_manifest_size_bytes: int | None
    promotion_clean_path: str | None
    promotion_clean_file_sha256: str | None
    promotion_clean_size_bytes: int | None
    final_candidate_roots: tuple[str, str, str, str]
    family_payload_roots: tuple[str, str, str, str]
    source_slot_count: int
    route_scaleless_binding_count: int
    ordinary_reduction_binding_count: int
    P_LSZ_formal_graph_binding_count: int
    exact_affine_MI_zero_slot_count: int
    warmed_Kira_cache_read_only: bool
    frozen_inputs_unchanged: bool
    registered_input_snapshot_sha256: str | None
    hard_gate_passed: bool


@dataclass(frozen=True, slots=True)
class BuildExecutionIdentity:
    """Kernel-observed identity of the process that created the build prefix."""

    pid: int
    boot_id: str
    process_start_ticks: int
    python_executable_path: str
    python_executable_file_sha256: str
    module_entry_path: str
    module_entry_file_sha256: str
    cli_entry_path: str
    cli_entry_file_sha256: str


@dataclass(frozen=True, slots=True)
class ReplayResult:
    status: str
    manifest_sha256: str
    build_execution_identity_sha256: str
    clean_replay_sha256: str | None
    file_count: int
    write_count: int
    job_count: int
    exact_affine_MI_zero_slot_count: int
    full_H1_H4_functional_gauge_hard_gate: bool


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise Phase3H1H4IntegratedGaugeError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H1H4IntegratedGaugeError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Any, expected: set[str], label: str) -> Mapping[str, Any]:
    record = _mapping(value, label)
    missing = sorted(expected - set(record))
    extra = sorted(set(record) - expected)
    if missing or extra:
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )
    return record


def _is_hash(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and value == value.lower()
        and all(character in "0123456789abcdef" for character in value)
    )


def _require_hash(value: Any, label: str) -> str:
    if not _is_hash(value):
        raise Phase3H1H4IntegratedGaugeError(f"{label} is not a lowercase SHA-256")
    return str(value)


def _current_process_identity() -> BuildExecutionIdentity:
    """Capture the caller-independent Linux PID/start identity of this process."""

    pid = os.getpid()
    try:
        raw_stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        close_paren = raw_stat.rfind(")")
        if close_paren < 0:
            raise ValueError("missing /proc stat comm terminator")
        # The tail starts at field 3; starttime is field 22 and therefore tail[19].
        tail = raw_stat[close_paren + 2 :].split()
        start_ticks = int(tail[19])
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="ascii"
        ).strip()
        executable = Path(f"/proc/{pid}/exe").resolve(strict=True)
        module_entry_path = EXPECTED_SOURCE_PIN_PATHS["module"]
        cli_entry_path = EXPECTED_SOURCE_PIN_PATHS["script"]
        module_entry = (ROOT / module_entry_path).resolve(strict=True)
        cli_entry = (ROOT / cli_entry_path).resolve(strict=True)
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"cannot capture real build/replay process identity: {exc}"
        ) from exc
    if not boot_id or start_ticks < 0:
        raise Phase3H1H4IntegratedGaugeError(
            "real build/replay process identity is incomplete"
        )
    return BuildExecutionIdentity(
        pid=pid,
        boot_id=boot_id,
        process_start_ticks=start_ticks,
        python_executable_path=executable.as_posix(),
        python_executable_file_sha256=_raw_sha256(executable),
        module_entry_path=module_entry_path,
        module_entry_file_sha256=_raw_sha256(module_entry),
        cli_entry_path=cli_entry_path,
        cli_entry_file_sha256=_raw_sha256(cli_entry),
    )


def _validate_process_identity(value: Any, label: str) -> BuildExecutionIdentity:
    record = _exact_keys(
        value,
        {
            "pid",
            "boot_id",
            "process_start_ticks",
            "python_executable_path",
            "python_executable_file_sha256",
            "module_entry_path",
            "module_entry_file_sha256",
            "cli_entry_path",
            "cli_entry_file_sha256",
        },
        label,
    )
    if (
        type(record["pid"]) is not int
        or record["pid"] <= 0
        or not isinstance(record["boot_id"], str)
        or not record["boot_id"]
        or type(record["process_start_ticks"]) is not int
        or record["process_start_ticks"] < 0
        or not isinstance(record["python_executable_path"], str)
        or not Path(record["python_executable_path"]).is_absolute()
        or not _is_hash(record["python_executable_file_sha256"])
        or record["module_entry_path"] != EXPECTED_SOURCE_PIN_PATHS["module"]
        or not _is_hash(record["module_entry_file_sha256"])
        or record["cli_entry_path"] != EXPECTED_SOURCE_PIN_PATHS["script"]
        or not _is_hash(record["cli_entry_file_sha256"])
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} is not a Linux PID/start identity"
        )
    executable = Path(record["python_executable_path"])
    module_entry = ROOT / record["module_entry_path"]
    cli_entry = ROOT / record["cli_entry_path"]
    if (
        _raw_sha256(executable) != record["python_executable_file_sha256"]
        or _raw_sha256(module_entry) != record["module_entry_file_sha256"]
        or _raw_sha256(cli_entry) != record["cli_entry_file_sha256"]
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} executable/module/CLI entry binding changed"
        )
    return BuildExecutionIdentity(
        pid=record["pid"],
        boot_id=record["boot_id"],
        process_start_ticks=record["process_start_ticks"],
        python_executable_path=record["python_executable_path"],
        python_executable_file_sha256=record["python_executable_file_sha256"],
        module_entry_path=record["module_entry_path"],
        module_entry_file_sha256=record["module_entry_file_sha256"],
        cli_entry_path=record["cli_entry_path"],
        cli_entry_file_sha256=record["cli_entry_file_sha256"],
    )


def _kernel_process_key(identity: BuildExecutionIdentity) -> tuple[str, int, int]:
    return (identity.boot_id, identity.pid, identity.process_start_ticks)


def _make_build_execution_identity(spec_hash: str) -> dict[str, Any]:
    identity = _current_process_identity()
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "execution_role": "formal_build_prefix_creator",
        "process_identity": asdict(identity),
        "captured_from_linux_procfs": True,
    }
    return make_artifact(
        artifact_type=BUILD_EXECUTION_IDENTITY_TYPE,
        spec_hash=spec_hash,
        payload={**core, "execution_identity_sha256": canonical_json_hash(core)},
    )


def _validate_build_execution_identity(
    artifact: Mapping[str, Any], *, spec_hash: str
) -> BuildExecutionIdentity:
    try:
        verify_artifact(artifact)
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"build execution identity envelope changed: {exc}"
        ) from exc
    _exact_keys(
        artifact,
        {
            "schema_version",
            "artifact_type",
            "spec_hash",
            "payload",
            "upstream_hashes",
            "content_hash",
        },
        "build execution identity envelope",
    )
    payload = _exact_keys(
        artifact["payload"],
        {
            "schema_version",
            "stage_id",
            "execution_role",
            "process_identity",
            "captured_from_linux_procfs",
            "execution_identity_sha256",
        },
        "build execution identity payload",
    )
    core = {
        key: value
        for key, value in payload.items()
        if key != "execution_identity_sha256"
    }
    identity = _validate_process_identity(
        payload["process_identity"], "stored build process identity"
    )
    if (
        artifact["artifact_type"] != BUILD_EXECUTION_IDENTITY_TYPE
        or artifact["spec_hash"] != spec_hash
        or artifact["upstream_hashes"] != []
        or payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["execution_role"] != "formal_build_prefix_creator"
        or payload["captured_from_linux_procfs"] is not True
        or payload["execution_identity_sha256"] != canonical_json_hash(core)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "build execution identity evidence changed"
        )
    return identity


def _raw_sha256(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase3H1H4IntegratedGaugeError(f"cannot read pinned path {path}: {exc}") from exc
    return digest.hexdigest()


def _workspace_path(value: Any, label: str, *, must_exist: bool = True) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise Phase3H1H4IntegratedGaugeError(f"{label} must be a POSIX relative path")
    pure = PurePosixPath(value)
    if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != value:
        raise Phase3H1H4IntegratedGaugeError(f"{label} is unsafe or non-canonical")
    if "__pycache__" in pure.parts or pure.suffix.lower() in {".pyc", ".pyo"}:
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} bytecode/cache path is structurally forbidden"
        )
    path = ROOT / pure
    try:
        resolved = path.resolve(strict=must_exist)
    except OSError as exc:
        raise Phase3H1H4IntegratedGaugeError(f"{label} does not exist: {path}") from exc
    if not resolved.is_relative_to(ROOT.resolve()):
        raise Phase3H1H4IntegratedGaugeError(f"{label} escapes the workspace")
    return path


def _load_unique_yaml(path: Path, label: str) -> Mapping[str, Any]:
    try:
        parsed = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except Phase3H1H4IntegratedGaugeError:
        raise
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H4IntegratedGaugeError(f"cannot read {label}: {exc}") from exc
    return _mapping(parsed, label)


def _audit_python_source_pin(path: Path, label: str) -> None:
    if path.suffix != ".py":
        raise Phase3H1H4IntegratedGaugeError(f"{label} code pin must be a .py source file")
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3H1H4IntegratedGaugeError(f"cannot AST-audit {label}: {exc}") from exc
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            imported.extend(f"{base}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            function = node.func
            dynamic_import = (
                isinstance(function, ast.Name) and function.id == "__import__"
            ) or (
                isinstance(function, ast.Attribute) and function.attr == "import_module"
            )
            if dynamic_import and isinstance(node.args[0].value, str):
                imported.append(node.args[0].value)
    offenders = sorted(
        name
        for name in imported
        if any(fragment in name.lower() for fragment in FORBIDDEN_IMPORT_FRAGMENTS)
    )
    if offenders:
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} AST import boundary contains target/known/benchmark modules: {offenders}"
        )


def _pending_claim() -> dict[str, Any]:
    return {
        "status": BLOCKED_STATUS,
        "registered_stream_count": 0,
        "registered_final_candidate_count": 0,
        "jobs_reverified": 0,
        "required_jobs": JOB_COUNT,
        "exact_affine_MI_zero_slots_reverified": 0,
        "required_exact_affine_MI_zero_slots": EXACT_ZERO_SLOT_COUNT,
        "route_scaleless_296_bound_independently_per_job": False,
        "ordinary_226_reduced_to_11MI_per_job": False,
        "P_LSZ_25_graph_namespace_bound_separately_per_job": False,
        "tree_or_point_Ward_consumed": False,
        "external_target_known_or_superseded_consumed": False,
        "full_H1_H4_functional_gauge_hard_gate": False,
        "registered_formal_hard_gate": False,
        "scientific_full_numerator_certificate": False,
        "persistent_artifact_count": 0,
    }


def _registered_claim() -> dict[str, Any]:
    value = _pending_claim()
    value.update(
        {
            "status": REGISTERED_STATUS,
            "registered_stream_count": 2,
            "registered_final_candidate_count": 4,
            "jobs_reverified": JOB_COUNT,
            "exact_affine_MI_zero_slots_reverified": EXACT_ZERO_SLOT_COUNT,
            "route_scaleless_296_bound_independently_per_job": True,
            "ordinary_226_reduced_to_11MI_per_job": True,
            "P_LSZ_25_graph_namespace_bound_separately_per_job": True,
            "full_H1_H4_functional_gauge_hard_gate": True,
            "registered_formal_hard_gate": True,
            "persistent_artifact_count": TOTAL_REGISTERED_OBJECT_COUNT,
        }
    )
    return value


def _build_ready_claim() -> dict[str, Any]:
    value = _pending_claim()
    value.update(
        {
            "status": BUILD_READY_STATUS,
            "registered_stream_count": 2,
            "registered_final_candidate_count": 4,
            "jobs_reverified": JOB_COUNT,
            "exact_affine_MI_zero_slots_reverified": EXACT_ZERO_SLOT_COUNT,
            "route_scaleless_296_bound_independently_per_job": True,
            "ordinary_226_reduced_to_11MI_per_job": True,
            "P_LSZ_25_graph_namespace_bound_separately_per_job": True,
            # The scientific READY root exists, but the public hard gate is
            # not registered until a different process appends clean replay.
            "full_H1_H4_functional_gauge_hard_gate": False,
            "registered_formal_hard_gate": False,
            # Only deterministic scientific roots are registered at this
            # point; the real-process build prefix does not exist yet.
            "persistent_artifact_count": 0,
        }
    )
    return value


def _build_written_claim() -> dict[str, Any]:
    value = _build_ready_claim()
    value.update(
        {
            "status": BUILD_WRITTEN_STATUS,
            "persistent_artifact_count": BUILD_OBJECT_COUNT,
        }
    )
    return value


def _input_ready_claim() -> dict[str, Any]:
    value = _pending_claim()
    value.update(
        {
            "status": INPUT_READY_STATUS,
            "registered_stream_count": 2,
            "registered_final_candidate_count": 4,
        }
    )
    return value


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = deepcopy(dict(spec))
    view["status"] = BLOCKED_STATUS
    for record in view["stream_inputs"]:
        record["ready"] = False
        record["producer_stage_spec_raw_sha256"] = "REGISTRATION_NORMALIZED"
        record["artifact_root"] = "REGISTRATION_NORMALIZED"
        record["job_artifact_paths"] = []
        record["ordered_job_chunk_roots"] = []
        record["build_execution_identity_path"] = "REGISTRATION_NORMALIZED"
        record["build_execution_identity_sha256"] = "REGISTRATION_NORMALIZED"
        record["manifest_path"] = "REGISTRATION_NORMALIZED"
        record["manifest_sha256"] = "REGISTRATION_NORMALIZED"
        record["clean_path"] = "REGISTRATION_NORMALIZED"
        record["clean_sha256"] = "REGISTRATION_NORMALIZED"
    for record in view["final_candidate_inputs"]:
        record["ready"] = False
        record["artifact_path"] = "REGISTRATION_NORMALIZED"
        record["artifact_sha256"] = "REGISTRATION_NORMALIZED"
        record["candidate_payload_path"] = "REGISTRATION_NORMALIZED"
        record["candidate_payload_sha256"] = "REGISTRATION_NORMALIZED"
    promotion = view["candidate_promotion_input"]
    promotion["ready"] = False
    promotion["producer_stage_spec_raw_sha256"] = "REGISTRATION_NORMALIZED"
    promotion["artifact_root"] = "REGISTRATION_NORMALIZED"
    promotion["manifest_path"] = "REGISTRATION_NORMALIZED"
    promotion["manifest_sha256"] = "REGISTRATION_NORMALIZED"
    promotion["clean_path"] = "REGISTRATION_NORMALIZED"
    promotion["clean_sha256"] = "REGISTRATION_NORMALIZED"
    registry = view["formal_promotion_registry"]
    registry["registration_state"] = "REGISTRATION_STATE_NORMALIZED"
    registry["formal_build_authorized"] = False
    registry["fresh_replay_authorized"] = False
    registry["public_zero_write_replay_authorized"] = False
    for key in (
        "contract_sha256",
        "input_audit_sha256",
        "ordered_job_audit_roots_sha256",
        "ready_sha256",
        "build_execution_identity_sha256",
        "manifest_sha256",
        "clean_replay_sha256",
    ):
        registry[key] = "REGISTRATION_NORMALIZED"
    view["claim_boundary"] = _pending_claim()
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def _validate_source_pins(pins: Mapping[str, Any]) -> None:
    expected = {
        "module",
        "script",
        "test",
        "documentation",
        "gauge_contract_module",
        "gauge_contract_spec",
        "H1_H2_stream_module",
        "H1_H2_stream_spec",
        "H3_H4_stream_module",
        "H3_H4_stream_spec",
        "artifact_dag_module",
        "candidate_promotion_module",
        "promoted_Kira_522_table",
    }
    _exact_keys(pins, expected, "source pins")
    for name in sorted(expected - {"promoted_Kira_522_table"}):
        record = _mapping(pins[name], f"source pin {name}")
        _exact_keys(record, {"path", "raw_sha256"}, f"source pin {name}")
        candidate_path = PurePosixPath(str(record["path"]))
        if "__pycache__" in candidate_path.parts or candidate_path.suffix.lower() in {
            ".pyc",
            ".pyo",
        }:
            raise Phase3H1H4IntegratedGaugeError(
                f"source pin {name} bytecode/cache path is structurally forbidden"
            )
        if record["path"] != EXPECTED_SOURCE_PIN_PATHS[name]:
            raise Phase3H1H4IntegratedGaugeError(
                f"source pin {name} canonical repo-relative path changed"
            )
        path = _workspace_path(record["path"], f"source pin {name}")
        lexical = (ROOT / record["path"]).absolute()
        if lexical.is_symlink() or path != lexical:
            raise Phase3H1H4IntegratedGaugeError(f"source pin {name} may not traverse symlinks")
        if name in PYTHON_SOURCE_PIN_IDS and path.suffix != ".py":
            raise Phase3H1H4IntegratedGaugeError(
                f"source pin {name} code pin must be a .py source file"
            )
        if name in AST_IMPORT_AUDIT_PIN_IDS:
            _audit_python_source_pin(path, f"source pin {name}")
        if _raw_sha256(path) != _require_hash(record["raw_sha256"], f"source pin {name}"):
            raise Phase3H1H4IntegratedGaugeError(f"stale raw source pin: {name}")
    kira = _mapping(pins["promoted_Kira_522_table"], "promoted Kira pin")
    _exact_keys(
        kira,
        {"path", "raw_sha256", "artifact_type", "content_sha256"},
        "promoted Kira pin",
    )
    kira_candidate = PurePosixPath(str(kira["path"]))
    if "__pycache__" in kira_candidate.parts or kira_candidate.suffix.lower() in {
        ".pyc",
        ".pyo",
    }:
        raise Phase3H1H4IntegratedGaugeError(
            "promoted Kira bytecode/cache path is structurally forbidden"
        )
    if kira["path"] != EXPECTED_SOURCE_PIN_PATHS["promoted_Kira_522_table"]:
        raise Phase3H1H4IntegratedGaugeError(
            "promoted Kira canonical repo-relative path changed"
        )
    path = _workspace_path(kira["path"], "promoted Kira table")
    lexical = (ROOT / kira["path"]).absolute()
    if lexical.is_symlink() or path != lexical:
        raise Phase3H1H4IntegratedGaugeError("promoted Kira pin may not traverse symlinks")
    if _raw_sha256(path) != _require_hash(kira["raw_sha256"], "Kira raw hash"):
        raise Phase3H1H4IntegratedGaugeError("stale promoted Kira raw pin")
    try:
        artifact = read_artifact(path, expected_content_hash=kira["content_sha256"])
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(f"promoted Kira table changed: {exc}") from exc
    if artifact["artifact_type"] != kira["artifact_type"]:
        raise Phase3H1H4IntegratedGaugeError("promoted Kira artifact type changed")


def _pending_stream(record: Mapping[str, Any]) -> bool:
    return (
        record["ready"] is False
        and record["producer_stage_spec_raw_sha256"] == "PENDING_REGISTERED_STAGE_SPEC"
        and record["artifact_root"] == "PENDING_REGISTERED_STREAM_ARTIFACT_ROOT"
        and record["job_artifact_paths"] == []
        and record["ordered_job_chunk_roots"] == []
        and record["build_execution_identity_path"]
        == "PENDING_REGISTERED_STREAM_BUILD_EXECUTION_IDENTITY"
        and record["build_execution_identity_sha256"]
        == "PENDING_REGISTERED_STREAM_BUILD_EXECUTION_IDENTITY_ROOT"
        and record["manifest_path"] == "PENDING_REGISTERED_STREAM_MANIFEST"
        and record["manifest_sha256"] == "PENDING_REGISTERED_STREAM_MANIFEST_ROOT"
        and record["clean_path"] == "PENDING_REGISTERED_STREAM_CLEAN_REPLAY"
        and record["clean_sha256"] == "PENDING_REGISTERED_STREAM_CLEAN_ROOT"
    )


def _validate_stream_inputs(records: Sequence[Any]) -> None:
    if len(records) != 2:
        raise Phase3H1H4IntegratedGaugeError("exactly two stream inputs are required")
    for position, raw in enumerate(records):
        record = _mapping(raw, "stream input")
        _exact_keys(
            record,
            {
                "stream_id",
                "families",
                "ready",
                "producer_stage_id",
                "producer_status",
                "producer_stage_spec_path",
                "producer_stage_spec_raw_sha256",
                "artifact_root",
                "job_artifact_type",
                "build_execution_identity_artifact_type",
                "manifest_artifact_type",
                "clean_artifact_type",
                "job_order",
                "job_artifact_paths",
                "ordered_job_chunk_roots",
                "build_execution_identity_path",
                "build_execution_identity_sha256",
                "manifest_path",
                "manifest_sha256",
                "clean_path",
                "clean_sha256",
                "missing_root_id",
            },
            "stream input",
        )
        stream_id = STREAM_ORDER[position]
        module = H1_H2_stream if stream_id == "H1_H2" else H3_H4_stream
        expected_families = ["H1", "H2"] if stream_id == "H1_H2" else ["H3", "H4"]
        if (
            record["stream_id"] != stream_id
            or record["families"] != expected_families
            or record["producer_stage_id"] != module.STAGE_ID
            or record["producer_status"] != module.VERIFIED_STATUS
            or record["job_artifact_type"] != module.JOB_TYPE
            or record["build_execution_identity_artifact_type"]
            != module.IDENTITY_TYPE
            or record["manifest_artifact_type"] != module.MANIFEST_TYPE
            or record["clean_artifact_type"] != module.CLEAN_TYPE
            or record["job_order"] != list(module.JOB_IDS)
            or not isinstance(record["missing_root_id"], str)
        ):
            raise Phase3H1H4IntegratedGaugeError(f"{stream_id} stream contract changed")
        _workspace_path(record["producer_stage_spec_path"], f"{stream_id} producer spec")
        if record["ready"] is False:
            if not _pending_stream(record):
                raise Phase3H1H4IntegratedGaugeError(f"{stream_id} pending registry changed")
            continue
        if record["ready"] is not True:
            raise Phase3H1H4IntegratedGaugeError(f"{stream_id} ready flag is not boolean")
        producer_spec = _workspace_path(
            record["producer_stage_spec_path"], f"{stream_id} producer spec"
        )
        if _raw_sha256(producer_spec) != _require_hash(
            record["producer_stage_spec_raw_sha256"], f"{stream_id} producer spec hash"
        ):
            raise Phase3H1H4IntegratedGaugeError(f"{stream_id} producer spec pin changed")
        artifact_root = _workspace_path(record["artifact_root"], f"{stream_id} artifact root")
        if (
            not artifact_root.is_dir()
            or artifact_root.is_symlink()
            or artifact_root.resolve(strict=True) != artifact_root.absolute()
        ):
            raise Phase3H1H4IntegratedGaugeError(f"{stream_id} artifact root is not a directory")
        paths = list(_sequence(record["job_artifact_paths"], f"{stream_id} job paths"))
        roots = list(_sequence(record["ordered_job_chunk_roots"], f"{stream_id} job roots"))
        if len(paths) != 20 or len(roots) != 20 or len(set(paths)) != 20 or len(set(roots)) != 20:
            raise Phase3H1H4IntegratedGaugeError(f"{stream_id} must register 20 unique jobs")
        for ordinal, (path_value, root) in enumerate(zip(paths, roots, strict=True)):
            job_path = _workspace_path(path_value, f"{stream_id} job path {ordinal}")
            job_root = _require_hash(root, f"{stream_id} job root {ordinal}")
            if job_path != artifact_root / record["job_artifact_type"] / f"{job_root}.json":
                raise Phase3H1H4IntegratedGaugeError(
                    f"{stream_id} job path is not the canonical content-addressed path"
                )
        identity_root = _require_hash(
            record["build_execution_identity_sha256"],
            f"{stream_id} build execution identity root",
        )
        identity_path = _workspace_path(
            record["build_execution_identity_path"],
            f"{stream_id} build execution identity",
        )
        if identity_path != (
            artifact_root
            / record["build_execution_identity_artifact_type"]
            / f"{identity_root}.json"
        ):
            raise Phase3H1H4IntegratedGaugeError(
                f"{stream_id} build identity path is not canonical content-addressed storage"
            )
        manifest_root = _require_hash(record["manifest_sha256"], f"{stream_id} manifest root")
        clean_root = _require_hash(record["clean_sha256"], f"{stream_id} clean root")
        manifest_path = _workspace_path(record["manifest_path"], f"{stream_id} manifest")
        clean_path = _workspace_path(record["clean_path"], f"{stream_id} clean replay")
        if manifest_path != artifact_root / record["manifest_artifact_type"] / f"{manifest_root}.json":
            raise Phase3H1H4IntegratedGaugeError(
                f"{stream_id} manifest path is not canonical content-addressed storage"
            )
        if clean_path != artifact_root / record["clean_artifact_type"] / f"{clean_root}.json":
            raise Phase3H1H4IntegratedGaugeError(
                f"{stream_id} clean path is not canonical content-addressed storage"
            )


def _promotion_scientific_spec_hash(spec: Mapping[str, Any]) -> str:
    """Recompute the promotion's registration-normalized scientific StageSpec."""

    view = deepcopy(dict(spec))
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    for record in view["upstream_inputs"]:
        record["ready"] = False
        for key in tuple(record):
            if key.endswith("_sha256"):
                record[key] = "REGISTRATION_NORMALIZED"
    registry = view["formal_registry"]
    registry["state"] = "REGISTRATION_STATE_NORMALIZED"
    for key in tuple(registry):
        if key.endswith("authorized"):
            registry[key] = False
        elif key.endswith("_sha256"):
            registry[key] = "REGISTRATION_NORMALIZED"
        elif key == "candidate_roots":
            registry[key] = {
                family: "REGISTRATION_NORMALIZED" for family in FAMILY_ORDER
            }
    claim = view["claim_boundary"]
    for key, value in tuple(claim.items()):
        if key == "status":
            claim[key] = "REGISTRATION_STATE_NORMALIZED"
        elif isinstance(value, bool) and key not in {
            "external_target_read",
            "known_answer_read",
            "master_integrals_evaluated",
            "scientific_full_numerator_certificate",
        }:
            claim[key] = False
    return canonical_json_hash(view)


def _load_validated_promotion_stage_spec(
    spec_path: Path,
) -> tuple[Any, Mapping[str, Any], str, str]:
    """Use the source-pinned producer's own complete StageSpec validator."""

    from . import (  # Lazy import avoids the producer/consumer import cycle.
        phase3_h1_h4_functional_gauge_final_candidate_promotion as promotion_stage,
    )

    try:
        spec, raw_hash, science_hash = promotion_stage.load_stage_spec(spec_path)
    except Exception as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"candidate promotion own StageSpec validation failed: {exc}"
        ) from exc
    return promotion_stage, spec, raw_hash, science_hash


def _validate_candidate_promotion_input(raw: Any) -> None:
    record = _exact_keys(
        raw,
        {
            "input_id",
            "ready",
            "producer_stage_id",
            "producer_status",
            "producer_stage_spec_path",
            "producer_stage_spec_raw_sha256",
            "producer_stage_spec_scientific_sha256",
            "artifact_root",
            "manifest_artifact_type",
            "manifest_path",
            "manifest_sha256",
            "clean_artifact_type",
            "clean_path",
            "clean_sha256",
            "member_count",
            "registered_object_count",
            "missing_root_id",
        },
        "candidate promotion input",
    )
    if (
        record["input_id"] != "H1_H4_FINAL_CANDIDATE_PROMOTION"
        or record["producer_stage_id"] != PROMOTION_STAGE_ID
        or record["producer_status"] != PROMOTION_STATUS
        or record["producer_stage_spec_path"]
        != "specs/phase3_h1_h4_functional_gauge_final_candidate_promotion_5pt.yaml"
        or not _is_hash(record["producer_stage_spec_scientific_sha256"])
        or record["manifest_artifact_type"] != PROMOTION_MANIFEST_TYPE
        or record["clean_artifact_type"] != PROMOTION_CLEAN_TYPE
        or record["member_count"] != PROMOTION_MEMBER_COUNT
        or record["registered_object_count"] != PROMOTION_OBJECT_COUNT
        or not isinstance(record["missing_root_id"], str)
        or not record["missing_root_id"]
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion bundle contract changed"
        )
    if record["ready"] is False:
        if (
            record["producer_stage_spec_raw_sha256"]
            != "PENDING_REGISTERED_PROMOTION_STAGE_SPEC"
            or record["artifact_root"] != "PENDING_REGISTERED_PROMOTION_ARTIFACT_ROOT"
            or record["manifest_path"] != "PENDING_REGISTERED_PROMOTION_MANIFEST"
            or record["manifest_sha256"] != "PENDING_REGISTERED_PROMOTION_MANIFEST_ROOT"
            or record["clean_path"] != "PENDING_REGISTERED_PROMOTION_CLEAN"
            or record["clean_sha256"] != "PENDING_REGISTERED_PROMOTION_CLEAN_ROOT"
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "pending candidate promotion registry changed"
            )
        return
    if record["ready"] is not True:
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion ready flag is not boolean"
        )
    spec_path = _workspace_path(
        record["producer_stage_spec_path"], "candidate promotion StageSpec"
    )
    promotion_stage, promotion_spec, raw_hash, science_hash = (
        _load_validated_promotion_stage_spec(spec_path)
    )
    del promotion_stage
    if raw_hash != _require_hash(
        record["producer_stage_spec_raw_sha256"], "candidate promotion StageSpec raw"
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion StageSpec raw pin changed"
        )
    if (
        science_hash != record["producer_stage_spec_scientific_sha256"]
        or _promotion_scientific_spec_hash(promotion_spec) != science_hash
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion scientific StageSpec changed"
        )
    artifact_root = _workspace_path(
        record["artifact_root"], "candidate promotion artifact root"
    )
    lexical_root = (ROOT / record["artifact_root"]).absolute()
    if (
        record["artifact_root"] != PROMOTION_ARTIFACT_ROOT
        or artifact_root != lexical_root
        or lexical_root.is_symlink()
        or promotion_spec["formal_protocol"]["artifact_root"]
        != record["artifact_root"]
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion artifact root is noncanonical or traverses a symlink"
        )
    manifest_root = _require_hash(record["manifest_sha256"], "promotion manifest")
    clean_root = _require_hash(record["clean_sha256"], "promotion clean")
    if _workspace_path(record["manifest_path"], "promotion manifest") != (
        artifact_root / PROMOTION_MANIFEST_TYPE / f"{manifest_root}.json"
    ) or _workspace_path(record["clean_path"], "promotion clean") != (
        artifact_root / PROMOTION_CLEAN_TYPE / f"{clean_root}.json"
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion manifest/clean path is not canonical"
        )


def _validate_candidate_inputs(records: Sequence[Any]) -> None:
    if len(records) != 4:
        raise Phase3H1H4IntegratedGaugeError("exactly four final candidate roots are required")
    for family, raw in zip(FAMILY_ORDER, records, strict=True):
        record = _mapping(raw, "final candidate input")
        _exact_keys(
            record,
            {
                "family_id",
                "ready",
                "artifact_type",
                "artifact_path",
                "artifact_sha256",
                "candidate_payload_artifact_type",
                "candidate_payload_path",
                "candidate_payload_sha256",
                "promotion_stage_id",
                "promotion_status",
                "accepted_producer_stage_ids",
                "accepted_producer_statuses",
                "missing_root_id",
            },
            "final candidate input",
        )
        producer_pairs = sorted(FINAL_CANDIDATE_PRODUCERS[family])
        if (
            record["family_id"] != family
            or record["artifact_type"] != FINAL_CANDIDATE_TYPE
            or record["candidate_payload_artifact_type"] != FAMILY_PAYLOAD_TYPE
            or record["promotion_stage_id"] != PROMOTION_STAGE_ID
            or record["promotion_status"] != PROMOTION_STATUS
            or record["accepted_producer_stage_ids"]
            != sorted({stage for stage, _status in producer_pairs})
            or record["accepted_producer_statuses"]
            != sorted({status for _stage, status in producer_pairs})
            or not isinstance(record["missing_root_id"], str)
        ):
            raise Phase3H1H4IntegratedGaugeError("final candidate family contract changed")
        if record["ready"] is False:
            if (
                record["artifact_path"] != "PENDING_FINAL_EXACT_CANDIDATE_ARTIFACT"
                or record["artifact_sha256"] != "PENDING_FINAL_EXACT_CANDIDATE_ROOT"
                or record["candidate_payload_path"]
                != "PENDING_TYPED_FAMILY_PAYLOAD_ARTIFACT"
                or record["candidate_payload_sha256"]
                != "PENDING_TYPED_FAMILY_PAYLOAD_ROOT"
            ):
                raise Phase3H1H4IntegratedGaugeError("pending final candidate registry changed")
        elif record["ready"] is True:
            path = _workspace_path(record["artifact_path"], f"{family} final candidate")
            root = _require_hash(record["artifact_sha256"], f"{family} final candidate root")
            payload_path = _workspace_path(
                record["candidate_payload_path"], f"{family} typed family payload"
            )
            payload_root = _require_hash(
                record["candidate_payload_sha256"], f"{family} typed family payload root"
            )
            if path.parent.name != FINAL_CANDIDATE_TYPE or path.name != f"{root}.json":
                raise Phase3H1H4IntegratedGaugeError(
                    f"{family} final candidate path is not canonical content-addressed storage"
                )
            if (
                payload_path.parent.name != FAMILY_PAYLOAD_TYPE
                or payload_path.name != f"{payload_root}.json"
                or payload_path.parents[1] != path.parents[1]
            ):
                raise Phase3H1H4IntegratedGaugeError(
                    f"{family} typed payload path is not canonical promotion storage"
                )
        else:
            raise Phase3H1H4IntegratedGaugeError("final candidate ready flag is not boolean")


def _validate_formal_registry(registry: Mapping[str, Any]) -> str:
    expected = {
        "registration_state",
        "formal_build_authorized",
        "fresh_replay_authorized",
        "public_zero_write_replay_authorized",
        "contract_sha256",
        "input_audit_sha256",
        "ordered_job_audit_roots_sha256",
        "ready_sha256",
        "build_execution_identity_sha256",
        "manifest_sha256",
        "clean_replay_sha256",
    }
    _exact_keys(registry, expected, "formal promotion registry")
    state = registry["registration_state"]
    science_root_keys = (
        "contract_sha256",
        "input_audit_sha256",
        "ordered_job_audit_roots_sha256",
        "ready_sha256",
    )
    dynamic_root_keys = ("build_execution_identity_sha256", "manifest_sha256")
    if state == "DRAFT_INPUT_ROOTS_PENDING":
        if any(
            registry[key] is not False
            for key in (
                "formal_build_authorized",
                "fresh_replay_authorized",
                "public_zero_write_replay_authorized",
            )
        ) or any(
            registry[key] != "PENDING_REGISTERED_INPUT_ROOTS"
            for key in science_root_keys
        ):
            raise Phase3H1H4IntegratedGaugeError("draft formal registry changed")
        if any(
            registry[key] != "PENDING_REAL_BUILD_PROCESS"
            for key in dynamic_root_keys
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "draft build-process registry changed"
            )
        if registry["clean_replay_sha256"] != "PENDING_FRESH_REPLAY":
            raise Phase3H1H4IntegratedGaugeError("draft clean registry changed")
    elif state == "INPUTS_REGISTERED_DISCOVERY_READY":
        if any(
            registry[key] is not False
            for key in (
                "formal_build_authorized",
                "fresh_replay_authorized",
                "public_zero_write_replay_authorized",
            )
        ) or any(
            registry[key] != "PENDING_NO_STORE_DISCOVERY"
            for key in science_root_keys
        ):
            raise Phase3H1H4IntegratedGaugeError("input-ready formal registry changed")
        if any(
            registry[key] != "PENDING_REAL_BUILD_PROCESS"
            for key in dynamic_root_keys
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "input-ready build-process registry changed"
            )
        if registry["clean_replay_sha256"] != "PENDING_FRESH_REPLAY":
            raise Phase3H1H4IntegratedGaugeError("input-ready clean registry changed")
    elif state == "BUILD_ROOTS_REGISTERED":
        if (
            registry["formal_build_authorized"] is not True
            or registry["fresh_replay_authorized"] is not False
            or registry["public_zero_write_replay_authorized"] is not False
        ):
            raise Phase3H1H4IntegratedGaugeError("build registry authorization changed")
        for key in science_root_keys:
            _require_hash(registry[key], f"registered {key}")
        if any(
            registry[key] != "PENDING_REAL_BUILD_PROCESS"
            for key in dynamic_root_keys
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "build registry may not forge a future process identity"
            )
        if registry["clean_replay_sha256"] != "PENDING_FRESH_REPLAY":
            raise Phase3H1H4IntegratedGaugeError("build clean registry changed")
    elif state == "BUILD_WRITTEN_REPLAY_REGISTERED":
        if (
            registry["formal_build_authorized"] is not False
            or registry["fresh_replay_authorized"] is not True
            or registry["public_zero_write_replay_authorized"] is not False
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "fresh-replay registry authorization changed"
            )
        for key in (*science_root_keys, *dynamic_root_keys):
            _require_hash(registry[key], f"registered {key}")
        if registry["clean_replay_sha256"] != "PENDING_FRESH_REPLAY":
            raise Phase3H1H4IntegratedGaugeError(
                "fresh-replay registry forged a future clean root"
            )
    elif state == "FULLY_REGISTERED":
        if (
            registry["formal_build_authorized"] is not False
            or registry["fresh_replay_authorized"] is not False
            or registry["public_zero_write_replay_authorized"] is not True
        ):
            raise Phase3H1H4IntegratedGaugeError("full registry authorization changed")
        for key in (
            *science_root_keys,
            *dynamic_root_keys,
            "clean_replay_sha256",
        ):
            _require_hash(registry[key], f"registered {key}")
    else:
        raise Phase3H1H4IntegratedGaugeError("unknown formal registration state")
    return str(state)


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    root = _mapping(spec, "StageSpec")
    _exact_keys(
        root,
        {
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "compatibility_contract",
            "stream_inputs",
            "candidate_promotion_input",
            "final_candidate_inputs",
            "exact_audit_contract",
            "execution_gate",
            "formal_artifact_contract",
            "formal_promotion_registry",
            "claim_boundary",
        },
        "StageSpec",
    )
    if root["schema_version"] != 1 or root["stage_id"] != STAGE_ID:
        raise Phase3H1H4IntegratedGaugeError("StageSpec identity changed")
    if root["scope"] != "target_unread_integrated_functional_epsilon_to_k_MI_zero_hard_gate":
        raise Phase3H1H4IntegratedGaugeError("StageSpec scope changed")
    _validate_source_pins(_mapping(root["source_pins"], "source pins"))
    compatibility = _mapping(root["compatibility_contract"], "compatibility contract")
    expected_ledger_hash = canonical_json_hash(gauge_contract.build_obligation_ledger())
    if compatibility != {
        "readiness_stage_id": gauge_contract.STAGE_ID,
        "readiness_obligation_ledger_sha256": expected_ledger_hash,
        "consumer_job_order": list(JOB_IDS),
        "consumer_job_count": JOB_COUNT,
        "H1_H2_producer_job_order": list(H1_H2_stream.JOB_IDS),
        "H3_H4_producer_job_order": list(H3_H4_stream.JOB_IDS),
        "producer_orders_concatenate_without_overlap": True,
        "tree_or_point_Ward_evidence_accepted": False,
    }:
        raise Phase3H1H4IntegratedGaugeError("existing consumer compatibility changed")
    if list(JOB_IDS) != list(gauge_contract.JOB_IDS) or len(set(JOB_IDS)) != JOB_COUNT:
        raise Phase3H1H4IntegratedGaugeError("producer orders no longer match consumer order")
    _validate_stream_inputs(_sequence(root["stream_inputs"], "stream inputs"))
    _validate_candidate_promotion_input(root["candidate_promotion_input"])
    _validate_candidate_inputs(
        _sequence(root["final_candidate_inputs"], "final candidate inputs")
    )
    if root["exact_audit_contract"] != {
        "job_count": JOB_COUNT,
        "job_order": list(JOB_IDS),
        "ordered_source_count_per_job": SOURCE_COUNT,
        "route_scaleless_count_per_job": SCALELESS_SOURCE_COUNT,
        "ordinary_source_count_per_job": ORDINARY_SOURCE_COUNT,
        "canonical_shifted_master_count": MASTER_COUNT,
        "affine_coefficients_per_master": 2,
        "exact_affine_MI_zero_slot_count": EXACT_ZERO_SLOT_COUNT,
        "P_LSZ_formal_graph_count_per_job": FORMAL_GRAPH_COUNT,
        "regular_graph_count_per_job": REGULAR_GRAPH_COUNT,
        "route_scaleless_and_P_LSZ_namespaces_strictly_separate": True,
        "tree_or_point_Ward_substitution_forbidden": True,
        "target_known_answer_and_superseded_provenance_forbidden": True,
    }:
        raise Phase3H1H4IntegratedGaugeError("exact audit contract changed")
    execution = _mapping(root["execution_gate"], "execution gate")
    if execution != {
        "start_method": "fork",
        "allowed_worker_counts": [4, 8],
        "default_worker_count": 4,
        "child_thread_count": 1,
        "minimum_MemAvailable_bytes": MIN_AVAILABLE_MEMORY_BYTES,
        "maximum_SwapUsed_bytes": MAX_SWAP_USED_BYTES,
        "promoted_Kira_cache_warmed_in_parent": True,
        "promoted_Kira_cache_read_only_in_workers": True,
        "input_artifacts_read_only": True,
        "conflicting_process_tokens": list(CONFLICT_PROCESS_TOKENS),
    }:
        raise Phase3H1H4IntegratedGaugeError("execution gate changed")
    if root["formal_artifact_contract"] != {
        "artifact_root": "artifacts/phase3-h1-h4-functional-gauge-hard-gate-integrated-production",
        "build_member_count": BUILD_MEMBER_COUNT,
        "build_object_count": BUILD_OBJECT_COUNT,
        "registered_object_count": TOTAL_REGISTERED_OBJECT_COUNT,
        "content_addressed_create_once": True,
        "atomic_complete_temp_hardlink_publish": True,
        "build_manifest_root_last": True,
        "fresh_replay_separate_process_clean_root_last": True,
        "registered_public_replay_zero_write": True,
        "recursive_inventory_exact": True,
        "canonical_json_lf_exact": True,
        "manifest_member_bytes_sha256_and_size_bound": True,
        "strong_root_directory_file_metadata_snapshot": True,
        "build_execution_identity_content_hashed": True,
        "unhashed_formal_metadata_forbidden": True,
    }:
        raise Phase3H1H4IntegratedGaugeError("formal artifact contract changed")
    state = _validate_formal_registry(
        _mapping(root["formal_promotion_registry"], "formal promotion registry")
    )
    all_inputs_ready = (
        all(record["ready"] is True for record in root["stream_inputs"])
        and root["candidate_promotion_input"]["ready"] is True
        and all(record["ready"] is True for record in root["final_candidate_inputs"])
    )
    if state == "DRAFT_INPUT_ROOTS_PENDING":
        if root["status"] != BLOCKED_STATUS or root["claim_boundary"] != _pending_claim():
            raise Phase3H1H4IntegratedGaugeError("blocked claim boundary changed")
    elif not all_inputs_ready:
        raise Phase3H1H4IntegratedGaugeError(
            "formal registration precedes seven input records"
        )
    elif state == "INPUTS_REGISTERED_DISCOVERY_READY":
        if (
            root["status"] != INPUT_READY_STATUS
            or root["claim_boundary"] != _input_ready_claim()
        ):
            raise Phase3H1H4IntegratedGaugeError("input-ready claim boundary changed")
    elif state == "FULLY_REGISTERED":
        if root["status"] != REGISTERED_STATUS or root["claim_boundary"] != _registered_claim():
            raise Phase3H1H4IntegratedGaugeError("registered claim boundary changed")
    elif state == "BUILD_WRITTEN_REPLAY_REGISTERED":
        if (
            root["status"] != BUILD_WRITTEN_STATUS
            or root["claim_boundary"] != _build_written_claim()
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "build-written claim boundary changed"
            )
    elif (
        root["status"] != BUILD_READY_STATUS
        or root["claim_boundary"] != _build_ready_claim()
    ):
        raise Phase3H1H4IntegratedGaugeError("build-ready claim boundary changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = dict(_load_unique_yaml(Path(path), "StageSpec"))
    validate_stage_spec(spec)
    return spec


def _forbidden_string(value: str) -> bool:
    lowered = value.lower()
    return any(fragment in lowered for fragment in FORBIDDEN_PROVENANCE_FRAGMENTS)


def _payload_mentions_forbidden_provenance(value: Any) -> bool:
    if isinstance(value, str):
        return _forbidden_string(value)
    if isinstance(value, list):
        return any(_payload_mentions_forbidden_provenance(item) for item in value)
    if isinstance(value, Mapping):
        for key, item in value.items():
            lowered_key = str(key).lower()
            if any(
                fragment in lowered_key
                for fragment in ("target", "known", "benchmark", "superseded")
            ) and item is not False:
                return True
            if _payload_mentions_forbidden_provenance(item):
                return True
        return False
    return False


def _envelope_binds_forbidden_superseded_root(envelope: Mapping[str, Any]) -> bool:
    return any(
        isinstance(root, str)
        and any(root.startswith(prefix) for prefix in FORBIDDEN_SUPERSEDED_PREFIXES)
        for root in envelope.get("upstream_hashes", [])
    )


def _static_import_guard() -> None:
    _audit_python_source_pin(Path(__file__).resolve(), "production module")


def _runtime_import_guard() -> None:
    bad = sorted(
        name
        for name in sys.modules
        if name.startswith("autobcj_minireplay")
        and any(fragment in name.lower() for fragment in FORBIDDEN_IMPORT_FRAGMENTS)
    )
    if bad:
        raise Phase3H1H4IntegratedGaugeError(f"forbidden target/known module loaded: {bad}")


def _validate_typed_family_payload(
    envelope: Mapping[str, Any], *, family_id: str, expected_root: str,
    source_lineage: str,
) -> str:
    try:
        root = verify_artifact(envelope)
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"{family_id} typed family payload changed: {exc}"
        ) from exc
    if root != expected_root or envelope["artifact_type"] != FAMILY_PAYLOAD_TYPE:
        raise Phase3H1H4IntegratedGaugeError(
            f"{family_id} candidate payload is not the typed family artifact"
        )
    payload = _mapping(envelope["payload"], "typed family candidate payload")
    _exact_keys(
        payload,
        {
            "schema_version",
            "family_id",
            "ordered_profile_ids",
            "source_kind",
            "source_root_sha256",
            "source_candidate_lineage_sha256",
            "ordered_profile_records",
            "ordered_profile_records_sha256",
            "lossless_typed_source_consumed",
            "naked_hash_accepted",
            "external_target_read",
            "known_answer_read",
            "master_integrals_evaluated",
        },
        "typed family candidate payload",
    )
    records = list(
        _sequence(payload["ordered_profile_records"], "typed family profile records")
    )
    expected_profiles = list(FAMILY_PROFILE_ORDER[family_id])
    expected_kind = (
        "registered_rational_candidate_maps"
        if family_id in {"H1", "H2"}
        else "registered_full_functional_profile_triplets"
    )
    source_root = payload["source_root_sha256"]
    required_external_roots = {source_lineage, source_root}
    expected_upstream_count = len(required_external_roots) + 1
    if (
        payload["schema_version"] != 1
        or payload["family_id"] != family_id
        or payload["ordered_profile_ids"] != expected_profiles
        or payload["source_kind"] != expected_kind
        or not _is_hash(source_root)
        or payload["source_candidate_lineage_sha256"] != source_lineage
        or [record.get("profile_id") for record in records] != expected_profiles
        or payload["ordered_profile_records_sha256"] != canonical_json_hash(records)
        or payload["lossless_typed_source_consumed"] is not True
        or payload["naked_hash_accepted"] is not False
        or payload["external_target_read"] is not False
        or payload["known_answer_read"] is not False
        or payload["master_integrals_evaluated"] is not False
        or len(envelope["upstream_hashes"]) != expected_upstream_count
        or not required_external_roots.issubset(envelope["upstream_hashes"])
        or _payload_mentions_forbidden_provenance(payload)
        or _envelope_binds_forbidden_superseded_root(envelope)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"{family_id} typed family payload identity or proof boundary changed"
        )
    return root


def validate_final_candidate(
    envelope: Mapping[str, Any], *, family_id: str, synthetic_allowed: bool = False,
    candidate_payload_envelope: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    try:
        root = verify_artifact(envelope)
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(f"{family_id} candidate envelope changed: {exc}") from exc
    if envelope["artifact_type"] != FINAL_CANDIDATE_TYPE:
        raise Phase3H1H4IntegratedGaugeError("final candidate artifact type changed")
    payload = _mapping(envelope["payload"], "final candidate payload")
    _exact_keys(
        payload,
        {
            "schema_version",
            "family_id",
            "producer_stage_id",
            "producer_status",
            "source_producer_stage_id",
            "source_producer_status",
            "synthetic_only",
            "registered_final_exact_candidate",
            "source_candidate_lineage_sha256",
            "candidate_payload_sha256",
            "target_or_known_answer_read_before_freeze",
            "superseded_lineage_consumed",
            "tree_or_point_Ward_used_as_functional_proof",
            "external_target_read",
        },
        "final candidate payload",
    )
    source_producer_pair = (
        payload["source_producer_stage_id"],
        payload["source_producer_status"],
    )
    if (
        payload["schema_version"] != 1
        or payload["family_id"] != family_id
        or payload["producer_stage_id"] != PROMOTION_STAGE_ID
        or payload["producer_status"] != PROMOTION_STATUS
        or not isinstance(payload["source_producer_stage_id"], str)
        or not payload["source_producer_stage_id"]
        or not isinstance(payload["source_producer_status"], str)
        or not payload["source_producer_status"]
        or type(payload["synthetic_only"]) is not bool
        or (payload["synthetic_only"] and not synthetic_allowed)
        or payload["registered_final_exact_candidate"] is not True
        or payload["target_or_known_answer_read_before_freeze"] is not False
        or payload["superseded_lineage_consumed"] is not False
        or payload["tree_or_point_Ward_used_as_functional_proof"] is not False
        or payload["external_target_read"] is not False
        or (
            payload["synthetic_only"] is False
            and source_producer_pair not in FINAL_CANDIDATE_PRODUCERS[family_id]
        )
    ):
        raise Phase3H1H4IntegratedGaugeError("final candidate identity or proof boundary changed")
    lineage = _require_hash(
        payload["source_candidate_lineage_sha256"], "source candidate lineage"
    )
    candidate_payload = _require_hash(payload["candidate_payload_sha256"], "candidate payload")
    if lineage not in envelope["upstream_hashes"]:
        raise Phase3H1H4IntegratedGaugeError("final candidate does not bind its source lineage")
    if candidate_payload not in envelope["upstream_hashes"]:
        raise Phase3H1H4IntegratedGaugeError(
            "final candidate does not bind its typed family payload"
        )
    if len(envelope["upstream_hashes"]) != 2 or candidate_payload_envelope is None:
        raise Phase3H1H4IntegratedGaugeError(
            "final candidate requires lineage plus an opened typed family payload"
        )
    _validate_typed_family_payload(
        candidate_payload_envelope,
        family_id=family_id,
        expected_root=candidate_payload,
        source_lineage=lineage,
    )
    if _payload_mentions_forbidden_provenance(payload) or _envelope_binds_forbidden_superseded_root(
        envelope
    ):
        raise Phase3H1H4IntegratedGaugeError("target/known/superseded provenance is forbidden")
    return {
        "family_id": family_id,
        "artifact_sha256": root,
        "source_candidate_lineage_sha256": lineage,
        "candidate_payload_sha256": candidate_payload,
    }


def _canonical_promotion_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(artifact) + b"\n"


def _strict_promotion_tree_entries(root: Path) -> dict[str, str]:
    if not root.exists() and not root.is_symlink():
        raise Phase3H1H4IntegratedGaugeError("candidate promotion root is absent")
    root_stat = root.lstat()
    if stat_module.S_ISLNK(root_stat.st_mode) or not stat_module.S_ISDIR(root_stat.st_mode):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion root must be a real directory"
        )
    entries = {".": "directory"}
    for current, directory_names, file_names in os.walk(root, followlinks=False):
        current_path = Path(current)
        for name in sorted([*directory_names, *file_names]):
            path = current_path / name
            logical = path.relative_to(root).as_posix()
            mode = path.lstat().st_mode
            if stat_module.S_ISLNK(mode):
                raise Phase3H1H4IntegratedGaugeError(
                    f"candidate promotion symlink is forbidden: {logical}"
                )
            if stat_module.S_ISDIR(mode):
                entries[logical] = "directory"
            elif stat_module.S_ISREG(mode):
                entries[logical] = "file"
            else:
                raise Phase3H1H4IntegratedGaugeError(
                    f"candidate promotion non-regular entry is forbidden: {logical}"
                )
    return entries


def _validate_promotion_internal_graph(
    members: Mapping[str, Mapping[str, Any]],
    *,
    manifest_payload: Mapping[str, Any],
    promotion_registry: Mapping[str, Any],
    graph_assembly_root: str,
) -> dict[str, Any]:
    """Independently verify the promotion's binding and H3/H4 lineage DAG."""

    bindings: dict[str, Mapping[str, Any]] = {}
    lineage_members: list[Mapping[str, Any]] = []
    for artifact in members.values():
        if artifact["artifact_type"] == PROMOTION_INPUT_BINDING_TYPE:
            payload = _mapping(artifact["payload"], "promotion input binding payload")
            input_id = payload.get("input_id")
            if input_id not in {"H1_H2", "H3_H4"} or input_id in bindings:
                raise Phase3H1H4IntegratedGaugeError(
                    "candidate promotion input binding coverage changed"
                )
            bindings[str(input_id)] = artifact
        elif artifact["artifact_type"] == PROMOTION_H3_H4_LINEAGE_TYPE:
            lineage_members.append(artifact)
    if set(bindings) != {"H1_H2", "H3_H4"} or len(lineage_members) != 1:
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion binding or lineage cardinality changed"
        )

    h1 = bindings["H1_H2"]
    h1_payload = _exact_keys(
        h1["payload"],
        {
            "schema_version",
            "input_id",
            "producer_stage_id",
            "producer_status",
            "candidate_maps_sha256",
            "clean_sha256",
            "build_execution_identity_sha256",
            "replay_execution_attestation_sha256",
            "shared_complete_strong_tree_sha256",
            "attestation_complete_strong_tree_sha256",
            "attestation_closure_sha256",
            "attestation_closure_root_semantics",
            "R2_typed_identity_attestation_closure_reverified",
            "R2_public_two_tree_zero_write_reverified",
            "typed_envelopes_reverified",
            "naked_hash_accepted",
            "synthetic_protocol_fixture",
            "external_target_read",
        },
        "H1/H2 promotion input binding",
    )
    h1_pair = (
        h1_payload["producer_stage_id"],
        h1_payload["producer_status"],
    )
    h1_candidate_maps = _require_hash(
        h1_payload["candidate_maps_sha256"], "H1/H2 candidate maps"
    )
    h1_clean = _require_hash(h1_payload["clean_sha256"], "H1/H2 clean")
    h1_build_identity = _require_hash(
        h1_payload["build_execution_identity_sha256"],
        "H1/H2 R2 build execution identity",
    )
    h1_replay_attestation = _require_hash(
        h1_payload["replay_execution_attestation_sha256"],
        "H1/H2 R2 replay execution attestation",
    )
    h1_shared_tree = _require_hash(
        h1_payload["shared_complete_strong_tree_sha256"],
        "H1/H2 R2 shared strong tree",
    )
    h1_attestation_tree = _require_hash(
        h1_payload["attestation_complete_strong_tree_sha256"],
        "H1/H2 R2 attestation strong tree",
    )
    h1_attestation_closure = _require_hash(
        h1_payload["attestation_closure_sha256"],
        "H1/H2 R2 typed attestation closure",
    )
    h1_direct_roots = {
        h1_candidate_maps,
        h1_clean,
        h1_build_identity,
        h1_replay_attestation,
        h1_attestation_closure,
    }
    if (
        h1_payload["schema_version"] != 2
        or h1_pair
        != (
            "5pt-phase3-h1-h2-cached-rational-function-formal-successor-r2-v1",
            "CACHED_FORMAL_SUCCESSOR_R2_PUBLIC_ZERO_WRITE_READY",
        )
        or len(h1_direct_roots) != 5
        or h1["upstream_hashes"] != sorted(h1_direct_roots)
        or h1_payload["attestation_closure_root_semantics"]
        != PROMOTION_H1_ATTESTATION_CLOSURE_ROOT_SEMANTICS
        or h1_payload["R2_typed_identity_attestation_closure_reverified"]
        is not True
        or h1_payload["R2_public_two_tree_zero_write_reverified"] is not True
        or h1_payload["typed_envelopes_reverified"] is not True
        or h1_payload["naked_hash_accepted"] is not False
        or h1_payload["synthetic_protocol_fixture"] is not False
        or h1_payload["external_target_read"] is not False
        or _payload_mentions_forbidden_provenance(h1_payload)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "H1/H2 promotion input binding changed"
        )

    h3 = bindings["H3_H4"]
    h3_payload = _exact_keys(
        h3["payload"],
        {
            "schema_version",
            "input_id",
            "producer_stage_id",
            "producer_status",
            "manifest_sha256",
            "clean_sha256",
            "typed_member_count",
            "typed_envelopes_reverified",
            "naked_hash_accepted",
            "external_target_read",
        },
        "H3/H4 promotion input binding",
    )
    h3_pair = (
        h3_payload["producer_stage_id"],
        h3_payload["producer_status"],
    )
    h3_manifest = _require_hash(
        h3_payload["manifest_sha256"], "H3/H4 source manifest"
    )
    h3_clean = _require_hash(h3_payload["clean_sha256"], "H3/H4 source clean")
    if (
        h3_payload["schema_version"] != 1
        or h3_pair
        != (
            "5pt-phase3-h3-h4-full-functional-522-source-mi-stream-v1",
            "PHASE3_H3_H4_FULL_FUNCTIONAL_522_STREAM_REGISTERED",
        )
        or h3["upstream_hashes"] != sorted({h3_manifest, h3_clean})
        or type(h3_payload["typed_member_count"]) is not int
        or h3_payload["typed_member_count"] < 12
        or h3_payload["typed_envelopes_reverified"] is not True
        or h3_payload["naked_hash_accepted"] is not False
        or h3_payload["external_target_read"] is not False
        or _payload_mentions_forbidden_provenance(h3_payload)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "H3/H4 promotion input binding changed"
        )

    lineage = lineage_members[0]
    lineage_payload = _exact_keys(
        lineage["payload"],
        {
            "schema_version",
            "families",
            "parity_sheets",
            "functional_gauge_replacement_authorized",
            "affine_u_graph_source_ready",
            "regular_graph_ids_sha256",
            "P_LSZ_formal_graph_ids_sha256",
            "scientific_full_candidate_lineage",
            "graph_assembly_content_sha256",
            "source_manifest_sha256",
            "source_clean_sha256",
            "ordered_profile_triplets",
            "ordered_profile_triplets_sha256",
            "external_target_read",
            "master_integrals_evaluated",
        },
        "H3/H4 promotion lineage",
    )
    triplets = list(
        _sequence(
            lineage_payload["ordered_profile_triplets"],
            "H3/H4 promotion lineage triplets",
        )
    )
    expected_profiles = [
        *FAMILY_PROFILE_ORDER["H3"],
        *FAMILY_PROFILE_ORDER["H4"],
    ]
    typed_roots: list[str] = []
    if len(triplets) == 4:
        for profile, raw_triplet in zip(expected_profiles, triplets, strict=True):
            triplet = _exact_keys(
                raw_triplet,
                {"profile_id", "source_sha256", "MI_sha256", "validation_sha256"},
                f"H3/H4 lineage triplet {profile}",
            )
            if triplet["profile_id"] != profile:
                raise Phase3H1H4IntegratedGaugeError(
                    "H3/H4 lineage profile order changed"
                )
            typed_roots.extend(
                _require_hash(triplet[key], f"{profile} {key}")
                for key in ("source_sha256", "MI_sha256", "validation_sha256")
            )
    if (
        len(triplets) != 4
        or len(set(typed_roots)) != 12
        or lineage["content_hash"] != manifest_payload["H3_H4_lineage_sha256"]
        or lineage["content_hash"]
        != promotion_registry["H3_H4_lineage_sha256"]
        or lineage["upstream_hashes"]
        != sorted({h3["content_hash"], *typed_roots})
        or lineage_payload["schema_version"] != 1
        or lineage_payload["families"] != ["H3", "H4"]
        or lineage_payload["parity_sheets"] != ["positive", "parity_swap"]
        or lineage_payload["functional_gauge_replacement_authorized"] is not True
        or lineage_payload["affine_u_graph_source_ready"] is not True
        or lineage_payload["regular_graph_ids_sha256"]
        != H3_H4_stream.REGULAR_GRAPH_IDS_SHA256
        or lineage_payload["P_LSZ_formal_graph_ids_sha256"]
        != H3_H4_stream.FORMAL_GRAPH_IDS_SHA256
        or lineage_payload["scientific_full_candidate_lineage"] is not True
        or lineage_payload["graph_assembly_content_sha256"]
        != _require_hash(graph_assembly_root, "promotion graph assembly root")
        or lineage_payload["source_manifest_sha256"] != h3_manifest
        or lineage_payload["source_clean_sha256"] != h3_clean
        or lineage_payload["ordered_profile_triplets_sha256"]
        != canonical_json_hash(triplets)
        or lineage_payload["external_target_read"] is not False
        or lineage_payload["master_integrals_evaluated"] is not False
        or _payload_mentions_forbidden_provenance(lineage_payload)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "H3/H4 promotion lineage DAG changed"
        )
    return {
        "H1_H2_binding": h1["content_hash"],
        "H1_H2_source": h1_candidate_maps,
        "H1_H2_build_identity": h1_build_identity,
        "H1_H2_replay_attestation": h1_replay_attestation,
        "H1_H2_attestation_closure": h1_attestation_closure,
        "H1_H2_shared_strong_tree": h1_shared_tree,
        "H1_H2_attestation_strong_tree": h1_attestation_tree,
        "H3_H4_binding": h3["content_hash"],
        "H3_H4_source": h3_manifest,
        "H3_H4_lineage": lineage["content_hash"],
        "H3_H4_triplets": triplets,
    }


def _audit_registered_candidate_promotion(
    spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Revalidate the registered 13-object promotion before consuming candidates."""

    record = spec["candidate_promotion_input"]
    if record["ready"] is not True:
        raise Phase3H1H4IntegratedGaugeError(
            "registered candidate promotion bundle is missing"
        )
    spec_path = _workspace_path(
        record["producer_stage_spec_path"], "candidate promotion StageSpec"
    )
    promotion_stage, promotion_spec, promotion_raw, promotion_science = (
        _load_validated_promotion_stage_spec(spec_path)
    )
    promotion_registry = _mapping(
        promotion_spec.get("formal_registry"), "candidate promotion formal registry"
    )
    if (
        promotion_raw != record["producer_stage_spec_raw_sha256"]
        or promotion_science
        != record["producer_stage_spec_scientific_sha256"]
        or promotion_spec.get("stage_id") != PROMOTION_STAGE_ID
        or promotion_spec.get("status") != PROMOTION_STATUS
        or promotion_registry.get("state") != "REGISTERED_PUBLIC_ZERO_WRITE"
        or promotion_registry.get("build_authorized") is not False
        or promotion_registry.get("fresh_replay_authorized") is not False
        or promotion_registry.get("public_replay_authorized") is not True
        or promotion_registry.get("manifest_sha256") != record["manifest_sha256"]
        or promotion_registry.get("clean_sha256") != record["clean_sha256"]
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "live candidate promotion is not public-zero-write registered"
        )
    artifact_root = _workspace_path(
        record["artifact_root"], "candidate promotion artifact root"
    )
    lexical_root = (ROOT / record["artifact_root"]).absolute()
    if (
        record["artifact_root"] != PROMOTION_ARTIFACT_ROOT
        or artifact_root != lexical_root
        or lexical_root.is_symlink()
        or promotion_spec["formal_protocol"]["artifact_root"]
        != record["artifact_root"]
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion artifact root is noncanonical or traverses a symlink"
        )
    try:
        producer_replay = promotion_stage.public_zero_write_replay(
            spec_path=spec_path,
            output_root=artifact_root,
        )
    except Exception as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"candidate promotion own public replay failed: {exc}"
        ) from exc
    if (
        producer_replay.get("status") != PROMOTION_STATUS
        or producer_replay.get("candidate_roots")
        != promotion_registry.get("candidate_roots")
        or producer_replay.get("manifest_sha256") != record["manifest_sha256"]
        or producer_replay.get("clean_sha256") != record["clean_sha256"]
        or producer_replay.get("object_count") != PROMOTION_OBJECT_COUNT
        or producer_replay.get("registered_public_replay_zero_write") is not True
        or producer_replay.get("persistent_write_count") != 0
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion own public replay result changed"
        )
    manifest_path = _workspace_path(record["manifest_path"], "promotion manifest")
    clean_path = _workspace_path(record["clean_path"], "promotion clean")
    manifest_raw = manifest_path.read_bytes()
    manifest = read_artifact(
        manifest_path, expected_content_hash=record["manifest_sha256"]
    )
    if manifest_raw != _canonical_promotion_bytes(manifest):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion manifest is not canonical JSON+LF"
        )
    payload = _exact_keys(
        manifest["payload"],
        {
            "schema_version",
            "stage_id",
            "member_count",
            "member_inventory",
            "member_inventory_sha256",
            "family_order",
            "ordered_candidate_roots",
            "ordered_family_payload_roots",
            "H3_H4_lineage_sha256",
            "manifest_root_last",
            "external_target_read",
            "scientific_full_numerator_certificate",
        },
        "candidate promotion manifest payload",
    )
    inventory = list(
        _sequence(payload["member_inventory"], "candidate promotion inventory")
    )
    candidate_roots = list(
        _sequence(payload["ordered_candidate_roots"], "ordered candidate roots")
    )
    family_payload_roots = list(
        _sequence(
            payload["ordered_family_payload_roots"], "ordered family payload roots"
        )
    )
    if (
        manifest["artifact_type"] != PROMOTION_MANIFEST_TYPE
        or manifest["spec_hash"]
        != record["producer_stage_spec_scientific_sha256"]
        or payload["schema_version"] != 1
        or payload["stage_id"] != PROMOTION_STAGE_ID
        or payload["member_count"] != PROMOTION_MEMBER_COUNT
        or len(inventory) != PROMOTION_MEMBER_COUNT
        or payload["member_inventory_sha256"] != canonical_json_hash(inventory)
        or payload["family_order"] != list(FAMILY_ORDER)
        or len(candidate_roots) != 4
        or manifest["upstream_hashes"] != sorted(candidate_roots)
        or len(family_payload_roots) != len(set(family_payload_roots))
        or len(family_payload_roots) != 4
        or not _is_hash(payload["H3_H4_lineage_sha256"])
        or payload["manifest_root_last"] is not True
        or payload["external_target_read"] is not False
        or payload["scientific_full_numerator_certificate"] is not False
        or promotion_registry["H3_H4_lineage_sha256"]
        != payload["H3_H4_lineage_sha256"]
        or _payload_mentions_forbidden_provenance(manifest)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion manifest contract changed"
        )
    # The unusual chained comparison above is deliberately avoided below for
    # payload roots; require pairwise distinctness explicitly.
    if len(set(candidate_roots)) != 4 or len(set(family_payload_roots)) != 4:
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion family roots are not pairwise distinct"
        )
    members: dict[str, Mapping[str, Any]] = {}
    expected_files = {manifest_path.relative_to(artifact_root).as_posix()}
    inventory_paths: list[str] = []
    inventory_hashes: list[str] = []
    for ordinal, raw_inventory in enumerate(inventory):
        item = _exact_keys(
            raw_inventory,
            {
                "relative_path",
                "artifact_type",
                "content_hash",
                "file_sha256",
                "size_bytes",
            },
            f"promotion inventory item {ordinal}",
        )
        logical = str(item["relative_path"])
        pure = PurePosixPath(logical)
        if (
            pure.is_absolute()
            or pure.as_posix() != logical
            or ".." in pure.parts
            or len(pure.parts) != 2
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "candidate promotion inventory path is unsafe"
            )
        content_root = _require_hash(item["content_hash"], "promotion member root")
        if pure.parts != (item["artifact_type"], f"{content_root}.json"):
            raise Phase3H1H4IntegratedGaugeError(
                "candidate promotion member path is not content-addressed"
            )
        path = artifact_root / pure
        raw = path.read_bytes()
        if (
            len(raw) != item["size_bytes"]
            or sha256(raw).hexdigest() != item["file_sha256"]
        ):
            raise Phase3H1H4IntegratedGaugeError(
                f"candidate promotion member byte inventory changed: {logical}"
            )
        artifact = read_artifact(path, expected_content_hash=content_root)
        if raw != _canonical_promotion_bytes(artifact):
            raise Phase3H1H4IntegratedGaugeError(
                f"candidate promotion member is not canonical JSON+LF: {logical}"
            )
        if (
            artifact["artifact_type"] != item["artifact_type"]
            or artifact["spec_hash"] != manifest["spec_hash"]
            or "metadata" in artifact
            or _payload_mentions_forbidden_provenance(artifact)
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "candidate promotion inventory artifact type changed"
            )
        members[logical] = artifact
        inventory_paths.append(logical)
        inventory_hashes.append(content_root)
        expected_files.add(logical)
    if (
        inventory_paths != sorted(inventory_paths)
        or len(set(inventory_paths)) != PROMOTION_MEMBER_COUNT
        or len(set(inventory_hashes)) != PROMOTION_MEMBER_COUNT
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion inventory order or uniqueness changed"
        )
    clean_raw = clean_path.read_bytes()
    clean = read_artifact(clean_path, expected_content_hash=record["clean_sha256"])
    if clean_raw != _canonical_promotion_bytes(clean):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion clean is not canonical JSON+LF"
        )
    clean_payload = _exact_keys(
        clean["payload"],
        {
            "schema_version",
            "stage_id",
            "manifest_sha256",
            "stored_manifest_file_sha256",
            "ordered_candidate_roots",
            "build_process_identity",
            "replay_process_identity",
            "fresh_typed_source_revalidation_equal",
            "prefix_unchanged_before_clean_append",
            "different_process_fresh_replay",
            "clean_terminal_root_last",
            "external_target_read",
            "scientific_full_numerator_certificate",
            "clean_evidence_sha256",
        },
        "candidate promotion clean payload",
    )
    clean_core = {
        key: value
        for key, value in clean_payload.items()
        if key != "clean_evidence_sha256"
    }
    manifest_metadata = _exact_keys(
        manifest.get("metadata"),
        {"build_process_identity"},
        "promotion manifest metadata",
    )
    build_identity = _exact_keys(
        clean_payload["build_process_identity"],
        {"pid", "boot_id", "process_start_ticks"},
        "promotion build process identity",
    )
    replay_identity = _exact_keys(
        clean_payload["replay_process_identity"],
        {"pid", "boot_id", "process_start_ticks"},
        "promotion replay process identity",
    )
    if (
        clean["artifact_type"] != PROMOTION_CLEAN_TYPE
        or "metadata" in clean
        or clean["spec_hash"] != manifest["spec_hash"]
        or clean["upstream_hashes"] != [manifest["content_hash"]]
        or clean_payload.get("schema_version") != 1
        or clean_payload.get("stage_id") != PROMOTION_STAGE_ID
        or clean_payload.get("manifest_sha256") != manifest["content_hash"]
        or clean_payload.get("stored_manifest_file_sha256")
        != sha256(manifest_raw).hexdigest()
        or clean_payload.get("ordered_candidate_roots") != candidate_roots
        or dict(build_identity) != manifest_metadata.get("build_process_identity")
        or dict(build_identity) == dict(replay_identity)
        or any(
            type(identity["pid"]) is not int
            or identity["pid"] <= 0
            or not isinstance(identity["boot_id"], str)
            or not identity["boot_id"]
            or type(identity["process_start_ticks"]) is not int
            or identity["process_start_ticks"] < 0
            for identity in (build_identity, replay_identity)
        )
        or clean_payload.get("fresh_typed_source_revalidation_equal") is not True
        or clean_payload.get("different_process_fresh_replay") is not True
        or clean_payload.get("prefix_unchanged_before_clean_append") is not True
        or clean_payload.get("clean_terminal_root_last") is not True
        or clean_payload.get("external_target_read") is not False
        or clean_payload.get("scientific_full_numerator_certificate") is not False
        or clean_payload.get("clean_evidence_sha256") != canonical_json_hash(clean_core)
        or _payload_mentions_forbidden_provenance(clean)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion process-bound clean changed"
        )
    expected_files.add(clean_path.relative_to(artifact_root).as_posix())
    entries = _strict_promotion_tree_entries(artifact_root)
    expected_directories: set[str] = set()
    for logical in expected_files:
        parts = PurePosixPath(logical).parts[:-1]
        for depth in range(1, len(parts) + 1):
            expected_directories.add(PurePosixPath(*parts[:depth]).as_posix())
    expected_entries = {".", *expected_directories, *expected_files}
    if set(entries) != expected_entries or sum(
        entry_type == "file" for entry_type in entries.values()
    ) != PROMOTION_OBJECT_COUNT:
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion tree is not the exact 13-object inventory"
        )
    manifest_mtime = manifest_path.stat().st_mtime_ns
    if any((artifact_root / path).stat().st_mtime_ns > manifest_mtime for path in inventory_paths):
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion manifest is not root-last"
        )
    if clean_path.stat().st_mtime_ns < manifest_mtime:
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion clean is not terminal"
        )
    internal_graph = _validate_promotion_internal_graph(
        members,
        manifest_payload=payload,
        promotion_registry=promotion_registry,
        graph_assembly_root=promotion_spec["family_contract"][
            "graph_assembly_content_sha256"
        ],
    )
    by_root = {artifact["content_hash"]: artifact for artifact in members.values()}
    candidates: list[Mapping[str, Any]] = []
    typed_payloads: list[Mapping[str, Any]] = []
    for family, candidate_root, typed_root, input_record in zip(
        FAMILY_ORDER,
        candidate_roots,
        family_payload_roots,
        spec["final_candidate_inputs"],
        strict=True,
    ):
        candidate = by_root.get(candidate_root)
        typed = by_root.get(typed_root)
        if candidate is None or typed is None:
            raise Phase3H1H4IntegratedGaugeError(
                "promotion manifest omitted candidate or typed payload"
            )
        if (
            input_record["artifact_sha256"] != candidate_root
            or input_record["candidate_payload_sha256"] != typed_root
            or _workspace_path(input_record["artifact_path"], "candidate input")
            != artifact_root / FINAL_CANDIDATE_TYPE / f"{candidate_root}.json"
            or _workspace_path(input_record["candidate_payload_path"], "payload input")
            != artifact_root / FAMILY_PAYLOAD_TYPE / f"{typed_root}.json"
            or promotion_registry["candidate_roots"].get(family) != candidate_root
        ):
            raise Phase3H1H4IntegratedGaugeError(
                f"registered promotion family roots changed: {family}"
            )
        validate_final_candidate(
            candidate,
            family_id=family,
            synthetic_allowed=False,
            candidate_payload_envelope=typed,
        )
        if family in {"H1", "H2"}:
            expected_lineage = internal_graph["H1_H2_source"]
            expected_source = internal_graph["H1_H2_source"]
            expected_binding = internal_graph["H1_H2_binding"]
        else:
            expected_lineage = internal_graph["H3_H4_lineage"]
            expected_source = internal_graph["H3_H4_source"]
            expected_binding = internal_graph["H3_H4_binding"]
        expected_records = None
        if family == "H3":
            expected_records = internal_graph["H3_H4_triplets"][:2]
        elif family == "H4":
            expected_records = internal_graph["H3_H4_triplets"][2:]
        if (
            candidate["payload"]["source_candidate_lineage_sha256"]
            != expected_lineage
            or typed["payload"]["source_root_sha256"] != expected_source
            or typed["upstream_hashes"]
            != sorted({expected_binding, expected_lineage, expected_source})
            or (
                expected_records is not None
                and typed["payload"]["ordered_profile_records"]
                != expected_records
            )
        ):
            raise Phase3H1H4IntegratedGaugeError(
                f"registered promotion internal family DAG changed: {family}"
            )
        candidates.append(candidate)
        typed_payloads.append(typed)
    type_counts: dict[str, int] = {}
    for artifact in members.values():
        type_counts[artifact["artifact_type"]] = type_counts.get(artifact["artifact_type"], 0) + 1
    if type_counts != {
        PROMOTION_INPUT_BINDING_TYPE: 2,
        PROMOTION_H3_H4_LINEAGE_TYPE: 1,
        FAMILY_PAYLOAD_TYPE: 4,
        FINAL_CANDIDATE_TYPE: 4,
    }:
        raise Phase3H1H4IntegratedGaugeError(
            "candidate promotion typed member counts changed"
        )
    return {
        "candidates": candidates,
        "typed_payloads": typed_payloads,
        "manifest": manifest,
        "clean": clean,
        "manifest_file_sha256": sha256(manifest_raw).hexdigest(),
        "manifest_size_bytes": len(manifest_raw),
        "clean_file_sha256": sha256(clean_raw).hexdigest(),
        "clean_size_bytes": len(clean_raw),
        "paths": [spec_path, *(artifact_root / path for path in expected_files)],
    }


def _stream_module(stream_id: str):
    if stream_id == "H1_H2":
        return H1_H2_stream
    if stream_id == "H3_H4":
        return H3_H4_stream
    raise Phase3H1H4IntegratedGaugeError(f"unknown stream id: {stream_id}")


_STREAM_ENVELOPE_KEYS = {
    "schema_version",
    "artifact_type",
    "spec_hash",
    "payload",
    "upstream_hashes",
    "content_hash",
}


def _canonical_stream_bytes(artifact: Mapping[str, Any]) -> bytes:
    """Canonical bytes accepted from a gauge producer (no unhashed metadata)."""

    _exact_keys(artifact, _STREAM_ENVELOPE_KEYS, "stream artifact envelope")
    try:
        verify_artifact(artifact)
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"stream artifact envelope changed: {exc}"
        ) from exc
    return canonical_json_bytes(artifact) + b"\n"


def _capture_stream_public_process_identity(module: Any) -> dict[str, Any]:
    """Capture this consumer process using the selected producer entry binding."""

    pid = os.getpid()
    try:
        raw_stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        close = raw_stat.rfind(")")
        if close < 0:
            raise ValueError("missing /proc stat terminator")
        start_ticks = int(raw_stat[close + 2 :].split()[19])
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="ascii"
        ).strip()
        cmdline_raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        argv = [
            os.fsdecode(value)
            for value in cmdline_raw.rstrip(b"\0").split(b"\0")
            if value
        ]
        executable = Path(f"/proc/{pid}/exe").resolve(strict=True)
        module_path = (ROOT / module.MODULE_SOURCE_RELATIVE).resolve(strict=True)
        cli_path = (ROOT / module.CLI_SOURCE_RELATIVE).resolve(strict=True)
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"cannot capture stream public process identity: {exc}"
        ) from exc
    core = {
        "pid": pid,
        "boot_id": boot_id,
        "process_start_ticks": start_ticks,
        "proc_cmdline_raw_hex": cmdline_raw.hex(),
        "proc_cmdline_raw_sha256": sha256(cmdline_raw).hexdigest(),
        "proc_cmdline_argv": argv,
        "python_executable_path": executable.as_posix(),
        "python_executable_file_sha256": _raw_sha256(executable),
        "module_entry_path": module.MODULE_SOURCE_RELATIVE,
        "module_entry_file_sha256": _raw_sha256(module_path),
        "cli_entry_path": module.CLI_SOURCE_RELATIVE,
        "cli_entry_file_sha256": _raw_sha256(cli_path),
    }
    if not boot_id or start_ticks <= 0 or not cmdline_raw or not argv:
        raise Phase3H1H4IntegratedGaugeError(
            "stream public process identity is incomplete"
        )
    return {**core, "identity_evidence_sha256": canonical_json_hash(core)}


def _validate_stream_process_identity(
    value: Any,
    *,
    module: Any,
    label: str,
    require_current_process: bool = False,
) -> dict[str, Any]:
    expected = {
        "pid",
        "boot_id",
        "process_start_ticks",
        "proc_cmdline_raw_hex",
        "proc_cmdline_raw_sha256",
        "proc_cmdline_argv",
        "python_executable_path",
        "python_executable_file_sha256",
        "module_entry_path",
        "module_entry_file_sha256",
        "cli_entry_path",
        "cli_entry_file_sha256",
        "identity_evidence_sha256",
    }
    record = dict(_exact_keys(value, expected, label))
    try:
        raw_cmdline = bytes.fromhex(record["proc_cmdline_raw_hex"])
    except (TypeError, ValueError) as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} command line is not exact raw hex"
        ) from exc
    decoded = [
        os.fsdecode(item)
        for item in raw_cmdline.rstrip(b"\0").split(b"\0")
        if item
    ]
    executable = Path(str(record["python_executable_path"]))
    try:
        executable_stat = executable.lstat()
    except OSError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} Python executable is unavailable: {exc}"
        ) from exc
    core = {
        key: item for key, item in record.items() if key != "identity_evidence_sha256"
    }
    if (
        type(record["pid"]) is not int
        or record["pid"] <= 0
        or not isinstance(record["boot_id"], str)
        or not record["boot_id"]
        or type(record["process_start_ticks"]) is not int
        or record["process_start_ticks"] <= 0
        or not raw_cmdline
        or sha256(raw_cmdline).hexdigest() != record["proc_cmdline_raw_sha256"]
        or decoded != record["proc_cmdline_argv"]
        or not executable.is_absolute()
        or stat_module.S_ISLNK(executable_stat.st_mode)
        or not stat_module.S_ISREG(executable_stat.st_mode)
        or _raw_sha256(executable) != record["python_executable_file_sha256"]
        or record["module_entry_path"] != module.MODULE_SOURCE_RELATIVE
        or record["module_entry_file_sha256"]
        != _raw_sha256(ROOT / module.MODULE_SOURCE_RELATIVE)
        or record["cli_entry_path"] != module.CLI_SOURCE_RELATIVE
        or record["cli_entry_file_sha256"]
        != _raw_sha256(ROOT / module.CLI_SOURCE_RELATIVE)
        or record["identity_evidence_sha256"] != canonical_json_hash(core)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} is not an exact kernel/process/entry identity"
        )
    if (
        require_current_process
        and record != _capture_stream_public_process_identity(module)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} does not describe the real public verifier process"
        )
    return record


def _stream_kernel_process_key(identity: Mapping[str, Any]) -> tuple[str, int, int]:
    return (
        str(identity["boot_id"]),
        int(identity["pid"]),
        int(identity["process_start_ticks"]),
    )


def _stream_entry_content_key(identity: Mapping[str, Any]) -> tuple[str, str, str]:
    return (
        str(identity["python_executable_file_sha256"]),
        str(identity["module_entry_file_sha256"]),
        str(identity["cli_entry_file_sha256"]),
    )


def _audit_stream_strong_tree(
    *,
    stream_id: str,
    artifact_root: Path,
    artifacts: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any],
) -> dict[str, tuple[Any, ...]]:
    """Independently bind the exact 23-object producer tree and its metadata."""

    if (
        artifact_root.is_symlink()
        or artifact_root.resolve(strict=True) != artifact_root.absolute()
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} formal root is noncanonical or traverses a symlink"
        )
    ordered = [*artifacts, manifest, clean]
    expected_bytes = {
        f"{artifact['artifact_type']}/{artifact['content_hash']}.json": (
            _canonical_stream_bytes(artifact)
        )
        for artifact in ordered
    }
    if len(expected_bytes) != 23:
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} formal tree is not 23 distinct content-addressed objects"
        )
    expected_directories = {
        PurePosixPath(logical).parts[0] for logical in expected_bytes
    }
    strong = _strong_tree_snapshot(artifact_root)
    if set(strong) != {".", *expected_directories, *expected_bytes}:
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} strong tree inventory is not exact object 1..23"
        )
    for logical in [".", *sorted(expected_directories)]:
        record = strong[logical]
        if record[0] != "directory" or record[1] != 0o755:
            raise Phase3H1H4IntegratedGaugeError(
                f"{stream_id} formal directory metadata changed: {logical}"
            )
    for logical, raw in expected_bytes.items():
        record = strong[logical]
        if (
            record[0] != "file"
            or record[1] != 0o644
            or record[4] != 1
            or record[7] != len(raw)
            or record[-1] != sha256(raw).hexdigest()
            or (artifact_root / logical).read_bytes() != raw
        ):
            raise Phase3H1H4IntegratedGaugeError(
                f"{stream_id} formal member bytes/metadata changed: {logical}"
            )
    manifest_logical = (
        f"{manifest['artifact_type']}/{manifest['content_hash']}.json"
    )
    clean_logical = f"{clean['artifact_type']}/{clean['content_hash']}.json"
    manifest_mtime = strong[manifest_logical][8]
    if any(
        strong[
            f"{artifact['artifact_type']}/{artifact['content_hash']}.json"
        ][8]
        > manifest_mtime
        for artifact in artifacts
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} manifest is not object 22/root-last"
        )
    if strong[clean_logical][8] < manifest_mtime:
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} clean replay is not object 23/terminal-root-last"
        )
    return strong


def audit_stream_bundle(
    *,
    stream_id: str,
    job_envelopes: Sequence[Mapping[str, Any]],
    build_execution_identity: Mapping[str, Any],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any],
    artifact_root: str | Path,
    synthetic_allowed: bool = False,
) -> dict[str, Any]:
    module = _stream_module(stream_id)
    if len(job_envelopes) != 20:
        raise Phase3H1H4IntegratedGaugeError(f"{stream_id} stream must contain 20 jobs")
    roots: list[str] = []
    payloads: list[Mapping[str, Any]] = []
    spec_hashes: list[str] = []
    for envelope in job_envelopes:
        try:
            root = verify_artifact(envelope)
        except ArtifactValidationError as exc:
            raise Phase3H1H4IntegratedGaugeError(f"{stream_id} job envelope changed: {exc}") from exc
        if envelope["artifact_type"] != module.JOB_TYPE:
            raise Phase3H1H4IntegratedGaugeError(f"{stream_id} job artifact type changed")
        if _envelope_binds_forbidden_superseded_root(envelope):
            raise Phase3H1H4IntegratedGaugeError(
                "target/known/superseded provenance is forbidden"
            )
        roots.append(root)
        spec_hashes.append(str(envelope["spec_hash"]))
        payloads.append(_mapping(envelope["payload"], f"{stream_id} job payload"))
    if len(set(roots)) != 20:
        raise Phase3H1H4IntegratedGaugeError(f"{stream_id} duplicate job root")
    try:
        identity_root = verify_artifact(build_execution_identity)
        manifest_root = verify_artifact(manifest)
        clean_root = verify_artifact(clean)
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} identity/manifest/clean changed: {exc}"
        ) from exc
    for artifact in (build_execution_identity, manifest, clean):
        _canonical_stream_bytes(artifact)
    if (
        build_execution_identity["artifact_type"] != module.IDENTITY_TYPE
        or manifest["artifact_type"] != module.MANIFEST_TYPE
        or clean["artifact_type"] != module.CLEAN_TYPE
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} identity/manifest/clean type changed"
        )
    if _envelope_binds_forbidden_superseded_root(
        manifest
    ) or _envelope_binds_forbidden_superseded_root(clean):
        raise Phase3H1H4IntegratedGaugeError("target/known/superseded provenance is forbidden")
    mpayload = _mapping(manifest["payload"], f"{stream_id} manifest payload")
    cpayload = _mapping(clean["payload"], f"{stream_id} clean payload")
    candidate_lineage = _require_hash(
        mpayload.get("candidate_lineage_sha256"), f"{stream_id} candidate lineage"
    )
    stream_gate_key = (
        "H1_H2_functional_gauge_gate"
        if stream_id == "H1_H2"
        else "H3_H4_functional_gauge_gate"
    )
    synthetic_only = mpayload.get("synthetic_only")
    try:
        producer_audit = module.validate_bundle_payloads(
            payloads, synthetic_allowed=synthetic_allowed
        )
    except (
        H1_H2_stream.Phase3H1H2FunctionalGaugeError,
        H3_H4_stream.Phase3H3H4FunctionalGaugeError,
    ) as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} producer cross-validation failed: {exc}"
        ) from exc
    identity_payload = _exact_keys(
        build_execution_identity["payload"],
        {
            "schema_version",
            "stage_id",
            "execution_role",
            "synthetic_only",
            "candidate_lineage_sha256",
            "ordered_job_chunk_roots_sha256",
            "process_identity",
            "captured_from_linux_procfs",
            "caller_supplied_process_identity_accepted",
            "cross_boot_replay_allowed_if_entry_content_identical",
            "build_identity_evidence_sha256",
        },
        f"{stream_id} build identity payload",
    )
    build_process_identity = _validate_stream_process_identity(
        identity_payload["process_identity"],
        module=module,
        label=f"{stream_id} build process identity",
    )
    identity_core = {
        key: value
        for key, value in identity_payload.items()
        if key != "build_identity_evidence_sha256"
    }
    if (
        build_execution_identity["spec_hash"] != spec_hashes[0]
        or build_execution_identity["upstream_hashes"]
        != sorted(set([candidate_lineage, *roots]))
        or identity_payload["schema_version"] != 1
        or identity_payload["stage_id"] != module.STAGE_ID
        or identity_payload["execution_role"] != "formal_prefix_builder"
        or identity_payload["synthetic_only"] is not synthetic_only
        or identity_payload["candidate_lineage_sha256"] != candidate_lineage
        or identity_payload["ordered_job_chunk_roots_sha256"]
        != canonical_json_hash(roots)
        or identity_payload["captured_from_linux_procfs"] is not True
        or identity_payload["caller_supplied_process_identity_accepted"] is not False
        or identity_payload[
            "cross_boot_replay_allowed_if_entry_content_identical"
        ]
        is not True
        or identity_payload["build_identity_evidence_sha256"]
        != canonical_json_hash(identity_core)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} build execution identity contract changed"
        )
    manifest_keys = {
        "schema_version",
        "stage_id",
        "status",
        "synthetic_only",
        "candidate_lineage_sha256",
        "job_count",
        "job_order",
        "ordered_job_chunk_roots",
        "ordered_job_chunk_roots_sha256",
        "build_execution_identity_sha256",
        "content_hashed_member_count",
        "member_inventory",
        "member_inventory_sha256",
        "source_slot_count",
        "route_scaleless_binding_count",
        "ordinary_reduction_binding_count",
        "P_LSZ_formal_graph_binding_count",
        "regular_graph_binding_count",
        "exact_affine_MI_zero_slot_count",
        "all_440_affine_MI_coefficients_exact_zero",
        stream_gate_key,
        "full_H1_H4_gauge_hard_gate",
        "external_target_read",
        "canonical_compact_JSON_plus_LF",
        "unhashed_metadata_forbidden",
        "manifest_is_object_22_and_root_last",
    }
    mpayload = _exact_keys(
        mpayload, manifest_keys, f"{stream_id} schema-2 manifest payload"
    )
    member_artifacts = [*job_envelopes, build_execution_identity]
    expected_member_inventory = [
        {
            "relative_path": (
                f"{artifact['artifact_type']}/{artifact['content_hash']}.json"
            ),
            "artifact_type": artifact["artifact_type"],
            "content_hash": artifact["content_hash"],
            "raw_file_sha256": sha256(
                _canonical_stream_bytes(artifact)
            ).hexdigest(),
            "size_bytes": len(_canonical_stream_bytes(artifact)),
        }
        for artifact in member_artifacts
    ]
    if (
        mpayload.get("schema_version") != 2
        or mpayload.get("stage_id") != module.STAGE_ID
        or mpayload.get("status") != module.VERIFIED_STATUS
        or type(mpayload.get("synthetic_only")) is not bool
        or (mpayload.get("synthetic_only") and not synthetic_allowed)
        or mpayload.get("job_count") != 20
        or mpayload.get("job_order") != list(module.JOB_IDS)
        or mpayload.get("ordered_job_chunk_roots") != roots
        or mpayload.get("ordered_job_chunk_roots_sha256") != canonical_json_hash(roots)
        or mpayload.get("build_execution_identity_sha256") != identity_root
        or mpayload.get("content_hashed_member_count") != 21
        or mpayload.get("member_inventory") != expected_member_inventory
        or mpayload.get("member_inventory_sha256")
        != canonical_json_hash(expected_member_inventory)
        or mpayload.get("source_slot_count") != 20 * SOURCE_COUNT
        or mpayload.get("route_scaleless_binding_count") != 20 * SCALELESS_SOURCE_COUNT
        or mpayload.get("ordinary_reduction_binding_count") != 20 * ORDINARY_SOURCE_COUNT
        or mpayload.get("P_LSZ_formal_graph_binding_count") != 20 * FORMAL_GRAPH_COUNT
        or mpayload.get("regular_graph_binding_count") != 20 * REGULAR_GRAPH_COUNT
        or mpayload.get("exact_affine_MI_zero_slot_count") != 440
        or mpayload.get("all_440_affine_MI_coefficients_exact_zero") is not True
        or mpayload.get(stream_gate_key) is not (not synthetic_only)
        or mpayload.get("full_H1_H4_gauge_hard_gate") is not False
        or mpayload.get("external_target_read") is not False
        or mpayload.get("canonical_compact_JSON_plus_LF") is not True
        or mpayload.get("unhashed_metadata_forbidden") is not True
        or mpayload.get("manifest_is_object_22_and_root_last") is not True
        or manifest["upstream_hashes"]
        != sorted(set([candidate_lineage, *roots, identity_root]))
        or len(set(spec_hashes)) != 1
        or manifest["spec_hash"] != spec_hashes[0]
        or clean["spec_hash"] != spec_hashes[0]
    ):
        raise Phase3H1H4IntegratedGaugeError(f"{stream_id} manifest contract changed")
    cpayload = _exact_keys(
        cpayload,
        {
            "schema_version",
            "stage_id",
            "status",
            "synthetic_only",
            "manifest_sha256",
            "stored_manifest_raw_file_sha256",
            "stored_manifest_size_bytes",
            "build_execution_identity_sha256",
            "build_process_identity",
            "replay_process_identity",
            "prefix_file_count",
            "prefix_raw_inventory",
            "prefix_raw_inventory_sha256",
            "fresh_full_scientific_recompute_equal",
            "prefix_strong_tree_unchanged_before_clean_append",
            "different_kernel_process_fresh_replay",
            "build_and_replay_entry_content_identical",
            "cross_boot_replay_allowed",
            "clean_is_object_23_and_terminal_root_last",
            stream_gate_key,
            "external_target_read",
            "clean_evidence_sha256",
        },
        f"{stream_id} schema-2 clean payload",
    )
    replay_process_identity = _validate_stream_process_identity(
        cpayload["replay_process_identity"],
        module=module,
        label=f"{stream_id} replay process identity",
    )
    public_process_identity = _validate_stream_process_identity(
        _capture_stream_public_process_identity(module),
        module=module,
        label=f"{stream_id} public process identity",
        require_current_process=True,
    )
    prefix_artifacts = [*job_envelopes, build_execution_identity, manifest]
    expected_prefix_inventory = [
        {
            "relative_path": (
                f"{artifact['artifact_type']}/{artifact['content_hash']}.json"
            ),
            "raw_file_sha256": sha256(
                _canonical_stream_bytes(artifact)
            ).hexdigest(),
            "size_bytes": len(_canonical_stream_bytes(artifact)),
        }
        for artifact in sorted(
            prefix_artifacts,
            key=lambda item: (
                f"{item['artifact_type']}/{item['content_hash']}.json"
            ),
        )
    ]
    manifest_raw = _canonical_stream_bytes(manifest)
    clean_core = {
        key: value for key, value in cpayload.items() if key != "clean_evidence_sha256"
    }
    process_keys = {
        _stream_kernel_process_key(build_process_identity),
        _stream_kernel_process_key(replay_process_identity),
        _stream_kernel_process_key(public_process_identity),
    }
    if (
        clean["upstream_hashes"] != sorted({identity_root, manifest_root})
        or cpayload.get("schema_version") != 2
        or cpayload.get("stage_id") != module.STAGE_ID
        or cpayload.get("status") != module.VERIFIED_STATUS
        or cpayload.get("synthetic_only") != mpayload.get("synthetic_only")
        or cpayload.get("manifest_sha256") != manifest_root
        or cpayload.get("stored_manifest_raw_file_sha256")
        != sha256(manifest_raw).hexdigest()
        or cpayload.get("stored_manifest_size_bytes") != len(manifest_raw)
        or cpayload.get("build_execution_identity_sha256") != identity_root
        or cpayload.get("build_process_identity") != build_process_identity
        or len(process_keys) != 3
        or _stream_entry_content_key(build_process_identity)
        != _stream_entry_content_key(replay_process_identity)
        or _stream_entry_content_key(build_process_identity)
        != _stream_entry_content_key(public_process_identity)
        or cpayload.get("prefix_file_count") != 22
        or cpayload.get("prefix_raw_inventory") != expected_prefix_inventory
        or cpayload.get("prefix_raw_inventory_sha256")
        != canonical_json_hash(expected_prefix_inventory)
        or cpayload.get("fresh_full_scientific_recompute_equal") is not True
        or cpayload.get("prefix_strong_tree_unchanged_before_clean_append") is not True
        or cpayload.get("different_kernel_process_fresh_replay") is not True
        or cpayload.get("build_and_replay_entry_content_identical") is not True
        or cpayload.get("cross_boot_replay_allowed") is not True
        or cpayload.get("clean_is_object_23_and_terminal_root_last") is not True
        or cpayload.get(stream_gate_key) is not (not synthetic_only)
        or cpayload.get("external_target_read") is not False
        or cpayload.get("clean_evidence_sha256") != canonical_json_hash(clean_core)
    ):
        raise Phase3H1H4IntegratedGaugeError(f"{stream_id} clean replay contract changed")
    if producer_audit["exact_affine_MI_zero_slot_count"] != 440:
        raise Phase3H1H4IntegratedGaugeError(f"{stream_id} producer zero count changed")
    if (
        _payload_mentions_forbidden_provenance(identity_payload)
        or _payload_mentions_forbidden_provenance(mpayload)
        or _payload_mentions_forbidden_provenance(cpayload)
    ):
        raise Phase3H1H4IntegratedGaugeError("target/known/superseded provenance is forbidden")
    root_path = Path(artifact_root)
    before = _strong_tree_snapshot(root_path)
    _audit_stream_strong_tree(
        stream_id=stream_id,
        artifact_root=root_path,
        artifacts=member_artifacts,
        manifest=manifest,
        clean=clean,
    )
    if _strong_tree_snapshot(root_path) != before:
        raise Phase3H1H4IntegratedGaugeError(
            f"{stream_id} independent consumer was not strong-tree zero-write"
        )
    return {
        "stream_id": stream_id,
        "job_roots": roots,
        "job_payloads": payloads,
        "build_execution_identity_sha256": identity_root,
        "manifest_sha256": manifest_root,
        "clean_sha256": clean_root,
        "candidate_lineage_sha256": candidate_lineage,
        "synthetic_only": mpayload["synthetic_only"],
    }


def _independent_job_audit(
    *,
    stream_id: str,
    envelope: Mapping[str, Any],
    candidate: Mapping[str, str],
    synthetic_allowed: bool,
    Kira_cache: Mapping[tuple[int, ...], tuple[str, str | None]] | None = None,
) -> JobAuditResult:
    module = _stream_module(stream_id)
    try:
        root = verify_artifact(envelope)
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(f"job envelope changed: {exc}") from exc
    payload = _mapping(envelope["payload"], "job payload")
    try:
        producer = module.validate_job_payload(payload, synthetic_allowed=synthetic_allowed)
    except (H1_H2_stream.Phase3H1H2FunctionalGaugeError, H3_H4_stream.Phase3H3H4FunctionalGaugeError) as exc:
        raise Phase3H1H4IntegratedGaugeError(f"producer job validation failed: {exc}") from exc
    job_id = str(payload["job_id"])
    family = str(payload["family_id"])
    if job_id not in JOB_IDS or family != candidate["family_id"]:
        raise Phase3H1H4IntegratedGaugeError("job/candidate family binding changed")
    lineage = _require_hash(payload["final_candidate_lineage_sha256"], "job candidate lineage")
    if lineage != candidate["source_candidate_lineage_sha256"]:
        raise Phase3H1H4IntegratedGaugeError("job does not bind its family final candidate lineage")
    if lineage not in envelope["upstream_hashes"]:
        raise Phase3H1H4IntegratedGaugeError("job envelope omits candidate lineage upstream")
    sources = list(_sequence(payload["source_records"], "source records"))
    formal = _mapping(payload["P_LSZ_graph_namespace"], "P_LSZ namespace")
    regular = _mapping(payload["regular_graph_namespace"], "regular graph namespace")
    formal_ids = list(_sequence(formal["all_formal_graph_ids"], "formal graph ids"))
    regular_ids = list(_sequence(regular["graph_ids"], "regular graph ids"))
    if (
        len(formal_ids) != FORMAL_GRAPH_COUNT
        or len(set(formal_ids)) != FORMAL_GRAPH_COUNT
        or len(regular_ids) != REGULAR_GRAPH_COUNT
        or len(set(regular_ids)) != REGULAR_GRAPH_COUNT
        or set(formal_ids) & set(regular_ids)
        or formal.get("excluded_from_522_source_exponent_namespace") is not True
        or formal.get("called_scaleless_IBP_or_integration_zero") is not False
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "route-scaleless/source and P_LSZ graph namespaces were confused"
        )
    scaleless = 0
    ordinary = 0
    for ordinal, raw in enumerate(sources):
        record = _mapping(raw, "source record")
        reduction_class = record.get("reduction_class")
        indices = tuple(record.get("indices", ()))
        if record.get("source_ordinal") != ordinal or len(indices) != 5:
            raise Phase3H1H4IntegratedGaugeError("lossless 522 source order changed")
        graph_ids = [item.get("graph_id") for item in record.get("graph_contributions", [])]
        if any(graph_id in formal_ids for graph_id in graph_ids):
            raise Phase3H1H4IntegratedGaugeError(
                "route-scaleless/source and P_LSZ graph namespaces were confused"
            )
        if reduction_class == "ROUTE_SCALELESS_INDEPENDENT_296":
            scaleless += 1
            witness = _require_hash(record.get("route_witness_record_sha256"), "route witness")
            cache_value = (reduction_class, witness)
        elif reduction_class == "ORDINARY_PROMOTED_KIRA_TO_11MI_226":
            ordinary += 1
            if record.get("route_witness_record_sha256") is not None:
                raise Phase3H1H4IntegratedGaugeError("ordinary source masquerades as route-scaleless")
            cache_value = (reduction_class, None)
        else:
            raise Phase3H1H4IntegratedGaugeError("unknown 522 reduction class")
        if Kira_cache is not None and Kira_cache.get(indices) != cache_value:
            raise Phase3H1H4IntegratedGaugeError("job source disagrees with read-only Kira inventory")
    coefficients = list(
        _sequence(payload["canonical_11MI_affine_coefficients"], "MI coefficients")
    )
    zero_slots = 0
    for record in coefficients:
        if (
            record.get("numerator_intercept") != "0"
            or record.get("numerator_slope") != "0"
            or record.get("intercept_exact_zero") is not True
            or record.get("slope_exact_zero") is not True
        ):
            raise Phase3H1H4IntegratedGaugeError("exact affine-u MI coefficient is nonzero")
        zero_slots += 2
    if (
        len(sources) != SOURCE_COUNT
        or scaleless != SCALELESS_SOURCE_COUNT
        or ordinary != ORDINARY_SOURCE_COUNT
        or len(coefficients) != MASTER_COUNT
        or zero_slots != 22
        or producer["exact_zero_slot_count"] != 22
    ):
        raise Phase3H1H4IntegratedGaugeError("per-job exact cardinality changed")
    if payload.get("external_target_read") is not False or _payload_mentions_forbidden_provenance(payload):
        raise Phase3H1H4IntegratedGaugeError("target/known/superseded provenance is forbidden")
    return JobAuditResult(
        job_id=job_id,
        family_id=family,
        stream_id=stream_id,
        job_chunk_sha256=root,
        final_candidate_sha256=candidate["artifact_sha256"],
        source_candidate_lineage_sha256=lineage,
        source_records_sha256=payload["source_records_sha256"],
        canonical_11MI_affine_coefficients_sha256=payload[
            "canonical_11MI_affine_coefficients_sha256"
        ],
        source_slot_count=SOURCE_COUNT,
        route_scaleless_binding_count=scaleless,
        ordinary_reduction_binding_count=ordinary,
        P_LSZ_formal_graph_binding_count=FORMAL_GRAPH_COUNT,
        regular_graph_binding_count=REGULAR_GRAPH_COUNT,
        exact_affine_MI_zero_slot_count=zero_slots,
        exact_zero=True,
        tree_or_point_Ward_consumed=False,
        target_known_or_superseded_consumed=False,
    )


def audit_evidence_no_store(
    *,
    H1_H2_jobs: Sequence[Mapping[str, Any]],
    H1_H2_build_execution_identity: Mapping[str, Any],
    H1_H2_manifest: Mapping[str, Any],
    H1_H2_clean: Mapping[str, Any],
    H1_H2_artifact_root: str | Path,
    H3_H4_jobs: Sequence[Mapping[str, Any]],
    H3_H4_build_execution_identity: Mapping[str, Any],
    H3_H4_manifest: Mapping[str, Any],
    H3_H4_clean: Mapping[str, Any],
    H3_H4_artifact_root: str | Path,
    final_candidates: Sequence[Mapping[str, Any]],
    final_candidate_payloads: Sequence[Mapping[str, Any]],
    synthetic_allowed: bool = False,
    Kira_cache: Mapping[tuple[int, ...], tuple[str, str | None]] | None = None,
) -> ProductionAuditResult:
    """Audit already-loaded evidence without any filesystem write.

    This entry point is restricted to compact synthetic regression fixtures.
    Production must use :func:`audit_registered_inputs`, which first opens and
    replays the registered thirteen-object promotion bundle.
    """

    if synthetic_allowed is not True:
        raise Phase3H1H4IntegratedGaugeError(
            "production evidence must enter through audit_registered_inputs"
        )
    _static_import_guard()
    streams = (
        audit_stream_bundle(
            stream_id="H1_H2",
            job_envelopes=H1_H2_jobs,
            build_execution_identity=H1_H2_build_execution_identity,
            manifest=H1_H2_manifest,
            clean=H1_H2_clean,
            artifact_root=H1_H2_artifact_root,
            synthetic_allowed=synthetic_allowed,
        ),
        audit_stream_bundle(
            stream_id="H3_H4",
            job_envelopes=H3_H4_jobs,
            build_execution_identity=H3_H4_build_execution_identity,
            manifest=H3_H4_manifest,
            clean=H3_H4_clean,
            artifact_root=H3_H4_artifact_root,
            synthetic_allowed=synthetic_allowed,
        ),
    )
    if len(final_candidates) != 4 or len(final_candidate_payloads) != 4:
        raise Phase3H1H4IntegratedGaugeError(
            "four final exact candidates and four typed payloads are required"
        )
    candidates = tuple(
        validate_final_candidate(
            envelope,
            family_id=family,
            synthetic_allowed=synthetic_allowed,
            candidate_payload_envelope=typed_payload,
        )
        for family, envelope, typed_payload in zip(
            FAMILY_ORDER,
            final_candidates,
            final_candidate_payloads,
            strict=True,
        )
    )
    if len({candidate["artifact_sha256"] for candidate in candidates}) != 4:
        raise Phase3H1H4IntegratedGaugeError("duplicate final exact candidate root")
    candidate_by_family = {record["family_id"]: record for record in candidates}
    if (
        candidates[0]["source_candidate_lineage_sha256"]
        != streams[0]["candidate_lineage_sha256"]
        or candidates[1]["source_candidate_lineage_sha256"]
        != streams[0]["candidate_lineage_sha256"]
        or candidates[2]["source_candidate_lineage_sha256"]
        != streams[1]["candidate_lineage_sha256"]
        or candidates[3]["source_candidate_lineage_sha256"]
        != streams[1]["candidate_lineage_sha256"]
    ):
        raise Phase3H1H4IntegratedGaugeError("stream/family final candidate lineage mismatch")
    audits: list[JobAuditResult] = []
    for stream, envelopes in zip(streams, (H1_H2_jobs, H3_H4_jobs), strict=True):
        for envelope in envelopes:
            family = envelope["payload"]["family_id"]
            audits.append(
                _independent_job_audit(
                    stream_id=stream["stream_id"],
                    envelope=envelope,
                    candidate=candidate_by_family[family],
                    synthetic_allowed=synthetic_allowed,
                    Kira_cache=Kira_cache,
                )
            )
    if [audit.job_id for audit in audits] != list(JOB_IDS):
        raise Phase3H1H4IntegratedGaugeError("forty-job consumer order changed")
    if len({audit.job_id for audit in audits}) != JOB_COUNT:
        raise Phase3H1H4IntegratedGaugeError("duplicate forty-job consumer entry")
    totals = {
        "source": sum(audit.source_slot_count for audit in audits),
        "scaleless": sum(audit.route_scaleless_binding_count for audit in audits),
        "ordinary": sum(audit.ordinary_reduction_binding_count for audit in audits),
        "formal": sum(audit.P_LSZ_formal_graph_binding_count for audit in audits),
        "zero": sum(audit.exact_affine_MI_zero_slot_count for audit in audits),
    }
    if totals != {
        "source": JOB_COUNT * SOURCE_COUNT,
        "scaleless": JOB_COUNT * SCALELESS_SOURCE_COUNT,
        "ordinary": JOB_COUNT * ORDINARY_SOURCE_COUNT,
        "formal": JOB_COUNT * FORMAL_GRAPH_COUNT,
        "zero": EXACT_ZERO_SLOT_COUNT,
    }:
        raise Phase3H1H4IntegratedGaugeError("global forty-job exact cardinality changed")
    return ProductionAuditResult(
        job_audits=tuple(audits),
        stream_build_identity_roots=tuple(
            stream["build_execution_identity_sha256"] for stream in streams
        ),
        stream_manifest_roots=tuple(stream["manifest_sha256"] for stream in streams),
        stream_clean_roots=tuple(stream["clean_sha256"] for stream in streams),
        promotion_manifest_root=None,
        promotion_clean_root=None,
        promotion_stage_spec_path=None,
        promotion_stage_spec_raw_sha256=None,
        promotion_stage_spec_scientific_sha256=None,
        promotion_artifact_root=None,
        promotion_manifest_path=None,
        promotion_manifest_file_sha256=None,
        promotion_manifest_size_bytes=None,
        promotion_clean_path=None,
        promotion_clean_file_sha256=None,
        promotion_clean_size_bytes=None,
        final_candidate_roots=tuple(candidate["artifact_sha256"] for candidate in candidates),
        family_payload_roots=tuple(
            candidate["candidate_payload_sha256"] for candidate in candidates
        ),
        source_slot_count=totals["source"],
        route_scaleless_binding_count=totals["scaleless"],
        ordinary_reduction_binding_count=totals["ordinary"],
        P_LSZ_formal_graph_binding_count=totals["formal"],
        exact_affine_MI_zero_slot_count=totals["zero"],
        warmed_Kira_cache_read_only=Kira_cache is not None,
        frozen_inputs_unchanged=True,
        registered_input_snapshot_sha256=None,
        hard_gate_passed=True,
    )


def missing_input_roots(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    blockers: list[dict[str, str]] = []
    for record in spec["stream_inputs"]:
        if record["ready"] is not True:
            blockers.append(
                {
                    "kind": "functional_gauge_stream",
                    "input_id": record["stream_id"],
                    "missing_root_id": record["missing_root_id"],
                }
            )
    promotion = spec["candidate_promotion_input"]
    if promotion["ready"] is not True:
        blockers.append(
            {
                "kind": "registered_candidate_promotion_bundle",
                "input_id": promotion["input_id"],
                "missing_root_id": promotion["missing_root_id"],
            }
        )
    for record in spec["final_candidate_inputs"]:
        if record["ready"] is not True:
            blockers.append(
                {
                    "kind": "final_exact_candidate",
                    "input_id": record["family_id"],
                    "missing_root_id": record["missing_root_id"],
                }
            )
    return blockers


def inspect_readiness(
    *, spec_path: str | Path = DEFAULT_SPEC_PATH, include_resource_probe: bool = False
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    blockers = missing_input_roots(spec)
    result: dict[str, Any] = {
        "status": spec["status"],
        "stage_id": STAGE_ID,
        "registered_stream_count": sum(record["ready"] is True for record in spec["stream_inputs"]),
        "registered_final_candidate_count": sum(
            record["ready"] is True for record in spec["final_candidate_inputs"]
        ),
        "registered_candidate_promotion_bundle": (
            spec["candidate_promotion_input"]["ready"] is True
        ),
        "missing_input_root_count": len(blockers),
        "ordered_missing_input_roots": blockers,
        "required_job_count": JOB_COUNT,
        "required_exact_affine_MI_zero_slot_count": EXACT_ZERO_SLOT_COUNT,
        "consumer_job_order_sha256": canonical_json_hash(list(JOB_IDS)),
        "build_authorized": spec["formal_promotion_registry"]["formal_build_authorized"],
        "persistent_artifact_count": spec["claim_boundary"]["persistent_artifact_count"],
        "persistent_write_count": 0,
        "tree_or_point_Ward_accepted": False,
        "external_target_known_or_superseded_consumed": False,
        "stage_spec_raw_sha256": _raw_sha256(Path(spec_path)),
        "full_H1_H4_functional_gauge_hard_gate": spec["claim_boundary"][
            "full_H1_H4_functional_gauge_hard_gate"
        ],
        "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
    }
    if include_resource_probe:
        result["resource_gate"] = inspect_resource_gate()
    return result


def discover_no_store(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    workers: int = 4,
    enforce_resources: bool = True,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    blockers = missing_input_roots(spec)
    if blockers:
        return {
            **inspect_readiness(spec_path=spec_path),
            "formal_root_discovery_executed": False,
            "formal_roots": None,
            "workers_requested": workers,
            "resource_gate_enforced": enforce_resources,
            "persistent_write_count": 0,
        }
    audit = audit_registered_inputs(spec, workers=workers, enforce_resources=enforce_resources)
    members = _build_scientific_members(spec, audit)
    roots = _science_root_map(members)
    return {
        "status": INPUT_READY_STATUS,
        "formal_root_discovery_executed": True,
        "formal_roots": {
            **roots,
            "build_execution_identity_sha256": "PENDING_REAL_BUILD_PROCESS",
            "manifest_sha256": "PENDING_REAL_BUILD_PROCESS",
            "clean_replay_sha256": "PENDING_FRESH_REPLAY",
        },
        "scientific_member_count": SCIENCE_MEMBER_COUNT,
        "build_member_count": BUILD_MEMBER_COUNT,
        "build_object_count": BUILD_OBJECT_COUNT,
        "registered_object_count": TOTAL_REGISTERED_OBJECT_COUNT,
        "job_count": JOB_COUNT,
        "exact_affine_MI_zero_slot_count": EXACT_ZERO_SLOT_COUNT,
        "full_H1_H4_functional_gauge_hard_gate_scientifically_passed": True,
        "registered_formal_hard_gate": False,
        "persistent_write_count": 0,
    }


def _read_meminfo() -> tuple[int, int]:
    values: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.strip().split()[0]) * 1024
    except (OSError, UnicodeError, ValueError) as exc:
        raise Phase3H1H4IntegratedGaugeError(f"cannot read Linux memory gate: {exc}") from exc
    try:
        return values["MemAvailable"], values["SwapTotal"] - values["SwapFree"]
    except KeyError as exc:
        raise Phase3H1H4IntegratedGaugeError("Linux memory gate fields are incomplete") from exc


def _conflicting_processes() -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    own_pid = os.getpid()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == own_pid:
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                "utf-8", errors="replace"
            )
        except OSError:
            continue
        matches = [token for token in CONFLICT_PROCESS_TOKENS if token in command]
        if matches:
            conflicts.append(
                {"pid": int(entry.name), "matching_tokens": matches, "command": command[:500]}
            )
    return sorted(conflicts, key=lambda record: record["pid"])


def inspect_resource_gate() -> dict[str, Any]:
    available, swap_used = _read_meminfo()
    conflicts = _conflicting_processes()
    return {
        "start_method": "fork",
        "allowed_worker_counts": list(ALLOWED_WORKERS),
        "MemAvailable_bytes": available,
        "minimum_MemAvailable_bytes": MIN_AVAILABLE_MEMORY_BYTES,
        "memory_gate_passed": available >= MIN_AVAILABLE_MEMORY_BYTES,
        "SwapUsed_bytes": swap_used,
        "maximum_SwapUsed_bytes": MAX_SWAP_USED_BYTES,
        "swap_gate_passed": swap_used <= MAX_SWAP_USED_BYTES,
        "conflicting_processes": conflicts,
        "conflict_gate_passed": not conflicts,
        "resource_gate_passed": (
            available >= MIN_AVAILABLE_MEMORY_BYTES
            and swap_used <= MAX_SWAP_USED_BYTES
            and not conflicts
        ),
    }


def enforce_resource_gate() -> dict[str, Any]:
    report = inspect_resource_gate()
    if not report["resource_gate_passed"]:
        raise Phase3H1H4IntegratedGaugeError(
            "96-GiB/swap/conflicting-process resource gate failed: "
            + json.dumps(report, sort_keys=True)
        )
    return report


def estimate_resources(*, spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    return {
        "production_only_estimate": True,
        "current_production_authorized": spec["formal_promotion_registry"][
            "formal_build_authorized"
        ],
        "start_method": "fork",
        "allowed_worker_counts": list(ALLOWED_WORKERS),
        "default_worker_count": 4,
        "required_MemAvailable_GiB": 96,
        "maximum_SwapUsed_MiB": 1,
        "read_only_cache_policy": {
            "promoted_Kira_522_inventory": True,
            "route_scaleless_witness_registry": True,
            "producer_stream_artifacts": True,
            "final_candidate_artifacts": True,
        },
        "job_count": JOB_COUNT,
        "source_slot_count": JOB_COUNT * SOURCE_COUNT,
        "exact_affine_MI_zero_slot_count": EXACT_ZERO_SLOT_COUNT,
        "heavy_run_executed": False,
        "persistent_write_count": 0,
    }


def _input_paths(spec: Mapping[str, Any]) -> list[Path]:
    paths = [
        _workspace_path(spec["source_pins"]["promoted_Kira_522_table"]["path"], "Kira table")
    ]
    for record in spec["stream_inputs"]:
        if record["ready"]:
            paths.append(_workspace_path(record["producer_stage_spec_path"], "producer spec"))
            paths.extend(_workspace_path(value, "job artifact") for value in record["job_artifact_paths"])
            paths.append(
                _workspace_path(
                    record["build_execution_identity_path"],
                    "stream build execution identity",
                )
            )
            paths.append(_workspace_path(record["manifest_path"], "stream manifest"))
            paths.append(_workspace_path(record["clean_path"], "stream clean"))
    for record in spec["final_candidate_inputs"]:
        if record["ready"]:
            paths.append(_workspace_path(record["artifact_path"], "final candidate"))
            paths.append(
                _workspace_path(record["candidate_payload_path"], "typed family payload")
            )
    promotion = spec["candidate_promotion_input"]
    if promotion["ready"]:
        paths.append(
            _workspace_path(
                promotion["producer_stage_spec_path"], "candidate promotion StageSpec"
            )
        )
        promotion_root = _workspace_path(
            promotion["artifact_root"], "candidate promotion artifact root"
        )
        paths.extend(
            path
            for path in promotion_root.rglob("*")
            if path.is_file() or path.is_symlink()
        )
    return paths


def _file_snapshot(paths: Sequence[Path]) -> dict[str, tuple[int, int, int, str]]:
    output: dict[str, tuple[int, int, int, str]] = {}
    for path in sorted(set(paths)):
        stat = path.stat()
        output[str(path.resolve())] = (stat.st_size, stat.st_mtime_ns, stat.st_ino, _raw_sha256(path))
    return output


def _file_snapshot_sha256(
    snapshot: Mapping[str, tuple[int, int, int, str]],
) -> str:
    """Hash one exact runtime-only input boundary without entering science."""

    return canonical_json_hash(
        [
            {
                "path": path,
                "size_bytes": record[0],
                "mtime_ns": record[1],
                "inode": record[2],
                "raw_sha256": record[3],
            }
            for path, record in sorted(snapshot.items())
        ]
    )


def _current_registered_input_snapshot_sha256(spec: Mapping[str, Any]) -> str:
    file_snapshot = _file_snapshot(_input_paths(spec))
    trees: list[dict[str, Any]] = []
    for record in spec["stream_inputs"]:
        if record["ready"] is True:
            root = _workspace_path(
                record["artifact_root"],
                f"{record['stream_id']} runtime input-boundary root",
            )
            strong = _strong_tree_snapshot(root)
            trees.append(
                {
                    "input_id": record["stream_id"],
                    "root": root.absolute().as_posix(),
                    "entries": [
                        {"logical_path": logical, "strong_record": list(value)}
                        for logical, value in sorted(strong.items())
                    ],
                }
            )
    promotion = spec["candidate_promotion_input"]
    if promotion["ready"] is True:
        root = _workspace_path(
            promotion["artifact_root"],
            "promotion runtime input-boundary root",
        )
        strong = _strong_tree_snapshot(root)
        trees.append(
            {
                "input_id": promotion["input_id"],
                "root": root.absolute().as_posix(),
                "entries": [
                    {"logical_path": logical, "strong_record": list(value)}
                    for logical, value in sorted(strong.items())
                ],
            }
        )
    return canonical_json_hash(
        {
            "file_snapshot_sha256": _file_snapshot_sha256(file_snapshot),
            "strong_input_trees": trees,
        }
    )


def _require_registered_input_snapshot_unchanged(
    spec: Mapping[str, Any],
    audit: ProductionAuditResult,
    *,
    label: str,
) -> None:
    """Continue the audit's terminal snapshot through an outer write boundary."""

    bound = audit.registered_input_snapshot_sha256
    if not _is_hash(bound):
        raise Phase3H1H4IntegratedGaugeError(
            f"{label} lacks the audit-terminal registered-input snapshot binding"
        )
    if _current_registered_input_snapshot_sha256(spec) != bound:
        raise Phase3H1H4IntegratedGaugeError(
            f"registered inputs changed between audit completion and {label}"
        )


_READ_ONLY_KIRA_CACHE: Mapping[tuple[int, ...], tuple[str, str | None]] | None = None


def _warm_read_only_Kira_cache(spec: Mapping[str, Any]) -> Mapping[tuple[int, ...], tuple[str, str | None]]:
    """Warm the canonical 522-row classification once before forking workers."""

    H1_spec, _raw, _science = H1_H2_stream.load_spec(
        _workspace_path(spec["source_pins"]["H1_H2_stream_spec"]["path"], "H1/H2 stream spec")
    )
    upstream = H1_H2_stream.audit_upstream_contracts(H1_spec)
    cache: dict[tuple[int, ...], tuple[str, str | None]] = {}
    for row in upstream["rows"]:
        indices = tuple(row["indices"])
        route = upstream["route_by_indices"].get(indices)
        if row["symbolic_zero"]:
            if route is None:
                raise Phase3H1H4IntegratedGaugeError("Kira scaleless row lacks route witness")
            cache[indices] = (
                "ROUTE_SCALELESS_INDEPENDENT_296",
                canonical_json_hash(route),
            )
        else:
            cache[indices] = ("ORDINARY_PROMOTED_KIRA_TO_11MI_226", None)
    if len(cache) != SOURCE_COUNT:
        raise Phase3H1H4IntegratedGaugeError("read-only Kira cache is not the 522-row inventory")
    return MappingProxyType(cache)


def _worker_initialiser() -> None:
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "FLINT_NUM_THREADS",
    ):
        os.environ[name] = "1"
    _static_import_guard()
    _runtime_import_guard()
    if _READ_ONLY_KIRA_CACHE is None:
        raise Phase3H1H4IntegratedGaugeError("fork worker did not inherit warmed Kira cache")


def _job_worker(task: Mapping[str, Any]) -> JobAuditResult:
    path = _workspace_path(task["path"], "worker job artifact")
    try:
        envelope = read_artifact(path, expected_content_hash=task["root"])
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(f"worker job read failed: {exc}") from exc
    return _independent_job_audit(
        stream_id=task["stream_id"],
        envelope=envelope,
        candidate=task["candidate"],
        synthetic_allowed=False,
        Kira_cache=_READ_ONLY_KIRA_CACHE,
    )


def audit_registered_inputs(
    spec: Mapping[str, Any], *, workers: int = 4, enforce_resources: bool = True
) -> ProductionAuditResult:
    """Audit all seven registered input records and forty jobs without writes."""

    global _READ_ONLY_KIRA_CACHE
    validate_stage_spec(spec)
    if workers not in ALLOWED_WORKERS:
        raise Phase3H1H4IntegratedGaugeError("production worker count must be 4 or 8")
    if missing_input_roots(spec):
        raise Phase3H1H4IntegratedGaugeError(
            "seven registered input records are still missing"
        )
    _static_import_guard()
    _runtime_import_guard()
    if enforce_resources:
        enforce_resource_gate()
    producer_public_results: dict[str, dict[str, Any]] = {}
    for record in spec["stream_inputs"]:
        stream_id = record["stream_id"]
        module = _stream_module(stream_id)
        artifact_root = _workspace_path(
            record["artifact_root"], f"{stream_id} registered artifact root"
        )
        try:
            public_result = asdict(
                module.public_zero_write_replay(
                    spec_path=_workspace_path(
                        record["producer_stage_spec_path"],
                        f"{stream_id} producer StageSpec",
                    ),
                    output_root=artifact_root,
                    authorize_public_replay=True,
                )
            )
        except (
            H1_H2_stream.Phase3H1H2FunctionalGaugeError,
            H3_H4_stream.Phase3H3H4FunctionalGaugeError,
        ) as exc:
            raise Phase3H1H4IntegratedGaugeError(
                f"{stream_id} producer public zero-write replay failed: {exc}"
            ) from exc
        gate_key = (
            "H1_H2_functional_gauge_gate"
            if stream_id == "H1_H2"
            else "H3_H4_functional_gauge_gate"
        )
        _exact_keys(
            public_result,
            {
                "status",
                "ordered_job_chunk_roots_sha256",
                "build_execution_identity_sha256",
                "manifest_sha256",
                "clean_replay_sha256",
                "file_count",
                "write_count",
                gate_key,
            },
            f"{stream_id} producer public replay result",
        )
        if (
            public_result["status"] != module.VERIFIED_STATUS
            or public_result["ordered_job_chunk_roots_sha256"]
            != canonical_json_hash(record["ordered_job_chunk_roots"])
            or public_result["build_execution_identity_sha256"]
            != record["build_execution_identity_sha256"]
            or public_result["manifest_sha256"] != record["manifest_sha256"]
            or public_result["clean_replay_sha256"] != record["clean_sha256"]
            or public_result["file_count"] != 23
            or public_result["write_count"] != 0
            or public_result[gate_key] is not True
        ):
            raise Phase3H1H4IntegratedGaugeError(
                f"{stream_id} producer public replay roots/protocol changed"
            )
        producer_public_results[stream_id] = public_result
    # The two real producer public replays above are deliberately the first
    # operations that open stream member bytes.  Only after both succeed may
    # this consumer snapshot or independently read the 23-object trees.
    before = _current_registered_input_snapshot_sha256(spec)
    promotion = _audit_registered_candidate_promotion(spec)
    candidates: dict[str, dict[str, str]] = {}
    candidate_envelopes: list[dict[str, Any]] = []
    for record, envelope, typed_payload in zip(
        spec["final_candidate_inputs"],
        promotion["candidates"],
        promotion["typed_payloads"],
        strict=True,
    ):
        candidate_envelopes.append(envelope)
        candidates[record["family_id"]] = validate_final_candidate(
            envelope,
            family_id=record["family_id"],
            synthetic_allowed=False,
            candidate_payload_envelope=typed_payload,
        )
    stream_evidence: list[dict[str, Any]] = []
    tasks: list[dict[str, Any]] = []
    for record in spec["stream_inputs"]:
        if record["stream_id"] not in producer_public_results:
            raise Phase3H1H4IntegratedGaugeError(
                "stream evidence read preceded producer public replay"
            )
        jobs = [
            read_artifact(_workspace_path(path, "job artifact"), expected_content_hash=root)
            for path, root in zip(
                record["job_artifact_paths"], record["ordered_job_chunk_roots"], strict=True
            )
        ]
        identity = read_artifact(
            _workspace_path(
                record["build_execution_identity_path"],
                "stream build execution identity",
            ),
            expected_content_hash=record["build_execution_identity_sha256"],
        )
        manifest = read_artifact(
            _workspace_path(record["manifest_path"], "stream manifest"),
            expected_content_hash=record["manifest_sha256"],
        )
        clean = read_artifact(
            _workspace_path(record["clean_path"], "stream clean"),
            expected_content_hash=record["clean_sha256"],
        )
        evidence = audit_stream_bundle(
            stream_id=record["stream_id"],
            job_envelopes=jobs,
            build_execution_identity=identity,
            manifest=manifest,
            clean=clean,
            artifact_root=_workspace_path(
                record["artifact_root"], "registered stream artifact root"
            ),
            synthetic_allowed=False,
        )
        stream_evidence.append(evidence)
        for path, root, job in zip(
            record["job_artifact_paths"], record["ordered_job_chunk_roots"], jobs, strict=True
        ):
            tasks.append(
                {
                    "stream_id": record["stream_id"],
                    "path": path,
                    "root": root,
                    "candidate": candidates[job["payload"]["family_id"]],
                }
            )
    if (
        candidates["H1"]["source_candidate_lineage_sha256"]
        != stream_evidence[0]["candidate_lineage_sha256"]
        or candidates["H2"]["source_candidate_lineage_sha256"]
        != stream_evidence[0]["candidate_lineage_sha256"]
        or candidates["H3"]["source_candidate_lineage_sha256"]
        != stream_evidence[1]["candidate_lineage_sha256"]
        or candidates["H4"]["source_candidate_lineage_sha256"]
        != stream_evidence[1]["candidate_lineage_sha256"]
    ):
        raise Phase3H1H4IntegratedGaugeError("stream/family final candidate lineage mismatch")
    _READ_ONLY_KIRA_CACHE = _warm_read_only_Kira_cache(spec)
    context = mp.get_context("fork")
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=context,
        initializer=_worker_initialiser,
    ) as executor:
        audits = list(executor.map(_job_worker, tasks))
    if [audit.job_id for audit in audits] != list(JOB_IDS):
        raise Phase3H1H4IntegratedGaugeError("parallel forty-job result order changed")
    after = _current_registered_input_snapshot_sha256(spec)
    if before != after:
        raise Phase3H1H4IntegratedGaugeError("read-only Kira/stream/candidate inputs changed")
    total_zero = sum(audit.exact_affine_MI_zero_slot_count for audit in audits)
    if total_zero != EXACT_ZERO_SLOT_COUNT:
        raise Phase3H1H4IntegratedGaugeError("parallel exact-zero total changed")
    return ProductionAuditResult(
        job_audits=tuple(audits),
        stream_build_identity_roots=tuple(
            item["build_execution_identity_sha256"] for item in stream_evidence
        ),
        stream_manifest_roots=tuple(item["manifest_sha256"] for item in stream_evidence),
        stream_clean_roots=tuple(item["clean_sha256"] for item in stream_evidence),
        promotion_manifest_root=promotion["manifest"]["content_hash"],
        promotion_clean_root=promotion["clean"]["content_hash"],
        promotion_stage_spec_path=spec["candidate_promotion_input"][
            "producer_stage_spec_path"
        ],
        promotion_stage_spec_raw_sha256=spec["candidate_promotion_input"][
            "producer_stage_spec_raw_sha256"
        ],
        promotion_stage_spec_scientific_sha256=spec["candidate_promotion_input"][
            "producer_stage_spec_scientific_sha256"
        ],
        promotion_artifact_root=spec["candidate_promotion_input"]["artifact_root"],
        promotion_manifest_path=spec["candidate_promotion_input"]["manifest_path"],
        promotion_manifest_file_sha256=promotion["manifest_file_sha256"],
        promotion_manifest_size_bytes=promotion["manifest_size_bytes"],
        promotion_clean_path=spec["candidate_promotion_input"]["clean_path"],
        promotion_clean_file_sha256=promotion["clean_file_sha256"],
        promotion_clean_size_bytes=promotion["clean_size_bytes"],
        final_candidate_roots=tuple(candidates[family]["artifact_sha256"] for family in FAMILY_ORDER),
        family_payload_roots=tuple(
            candidates[family]["candidate_payload_sha256"] for family in FAMILY_ORDER
        ),
        source_slot_count=JOB_COUNT * SOURCE_COUNT,
        route_scaleless_binding_count=JOB_COUNT * SCALELESS_SOURCE_COUNT,
        ordinary_reduction_binding_count=JOB_COUNT * ORDINARY_SOURCE_COUNT,
        P_LSZ_formal_graph_binding_count=JOB_COUNT * FORMAL_GRAPH_COUNT,
        exact_affine_MI_zero_slot_count=total_zero,
        warmed_Kira_cache_read_only=True,
        frozen_inputs_unchanged=True,
        registered_input_snapshot_sha256=after,
        hard_gate_passed=True,
    )


def _build_scientific_members(
    spec: Mapping[str, Any], audit: ProductionAuditResult
) -> OrderedDict[str, dict[str, Any]]:
    if len(audit.job_audits) != JOB_COUNT or not audit.hard_gate_passed:
        raise Phase3H1H4IntegratedGaugeError("formal artifacts require a complete forty-job audit")
    if (
        len(audit.stream_build_identity_roots) != 2
        or len(set(audit.stream_build_identity_roots)) != 2
        or not all(_is_hash(root) for root in audit.stream_build_identity_roots)
        or len(audit.stream_manifest_roots) != 2
        or not all(_is_hash(root) for root in audit.stream_manifest_roots)
        or len(audit.stream_clean_roots) != 2
        or not all(_is_hash(root) for root in audit.stream_clean_roots)
        or len(audit.final_candidate_roots) != 4
        or len(set(audit.final_candidate_roots)) != 4
        or not all(_is_hash(root) for root in audit.final_candidate_roots)
        or len(audit.family_payload_roots) != 4
        or len(set(audit.family_payload_roots)) != 4
        or not all(_is_hash(root) for root in audit.family_payload_roots)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "formal artifacts require four distinct candidate and payload roots"
        )
    science = scientific_stage_spec_hash(spec)
    contract = make_artifact(
        artifact_type=CONTRACT_TYPE,
        spec_hash=science,
        payload={
            "stage_id": STAGE_ID,
            "readiness_stage_id": gauge_contract.STAGE_ID,
            "readiness_obligation_ledger_sha256": canonical_json_hash(
                gauge_contract.build_obligation_ledger()
            ),
            "job_order": list(JOB_IDS),
            "job_count": JOB_COUNT,
            "source_partition_per_job": [SOURCE_COUNT, SCALELESS_SOURCE_COUNT, ORDINARY_SOURCE_COUNT],
            "canonical_shifted_master_count": MASTER_COUNT,
            "affine_coefficients_per_master": 2,
            "required_exact_affine_MI_zero_slot_count": EXACT_ZERO_SLOT_COUNT,
            "P_LSZ_formal_graph_count_per_job": FORMAL_GRAPH_COUNT,
            "P_LSZ_bound_separately_from_route_scaleless": True,
            "tree_or_point_Ward_evidence_accepted": False,
            "external_target_known_or_superseded_consumed": False,
        },
    )
    promotion_commitments = (
        audit.promotion_stage_spec_path,
        audit.promotion_stage_spec_raw_sha256,
        audit.promotion_stage_spec_scientific_sha256,
        audit.promotion_artifact_root,
        audit.promotion_manifest_path,
        audit.promotion_manifest_root,
        audit.promotion_manifest_file_sha256,
        audit.promotion_manifest_size_bytes,
        audit.promotion_clean_path,
        audit.promotion_clean_root,
        audit.promotion_clean_file_sha256,
        audit.promotion_clean_size_bytes,
    )
    synthetic_promotion_fixture = all(value is None for value in promotion_commitments)
    if not synthetic_promotion_fixture:
        if any(value is None for value in promotion_commitments):
            raise Phase3H1H4IntegratedGaugeError(
                "registered promotion binding commitments are incomplete"
            )
        for value, label in (
            (audit.promotion_stage_spec_raw_sha256, "promotion StageSpec raw"),
            (
                audit.promotion_stage_spec_scientific_sha256,
                "promotion StageSpec science",
            ),
            (audit.promotion_manifest_root, "promotion manifest"),
            (audit.promotion_manifest_file_sha256, "promotion manifest file"),
            (audit.promotion_clean_root, "promotion clean"),
            (audit.promotion_clean_file_sha256, "promotion clean file"),
        ):
            _require_hash(value, label)
        if (
            audit.promotion_stage_spec_path
            != spec["candidate_promotion_input"]["producer_stage_spec_path"]
            or audit.promotion_stage_spec_raw_sha256
            != spec["candidate_promotion_input"]["producer_stage_spec_raw_sha256"]
            or audit.promotion_stage_spec_scientific_sha256
            != spec["candidate_promotion_input"][
                "producer_stage_spec_scientific_sha256"
            ]
            or audit.promotion_artifact_root
            != spec["candidate_promotion_input"]["artifact_root"]
            or audit.promotion_manifest_path
            != spec["candidate_promotion_input"]["manifest_path"]
            or audit.promotion_manifest_root
            != spec["candidate_promotion_input"]["manifest_sha256"]
            or audit.promotion_clean_path
            != spec["candidate_promotion_input"]["clean_path"]
            or audit.promotion_clean_root
            != spec["candidate_promotion_input"]["clean_sha256"]
            or type(audit.promotion_manifest_size_bytes) is not int
            or audit.promotion_manifest_size_bytes <= 0
            or type(audit.promotion_clean_size_bytes) is not int
            or audit.promotion_clean_size_bytes <= 0
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "registered promotion binding differs from live StageSpec"
            )
    promotion_binding_payload = {
        "schema_version": 1,
        "promotion_stage_id": PROMOTION_STAGE_ID,
        "promotion_status": PROMOTION_STATUS,
        "promotion_stage_spec_path": audit.promotion_stage_spec_path,
        "promotion_stage_spec_raw_sha256": audit.promotion_stage_spec_raw_sha256,
        "promotion_stage_spec_scientific_sha256": (
            audit.promotion_stage_spec_scientific_sha256
        ),
        "promotion_artifact_root": audit.promotion_artifact_root,
        "promotion_manifest_path": audit.promotion_manifest_path,
        "promotion_manifest_sha256": audit.promotion_manifest_root,
        "promotion_manifest_file_sha256": audit.promotion_manifest_file_sha256,
        "promotion_manifest_size_bytes": audit.promotion_manifest_size_bytes,
        "promotion_clean_path": audit.promotion_clean_path,
        "promotion_clean_sha256": audit.promotion_clean_root,
        "promotion_clean_file_sha256": audit.promotion_clean_file_sha256,
        "promotion_clean_size_bytes": audit.promotion_clean_size_bytes,
        "family_order": list(FAMILY_ORDER),
        "ordered_family_payload_roots": list(audit.family_payload_roots),
        "ordered_final_candidate_roots": list(audit.final_candidate_roots),
        "promotion_public_zero_write_replayed": not synthetic_promotion_fixture,
        "synthetic_fixture_only": synthetic_promotion_fixture,
        "external_target_read": False,
        "scientific_full_numerator_certificate": False,
    }
    promotion_binding = make_artifact(
        artifact_type=PROMOTION_BUNDLE_INPUT_BINDING_TYPE,
        spec_hash=science,
        payload={
            **promotion_binding_payload,
            "promotion_binding_sha256": canonical_json_hash(
                promotion_binding_payload
            ),
        },
        upstream_hashes=[contract["content_hash"]],
    )
    input_audit = make_artifact(
        artifact_type=INPUT_AUDIT_TYPE,
        spec_hash=science,
        payload={
            "stream_order": list(STREAM_ORDER),
            "stream_build_execution_identity_roots": list(
                audit.stream_build_identity_roots
            ),
            "stream_manifest_roots": list(audit.stream_manifest_roots),
            "stream_clean_roots": list(audit.stream_clean_roots),
            "promotion_manifest_root": audit.promotion_manifest_root,
            "promotion_clean_root": audit.promotion_clean_root,
            "promotion_stage_spec_path": audit.promotion_stage_spec_path,
            "promotion_stage_spec_raw_sha256": (
                audit.promotion_stage_spec_raw_sha256
            ),
            "promotion_stage_spec_scientific_sha256": (
                audit.promotion_stage_spec_scientific_sha256
            ),
            "promotion_bundle_input_binding_sha256": promotion_binding[
                "content_hash"
            ],
            "family_order": list(FAMILY_ORDER),
            "final_candidate_roots": list(audit.final_candidate_roots),
            "family_payload_roots": list(audit.family_payload_roots),
            "pairwise_distinct_final_candidate_roots": len(set(audit.final_candidate_roots)) == 4,
            "warmed_Kira_cache_read_only": audit.warmed_Kira_cache_read_only,
            "frozen_inputs_unchanged": audit.frozen_inputs_unchanged,
            "tree_or_point_Ward_consumed": False,
            "external_target_known_or_superseded_consumed": False,
        },
        # The typed binding bridges source-spec external roots into this
        # same-spec, dependency-closed formal bundle.
        upstream_hashes=[promotion_binding["content_hash"]],
    )
    members: OrderedDict[str, dict[str, Any]] = OrderedDict()
    for artifact in (contract, promotion_binding, input_audit):
        members[f"{artifact['artifact_type']}/{artifact['content_hash']}.json"] = artifact
    job_artifacts: list[dict[str, Any]] = []
    for result in audit.job_audits:
        artifact = make_artifact(
            artifact_type=JOB_AUDIT_TYPE,
            spec_hash=science,
            payload=asdict(result),
            # External job/candidate roots are already bound in the hashed
            # JobAuditResult payload; keep the formal bundle dependency graph
            # internally closed.
            upstream_hashes=[input_audit["content_hash"]],
        )
        job_artifacts.append(artifact)
        members[f"{JOB_AUDIT_TYPE}/{artifact['content_hash']}.json"] = artifact
    ready = make_artifact(
        artifact_type=READY_TYPE,
        spec_hash=science,
        payload={
            "job_order": list(JOB_IDS),
            "ordered_job_audit_roots": [artifact["content_hash"] for artifact in job_artifacts],
            "ordered_job_audit_roots_sha256": canonical_json_hash(
                [artifact["content_hash"] for artifact in job_artifacts]
            ),
            "job_count": JOB_COUNT,
            "source_slot_count": audit.source_slot_count,
            "route_scaleless_binding_count": audit.route_scaleless_binding_count,
            "ordinary_reduction_binding_count": audit.ordinary_reduction_binding_count,
            "P_LSZ_formal_graph_binding_count": audit.P_LSZ_formal_graph_binding_count,
            "exact_affine_MI_zero_slot_count": audit.exact_affine_MI_zero_slot_count,
            "all_880_affine_MI_coefficients_exact_zero": True,
            "route_scaleless_and_P_LSZ_namespaces_strictly_separate": True,
            "tree_or_point_Ward_consumed": False,
            "external_target_known_or_superseded_consumed": False,
            "full_H1_H4_functional_gauge_hard_gate_scientifically_passed": True,
            "registration_and_clean_replay_still_required": True,
            "scientific_full_numerator_certificate": False,
        },
        upstream_hashes=[artifact["content_hash"] for artifact in job_artifacts],
    )
    members[f"{READY_TYPE}/{ready['content_hash']}.json"] = ready
    if len(members) != SCIENCE_MEMBER_COUNT:
        raise Phase3H1H4IntegratedGaugeError("scientific formal member count changed")
    return members


def _logical_path(artifact: Mapping[str, Any]) -> str:
    return f"{artifact['artifact_type']}/{artifact['content_hash']}.json"


def _artifact_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / PurePosixPath(_logical_path(artifact))


def _artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return canonical_json_bytes(artifact) + b"\n"


def _manifest_member_inventory(
    members: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    inventory: list[dict[str, Any]] = []
    for logical, artifact in sorted(members.items()):
        _exact_keys(
            artifact,
            {
                "schema_version",
                "artifact_type",
                "spec_hash",
                "payload",
                "upstream_hashes",
                "content_hash",
            },
            f"formal member envelope {logical}",
        )
        raw = _artifact_bytes(artifact)
        inventory.append(
            {
                "path": logical,
                "artifact_type": artifact["artifact_type"],
                "spec_hash": artifact["spec_hash"],
                "content_hash": artifact["content_hash"],
                "upstream_hashes": list(artifact["upstream_hashes"]),
                "file_sha256": sha256(raw).hexdigest(),
                "size_bytes": len(raw),
            }
        )
    return inventory


def _make_byte_bound_manifest(
    members: Mapping[str, Mapping[str, Any]],
    *,
    spec_hash: str,
    ready_sha256: str,
    build_execution_identity_sha256: str,
) -> dict[str, Any]:
    roots = sorted([ready_sha256, build_execution_identity_sha256])
    # Reuse the shared DAG checker, but publish a stricter byte-bound envelope.
    legacy = make_bundle_manifest(
        members,
        spec_hash=spec_hash,
        root_hashes=roots,
    )
    verify_bundle_manifest(legacy, members)
    inventory = _manifest_member_inventory(members)
    manifest = make_artifact(
        artifact_type=BUNDLE_MANIFEST_TYPE,
        spec_hash=spec_hash,
        upstream_hashes=roots,
        payload={
            "byte_bound_bundle_schema_version": 1,
            "member_count": len(inventory),
            "members": inventory,
            "member_inventory_sha256": canonical_json_hash(inventory),
            "root_hashes": roots,
            "ready_sha256": ready_sha256,
            "build_execution_identity_sha256": (
                build_execution_identity_sha256
            ),
            "manifest_root_last": True,
            "canonical_json_lf_exact": True,
            "unhashed_member_metadata_forbidden": True,
        },
    )
    _validate_byte_bound_manifest(manifest, members)
    return manifest


def _validate_byte_bound_manifest(
    manifest: Mapping[str, Any],
    members: Mapping[str, Mapping[str, Any]],
) -> None:
    try:
        verify_artifact(manifest)
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"byte-bound manifest envelope changed: {exc}"
        ) from exc
    _exact_keys(
        manifest,
        {
            "schema_version",
            "artifact_type",
            "spec_hash",
            "payload",
            "upstream_hashes",
            "content_hash",
        },
        "byte-bound manifest envelope",
    )
    payload = _exact_keys(
        manifest["payload"],
        {
            "byte_bound_bundle_schema_version",
            "member_count",
            "members",
            "member_inventory_sha256",
            "root_hashes",
            "ready_sha256",
            "build_execution_identity_sha256",
            "manifest_root_last",
            "canonical_json_lf_exact",
            "unhashed_member_metadata_forbidden",
        },
        "byte-bound manifest payload",
    )
    inventory = _manifest_member_inventory(members)
    roots = sorted(
        [payload["ready_sha256"], payload["build_execution_identity_sha256"]]
    )
    if (
        manifest["artifact_type"] != BUNDLE_MANIFEST_TYPE
        or payload["byte_bound_bundle_schema_version"] != 1
        or payload["member_count"] != BUILD_MEMBER_COUNT
        or len(members) != BUILD_MEMBER_COUNT
        or payload["members"] != inventory
        or payload["member_inventory_sha256"] != canonical_json_hash(inventory)
        or payload["root_hashes"] != roots
        or manifest["upstream_hashes"] != roots
        or payload["manifest_root_last"] is not True
        or payload["canonical_json_lf_exact"] is not True
        or payload["unhashed_member_metadata_forbidden"] is not True
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "byte-bound manifest member inventory changed"
        )
    by_hash = {artifact["content_hash"]: artifact for artifact in members.values()}
    identity = by_hash.get(payload["build_execution_identity_sha256"])
    ready = by_hash.get(payload["ready_sha256"])
    if identity is None or ready is None or ready["artifact_type"] != READY_TYPE:
        raise Phase3H1H4IntegratedGaugeError(
            "byte-bound manifest roots are not typed build/READY members"
        )
    _validate_build_execution_identity(identity, spec_hash=manifest["spec_hash"])
    legacy = make_bundle_manifest(
        members,
        spec_hash=manifest["spec_hash"],
        root_hashes=roots,
    )
    try:
        verify_bundle_manifest(legacy, members)
    except BundleValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"formal member DAG verification failed: {exc}"
        ) from exc


def _science_root_map(
    members: Mapping[str, Mapping[str, Any]],
) -> dict[str, str]:
    by_type: dict[str, list[Mapping[str, Any]]] = {}
    for artifact in members.values():
        by_type.setdefault(str(artifact["artifact_type"]), []).append(artifact)
    job_roots = [artifact["content_hash"] for artifact in by_type[JOB_AUDIT_TYPE]]
    return {
        "contract_sha256": by_type[CONTRACT_TYPE][0]["content_hash"],
        "input_audit_sha256": by_type[INPUT_AUDIT_TYPE][0]["content_hash"],
        "ordered_job_audit_roots_sha256": canonical_json_hash(job_roots),
        "ready_sha256": by_type[READY_TYPE][0]["content_hash"],
    }


def _formal_root_map(
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any] | None,
) -> dict[str, str]:
    roots = _science_root_map(members)
    identity = next(
        artifact
        for artifact in members.values()
        if artifact["artifact_type"] == BUILD_EXECUTION_IDENTITY_TYPE
    )
    return {
        **roots,
        "build_execution_identity_sha256": identity["content_hash"],
        "manifest_sha256": manifest["content_hash"],
        "clean_replay_sha256": (
            clean["content_hash"]
            if clean is not None
            else "PENDING_FRESH_REPLAY"
        ),
    }


def _assert_registered_science_roots(
    spec: Mapping[str, Any], members: Mapping[str, Mapping[str, Any]]
) -> None:
    expected = _science_root_map(members)
    registry = spec["formal_promotion_registry"]
    for key, value in expected.items():
        if registry[key] != value:
            raise Phase3H1H4IntegratedGaugeError(
                f"registered scientific formal root mismatch: {key}"
            )


def _assert_registered_prefix_roots(
    spec: Mapping[str, Any],
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
) -> None:
    _assert_registered_science_roots(spec, members)
    expected = _formal_root_map(members, manifest, None)
    registry = spec["formal_promotion_registry"]
    for key in ("build_execution_identity_sha256", "manifest_sha256"):
        if registry[key] != expected[key]:
            raise Phase3H1H4IntegratedGaugeError(
                f"registered build-prefix root mismatch: {key}"
            )


def _assert_registered_clean_root(
    spec: Mapping[str, Any], clean: Mapping[str, Any]
) -> None:
    if spec["formal_promotion_registry"]["clean_replay_sha256"] != clean[
        "content_hash"
    ]:
        raise Phase3H1H4IntegratedGaugeError(
            "registered clean replay root mismatch"
        )


def _assemble_formal_prefix(
    spec: Mapping[str, Any],
    audit: ProductionAuditResult,
    build_identity: Mapping[str, Any],
) -> tuple[OrderedDict[str, dict[str, Any]], dict[str, Any]]:
    science = scientific_stage_spec_hash(spec)
    identity = _validate_build_execution_identity(build_identity, spec_hash=science)
    if (
        identity.module_entry_file_sha256
        != spec["source_pins"]["module"]["raw_sha256"]
        or identity.cli_entry_file_sha256
        != spec["source_pins"]["script"]["raw_sha256"]
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "build identity module/CLI entry differs from StageSpec source pins"
        )
    scientific_members = _build_scientific_members(spec, audit)
    members: OrderedDict[str, dict[str, Any]] = OrderedDict()
    members[_logical_path(build_identity)] = dict(build_identity)
    members.update(scientific_members)
    if len(members) != BUILD_MEMBER_COUNT:
        raise Phase3H1H4IntegratedGaugeError("formal build member count changed")
    ready = next(
        artifact
        for artifact in members.values()
        if artifact["artifact_type"] == READY_TYPE
    )
    manifest = _make_byte_bound_manifest(
        members,
        spec_hash=science,
        ready_sha256=ready["content_hash"],
        build_execution_identity_sha256=build_identity["content_hash"],
    )
    return members, manifest


def build_formal_artifacts(
    spec: Mapping[str, Any], audit: ProductionAuditResult
) -> tuple[OrderedDict[str, dict[str, Any]], dict[str, Any], None]:
    """Build a real-process-bound prefix in memory; never pre-create clean."""

    identity = _make_build_execution_identity(scientific_stage_spec_hash(spec))
    members, manifest = _assemble_formal_prefix(spec, audit, identity)
    return members, manifest, None


def _read_exact_artifact(path: Path, expected_content_hash: str) -> dict[str, Any]:
    try:
        entry = path.lstat()
    except OSError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"cannot stat formal artifact {path}: {exc}"
        ) from exc
    if stat_module.S_ISLNK(entry.st_mode) or not stat_module.S_ISREG(entry.st_mode):
        raise Phase3H1H4IntegratedGaugeError(
            f"formal artifact is not a real regular file: {path}"
        )
    try:
        artifact = read_artifact(path, expected_content_hash=expected_content_hash)
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"formal artifact envelope changed: {exc}"
        ) from exc
    if path.read_bytes() != _artifact_bytes(artifact):
        raise Phase3H1H4IntegratedGaugeError(
            f"formal artifact is not exact canonical JSON+LF: {path}"
        )
    if "metadata" in artifact:
        raise Phase3H1H4IntegratedGaugeError(
            f"unhashed formal metadata is forbidden: {path}"
        )
    return artifact


def _prepare_real_formal_root(root: Path) -> tuple[int, int]:
    """Return open parent/root FDs for one exact real no-follow 0755 root."""

    if not root.is_absolute():
        root = root.absolute()
    try:
        parent_stat = root.parent.lstat()
    except OSError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"formal root parent does not exist: {exc}"
        ) from exc
    if stat_module.S_ISLNK(parent_stat.st_mode) or not stat_module.S_ISDIR(
        parent_stat.st_mode
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "formal root parent must be a real directory"
        )
    try:
        if root.parent.resolve(strict=True) != root.parent.absolute():
            raise Phase3H1H4IntegratedGaugeError(
                "formal root parent path may not traverse symlinks"
            )
    except OSError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"cannot resolve formal root parent: {exc}"
        ) from exc
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        directory_flags |= os.O_NOFOLLOW
    parent_fd: int | None = None
    root_fd: int | None = None
    try:
        parent_fd = os.open(root.parent, directory_flags)
        opened_parent = os.fstat(parent_fd)
        if (
            not stat_module.S_ISDIR(opened_parent.st_mode)
            or (opened_parent.st_dev, opened_parent.st_ino)
            != (parent_stat.st_dev, parent_stat.st_ino)
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "formal root parent changed during preparation"
            )
        created = False
        try:
            os.mkdir(root.name, 0o755, dir_fd=parent_fd)
            created = True
        except FileExistsError:
            pass
        root_fd = os.open(root.name, directory_flags, dir_fd=parent_fd)
        if created:
            os.fchmod(root_fd, 0o755)
            os.fsync(parent_fd)
        entry = os.fstat(root_fd)
        if (
            not stat_module.S_ISDIR(entry.st_mode)
            or stat_module.S_IMODE(entry.st_mode) != 0o755
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "formal root must be a real exact-0755 directory"
            )
        result = (parent_fd, root_fd)
        parent_fd = None
        root_fd = None
        return result
    except Phase3H1H4IntegratedGaugeError:
        raise
    except OSError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"cannot prepare formal root through no-follow descriptors: {exc}"
        ) from exc
    finally:
        if root_fd is not None:
            os.close(root_fd)
        if parent_fd is not None:
            os.close(parent_fd)


def _write_create_once(path: Path, data: bytes) -> None:
    """Atomically publish one complete file through no-follow directory FDs."""

    path = path.absolute()
    root = path.parent.parent
    if (
        path.name in {"", ".", ".."}
        or path.parent.name in {"", ".", ".."}
        or path.parent.parent == path.parent
    ):
        raise Phase3H1H4IntegratedGaugeError(
            f"unsafe formal create-once path: {path}"
        )
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        directory_flags |= os.O_NOFOLLOW
    outer_parent_fd: int | None = None
    root_fd: int | None = None
    parent_fd: int | None = None
    descriptor: int | None = None
    temporary_name: str | None = None
    published = False
    try:
        outer_parent_fd, root_fd = _prepare_real_formal_root(root)
        root_stat = os.fstat(root_fd)
        if (
            not stat_module.S_ISDIR(root_stat.st_mode)
            or stat_module.S_IMODE(root_stat.st_mode) != 0o755
        ):
            raise Phase3H1H4IntegratedGaugeError(
                "formal root descriptor metadata changed"
            )
        parent_created = False
        try:
            os.mkdir(path.parent.name, 0o755, dir_fd=root_fd)
            parent_created = True
        except FileExistsError:
            pass
        parent_fd = os.open(path.parent.name, directory_flags, dir_fd=root_fd)
        if parent_created:
            os.fchmod(parent_fd, 0o755)
        parent_stat = os.fstat(parent_fd)
        if (
            not stat_module.S_ISDIR(parent_stat.st_mode)
            or stat_module.S_IMODE(parent_stat.st_mode) != 0o755
            or (parent_stat.st_uid, parent_stat.st_gid)
            != (root_stat.st_uid, root_stat.st_gid)
        ):
            raise Phase3H1H4IntegratedGaugeError(
                f"formal member directory metadata changed: {path.parent.name}"
            )
        try:
            os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise Phase3H1H4IntegratedGaugeError(
                f"create-once path already exists: {path}"
            )
        temporary_name = (
            f".{path.name}.tmp-{os.getpid()}-{os.urandom(16).hex()}"
        )
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(temporary_name, flags, 0o600, dir_fd=parent_fd)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            os.fchmod(handle.fileno(), 0o644)
            os.fsync(handle.fileno())
        os.link(
            temporary_name,
            path.name,
            src_dir_fd=parent_fd,
            dst_dir_fd=parent_fd,
            follow_symlinks=False,
        )
        published = True
        os.unlink(temporary_name, dir_fd=parent_fd)
        temporary_name = None
        os.fsync(parent_fd)
        if parent_created:
            os.fsync(root_fd)
    except FileExistsError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"create-once path already exists: {path}"
        ) from exc
    except Phase3H1H4IntegratedGaugeError:
        raise
    except OSError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"cannot atomically create formal artifact {path}: {exc}"
        ) from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if temporary_name is not None and parent_fd is not None:
            try:
                os.unlink(temporary_name, dir_fd=parent_fd)
                os.fsync(parent_fd)
            except OSError:
                # A complete published final is never removed. A failed
                # pre-publish temp cleanup remains visible and fail-closed.
                if not published:
                    pass
        if parent_fd is not None:
            os.close(parent_fd)
        if root_fd is not None:
            os.close(root_fd)
        if outer_parent_fd is not None:
            os.close(outer_parent_fd)


def _strong_tree_snapshot(root: Path) -> dict[str, tuple[Any, ...]]:
    """Bind root, directories and regular files; reject every exotic entry."""

    if not root.exists():
        if root.is_symlink():
            raise Phase3H1H4IntegratedGaugeError(
                "formal root may not be a dangling symlink"
            )
        return {}
    try:
        root_stat = root.lstat()
    except OSError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"cannot stat formal root: {exc}"
        ) from exc
    if stat_module.S_ISLNK(root_stat.st_mode) or not stat_module.S_ISDIR(
        root_stat.st_mode
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "formal root must be a real directory, not a symlink"
        )

    def directory_record(entry: os.stat_result) -> tuple[Any, ...]:
        return (
            "directory",
            stat_module.S_IMODE(entry.st_mode),
            entry.st_uid,
            entry.st_gid,
            entry.st_nlink,
            entry.st_dev,
            entry.st_ino,
            entry.st_size,
            entry.st_mtime_ns,
            entry.st_ctime_ns,
        )

    output: dict[str, tuple[Any, ...]] = {".": directory_record(root_stat)}
    for current, directory_names, file_names in os.walk(root, followlinks=False):
        directory_names.sort()
        file_names.sort()
        current_path = Path(current)
        for name in [*directory_names, *file_names]:
            path = current_path / name
            logical = path.relative_to(root).as_posix()
            pure = PurePosixPath(logical)
            if "__pycache__" in pure.parts or pure.suffix.lower() in {
                ".pyc",
                ".pyo",
            }:
                raise Phase3H1H4IntegratedGaugeError(
                    f"formal bytecode/cache entry is forbidden: {logical}"
                )
            try:
                entry = path.lstat()
            except OSError as exc:
                raise Phase3H1H4IntegratedGaugeError(
                    f"cannot stat formal entry {logical}: {exc}"
                ) from exc
            if stat_module.S_ISLNK(entry.st_mode):
                raise Phase3H1H4IntegratedGaugeError(
                    f"formal tree symlink is forbidden: {logical}"
                )
            if stat_module.S_ISDIR(entry.st_mode):
                output[logical] = directory_record(entry)
            elif stat_module.S_ISREG(entry.st_mode):
                raw = path.read_bytes()
                output[logical] = (
                    "file",
                    stat_module.S_IMODE(entry.st_mode),
                    entry.st_uid,
                    entry.st_gid,
                    entry.st_nlink,
                    entry.st_dev,
                    entry.st_ino,
                    len(raw),
                    entry.st_mtime_ns,
                    entry.st_ctime_ns,
                    sha256(raw).hexdigest(),
                )
            else:
                raise Phase3H1H4IntegratedGaugeError(
                    f"non-regular formal entry is forbidden: {logical}"
                )
    return dict(sorted(output.items()))


def _tree_snapshot(root: Path) -> dict[str, tuple[Any, ...]]:
    return _strong_tree_snapshot(root)


def _expected_inventory(
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any] | None,
) -> tuple[dict[str, Mapping[str, Any]], set[str]]:
    expected: dict[str, Mapping[str, Any]] = dict(members)
    expected[_logical_path(manifest)] = manifest
    if clean is not None:
        expected[_logical_path(clean)] = clean
    directories: set[str] = set()
    for logical in expected:
        parts = PurePosixPath(logical).parts[:-1]
        for depth in range(1, len(parts) + 1):
            directories.add(PurePosixPath(*parts[:depth]).as_posix())
    return expected, directories


def _prefix_file_metadata(
    root: Path,
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
) -> list[dict[str, Any]]:
    strong = _strong_tree_snapshot(root)
    logicals = sorted([*members, _logical_path(manifest)])
    records: list[dict[str, Any]] = []
    for logical in logicals:
        record = strong.get(logical)
        if record is None or record[0] != "file":
            raise Phase3H1H4IntegratedGaugeError(
                f"build prefix file metadata is missing: {logical}"
            )
        records.append(
            {
                "path": logical,
                "mode": record[1],
                "uid": record[2],
                "gid": record[3],
                "nlink": record[4],
                "device": record[5],
                "inode": record[6],
                "size_bytes": record[7],
                "mtime_ns": record[8],
                "ctime_ns": record[9],
                "file_sha256": record[10],
            }
        )
    return records


def _make_process_bound_clean(
    *,
    root: Path,
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    build_identity_artifact: Mapping[str, Any],
) -> dict[str, Any]:
    build_identity = _validate_build_execution_identity(
        build_identity_artifact, spec_hash=manifest["spec_hash"]
    )
    replay_identity = _current_process_identity()
    if _kernel_process_key(build_identity) == _kernel_process_key(replay_identity):
        raise Phase3H1H4IntegratedGaugeError(
            "fresh replay must run in a genuinely different process"
        )
    prefix_metadata = _prefix_file_metadata(root, members, manifest)
    manifest_bytes = _artifact_bytes(manifest)
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "manifest_sha256": manifest["content_hash"],
        "stored_manifest_file_sha256": sha256(manifest_bytes).hexdigest(),
        "build_execution_identity_sha256": build_identity_artifact[
            "content_hash"
        ],
        "build_process_identity": asdict(build_identity),
        "replay_process_identity": asdict(replay_identity),
        "build_prefix_file_count": BUILD_OBJECT_COUNT,
        "build_prefix_file_metadata_sha256": canonical_json_hash(prefix_metadata),
        "fresh_full_scientific_recompute_equal": True,
        "fresh_manifest_bytes_identical": True,
        "build_prefix_files_strongly_unchanged": True,
        "fresh_replay_executed_in_different_process": True,
        "clean_terminal_root_last": True,
        "job_count": JOB_COUNT,
        "exact_affine_MI_zero_slot_count": EXACT_ZERO_SLOT_COUNT,
        "tree_or_point_Ward_consumed": False,
        "external_target_known_or_superseded_consumed": False,
        "full_H1_H4_functional_gauge_hard_gate": True,
        "scientific_full_numerator_certificate": False,
    }
    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=manifest["spec_hash"],
        payload={**core, "clean_evidence_sha256": canonical_json_hash(core)},
        upstream_hashes=[
            manifest["content_hash"],
            build_identity_artifact["content_hash"],
        ],
    )


def _validate_process_bound_clean(
    clean: Mapping[str, Any],
    *,
    root: Path,
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    build_identity_artifact: Mapping[str, Any],
) -> None:
    try:
        verify_artifact(clean)
    except ArtifactValidationError as exc:
        raise Phase3H1H4IntegratedGaugeError(
            f"process-bound clean envelope changed: {exc}"
        ) from exc
    _exact_keys(
        clean,
        {
            "schema_version",
            "artifact_type",
            "spec_hash",
            "payload",
            "upstream_hashes",
            "content_hash",
        },
        "process-bound clean envelope",
    )
    payload = _mapping(clean["payload"], "process-bound clean payload")
    expected_keys = {
        "schema_version",
        "stage_id",
        "manifest_sha256",
        "stored_manifest_file_sha256",
        "build_execution_identity_sha256",
        "build_process_identity",
        "replay_process_identity",
        "build_prefix_file_count",
        "build_prefix_file_metadata_sha256",
        "fresh_full_scientific_recompute_equal",
        "fresh_manifest_bytes_identical",
        "build_prefix_files_strongly_unchanged",
        "fresh_replay_executed_in_different_process",
        "clean_terminal_root_last",
        "job_count",
        "exact_affine_MI_zero_slot_count",
        "tree_or_point_Ward_consumed",
        "external_target_known_or_superseded_consumed",
        "full_H1_H4_functional_gauge_hard_gate",
        "scientific_full_numerator_certificate",
        "clean_evidence_sha256",
    }
    _exact_keys(payload, expected_keys, "process-bound clean payload")
    build_identity = _validate_build_execution_identity(
        build_identity_artifact, spec_hash=manifest["spec_hash"]
    )
    stored_build = _validate_process_identity(
        payload["build_process_identity"], "clean build process identity"
    )
    replay = _validate_process_identity(
        payload["replay_process_identity"], "clean replay process identity"
    )
    core = {
        key: value for key, value in payload.items() if key != "clean_evidence_sha256"
    }
    prefix_metadata = _prefix_file_metadata(root, members, manifest)
    expected_upstreams = sorted(
        [manifest["content_hash"], build_identity_artifact["content_hash"]]
    )
    if (
        clean["artifact_type"] != CLEAN_TYPE
        or clean["spec_hash"] != manifest["spec_hash"]
        or clean["upstream_hashes"] != expected_upstreams
        or payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["manifest_sha256"] != manifest["content_hash"]
        or payload["stored_manifest_file_sha256"]
        != sha256(_artifact_bytes(manifest)).hexdigest()
        or payload["build_execution_identity_sha256"]
        != build_identity_artifact["content_hash"]
        or stored_build != build_identity
        or _kernel_process_key(replay) == _kernel_process_key(build_identity)
        or payload["build_prefix_file_count"] != BUILD_OBJECT_COUNT
        or payload["build_prefix_file_metadata_sha256"]
        != canonical_json_hash(prefix_metadata)
        or payload["fresh_full_scientific_recompute_equal"] is not True
        or payload["fresh_manifest_bytes_identical"] is not True
        or payload["build_prefix_files_strongly_unchanged"] is not True
        or payload["fresh_replay_executed_in_different_process"] is not True
        or payload["clean_terminal_root_last"] is not True
        or payload["job_count"] != JOB_COUNT
        or payload["exact_affine_MI_zero_slot_count"] != EXACT_ZERO_SLOT_COUNT
        or payload["tree_or_point_Ward_consumed"] is not False
        or payload["external_target_known_or_superseded_consumed"] is not False
        or payload["full_H1_H4_functional_gauge_hard_gate"] is not True
        or payload["scientific_full_numerator_certificate"] is not False
        or payload["clean_evidence_sha256"] != canonical_json_hash(core)
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "process-bound clean replay evidence changed"
        )


def _verify_formal_tree(
    root: Path,
    members: Mapping[str, Mapping[str, Any]],
    manifest: Mapping[str, Any],
    clean: Mapping[str, Any] | None,
) -> dict[str, tuple[Any, ...]]:
    _validate_byte_bound_manifest(manifest, members)
    expected, expected_directories = _expected_inventory(members, manifest, clean)
    strong = _strong_tree_snapshot(root)
    expected_entries = {".", *expected_directories, *expected}
    if set(strong) != expected_entries:
        raise Phase3H1H4IntegratedGaugeError(
            "formal root/directory/file inventory changed: "
            f"extra={sorted(set(strong) - expected_entries)} "
            f"missing={sorted(expected_entries - set(strong))}"
        )
    root_record = strong["."]
    if root_record[1] != 0o755:
        raise Phase3H1H4IntegratedGaugeError("formal root mode metadata changed")
    for logical in expected_directories:
        record = strong[logical]
        if (
            record[0] != "directory"
            or record[1] != 0o755
            or record[2:4] != root_record[2:4]
        ):
            raise Phase3H1H4IntegratedGaugeError(
                f"formal directory metadata changed: {logical}"
            )
    for logical, artifact in expected.items():
        record = strong[logical]
        if (
            record[0] != "file"
            or record[1] != 0o644
            or record[2:4] != root_record[2:4]
            or record[4] != 1
        ):
            raise Phase3H1H4IntegratedGaugeError(
                f"formal file metadata changed: {logical}"
            )
        stored = _read_exact_artifact(root / PurePosixPath(logical), artifact["content_hash"])
        if stored != artifact:
            raise Phase3H1H4IntegratedGaugeError(
                f"formal artifact envelope differs from reconstruction: {logical}"
            )
    manifest_path = _artifact_path(root, manifest)
    manifest_mtime = manifest_path.stat().st_mtime_ns
    if any((root / PurePosixPath(path)).stat().st_mtime_ns > manifest_mtime for path in members):
        raise Phase3H1H4IntegratedGaugeError(
            "bundle manifest is not build-root-last"
        )
    if clean is not None:
        identity = next(
            artifact
            for artifact in members.values()
            if artifact["artifact_type"] == BUILD_EXECUTION_IDENTITY_TYPE
        )
        _validate_process_bound_clean(
            clean,
            root=root,
            members=members,
            manifest=manifest,
            build_identity_artifact=identity,
        )
        clean_path = _artifact_path(root, clean)
        if clean_path.stat().st_mtime_ns < manifest_mtime:
            raise Phase3H1H4IntegratedGaugeError(
                "clean replay is not terminal-root-last"
            )
    return strong


def build_registered(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    workers: int = 4,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        spec["status"] != BUILD_READY_STATUS
        or registry["registration_state"] != "BUILD_ROOTS_REGISTERED"
        or registry["formal_build_authorized"] is not True
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "formal functional-gauge build is not registered or authorized"
        )
    root = Path(output_root)
    existing = _strong_tree_snapshot(root)
    if any(logical != "." for logical in existing):
        raise Phase3H1H4IntegratedGaugeError(
            "formal build requires an empty real artifact root"
        )
    audit = audit_registered_inputs(spec, workers=workers, enforce_resources=True)
    members, manifest, clean = build_formal_artifacts(spec, audit)
    if clean is not None:
        raise Phase3H1H4IntegratedGaugeError(
            "build phase illegally pre-created clean replay"
    )
    _assert_registered_science_roots(spec, members)
    _require_registered_input_snapshot_unchanged(
        spec, audit, label="formal build write boundary"
    )
    identity_logical = next(
        logical
        for logical, artifact in members.items()
        if artifact["artifact_type"] == BUILD_EXECUTION_IDENTITY_TYPE
    )
    _write_create_once(
        root / PurePosixPath(identity_logical),
        _artifact_bytes(members[identity_logical]),
    )
    for logical, artifact in sorted(members.items()):
        if logical == identity_logical:
            continue
        _write_create_once(root / PurePosixPath(logical), _artifact_bytes(artifact))
    _write_create_once(_artifact_path(root, manifest), _artifact_bytes(manifest))
    verified = _verify_formal_tree(root, members, manifest, None)
    file_count = sum(record[0] == "file" for record in verified.values())
    if file_count != BUILD_OBJECT_COUNT:
        raise Phase3H1H4IntegratedGaugeError("build prefix object count changed")
    identity = members[identity_logical]
    return ReplayResult(
        status=BUILD_WRITTEN_STATUS,
        manifest_sha256=manifest["content_hash"],
        build_execution_identity_sha256=identity["content_hash"],
        clean_replay_sha256=None,
        file_count=BUILD_OBJECT_COUNT,
        write_count=BUILD_OBJECT_COUNT,
        job_count=JOB_COUNT,
        exact_affine_MI_zero_slot_count=EXACT_ZERO_SLOT_COUNT,
        full_H1_H4_functional_gauge_hard_gate=False,
    )


def append_fresh_clean_replay(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    workers: int = 4,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        spec["status"] != BUILD_WRITTEN_STATUS
        or registry["registration_state"] != "BUILD_WRITTEN_REPLAY_REGISTERED"
        or registry["fresh_replay_authorized"] is not True
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "fresh functional-gauge replay is not registered or authorized"
        )
    root = Path(output_root)
    identity_path = (
        root
        / BUILD_EXECUTION_IDENTITY_TYPE
        / f"{registry['build_execution_identity_sha256']}.json"
    )
    build_identity = _read_exact_artifact(
        identity_path, registry["build_execution_identity_sha256"]
    )
    audit = audit_registered_inputs(spec, workers=workers, enforce_resources=True)
    members, manifest = _assemble_formal_prefix(spec, audit, build_identity)
    _assert_registered_prefix_roots(spec, members, manifest)
    stored_manifest = _read_exact_artifact(
        _artifact_path(root, manifest), manifest["content_hash"]
    )
    if stored_manifest != manifest:
        raise Phase3H1H4IntegratedGaugeError(
            "fresh exact science changed the stored manifest bytes"
        )
    before = _verify_formal_tree(root, members, manifest, None)
    prefix_before = _prefix_file_metadata(root, members, manifest)
    clean = _make_process_bound_clean(
        root=root,
        members=members,
        manifest=manifest,
        build_identity_artifact=build_identity,
    )
    if _strong_tree_snapshot(root) != before:
        raise Phase3H1H4IntegratedGaugeError(
            "build prefix strong snapshot changed before clean append"
        )
    _require_registered_input_snapshot_unchanged(
        spec, audit, label="fresh clean append write boundary"
    )
    _write_create_once(_artifact_path(root, clean), _artifact_bytes(clean))
    after = _verify_formal_tree(root, members, manifest, clean)
    if _prefix_file_metadata(root, members, manifest) != prefix_before:
        raise Phase3H1H4IntegratedGaugeError(
            "build prefix file metadata changed before clean append"
        )
    file_count = sum(record[0] == "file" for record in after.values())
    if file_count != TOTAL_REGISTERED_OBJECT_COUNT:
        raise Phase3H1H4IntegratedGaugeError(
            "fresh replay object count changed"
        )
    return ReplayResult(
        status=CLEAN_WRITTEN_STATUS,
        manifest_sha256=manifest["content_hash"],
        build_execution_identity_sha256=build_identity["content_hash"],
        clean_replay_sha256=clean["content_hash"],
        file_count=TOTAL_REGISTERED_OBJECT_COUNT,
        write_count=1,
        job_count=JOB_COUNT,
        exact_affine_MI_zero_slot_count=EXACT_ZERO_SLOT_COUNT,
        full_H1_H4_functional_gauge_hard_gate=False,
    )


def public_zero_write_replay(
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    workers: int = 4,
) -> ReplayResult:
    spec = load_stage_spec(spec_path)
    registry = spec["formal_promotion_registry"]
    if (
        spec["status"] != REGISTERED_STATUS
        or registry["registration_state"] != "FULLY_REGISTERED"
        or registry["public_zero_write_replay_authorized"] is not True
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "public functional-gauge replay is not registered"
        )
    root = Path(output_root)
    before = _strong_tree_snapshot(root)
    build_identity = _read_exact_artifact(
        root
        / BUILD_EXECUTION_IDENTITY_TYPE
        / f"{registry['build_execution_identity_sha256']}.json",
        registry["build_execution_identity_sha256"],
    )
    audit = audit_registered_inputs(spec, workers=workers, enforce_resources=True)
    members, manifest = _assemble_formal_prefix(spec, audit, build_identity)
    _assert_registered_prefix_roots(spec, members, manifest)
    clean = _read_exact_artifact(
        root / CLEAN_TYPE / f"{registry['clean_replay_sha256']}.json",
        registry["clean_replay_sha256"],
    )
    _assert_registered_clean_root(spec, clean)
    verified = _verify_formal_tree(root, members, manifest, clean)
    after = _strong_tree_snapshot(root)
    if (
        before != verified
        or verified != after
    ):
        raise Phase3H1H4IntegratedGaugeError(
            "registered public replay was not strongly zero-write"
        )
    _require_registered_input_snapshot_unchanged(
        spec, audit, label="public replay return boundary"
    )
    return ReplayResult(
        status=REGISTERED_STATUS,
        manifest_sha256=manifest["content_hash"],
        build_execution_identity_sha256=build_identity["content_hash"],
        clean_replay_sha256=clean["content_hash"],
        file_count=TOTAL_REGISTERED_OBJECT_COUNT,
        write_count=0,
        job_count=JOB_COUNT,
        exact_affine_MI_zero_slot_count=EXACT_ZERO_SLOT_COUNT,
        full_H1_H4_functional_gauge_hard_gate=True,
    )


__all__ = [
    "ALLOWED_WORKERS",
    "BLOCKED_STATUS",
    "BUILD_EXECUTION_IDENTITY_TYPE",
    "BUILD_MEMBER_COUNT",
    "BUILD_OBJECT_COUNT",
    "BUILD_READY_STATUS",
    "BUILD_WRITTEN_STATUS",
    "BuildExecutionIdentity",
    "CLEAN_WRITTEN_STATUS",
    "CLEAN_TYPE",
    "CONTRACT_TYPE",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "EXACT_ZERO_SLOT_COUNT",
    "FAMILY_ORDER",
    "FINAL_CANDIDATE_TYPE",
    "INPUT_AUDIT_TYPE",
    "JOB_AUDIT_TYPE",
    "JOB_COUNT",
    "JOB_IDS",
    "Phase3H1H4IntegratedGaugeError",
    "ProductionAuditResult",
    "PROMOTION_BUNDLE_INPUT_BINDING_TYPE",
    "READY_TYPE",
    "REGISTERED_STATUS",
    "ReplayResult",
    "SCIENCE_MEMBER_COUNT",
    "STAGE_ID",
    "TOTAL_REGISTERED_OBJECT_COUNT",
    "append_fresh_clean_replay",
    "audit_evidence_no_store",
    "audit_registered_inputs",
    "audit_stream_bundle",
    "build_formal_artifacts",
    "build_registered",
    "discover_no_store",
    "estimate_resources",
    "inspect_readiness",
    "inspect_resource_gate",
    "load_stage_spec",
    "missing_input_roots",
    "public_zero_write_replay",
    "scientific_stage_spec_hash",
    "validate_final_candidate",
    "validate_stage_spec",
]
