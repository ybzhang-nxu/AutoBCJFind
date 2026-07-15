"""Hardened exact cached functional clearing for the H1/H2 successor.

The active H1/H2 formal successor currently calls the immutable baseline
``build_functional_laurent_candidate``.  That baseline clears 25 related
chart-rational sums independently per profile, repeatedly factoring the same
denominators and rebuilding the same LCM multipliers.  This module provides a
drop-in, target-unread production path which clears the complete valuation,
pole, logarithm, and finite batch through one profile-scoped exact cache.

This checked-in revision is deliberately *not* imported by the active formal
successor.  A full four-profile baseline/cached byte-equivalence campaign is
still unauthorized.  The module may run synthetic and lightweight real-input
checks, and it may write an explicitly requested tamper-evident diagnostic
progress journal, but it never writes a formal artifact.
"""

from __future__ import annotations

import ast
from collections import OrderedDict
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass
import fcntl
import gc
from hashlib import sha256
import json
import multiprocessing
from multiprocessing.connection import Connection, wait
import os
from pathlib import Path, PurePosixPath
import re
import resource
import stat
import sys
from time import perf_counter
from typing import Any, Callable, Mapping, Sequence

import yaml

from .all_plus_nlo_smoke import (
    BOX_KINEMATICS,
    BUBBLE_KINEMATICS,
    LOG_LETTERS,
    MASTER_IDS,
)
from .artifact_dag import canonical_json_bytes, canonical_json_hash
from . import phase3_h1_h2_functional_laurent as baseline
from . import phase3_h1_h2_current_formula_streaming as streaming
from .phase3_h1_h2_current_formula_rational_function_theorem import (
    PROFILE_IDS,
    _poly_text,
    registered_chart_alphabet,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h1_h2_functional_clear_cache_production_5pt.yaml"
)
DEFAULT_PROGRESS_ROOT = ROOT / "runtime/phase3-h1-h2-functional-clear-cache-production"
DEFAULT_CAMPAIGN_ROOT = DEFAULT_PROGRESS_ROOT / "campaigns"
FORMAL_ARTIFACT_ROOT = ROOT / "artifacts/phase3-h1-h2-current-formula-rational-function-theorem"

STAGE_ID = "5pt-phase3-h1-h2-functional-clear-cache-production-v1"
STATUS = "CODE_READY_FULL_PROFILE_AB_AND_SUCCESSOR_INTEGRATION_UNAUTHORIZED"
FULL_AB_AUTHORIZED_STATUS = (
    "FULL_PROFILE_AB_EXECUTION_AUTHORIZED_SUCCESSOR_INTEGRATION_UNAUTHORIZED"
)
FULL_AB_REGISTERED_STATUS = (
    "FULL_PROFILE_AB_REGISTERED_SUCCESSOR_INTEGRATION_PENDING"
)
SPEC_STATUSES = {STATUS, FULL_AB_AUTHORIZED_STATUS, FULL_AB_REGISTERED_STATUS}
BASELINE_CLEAR_CALLS_PER_PROFILE = 25
VALUATION_LABEL_COUNT = 17
PHYSICAL_LABEL_COUNT = 8

POLE_LABELS = ("epsilon^-2", "epsilon^-1")
EXPECTED_BATCH_LABELS = tuple(
    [
        f"valuation/box/{master}/epsilon^{power}"
        for master in BOX_KINEMATICS
        for power in (baseline.FUNCTIONAL_SERIES_MIN_POWER, 0)
    ]
    + [
        f"valuation/bubble/{master}/epsilon^{baseline.FUNCTIONAL_SERIES_MIN_POWER}"
        for master in BUBBLE_KINEMATICS
    ]
    + [
        f"valuation/P5_Dplus2/epsilon^{power}"
        for power in (baseline.FUNCTIONAL_SERIES_MIN_POWER, 0)
    ]
    + [f"pole/{label}" for label in POLE_LABELS]
    + [f"log/{letter}" for letter in LOG_LETTERS]
    + ["finite"]
)

DEFAULT_CACHE_LIMITS = {
    "maximum_denominator_entries": 4_096,
    "maximum_lcm_entries": 256,
    "maximum_multiplier_entries": 65_536,
    "maximum_polynomial_terms_per_cached_object": 2_000_000,
}
MIN_PROFILE_MEM_AVAILABLE_BYTES = 48 * 1024**3
MIN_TWO_LANE_MEM_AVAILABLE_BYTES = 96 * 1024**3
MAX_SWAP_USED_BYTES = 1024**2
CONFLICT_PROCESS_TOKENS = (
    "build_phase3_h1_h2_functional_clear_cache_production.py",
    "build_phase3_h1_h2_current_formula_rational_function_theorem.py",
    "build_stage_s",
    "build_phase3_h3_h4_full_functional_522_source_mi_stream.py",
    "build_phase3_h3_h4_finite_candidate_assembly.py",
)
TWO_LANE_PROFILE_PLAN = (
    ("H1_positive", "H2_parity_swap"),
    ("H1_parity_swap", "H2_positive"),
)
THREAD_ENVIRONMENT_KEYS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)

EXPECTED_SOURCE_PIN_PATHS = {
    "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
    "source_theorem": "src/autobcj_minireplay/phase3_h1_h2_current_formula_rational_function_theorem.py",
    "source_streaming": "src/autobcj_minireplay/phase3_h1_h2_current_formula_streaming.py",
    "source_functional": "src/autobcj_minireplay/phase3_h1_h2_functional_laurent.py",
    "formal_successor": "src/autobcj_minireplay/phase3_h1_h2_rational_function_formal_successor.py",
    "formal_successor_spec": "specs/phase3_h1_h2_rational_function_formal_successor_5pt.yaml",
    "prototype_module": "src/autobcj_minireplay/phase3_h1_h2_functional_clear_cache_prototype.py",
    "prototype_spec": "specs/phase3_h1_h2_functional_clear_cache_prototype_5pt.yaml",
    "production_module": "src/autobcj_minireplay/phase3_h1_h2_functional_clear_cache_production.py",
    "production_cli": "scripts/build_phase3_h1_h2_functional_clear_cache_production.py",
    "production_test": "tests/test_phase3_h1_h2_functional_clear_cache_production.py",
    "production_documentation": "docs/PHASE3_H1_H2_FUNCTIONAL_CLEAR_CACHE_PRODUCTION.md",
}

_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_ZERO_HASH = "0" * 64
_UNREGISTERED = "UNREGISTERED"
_PROFILE_EVENT_COUNT = 39
_GRAPH_EVENT_COUNT = 31


class FunctionalClearCacheProductionError(RuntimeError):
    """A source, exact-cache, progress, resource, or authorization gate failed."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """Recursive duplicate-key rejecting safe loader."""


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
            raise FunctionalClearCacheProductionError("unhashable YAML key") from exc
        if duplicate:
            raise FunctionalClearCacheProductionError(
                f"duplicate production StageSpec key rejected recursively: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FunctionalClearCacheProductionError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FunctionalClearCacheProductionError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise FunctionalClearCacheProductionError(
            f"{label} schema changed: missing={missing}, extra={extra}"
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
        raise FunctionalClearCacheProductionError(f"{label} is not a lowercase SHA-256")
    return str(value)


def _raw_sha256(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise FunctionalClearCacheProductionError(f"cannot read pinned path {path}: {exc}") from exc
    return digest.hexdigest()


def _workspace_path(value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise FunctionalClearCacheProductionError(f"{label} must be a POSIX relative path")
    pure = PurePosixPath(value)
    if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != value:
        raise FunctionalClearCacheProductionError(f"{label} is unsafe")
    path = ROOT / pure
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise FunctionalClearCacheProductionError(f"{label} is absent: {path}") from exc
    if not resolved.is_relative_to(ROOT.resolve()):
        raise FunctionalClearCacheProductionError(f"{label} escapes the repository")
    return path


def _canonical_source_pin_path(value: Any, *, name: str) -> Path:
    """Resolve one fixed source pin while rejecting bytecode aliases."""

    label = f"source_pins.{name}.path"
    if not isinstance(value, str):
        raise FunctionalClearCacheProductionError(f"{label} must be a string")
    logical = PurePosixPath(value)
    if "__pycache__" in logical.parts or logical.suffix in {".pyc", ".pyo"}:
        raise FunctionalClearCacheProductionError(
            f"bytecode source pin forbidden: {name}"
        )
    expected = EXPECTED_SOURCE_PIN_PATHS[name]
    if value != expected:
        raise FunctionalClearCacheProductionError(
            f"noncanonical source-pin path: {name}"
        )
    if expected.endswith(".py") and logical.suffix != ".py":
        raise FunctionalClearCacheProductionError(f"Python source pin required: {name}")
    path = _workspace_path(value, label)
    if path.is_symlink() or not path.resolve(strict=True).is_file():
        raise FunctionalClearCacheProductionError(f"unsafe source pin: {name}")
    return path


def _audit_source_imports(path: Path, *, name: str) -> None:
    """Reject static target imports in every pinned Python source."""

    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise FunctionalClearCacheProductionError(
            f"cannot audit Python source pin {name}: {exc}"
        ) from exc
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    for imported in imports:
        normalized = imported.lstrip(".")
        if any(
            normalized == forbidden
            or normalized.endswith("." + forbidden.rsplit(".", 1)[-1])
            or normalized == forbidden.rsplit(".", 1)[-1]
            for forbidden in FORBIDDEN_TARGET_MODULES
        ):
            raise FunctionalClearCacheProductionError(
                f"forbidden target import in source pin {name}: {imported}"
            )


def _workspace_relative(path: Path, label: str) -> str:
    try:
        resolved = path.resolve(strict=True)
        relative = resolved.relative_to(ROOT.resolve())
    except (OSError, ValueError) as exc:
        raise FunctionalClearCacheProductionError(
            f"{label} is not a repository-contained file"
        ) from exc
    if path.is_symlink() or not resolved.is_file():
        raise FunctionalClearCacheProductionError(f"{label} is not a regular file")
    return relative.as_posix()


def _fsync_directory(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise FunctionalClearCacheProductionError(
            f"cannot fsync directory {path}: {exc}"
        ) from exc


def _ensure_directory_fsynced(path: Path) -> None:
    missing: list[Path] = []
    cursor = path
    while not cursor.exists():
        missing.append(cursor)
        cursor = cursor.parent
    if not cursor.is_dir():
        raise FunctionalClearCacheProductionError(
            f"directory ancestor is not a directory: {cursor}"
        )
    for directory in reversed(missing):
        try:
            directory.mkdir()
        except OSError as exc:
            raise FunctionalClearCacheProductionError(
                f"cannot create evidence directory {directory}: {exc}"
            ) from exc
        _fsync_directory(directory.parent)


def _read_regular_bytes(path: Path, label: str) -> bytes:
    if path.is_symlink():
        raise FunctionalClearCacheProductionError(f"{label} may not be a symlink")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
        try:
            file_stat = os.fstat(descriptor)
            if not stat.S_ISREG(file_stat.st_mode):
                raise FunctionalClearCacheProductionError(
                    f"{label} is not a regular file"
                )
            chunks: list[bytes] = []
            while True:
                block = os.read(descriptor, 1 << 20)
                if not block:
                    break
                chunks.append(block)
            return b"".join(chunks)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise FunctionalClearCacheProductionError(
            f"cannot read {label} at {path}: {exc}"
        ) from exc


def _write_immutable_bytes(path: Path, raw: bytes, label: str) -> None:
    _ensure_directory_fsynced(path.parent)
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
    )
    try:
        descriptor = os.open(path, flags, 0o444)
        try:
            view = memoryview(raw)
            while view:
                written = os.write(descriptor, view)
                if written <= 0:
                    raise OSError("short immutable write")
                view = view[written:]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        _fsync_directory(path.parent)
    except FileExistsError as exc:
        raise FunctionalClearCacheProductionError(
            f"{label} already exists; immutable runs never overwrite"
        ) from exc
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise FunctionalClearCacheProductionError(
            f"cannot persist immutable {label}: {exc}"
        ) from exc


def _json_file_pin(
    path: Path,
    payload: Mapping[str, Any] | Sequence[Any],
    *,
    artifact_type: str,
) -> dict[str, Any]:
    raw = canonical_json_bytes(payload)
    return {
        "path": _workspace_relative(path, artifact_type),
        "raw_sha256": sha256(raw).hexdigest(),
        "content_sha256": canonical_json_hash(payload),
        "byte_count": len(raw),
        "artifact_type": artifact_type,
    }


def _write_immutable_json(
    path: Path,
    payload: Mapping[str, Any] | Sequence[Any],
    *,
    artifact_type: str,
) -> dict[str, Any]:
    raw = canonical_json_bytes(payload)
    _write_immutable_bytes(path, raw, artifact_type)
    return _json_file_pin(path, payload, artifact_type=artifact_type)


def _verify_json_file_pin(
    raw_record: Mapping[str, Any],
    *,
    label: str,
    artifact_type: str,
) -> tuple[dict[str, Any] | list[Any], dict[str, Any]]:
    record = dict(_mapping(raw_record, label))
    _exact_keys(
        record,
        {"path", "raw_sha256", "content_sha256", "byte_count", "artifact_type"},
        label,
    )
    if record["artifact_type"] != artifact_type:
        raise FunctionalClearCacheProductionError(f"{label} artifact type changed")
    path = _workspace_path(record["path"], f"{label}.path")
    raw = _read_regular_bytes(path, label)
    if (
        sha256(raw).hexdigest()
        != _require_hash(record["raw_sha256"], f"{label}.raw_sha256")
        or len(raw) != record["byte_count"]
    ):
        raise FunctionalClearCacheProductionError(f"{label} raw pin changed")
    try:
        payload = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise FunctionalClearCacheProductionError(f"{label} is not canonical JSON") from exc
    if not isinstance(payload, (dict, list)) or canonical_json_bytes(payload) != raw:
        raise FunctionalClearCacheProductionError(f"{label} canonical bytes changed")
    if canonical_json_hash(payload) != _require_hash(
        record["content_sha256"], f"{label}.content_sha256"
    ):
        raise FunctionalClearCacheProductionError(f"{label} content pin changed")
    return payload, record


def _target_guard(label: str) -> None:
    loaded = [name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules]
    if loaded:
        raise FunctionalClearCacheProductionError(
            f"target/benchmark module loaded {label}: {loaded}"
        )


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Exclude authorization/registration state without excluding science.

    The execution-authorized campaign snapshot and a later registered spec must
    have the same scientific hash.  Evidence paths and roots are publication
    state: the validator replays them, but they must not make the science hash
    self-referential.
    """

    view = deepcopy(dict(spec))
    view["status"] = STATUS
    validation = view.get("validation_contract")
    authorization = view.get("authorization")
    claim = view.get("claim_boundary")
    if isinstance(validation, dict):
        validation["full_31_graph_profile_AB_executed"] = False
        validation["full_four_profile_AB_root_sha256"] = _UNREGISTERED
        validation["authorized_campaign_stage_spec_scientific_sha256"] = (
            _UNREGISTERED
        )
        validation["full_profile_AB_evidence_records"] = []
        validation["registration_reverified_from_evidence"] = False
    if isinstance(authorization, dict):
        authorization["full_profile_AB_authorized"] = False
    if isinstance(claim, dict):
        claim["full_profile_AB_verified"] = False
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def validate_stage_spec(
    spec: Mapping[str, Any], *, verify_registered_evidence: bool = True
) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "baseline_hotspot_audit",
            "exact_cache_contract",
            "production_integration_contract",
            "progress_contract",
            "resource_gate",
            "validation_contract",
            "authorization",
            "claim_boundary",
        },
        "production StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["status"] not in SPEC_STATUSES
        or spec["scope"]
        != "target_unread_per_profile_exact_cached_25_functional_clear_batch"
    ):
        raise FunctionalClearCacheProductionError("production StageSpec identity changed")
    pins = _mapping(spec["source_pins"], "source_pins")
    expected_pin_names = set(EXPECTED_SOURCE_PIN_PATHS)
    if set(pins) != expected_pin_names:
        raise FunctionalClearCacheProductionError("source pin inventory changed")
    for name, raw in pins.items():
        record = _mapping(raw, f"source_pins.{name}")
        _exact_keys(record, {"path", "raw_sha256"}, f"source_pins.{name}")
        path = _canonical_source_pin_path(record["path"], name=name)
        if _raw_sha256(path) != _require_hash(
            record["raw_sha256"], f"source_pins.{name}.raw_sha256"
        ):
            raise FunctionalClearCacheProductionError(f"stale source pin: {name}")
        if path.suffix == ".py":
            _audit_source_imports(path, name=name)

    if spec["baseline_hotspot_audit"] != {
        "baseline_entrypoint": "phase3_h1_h2_functional_laurent.build_functional_laurent_candidate",
        "baseline_independent_clear_calls_per_profile": 25,
        "valuation_clear_count": 17,
        "pole_clear_count": 2,
        "log_clear_count": 5,
        "finite_clear_count": 1,
        "repeated_denominator_factorization_identified": True,
        "old_predecessor_five_files_modified": False,
    }:
        raise FunctionalClearCacheProductionError("baseline hotspot audit changed")

    cache = _mapping(spec["exact_cache_contract"], "exact_cache_contract")
    if cache != {
        "scope": "one_profile_one_fresh_process",
        "ordered_batch_label_count": 25,
        "ordered_batch_labels_sha256": canonical_json_hash(list(EXPECTED_BATCH_LABELS)),
        "denominator_factorization_cache": True,
        "observed_signature_LCM_cache": True,
        "signature_denominator_multiplier_cache": True,
        "every_cache_hit_revalidated_exactly": True,
        "lcm_hit_rebuilt_from_registered_factors": True,
        "canonical_context_fingerprint_required": True,
        "derived_profile_factor_caps_required": True,
        "cache_entry_limits": DEFAULT_CACHE_LIMITS,
        "cache_lifetime": "discard_after_profile",
    }:
        raise FunctionalClearCacheProductionError("exact cache contract changed")

    integration = _mapping(
        spec["production_integration_contract"], "production_integration_contract"
    )
    if integration != {
        "drop_in_input_type": "MasterLaurentMapResult",
        "drop_in_output_type": "FunctionalLaurentCandidate",
        "target_unread": True,
        "pole_log_finite_cleared_in_one_batch": True,
        "candidate_transfer_payload_unchanged": True,
        "active_formal_successor_imports_this_module": False,
        "future_successor_switch_requires_registered_full_profile_AB": True,
        "formal_artifact_write_count": 0,
    }:
        raise FunctionalClearCacheProductionError("production integration contract changed")

    progress = _mapping(spec["progress_contract"], "progress_contract")
    if progress != {
        "format": "append_only_canonical_JSONL_SHA256_chain",
        "graph_progress_event_each_completed_graph": True,
        "never_computation_or_resume_input": True,
        "registration_evidence_input": True,
        "baseline_then_cached_canonical_output_snapshots": True,
        "immutable_per_profile_evidence_record": True,
        "formal_artifact": False,
        "explicit_CLI_authorization_required": True,
        "fsync_each_event_and_output": True,
        "fsync_parent_directory_after_each_immutable_write": True,
        "formal_artifact_root_forbidden": True,
    }:
        raise FunctionalClearCacheProductionError("progress contract changed")

    resource_gate = _mapping(spec["resource_gate"], "resource_gate")
    if resource_gate != {
        "standalone_profile_minimum_MemAvailable_bytes": MIN_PROFILE_MEM_AVAILABLE_BYTES,
        "two_lane_minimum_MemAvailable_bytes": MIN_TWO_LANE_MEM_AVAILABLE_BYTES,
        "maximum_SwapUsed_bytes": MAX_SWAP_USED_BYTES,
        "child_thread_count": 1,
        "conflicting_process_tokens": list(CONFLICT_PROCESS_TOKENS),
        "campaign_exclusive_flock_required": True,
        "unique_run_claim_and_flock_required": True,
        "fsynced_resource_reservation_required": True,
        "resource_diagnostics_not_equivalence_evidence": True,
    }:
        raise FunctionalClearCacheProductionError("resource gate changed")

    validation = _mapping(spec["validation_contract"], "validation_contract")
    _exact_keys(
        validation,
        {
            "synthetic_batch_exact_byte_equivalence",
            "synthetic_candidate_integration_exact_byte_equivalence",
            "real_H1_registered_denominator_lightweight_equivalence",
            "factor_cap_context_and_cache_tamper_negative_controls",
            "progress_chain_tamper_and_order_negative_controls",
            "evidence_output_pin_and_structure_tamper_negative_controls",
            "full_31_graph_profile_AB_executed",
            "full_four_profile_AB_root_sha256",
            "authorized_campaign_stage_spec_scientific_sha256",
            "full_profile_AB_evidence_records",
            "registration_reverified_from_evidence",
        },
        "validation_contract",
    )
    expected_validation_static = {
        "synthetic_batch_exact_byte_equivalence": True,
        "synthetic_candidate_integration_exact_byte_equivalence": True,
        "real_H1_registered_denominator_lightweight_equivalence": True,
        "factor_cap_context_and_cache_tamper_negative_controls": True,
        "progress_chain_tamper_and_order_negative_controls": True,
        "evidence_output_pin_and_structure_tamper_negative_controls": True,
    }
    if any(validation[key] != value for key, value in expected_validation_static.items()):
        raise FunctionalClearCacheProductionError("validation contract changed")
    authorization = _mapping(spec["authorization"], "authorization")
    expected_authorization_base = {
        "synthetic_and_lightweight_tests_authorized": True,
        "evidence_progress_write_requires_explicit_CLI_flag": True,
        "active_successor_cached_path_authorized": False,
        "formal_artifact_write_authorized": False,
    }
    _exact_keys(
        authorization,
        {*expected_authorization_base, "full_profile_AB_authorized"},
        "authorization",
    )
    if any(
        authorization[key] != value
        for key, value in expected_authorization_base.items()
    ):
        raise FunctionalClearCacheProductionError("authorization boundary changed")
    claim = _mapping(spec["claim_boundary"], "claim_boundary")
    expected_claim_base = {
        "code_ready": True,
        "synthetic_and_lightweight_AB_verified": True,
        "active_successor_changed": False,
        "target_or_benchmark_imported": False,
        "formal_CAS_written": False,
        "H1_H2_function_theorem_complete_via_cached_path": False,
        "scientific_full_numerator_certificate": False,
    }
    _exact_keys(
        claim,
        {*expected_claim_base, "full_profile_AB_verified"},
        "claim_boundary",
    )
    if any(claim[key] != value for key, value in expected_claim_base.items()):
        raise FunctionalClearCacheProductionError("claim boundary changed")
    if spec["status"] == STATUS:
        expected_dynamic = (
            False,
            False,
            _UNREGISTERED,
            _UNREGISTERED,
            [],
            False,
            False,
        )
    elif spec["status"] == FULL_AB_AUTHORIZED_STATUS:
        expected_dynamic = (
            True,
            False,
            _UNREGISTERED,
            _UNREGISTERED,
            [],
            False,
            False,
        )
    else:
        expected_dynamic = (False, True, None, None, None, True, True)
    (
        expected_full_authorized,
        expected_ab_executed,
        expected_root,
        expected_campaign_science,
        expected_evidence,
        expected_reverified,
        expected_claim,
    ) = expected_dynamic
    if (
        authorization["full_profile_AB_authorized"] is not expected_full_authorized
        or validation["full_31_graph_profile_AB_executed"] is not expected_ab_executed
        or validation["registration_reverified_from_evidence"]
        is not expected_reverified
        or claim["full_profile_AB_verified"] is not expected_claim
    ):
        raise FunctionalClearCacheProductionError(
            "full-profile A/B status, authorization, validation, and claim disagree"
        )
    if expected_root is None:
        _require_hash(
            validation["full_four_profile_AB_root_sha256"],
            "full_four_profile_AB_root_sha256",
        )
    elif validation["full_four_profile_AB_root_sha256"] != expected_root:
        raise FunctionalClearCacheProductionError(
            "full-profile A/B root registration state changed"
        )
    if expected_campaign_science is None:
        campaign_science = _require_hash(
            validation["authorized_campaign_stage_spec_scientific_sha256"],
            "authorized campaign StageSpec science root",
        )
        evidence_records = _sequence(
            validation["full_profile_AB_evidence_records"],
            "registered full-profile A/B evidence records",
        )
        if len(evidence_records) != len(PROFILE_IDS):
            raise FunctionalClearCacheProductionError(
                "registered state requires four evidence records"
            )
        if campaign_science != scientific_stage_spec_hash(spec):
            raise FunctionalClearCacheProductionError(
                "registered campaign science differs from the current normalized science"
            )
        if verify_registered_evidence:
            combined = combine_full_profile_AB_evidence(
                evidence_records,
                expected_campaign_scientific_sha256=campaign_science,
            )
            if (
                combined["full_four_profile_AB_root_sha256"]
                != validation["full_four_profile_AB_root_sha256"]
            ):
                raise FunctionalClearCacheProductionError(
                    "registered four-profile root differs from live evidence replay"
                )
    else:
        if (
            validation["authorized_campaign_stage_spec_scientific_sha256"]
            != expected_campaign_science
            or validation["full_profile_AB_evidence_records"] != expected_evidence
        ):
            raise FunctionalClearCacheProductionError(
                "unregistered state contains campaign evidence or roots"
            )


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FunctionalClearCacheProductionError(
            f"cannot load production StageSpec: {exc}"
        ) from exc
    spec = json.loads(canonical_json_bytes(dict(_mapping(parsed, "production StageSpec"))))
    validate_stage_spec(spec)
    return spec


@dataclass(slots=True)
class CacheStatistics:
    batch_calls: int = 0
    cleared_value_count: int = 0
    factorization_requests: int = 0
    factorization_misses: int = 0
    denominator_hit_revalidations: int = 0
    lcm_requests: int = 0
    lcm_misses: int = 0
    lcm_hit_revalidations: int = 0
    multiplier_requests: int = 0
    multiplier_misses: int = 0
    multiplier_hit_revalidations: int = 0
    polynomial_multiply_add_count: int = 0
    integrity_audit_count: int = 0


@dataclass(frozen=True, slots=True)
class _DenominatorRecord:
    key: str
    denominator: Any
    factors: tuple[tuple[str, int], ...]
    record_sha256: str


@dataclass(frozen=True, slots=True)
class _LCMRecord:
    signature: tuple[tuple[str, int], ...]
    polynomial: Any
    record_sha256: str


@dataclass(frozen=True, slots=True)
class _MultiplierRecord:
    signature: tuple[tuple[str, int], ...]
    denominator_key: str
    polynomial: Any
    record_sha256: str


@dataclass(frozen=True, slots=True)
class _PreparedClear:
    value: baseline.FactoredChartRationalSum
    signature: tuple[tuple[str, int], ...]
    denominators: tuple[_DenominatorRecord, ...]


def _context_fingerprint(context: Any) -> str:
    try:
        generators = [_poly_text(generator) for generator in context.gens()]
        nvars = int(context.nvars())
    except Exception as exc:
        raise FunctionalClearCacheProductionError(
            f"cannot fingerprint polynomial context: {exc}"
        ) from exc
    return canonical_json_hash({"nvars": nvars, "generators": generators})


def _polynomial_payload(polynomial: Any) -> dict[str, Any]:
    return {
        "canonical_text": _poly_text(polynomial),
        "term_count": len(polynomial),
        "context_sha256": _context_fingerprint(polynomial.context()),
    }


class ProfileFunctionalClearCache:
    """Profile-private exact cache with validation on every hit and final audit."""

    def __init__(
        self,
        profile_id: str,
        factor_caps: Mapping[str, int],
        *,
        cache_limits: Mapping[str, int] = DEFAULT_CACHE_LIMITS,
    ) -> None:
        if profile_id not in PROFILE_IDS:
            raise FunctionalClearCacheProductionError(
                f"unknown functional cache profile: {profile_id}"
            )
        registered = set(registered_chart_alphabet())
        caps = dict(_mapping(factor_caps, "functional factor caps"))
        if set(caps) != registered or any(
            type(power) is not int or power < 0 for power in caps.values()
        ):
            raise FunctionalClearCacheProductionError(
                "functional factor-cap alphabet or exponent changed"
            )
        limits = dict(_mapping(cache_limits, "cache limits"))
        if limits != DEFAULT_CACHE_LIMITS:
            raise FunctionalClearCacheProductionError("production cache limits changed")
        self.profile_id = profile_id
        self.factor_caps = dict(sorted(caps.items()))
        self.factor_caps_sha256 = canonical_json_hash(self.factor_caps)
        self.cache_limits = limits
        self.context: Any | None = None
        self.context_sha256: str | None = None
        self.factor_by_text: dict[str, Any] = {}
        self.denominator_cache: dict[str, _DenominatorRecord] = {}
        self.lcm_cache: dict[tuple[tuple[str, int], ...], _LCMRecord] = {}
        self.multiplier_cache: dict[
            tuple[tuple[tuple[str, int], ...], str], _MultiplierRecord
        ] = {}
        self.statistics = CacheStatistics()

    def _require_context(self, context: Any) -> None:
        fingerprint = _context_fingerprint(context)
        if self.context is None:
            self.context = context
            self.context_sha256 = fingerprint
            return
        if self.context != context or self.context_sha256 != fingerprint:
            raise FunctionalClearCacheProductionError(
                "one profile cache received different polynomial contexts"
            )

    def _check_polynomial_size(self, polynomial: Any, label: str) -> None:
        if len(polynomial) > self.cache_limits[
            "maximum_polynomial_terms_per_cached_object"
        ]:
            raise FunctionalClearCacheProductionError(
                f"{label} exceeded the registered cached-polynomial term cap"
            )

    def _denominator_record_hash(
        self, key: str, denominator: Any, factors: Sequence[tuple[str, int]]
    ) -> str:
        return canonical_json_hash(
            {
                "profile_id": self.profile_id,
                "factor_caps_sha256": self.factor_caps_sha256,
                "key": key,
                "denominator": _polynomial_payload(denominator),
                "factors": [list(item) for item in factors],
            }
        )

    def _validate_denominator_record(self, record: _DenominatorRecord) -> None:
        if record.key != _poly_text(record.denominator):
            raise FunctionalClearCacheProductionError(
                "cached denominator canonical key changed"
            )
        if self.context is None or record.denominator.context() != self.context:
            raise FunctionalClearCacheProductionError(
                "cached denominator context changed"
            )
        reconstructed = self.context.constant(1)
        for text, power in record.factors:
            if (
                text not in self.factor_by_text
                or text not in self.factor_caps
                or type(power) is not int
                or power <= 0
                or power > self.factor_caps[text]
            ):
                raise FunctionalClearCacheProductionError(
                    "cached denominator factor/cap record changed"
                )
            factor = self.factor_by_text[text]
            if _poly_text(factor) != text or factor.context() != self.context:
                raise FunctionalClearCacheProductionError(
                    "cached canonical factor object changed"
                )
            reconstructed *= factor**power
        if reconstructed != record.denominator:
            raise FunctionalClearCacheProductionError(
                "cached denominator no longer equals its factorization"
            )
        expected_hash = self._denominator_record_hash(
            record.key, record.denominator, record.factors
        )
        if record.record_sha256 != expected_hash:
            raise FunctionalClearCacheProductionError(
                "cached denominator record commitment changed"
            )

    def _factor_denominator(self, denominator: Any) -> _DenominatorRecord:
        self._require_context(denominator.context())
        self._check_polynomial_size(denominator, "functional denominator")
        self.statistics.factorization_requests += 1
        if not denominator:
            raise ZeroDivisionError("zero functional denominator")
        key = _poly_text(denominator)
        cached = self.denominator_cache.get(key)
        if cached is not None:
            if cached.denominator != denominator:
                raise FunctionalClearCacheProductionError(
                    "canonical denominator text collision"
                )
            self._validate_denominator_record(cached)
            self.statistics.denominator_hit_revalidations += 1
            return cached
        if len(self.denominator_cache) >= self.cache_limits[
            "maximum_denominator_entries"
        ]:
            raise FunctionalClearCacheProductionError(
                "denominator factorization cache entry cap exceeded"
            )
        self.statistics.factorization_misses += 1
        _constant, raw_factors = denominator.factor()
        factors: list[tuple[str, int]] = []
        reconstructed = denominator.context().constant(1)
        for factor, raw_power in raw_factors:
            monic = factor / factor.leading_coefficient()
            text = _poly_text(monic)
            power = int(raw_power)
            if text not in self.factor_caps:
                raise FunctionalClearCacheProductionError(
                    f"denominator left registered alphabet: {text}"
                )
            if power <= 0 or power > self.factor_caps[text]:
                raise FunctionalClearCacheProductionError(
                    f"denominator exceeded registered factor cap: {text}"
                )
            existing = self.factor_by_text.get(text)
            if existing is not None and existing != monic:
                raise FunctionalClearCacheProductionError(
                    "canonical factor text collision"
                )
            self.factor_by_text[text] = monic
            factors.append((text, power))
            reconstructed *= monic**power
        factors.sort()
        if reconstructed != denominator:
            raise FunctionalClearCacheProductionError(
                "functional denominator is not a normalized monic factor product"
            )
        record = _DenominatorRecord(
            key=key,
            denominator=denominator,
            factors=tuple(factors),
            record_sha256=self._denominator_record_hash(key, denominator, factors),
        )
        self._validate_denominator_record(record)
        self.denominator_cache[key] = record
        return record

    def _prepare(self, value: baseline.FactoredChartRationalSum) -> _PreparedClear:
        if not isinstance(value, baseline.FactoredChartRationalSum):
            raise FunctionalClearCacheProductionError(
                "cache input must be a FactoredChartRationalSum"
            )
        self._require_context(value.context)
        observed: dict[str, int] = {}
        denominators: list[_DenominatorRecord] = []
        for term in value.terms:
            if (
                term.numerator.context() != value.context
                or term.denominator.context() != value.context
            ):
                raise FunctionalClearCacheProductionError(
                    "functional term context changed"
                )
            record = self._factor_denominator(term.denominator)
            denominators.append(record)
            for text, power in record.factors:
                observed[text] = max(observed.get(text, 0), power)
        signature = tuple(sorted(observed.items()))
        if any(power > self.factor_caps[text] for text, power in signature):
            raise FunctionalClearCacheProductionError(
                "observed LCM signature exceeded factor caps"
            )
        return _PreparedClear(value, signature, tuple(denominators))

    def _compute_lcm(self, signature: tuple[tuple[str, int], ...]) -> Any:
        if self.context is None:
            raise FunctionalClearCacheProductionError("cache context is absent")
        lcm = self.context.constant(1)
        for text, power in signature:
            if (
                text not in self.factor_by_text
                or text not in self.factor_caps
                or type(power) is not int
                or power <= 0
                or power > self.factor_caps[text]
            ):
                raise FunctionalClearCacheProductionError(
                    "LCM signature left the registered cache/caps"
                )
            lcm *= self.factor_by_text[text] ** power
        self._check_polynomial_size(lcm, "functional LCM")
        return lcm

    def _lcm_record_hash(
        self, signature: tuple[tuple[str, int], ...], polynomial: Any
    ) -> str:
        return canonical_json_hash(
            {
                "profile_id": self.profile_id,
                "signature": [list(item) for item in signature],
                "polynomial": _polynomial_payload(polynomial),
            }
        )

    def _lcm(self, signature: tuple[tuple[str, int], ...]) -> Any:
        self.statistics.lcm_requests += 1
        cached = self.lcm_cache.get(signature)
        if cached is not None:
            reconstructed = self._compute_lcm(signature)
            expected_hash = self._lcm_record_hash(signature, cached.polynomial)
            if (
                cached.signature != signature
                or cached.polynomial != reconstructed
                or cached.record_sha256 != expected_hash
            ):
                raise FunctionalClearCacheProductionError(
                    "cached LCM integrity changed"
                )
            self.statistics.lcm_hit_revalidations += 1
            return cached.polynomial
        if len(self.lcm_cache) >= self.cache_limits["maximum_lcm_entries"]:
            raise FunctionalClearCacheProductionError("LCM cache entry cap exceeded")
        self.statistics.lcm_misses += 1
        lcm = self._compute_lcm(signature)
        record = _LCMRecord(
            signature,
            lcm,
            self._lcm_record_hash(signature, lcm),
        )
        self.lcm_cache[signature] = record
        return lcm

    def _multiplier_record_hash(
        self,
        signature: tuple[tuple[str, int], ...],
        denominator_key: str,
        polynomial: Any,
    ) -> str:
        return canonical_json_hash(
            {
                "profile_id": self.profile_id,
                "signature": [list(item) for item in signature],
                "denominator_key": denominator_key,
                "polynomial": _polynomial_payload(polynomial),
            }
        )

    def _multiplier(
        self,
        signature: tuple[tuple[str, int], ...],
        denominator: _DenominatorRecord,
        lcm: Any,
    ) -> Any:
        self.statistics.multiplier_requests += 1
        key = (signature, denominator.key)
        cached = self.multiplier_cache.get(key)
        if cached is not None:
            expected_hash = self._multiplier_record_hash(
                signature, denominator.key, cached.polynomial
            )
            if (
                cached.signature != signature
                or cached.denominator_key != denominator.key
                or cached.polynomial * denominator.denominator != lcm
                or cached.record_sha256 != expected_hash
            ):
                raise FunctionalClearCacheProductionError(
                    "cached denominator multiplier changed"
                )
            self.statistics.multiplier_hit_revalidations += 1
            return cached.polynomial
        if len(self.multiplier_cache) >= self.cache_limits[
            "maximum_multiplier_entries"
        ]:
            raise FunctionalClearCacheProductionError(
                "denominator multiplier cache entry cap exceeded"
            )
        self.statistics.multiplier_misses += 1
        multiplier = lcm / denominator.denominator
        self._check_polynomial_size(multiplier, "denominator multiplier")
        if multiplier * denominator.denominator != lcm:
            raise FunctionalClearCacheProductionError(
                "functional denominator does not divide its observed LCM"
            )
        record = _MultiplierRecord(
            signature,
            denominator.key,
            multiplier,
            self._multiplier_record_hash(signature, denominator.key, multiplier),
        )
        self.multiplier_cache[key] = record
        return multiplier

    def audit_integrity(self) -> str:
        if self.context is None or self.context_sha256 != _context_fingerprint(self.context):
            raise FunctionalClearCacheProductionError("cached polynomial context changed")
        for key in sorted(self.denominator_cache):
            self._validate_denominator_record(self.denominator_cache[key])
        for signature, record in sorted(self.lcm_cache.items()):
            recomputed = self._compute_lcm(signature)
            if (
                record.signature != signature
                or record.polynomial != recomputed
                or record.record_sha256
                != self._lcm_record_hash(signature, record.polynomial)
            ):
                raise FunctionalClearCacheProductionError("cached LCM integrity changed")
        for key, record in sorted(self.multiplier_cache.items()):
            signature, denominator_key = key
            denominator = self.denominator_cache.get(denominator_key)
            lcm = self.lcm_cache.get(signature)
            if (
                denominator is None
                or lcm is None
                or record.signature != signature
                or record.denominator_key != denominator_key
                or record.polynomial * denominator.denominator != lcm.polynomial
                or record.record_sha256
                != self._multiplier_record_hash(
                    signature, denominator_key, record.polynomial
                )
            ):
                raise FunctionalClearCacheProductionError(
                    "cached multiplier integrity changed"
                )
        self.statistics.integrity_audit_count += 1
        payload = {
            "profile_id": self.profile_id,
            "factor_caps_sha256": self.factor_caps_sha256,
            "context_sha256": self.context_sha256,
            "denominator_records": [
                self.denominator_cache[key].record_sha256
                for key in sorted(self.denominator_cache)
            ],
            "lcm_records": [
                self.lcm_cache[key].record_sha256 for key in sorted(self.lcm_cache)
            ],
            "multiplier_records": [
                self.multiplier_cache[key].record_sha256
                for key in sorted(self.multiplier_cache)
            ],
        }
        return canonical_json_hash(payload)

    def clear_batch(
        self,
        values: Mapping[str, baseline.FactoredChartRationalSum],
        *,
        expected_labels: Sequence[str] | None = None,
        interrupt_check: Callable[[], bool] | None = None,
    ) -> OrderedDict[str, baseline.ClearedChartRational]:
        rows = _mapping(values, "functional clear batch")
        labels = tuple(rows)
        if not labels:
            raise FunctionalClearCacheProductionError("functional clear batch is empty")
        if expected_labels is not None and labels != tuple(expected_labels):
            raise FunctionalClearCacheProductionError(
                "functional clear batch label order changed"
            )
        if interrupt_check is not None and interrupt_check():
            raise FunctionalClearCacheProductionError(
                "functional clear batch interrupted before preparation"
            )
        prepared = OrderedDict((label, self._prepare(rows[label])) for label in labels)
        self.statistics.batch_calls += 1
        self.statistics.cleared_value_count += len(prepared)
        output: OrderedDict[str, baseline.ClearedChartRational] = OrderedDict()
        for label, row in prepared.items():
            if interrupt_check is not None and interrupt_check():
                raise FunctionalClearCacheProductionError(
                    f"functional clear batch interrupted before {label}"
                )
            lcm = self._lcm(row.signature)
            numerator = row.value.context.constant(0)
            for term, denominator in zip(
                row.value.terms, row.denominators, strict=True
            ):
                if interrupt_check is not None and interrupt_check():
                    raise FunctionalClearCacheProductionError(
                        f"functional clear batch interrupted during {label}"
                    )
                multiplier = self._multiplier(row.signature, denominator, lcm)
                numerator += term.numerator * multiplier
                self.statistics.polynomial_multiply_add_count += 1
            observed = dict(row.signature)
            output[label] = baseline.ClearedChartRational(
                numerator=numerator,
                denominator=lcm,
                factor_powers=tuple(
                    (text, observed.get(text, 0)) for text in self.factor_caps
                ),
            )
        self.audit_integrity()
        return output


def _sum_values(
    values: Sequence[baseline.FactoredChartRationalSum], context: Any
) -> baseline.FactoredChartRationalSum:
    accumulator = baseline.ChartRationalAccumulator(context)
    for value in values:
        accumulator.extend(value)
    return accumulator.freeze()


def _validate_master_series(series: baseline.FunctionalMasterSeries) -> None:
    if series.profile_id not in PROFILE_IDS:
        raise FunctionalClearCacheProductionError("functional series profile changed")
    if tuple(series.coefficients) != tuple(MASTER_IDS):
        raise FunctionalClearCacheProductionError("functional series master order changed")
    expected_powers = tuple(
        range(
            baseline.FUNCTIONAL_SERIES_MIN_POWER,
            baseline.FUNCTIONAL_SERIES_MAX_POWER + 1,
        )
    )
    for master in MASTER_IDS:
        if tuple(series.coefficients[master]) != expected_powers:
            raise FunctionalClearCacheProductionError(
                f"functional series power order changed for {master}"
            )
        if any(
            not isinstance(value, baseline.FactoredChartRationalSum)
            for value in series.coefficients[master].values()
        ):
            raise FunctionalClearCacheProductionError(
                f"functional series value type changed for {master}"
            )
    derived = baseline.derive_functional_factor_caps(series.profile_id)
    if dict(series.factor_caps) != derived:
        raise FunctionalClearCacheProductionError(
            "functional series factor caps differ from the derived profile caps"
        )


@dataclass(frozen=True, slots=True)
class PreparedFunctionalBatch:
    series: baseline.FunctionalMasterSeries
    values: OrderedDict[str, baseline.FactoredChartRationalSum]


def prepare_functional_clear_batch(
    series: baseline.FunctionalMasterSeries,
) -> PreparedFunctionalBatch:
    """Build the exact 17 valuation + 2 pole + 5 log + finite batch."""

    _validate_master_series(series)
    chart = baseline._chart_context()
    invariants = dict(
        zip(
            ("s12", "s23", "s34", "s45", "s51"),
            baseline.build_spinor_chart().adjacent_invariants(),
            strict=True,
        )
    )

    def coefficient(master: str, power: int) -> baseline.FactoredChartRationalSum:
        return series.coefficients[master][power]

    values: OrderedDict[str, baseline.FactoredChartRationalSum] = OrderedDict()
    for master in BOX_KINEMATICS:
        for power in (baseline.FUNCTIONAL_SERIES_MIN_POWER, 0):
            values[f"valuation/box/{master}/epsilon^{power}"] = coefficient(
                master, power
            )
    for master in BUBBLE_KINEMATICS:
        power = baseline.FUNCTIONAL_SERIES_MIN_POWER
        values[f"valuation/bubble/{master}/epsilon^{power}"] = coefficient(
            master, power
        )
    for power in (baseline.FUNCTIONAL_SERIES_MIN_POWER, 0):
        values[f"valuation/P5_Dplus2/epsilon^{power}"] = coefficient(
            "P5_Dplus2", power
        )

    double_pole_terms: list[baseline.FactoredChartRationalSum] = []
    single_pole_terms: list[baseline.FactoredChartRationalSum] = []
    log_terms: dict[str, list[baseline.FactoredChartRationalSum]] = {
        letter: [] for letter in LOG_LETTERS
    }
    finite_terms: list[baseline.FactoredChartRationalSum] = []
    for master, (s_name, t_name, mass_name) in BOX_KINEMATICS.items():
        scale_denominator = invariants[s_name] * invariants[t_name]
        c0 = coefficient(master, 0).multiply(2, scale_denominator)
        c1 = coefficient(master, 1).multiply(2, scale_denominator)
        c2 = coefficient(master, 2).multiply(2, scale_denominator)
        double_pole_terms.append(c0)
        single_pole_terms.append(c1)
        log_terms[f"L_{mass_name}"].append(c1)
        log_terms[f"L_{s_name}"].append(c1.multiply(-1))
        log_terms[f"L_{t_name}"].append(c1.multiply(-1))
        finite_terms.append(c2)
    for master, invariant_name in BUBBLE_KINEMATICS.items():
        u0 = coefficient(master, 0)
        u1 = coefficient(master, 1)
        single_pole_terms.append(u0)
        log_terms[f"L_{invariant_name}"].append(u0.multiply(-1))
        finite_terms.extend((u0.multiply(2), u1))
    values["pole/epsilon^-2"] = _sum_values(double_pole_terms, chart)
    values["pole/epsilon^-1"] = _sum_values(single_pole_terms, chart)
    for letter in LOG_LETTERS:
        values[f"log/{letter}"] = _sum_values(log_terms[letter], chart)
    values["finite"] = _sum_values(finite_terms, chart)
    if tuple(values) != EXPECTED_BATCH_LABELS or len(values) != BASELINE_CLEAR_CALLS_PER_PROFILE:
        raise FunctionalClearCacheProductionError(
            "functional 25-value batch construction changed"
        )
    return PreparedFunctionalBatch(series=series, values=values)


def build_candidate_from_prepared_batch(
    prepared: PreparedFunctionalBatch,
    cleared: Mapping[str, baseline.ClearedChartRational],
    *,
    complete_31_graph_stream: bool,
    require_complete: bool = True,
    require_cancellation: bool = True,
) -> baseline.FunctionalLaurentCandidate:
    """Assemble the immutable baseline candidate type from exact cached output."""

    if tuple(cleared) != EXPECTED_BATCH_LABELS:
        raise FunctionalClearCacheProductionError("cleared functional batch order changed")
    if require_complete and complete_31_graph_stream is not True:
        raise baseline.FunctionalLaurentError(
            "functional candidate requires all 31 graphs"
        )
    box_checks = [
        cleared[f"valuation/box/{master}/epsilon^{power}"].is_zero
        for master in BOX_KINEMATICS
        for power in (baseline.FUNCTIONAL_SERIES_MIN_POWER, 0)
    ]
    bubble_checks = [
        cleared[
            f"valuation/bubble/{master}/epsilon^{baseline.FUNCTIONAL_SERIES_MIN_POWER}"
        ].is_zero
        for master in BUBBLE_KINEMATICS
    ]
    p5_checks = [
        cleared[f"valuation/P5_Dplus2/epsilon^{power}"].is_zero
        for power in (baseline.FUNCTIONAL_SERIES_MIN_POWER, 0)
    ]
    box_ok, bubble_ok, p5_ok = all(box_checks), all(bubble_checks), all(p5_checks)
    if require_cancellation and not box_ok:
        raise baseline.FunctionalLaurentError(
            "a box coefficient has valuation below epsilon^1"
        )
    if require_cancellation and not bubble_ok:
        raise baseline.FunctionalLaurentError(
            "a bubble coefficient has negative epsilon valuation"
        )
    if require_cancellation and not p5_ok:
        raise baseline.FunctionalLaurentError(
            "P5 coefficient valuation is below epsilon^1"
        )
    poles = OrderedDict(
        (label, cleared[f"pole/{label}"]) for label in POLE_LABELS
    )
    logs = OrderedDict((letter, cleared[f"log/{letter}"]) for letter in LOG_LETTERS)
    poles_logs_zero = all(value.is_zero for value in poles.values()) and all(
        value.is_zero for value in logs.values()
    )
    if require_cancellation and not poles_logs_zero:
        first = next(
            label
            for label, value in (*poles.items(), *logs.items())
            if not value.is_zero
        )
        raise baseline.FunctionalLaurentError(
            f"first functional pole/log residual: {first}"
        )
    finite_sum = prepared.values["finite"]
    finite_cleared = cleared["finite"]
    candidate = finite_cleared.canonical_fraction()
    eligible = (
        complete_31_graph_stream
        and box_ok
        and bubble_ok
        and p5_ok
        and poles_logs_zero
    )
    return baseline.FunctionalLaurentCandidate(
        profile_id=prepared.series.profile_id,
        master_series=prepared.series,
        epsilon_pole_residuals=poles,
        formal_log_residuals=logs,
        finite_sum=finite_sum,
        finite_cleared=finite_cleared,
        candidate_fraction=candidate,
        box_valuation_at_least_one=box_ok,
        bubble_valuation_at_least_zero=bubble_ok,
        p5_valuation_at_least_one=p5_ok,
        all_poles_and_logs_zero=poles_logs_zero,
        eligible_for_candidate_freeze=eligible,
    )


def _cleared_payload(value: baseline.ClearedChartRational) -> dict[str, Any]:
    return {
        "numerator": _poly_text(value.numerator),
        "denominator": _poly_text(value.denominator),
        "factor_powers": [list(item) for item in value.factor_powers],
        "canonical_fraction": value.canonical_fraction().payload(),
    }


def _factored_sum_payload(value: baseline.FactoredChartRationalSum) -> dict[str, Any]:
    return {
        "terms": [
            {
                "numerator": _poly_text(term.numerator),
                "denominator": _poly_text(term.denominator),
            }
            for term in value.terms
        ]
    }


def functional_candidate_equivalence_payload(
    candidate: baseline.FunctionalLaurentCandidate,
) -> dict[str, Any]:
    return {
        "profile_id": candidate.profile_id,
        "epsilon_pole_residuals": {
            label: _cleared_payload(candidate.epsilon_pole_residuals[label])
            for label in POLE_LABELS
        },
        "formal_log_residuals": {
            letter: _cleared_payload(candidate.formal_log_residuals[letter])
            for letter in LOG_LETTERS
        },
        "finite_sum": _factored_sum_payload(candidate.finite_sum),
        "finite_cleared": _cleared_payload(candidate.finite_cleared),
        "candidate_fraction": candidate.candidate_fraction.payload(),
        "box_valuation_at_least_one": candidate.box_valuation_at_least_one,
        "bubble_valuation_at_least_zero": candidate.bubble_valuation_at_least_zero,
        "p5_valuation_at_least_one": candidate.p5_valuation_at_least_one,
        "all_poles_and_logs_zero": candidate.all_poles_and_logs_zero,
        "eligible_for_candidate_freeze": candidate.eligible_for_candidate_freeze,
    }


@dataclass(frozen=True, slots=True)
class CachedFunctionalCandidateBuild:
    candidate: baseline.FunctionalLaurentCandidate
    candidate_equivalence_sha256: str
    candidate_equivalence_bytes_sha256: str
    cache_integrity_sha256: str
    cache_statistics: Mapping[str, int]
    wall_seconds: float
    baseline_AB_executed: bool
    baseline_AB_exact_bytes_equal: bool
    baseline_equivalence_sha256: str | None
    baseline_output_pin: Mapping[str, Any] | None
    cached_output_pin: Mapping[str, Any] | None
    target_modules_imported: bool
    formal_CAS_written: bool


@dataclass(slots=True)
class ProfileABOutputWriter:
    """Persist baseline first and cached second as immutable canonical JSON."""

    run_directory: Path
    _next_kind: str = "baseline"
    baseline_pin: Mapping[str, Any] | None = None
    cached_pin: Mapping[str, Any] | None = None

    def write(self, kind: str, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        if kind != self._next_kind or kind not in {"baseline", "cached"}:
            raise FunctionalClearCacheProductionError(
                "full-profile output snapshots must be baseline-first/cached-second"
            )
        filename = (
            "01-baseline-reference.json"
            if kind == "baseline"
            else "02-cached-candidate.json"
        )
        artifact_type = (
            "Phase3H1H2FullProfileABBaselineOutput"
            if kind == "baseline"
            else "Phase3H1H2FullProfileABCachedOutput"
        )
        pin = _write_immutable_json(
            self.run_directory / filename,
            payload,
            artifact_type=artifact_type,
        )
        if kind == "baseline":
            self.baseline_pin = pin
            self._next_kind = "cached"
        else:
            self.cached_pin = pin
            self._next_kind = "complete"
        return pin

    def require_complete(self) -> tuple[Mapping[str, Any], Mapping[str, Any]]:
        if (
            self._next_kind != "complete"
            or self.baseline_pin is None
            or self.cached_pin is None
        ):
            raise FunctionalClearCacheProductionError(
                "baseline/cached output snapshot chain is incomplete"
            )
        return self.baseline_pin, self.cached_pin


class AppendOnlyProgressJournal:
    """Fsync'd canonical JSONL hash chain; never a computation/resume input."""

    def __init__(
        self,
        path: str | Path,
        *,
        allowed_root: str | Path,
        run_id: str,
        stage_spec_scientific_sha256: str,
        allow_write: bool = False,
        read_only: bool = False,
    ) -> None:
        if allow_write is read_only:
            raise FunctionalClearCacheProductionError(
                "progress journal authorization requires exactly one of write/read-only"
            )
        if _RUN_ID_RE.fullmatch(run_id) is None:
            raise FunctionalClearCacheProductionError("unsafe progress run_id")
        self.allowed_root = Path(allowed_root).resolve(strict=False)
        self.path = Path(path).resolve(strict=False)
        try:
            self.path.relative_to(self.allowed_root)
        except ValueError as exc:
            raise FunctionalClearCacheProductionError(
                "progress journal path escapes its allowed root"
            ) from exc
        formal_root = FORMAL_ARTIFACT_ROOT.resolve(strict=False)
        if self.path == formal_root or self.path.is_relative_to(formal_root):
            raise FunctionalClearCacheProductionError(
                "progress journal may not enter the formal artifact root"
            )
        if self.path.exists() and self.path.is_symlink():
            raise FunctionalClearCacheProductionError("progress journal may not be a symlink")
        self.run_id = run_id
        self.allow_write = allow_write
        self.spec_hash = _require_hash(
            stage_spec_scientific_sha256, "progress StageSpec hash"
        )

    @staticmethod
    def _scientific_event(record: Mapping[str, Any]) -> dict[str, Any]:
        return {
            key: record[key]
            for key in (
                "schema_version",
                "stage_id",
                "run_id",
                "stage_spec_scientific_sha256",
                "sequence",
                "previous_event_sha256",
                "event",
                "payload",
            )
        }

    def _parse(self, raw: bytes) -> list[dict[str, Any]]:
        if not raw:
            return []
        if not raw.endswith(b"\n"):
            raise FunctionalClearCacheProductionError(
                "progress journal has a truncated final record"
            )
        records: list[dict[str, Any]] = []
        previous = _ZERO_HASH
        for index, line in enumerate(raw.splitlines()):
            try:
                value = json.loads(line.decode("utf-8"))
            except (UnicodeError, json.JSONDecodeError) as exc:
                raise FunctionalClearCacheProductionError(
                    f"progress journal record {index} is invalid JSON"
                ) from exc
            record = dict(_mapping(value, f"progress journal record {index}"))
            _exact_keys(
                record,
                {
                    "schema_version",
                    "stage_id",
                    "run_id",
                    "stage_spec_scientific_sha256",
                    "sequence",
                    "previous_event_sha256",
                    "event",
                    "payload",
                    "event_sha256",
                },
                f"progress journal record {index}",
            )
            if (
                record["schema_version"] != 1
                or record["stage_id"] != STAGE_ID
                or record["run_id"] != self.run_id
                or record["stage_spec_scientific_sha256"] != self.spec_hash
                or record["sequence"] != index
                or record["previous_event_sha256"] != previous
                or not isinstance(record["event"], str)
                or not record["event"]
                or not isinstance(record["payload"], dict)
            ):
                raise FunctionalClearCacheProductionError(
                    f"progress journal chain/order changed at record {index}"
                )
            expected = canonical_json_hash(self._scientific_event(record))
            if record["event_sha256"] != expected:
                raise FunctionalClearCacheProductionError(
                    f"progress journal event hash changed at record {index}"
                )
            previous = expected
            records.append(record)
        return records

    def verify(self) -> tuple[dict[str, Any], ...]:
        if not self.path.exists():
            return ()
        if self.path.is_symlink() or not self.path.is_file():
            raise FunctionalClearCacheProductionError("unsafe progress journal file")
        return tuple(self._parse(_read_regular_bytes(self.path, "progress journal")))

    def append(self, event: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        if self.allow_write is not True:
            raise FunctionalClearCacheProductionError(
                "read-only progress journal cannot append"
            )
        if not isinstance(event, str) or not event or len(event) > 128:
            raise FunctionalClearCacheProductionError("invalid progress event name")
        safe_payload = json.loads(canonical_json_bytes(dict(_mapping(payload, "progress payload"))))
        _ensure_directory_fsynced(self.path.parent)
        if self.path.exists() and self.path.is_symlink():
            raise FunctionalClearCacheProductionError("progress journal became a symlink")
        existed = self.path.exists()
        flags = (
            os.O_RDWR
            | os.O_APPEND
            | os.O_CREAT
            | getattr(os, "O_NOFOLLOW", 0)
        )
        descriptor = os.open(self.path, flags, 0o600)
        with os.fdopen(descriptor, "a+b", closefd=True) as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            handle.seek(0)
            records = self._parse(handle.read())
            previous = records[-1]["event_sha256"] if records else _ZERO_HASH
            record = {
                "schema_version": 1,
                "stage_id": STAGE_ID,
                "run_id": self.run_id,
                "stage_spec_scientific_sha256": self.spec_hash,
                "sequence": len(records),
                "previous_event_sha256": previous,
                "event": event,
                "payload": safe_payload,
            }
            record["event_sha256"] = canonical_json_hash(
                self._scientific_event(record)
            )
            handle.seek(0, os.SEEK_END)
            handle.write(canonical_json_bytes(record) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
            _fsync_directory(self.path.parent)
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        if not existed:
            _fsync_directory(self.path.parent)
        return record

    def evidence_pin(self) -> dict[str, Any]:
        records = self.verify()
        raw = _read_regular_bytes(self.path, "progress journal")
        return {
            "path": _workspace_relative(self.path, "progress journal"),
            "raw_sha256": sha256(raw).hexdigest(),
            "content_sha256": canonical_json_hash(list(records)),
            "byte_count": len(raw),
            "event_count": len(records),
            "terminal_event_sha256": (
                records[-1]["event_sha256"] if records else _ZERO_HASH
            ),
            "artifact_type": "Phase3H1H2FullProfileABProgressJournal",
        }

    def seal(self) -> dict[str, Any]:
        if self.allow_write is not True:
            raise FunctionalClearCacheProductionError(
                "read-only progress journal cannot be sealed"
            )
        try:
            os.chmod(self.path, 0o444, follow_symlinks=False)
            descriptor = os.open(
                self.path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            )
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            _fsync_directory(self.path.parent)
        except OSError as exc:
            raise FunctionalClearCacheProductionError(
                f"cannot seal progress journal: {exc}"
            ) from exc
        return self.evidence_pin()


@dataclass(slots=True)
class ProfileProgressRecorder:
    journal: AppendOnlyProgressJournal
    profile_id: str
    _next_index: int = 0
    _last_graph_ordinal: int = 0

    EVENT_ORDER = (
        "profile_started",
        "master_map_ready",
        "baseline_reference_started",
        "baseline_reference_ready",
        "functional_batch_prepared",
        "cached_batch_cleared",
        "baseline_AB_verified",
        "profile_complete",
    )

    def emit(self, event: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        if self.profile_id not in PROFILE_IDS:
            raise FunctionalClearCacheProductionError("progress profile changed")
        if self._next_index >= len(self.EVENT_ORDER) or event != self.EVENT_ORDER[
            self._next_index
        ]:
            raise FunctionalClearCacheProductionError(
                "profile progress event order changed"
            )
        record = self.journal.append(
            event,
            {"profile_id": self.profile_id, **dict(payload)},
        )
        self._next_index += 1
        return record

    def emit_graph_progress(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Persist a completed graph while awaiting ``master_map_ready``."""

        if self.profile_id not in PROFILE_IDS or self._next_index != 1:
            raise FunctionalClearCacheProductionError(
                "graph progress is only valid after profile start and before master-map completion"
            )
        diagnostic = dict(_mapping(payload, "graph progress payload"))
        ordinal = diagnostic.get("graph_ordinal")
        graph_id = diagnostic.get("graph_id")
        if (
            type(ordinal) is not int
            or ordinal != self._last_graph_ordinal + 1
            or not isinstance(graph_id, str)
            or not graph_id
        ):
            raise FunctionalClearCacheProductionError(
                "graph progress ordinal or graph id changed"
            )
        record = self.journal.append(
            "graph_progress",
            {"profile_id": self.profile_id, **diagnostic},
        )
        self._last_graph_ordinal = ordinal
        return record


def build_cached_candidate_with_report(
    result: streaming.MasterLaurentMapResult,
    *,
    require_complete: bool = True,
    require_cancellation: bool = True,
    require_baseline_byte_equivalence: bool = False,
    interrupt_check: Callable[[], bool] | None = None,
    progress: ProfileProgressRecorder | None = None,
    output_writer: ProfileABOutputWriter | None = None,
) -> CachedFunctionalCandidateBuild:
    """Compute one exact cached candidate; optionally shadow the baseline bytewise."""

    _target_guard("before cached candidate")
    if not isinstance(result, streaming.MasterLaurentMapResult):
        raise FunctionalClearCacheProductionError(
            "cached production path requires MasterLaurentMapResult"
        )
    if result.profile_id not in PROFILE_IDS:
        raise FunctionalClearCacheProductionError("master map profile changed")
    if output_writer is not None and not require_baseline_byte_equivalence:
        raise FunctionalClearCacheProductionError(
            "persistent output snapshots require baseline A/B"
        )
    if progress is not None:
        progress.emit(
            "master_map_ready",
            {
                "complete_31_graph_stream": result.complete_31_graph_stream,
                "graph_count": len(result.graph_ids),
                "source_union_count": result.source_union_count,
            },
        )
    started = perf_counter()
    baseline_root: str | None = None
    baseline_output_pin: Mapping[str, Any] | None = None
    cached_output_pin: Mapping[str, Any] | None = None
    reference_payload: dict[str, Any] | None = None
    reference_bytes: bytes | None = None
    if require_baseline_byte_equivalence:
        if progress is not None:
            progress.emit(
                "baseline_reference_started",
                {"immutable_baseline": True, "target_unread": True},
            )
        reference = baseline.build_functional_laurent_candidate(
            result,
            require_complete=require_complete,
            require_cancellation=require_cancellation,
        )
        reference_payload = functional_candidate_equivalence_payload(reference)
        reference_bytes = canonical_json_bytes(reference_payload)
        baseline_root = canonical_json_hash(reference_payload)
        if output_writer is not None:
            baseline_output_pin = output_writer.write("baseline", reference_payload)
        del reference
        gc.collect()
        try:
            import ctypes

            trim = getattr(ctypes.CDLL(None), "malloc_trim", None)
            if trim is not None:
                trim(0)
        except Exception:
            pass
        if progress is not None:
            progress.emit(
                "baseline_reference_ready",
                {
                    "baseline_equivalence_sha256": baseline_root,
                    "baseline_output_pin": baseline_output_pin,
                    "baseline_large_objects_released_before_cached_path": True,
                },
            )
    series = baseline.expand_master_laurent_map(result)
    prepared = prepare_functional_clear_batch(series)
    if progress is not None:
        progress.emit(
            "functional_batch_prepared",
            {
                "ordered_batch_label_count": len(prepared.values),
                "ordered_batch_labels_sha256": canonical_json_hash(
                    list(prepared.values)
                ),
            },
        )
    cache = ProfileFunctionalClearCache(result.profile_id, series.factor_caps)
    cleared = cache.clear_batch(
        prepared.values,
        expected_labels=EXPECTED_BATCH_LABELS,
        interrupt_check=interrupt_check,
    )
    cache_integrity = cache.audit_integrity()
    candidate = build_candidate_from_prepared_batch(
        prepared,
        cleared,
        complete_31_graph_stream=result.complete_31_graph_stream,
        require_complete=require_complete,
        require_cancellation=require_cancellation,
    )
    payload = functional_candidate_equivalence_payload(candidate)
    payload_bytes = canonical_json_bytes(payload)
    payload_root = canonical_json_hash(payload)
    if output_writer is not None:
        if not require_baseline_byte_equivalence:
            raise FunctionalClearCacheProductionError(
                "persistent output snapshots require baseline A/B"
            )
        cached_output_pin = output_writer.write("cached", payload)
    if progress is not None:
        progress.emit(
            "cached_batch_cleared",
            {
                "candidate_equivalence_sha256": payload_root,
                "cached_output_pin": cached_output_pin,
                "cache_integrity_sha256": cache_integrity,
                "cache_statistics": asdict(cache.statistics),
            },
        )
    baseline_equal = False
    if require_baseline_byte_equivalence:
        if reference_payload is None or reference_bytes is None or baseline_root is None:
            raise FunctionalClearCacheProductionError(
                "baseline A/B reference state was lost"
            )
        if reference_payload != payload or reference_bytes != payload_bytes:
            raise FunctionalClearCacheProductionError(
                "cached candidate differs from baseline exact canonical bytes"
            )
        baseline_equal = True
        if progress is not None:
            progress.emit(
                "baseline_AB_verified",
                {
                    "cached_equivalence_sha256": payload_root,
                    "baseline_equivalence_sha256": baseline_root,
                    "exact_canonical_bytes_equal": True,
                },
            )
    elif progress is not None:
        raise FunctionalClearCacheProductionError(
            "persistent profile progress requires baseline A/B in this revision"
        )
    _target_guard("after cached candidate")
    report = CachedFunctionalCandidateBuild(
        candidate=candidate,
        candidate_equivalence_sha256=payload_root,
        candidate_equivalence_bytes_sha256=sha256(payload_bytes).hexdigest(),
        cache_integrity_sha256=cache_integrity,
        cache_statistics=asdict(cache.statistics),
        wall_seconds=perf_counter() - started,
        baseline_AB_executed=require_baseline_byte_equivalence,
        baseline_AB_exact_bytes_equal=baseline_equal,
        baseline_equivalence_sha256=baseline_root,
        baseline_output_pin=baseline_output_pin,
        cached_output_pin=cached_output_pin,
        target_modules_imported=False,
        formal_CAS_written=False,
    )
    if progress is not None:
        progress.emit(
            "profile_complete",
            {
                "candidate_equivalence_sha256": payload_root,
                "baseline_AB_exact_bytes_equal": baseline_equal,
                "formal_CAS_written": False,
            },
        )
    return report


def build_functional_laurent_candidate_cached(
    result: streaming.MasterLaurentMapResult,
    *,
    require_complete: bool = True,
    require_cancellation: bool = True,
    interrupt_check: Callable[[], bool] | None = None,
) -> baseline.FunctionalLaurentCandidate:
    """Drop-in candidate API for a future, separately authorized successor switch."""

    return build_cached_candidate_with_report(
        result,
        require_complete=require_complete,
        require_cancellation=require_cancellation,
        require_baseline_byte_equivalence=False,
        interrupt_check=interrupt_check,
    ).candidate


def compare_clear_batch_with_baseline(
    *,
    profile_id: str,
    factor_caps: Mapping[str, int],
    values: Mapping[str, baseline.FactoredChartRationalSum],
    repeats: int = 2,
) -> dict[str, Any]:
    """Bounded exact batch A/B used by synthetic and real-denominator tests."""

    if type(repeats) is not int or not 1 <= repeats <= 8:
        raise FunctionalClearCacheProductionError("batch A/B repeats must be 1..8")
    _target_guard("before lightweight A/B")
    rows = _mapping(values, "lightweight A/B values")
    baseline_started = perf_counter()
    reference: dict[str, baseline.ClearedChartRational] = {}
    for _ in range(repeats):
        reference = {
            label: rows[label].cleared(factor_caps=factor_caps) for label in rows
        }
    baseline_seconds = perf_counter() - baseline_started
    cache = ProfileFunctionalClearCache(profile_id, factor_caps)
    cached_started = perf_counter()
    cached: Mapping[str, baseline.ClearedChartRational] = {}
    for _ in range(repeats):
        cached = cache.clear_batch(rows)
    cached_seconds = perf_counter() - cached_started
    reference_payload = {
        label: _cleared_payload(reference[label]) for label in rows
    }
    cached_payload = {label: _cleared_payload(cached[label]) for label in rows}
    reference_bytes = canonical_json_bytes(reference_payload)
    cached_bytes = canonical_json_bytes(cached_payload)
    if reference_payload != cached_payload or reference_bytes != cached_bytes:
        raise FunctionalClearCacheProductionError(
            "cached clear batch differs from baseline exact canonical bytes"
        )
    _target_guard("after lightweight A/B")
    return {
        "profile_id": profile_id,
        "label_order": list(rows),
        "repeat_count": repeats,
        "baseline_canonical_bytes_sha256": sha256(reference_bytes).hexdigest(),
        "cached_canonical_bytes_sha256": sha256(cached_bytes).hexdigest(),
        "equivalence_payload_sha256": canonical_json_hash(cached_payload),
        "exact_numerator_denominator_factor_powers_fraction_and_bytes_equal": True,
        "baseline_wall_seconds": baseline_seconds,
        "cached_wall_seconds": cached_seconds,
        "observed_wall_speedup_ratio": (
            baseline_seconds / cached_seconds if cached_seconds else None
        ),
        "baseline_factorization_request_count": repeats
        * sum(len(value.terms) for value in rows.values()),
        "cache_statistics": asdict(cache.statistics),
        "cache_entry_counts": {
            "denominator": len(cache.denominator_cache),
            "lcm": len(cache.lcm_cache),
            "multiplier": len(cache.multiplier_cache),
        },
        "cache_integrity_sha256": cache.audit_integrity(),
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "full_31_graph_profile_executed": False,
        "target_or_benchmark_imported": False,
        "formal_CAS_written": False,
        "resource_diagnostics_are_not_promotion_evidence": True,
    }


def _factored_sum(
    context: Any,
    entries: Sequence[tuple[Any, Any]],
) -> baseline.FactoredChartRationalSum:
    accumulator = baseline.ChartRationalAccumulator(context)
    for numerator, denominator in entries:
        accumulator.add(numerator, denominator)
    return accumulator.freeze()


def synthetic_probe_inputs() -> tuple[
    dict[str, int], dict[str, baseline.FactoredChartRationalSum]
]:
    """Tiny exact batch; independent of the prototype at runtime."""

    context = baseline._chart_context()
    x, y, z, a, b = context.gens()
    caps = {text: 4 for text in registered_chart_alphabet()}
    values = {
        "epsilon^-2": _factored_sum(
            context,
            (
                (x + y + 1, a),
                (z - b, a * x),
                (a + 2, x),
            ),
        ),
        "L_s12": _factored_sum(
            context,
            ((2 * x - y, a), (b + 3, a * x)),
        ),
        "finite": _factored_sum(
            context,
            ((x * y + z, x), (a * b - 1, a * x), (x - z, a)),
        ),
    }
    return caps, values


def real_H1_registered_denominator_probe_inputs() -> tuple[
    dict[str, int],
    dict[str, baseline.FactoredChartRationalSum],
    dict[str, Any],
]:
    """Use the real H1 denominator/caps without extracting a graph."""

    profile_id = "H1_positive"
    registry = streaming.build_source_denominator_registry(profile_id)
    caps = baseline.derive_functional_factor_caps(profile_id)
    denominator = registry.global_denominator
    context = denominator.context()
    if context.nvars() != 5:
        raise FunctionalClearCacheProductionError(
            "real H1 source denominator left the five-variable chart"
        )
    _constant, raw_factors = denominator.factor()
    factors = sorted(
        (
            (factor / factor.leading_coefficient(), int(power))
            for factor, power in raw_factors
        ),
        key=lambda item: _poly_text(item[0]),
    )
    if len(factors) < 3:
        raise FunctionalClearCacheProductionError(
            "real H1 source denominator has fewer than three factors"
        )
    selected = [factor for factor, _power in factors[:3]]
    selected_text = [_poly_text(factor) for factor in selected]
    if any(text not in caps or caps[text] < 1 for text in selected_text):
        raise FunctionalClearCacheProductionError(
            "real H1 factor is absent from functional caps"
        )
    first, second, third = selected
    x, y, z, a, b = context.gens()
    values = {
        "epsilon^-2": _factored_sum(
            context,
            (
                (x + 2 * y - a, first),
                (z + b + 1, first * second),
                (x * z - y, second * third),
            ),
        ),
        "epsilon^-1": _factored_sum(
            context,
            ((a * x + b, first * second), (y - z + 2, first)),
        ),
        "L_s12": _factored_sum(
            context,
            ((x * y + a, first * second), (z * b - 3, second * third)),
        ),
        "L_s23": _factored_sum(
            context,
            ((x + z, first), (a + b, second * third)),
        ),
        "finite": _factored_sum(
            context,
            (
                (x * y * z + 1, first * second),
                (a * b + x, second * third),
                (y + z, first),
            ),
        ),
    }
    metadata = {
        "profile_id": profile_id,
        "source_denominator_sha256": canonical_json_hash(
            {"denominator": _poly_text(denominator)}
        ),
        "source_denominator_factor_count": len(factors),
        "selected_real_factor_texts": selected_text,
        "factor_caps_sha256": canonical_json_hash(caps),
        "graph_stream_executed": False,
    }
    return caps, values, metadata


def run_synthetic_batch_equivalence(*, repeats: int = 3) -> dict[str, Any]:
    caps, values = synthetic_probe_inputs()
    return compare_clear_batch_with_baseline(
        profile_id="H1_positive",
        factor_caps=caps,
        values=values,
        repeats=repeats,
    )


def run_real_H1_lightweight_equivalence(
    *, authorize_real_lightweight_probe: bool = False, repeats: int = 2
) -> dict[str, Any]:
    if authorize_real_lightweight_probe is not True:
        raise FunctionalClearCacheProductionError(
            "real H1 lightweight probe requires explicit authorization"
        )
    caps, values, metadata = real_H1_registered_denominator_probe_inputs()
    result = compare_clear_batch_with_baseline(
        profile_id="H1_positive",
        factor_caps=caps,
        values=values,
        repeats=repeats,
    )
    return {**result, "real_input": metadata}


def _read_resource_state() -> tuple[int, int]:
    values: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.strip().split()[0]) * 1024
    except (OSError, UnicodeError, ValueError) as exc:
        raise FunctionalClearCacheProductionError(
            f"cannot read Linux resource gate: {exc}"
        ) from exc
    for key in ("MemAvailable", "SwapTotal", "SwapFree"):
        if key not in values:
            raise FunctionalClearCacheProductionError(
                f"Linux resource gate is missing {key}"
            )
    return values["MemAvailable"], values["SwapTotal"] - values["SwapFree"]


def _ancestor_process_ids(
    *, current_pid: int | None = None, proc_root: Path = Path("/proc")
) -> set[int]:
    """Return this process and its wrapper ancestry from a procfs snapshot.

    The production CLI is normally launched through ``bash``, ``time``, and
    ``systemd-run``.  Those wrappers retain the child CLI text in their own
    command lines, so treating ancestors as independent conflicts makes the
    self-conflict token fail every legitimate launch.  Siblings and unrelated
    processes are deliberately not excluded.
    """

    ancestors: set[int] = set()
    pid = os.getpid() if current_pid is None else current_pid
    while pid > 0 and pid not in ancestors:
        ancestors.add(pid)
        try:
            status = (proc_root / str(pid) / "status").read_text(
                encoding="ascii", errors="replace"
            )
        except OSError:
            break
        parent_line = next(
            (line for line in status.splitlines() if line.startswith("PPid:")), None
        )
        if parent_line is None:
            break
        try:
            pid = int(parent_line.split(":", 1)[1].strip())
        except ValueError:
            break
    return ancestors


def _conflicting_processes(
    *, proc_root: Path = Path("/proc"), current_pid: int | None = None
) -> list[dict[str, Any]]:
    excluded_pids = _ancestor_process_ids(
        current_pid=current_pid, proc_root=proc_root
    )
    conflicts: list[dict[str, Any]] = []
    for entry in proc_root.iterdir():
        if not entry.name.isdigit() or int(entry.name) in excluded_pids:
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
    return sorted(conflicts, key=lambda row: row["pid"])


def inspect_resource_gate(*, future_two_lane: bool = False) -> dict[str, Any]:
    available, swap_used = _read_resource_state()
    required = (
        MIN_TWO_LANE_MEM_AVAILABLE_BYTES
        if future_two_lane
        else MIN_PROFILE_MEM_AVAILABLE_BYTES
    )
    conflicts = _conflicting_processes()
    return {
        "mode": "two_lane" if future_two_lane else "standalone_profile",
        "MemAvailable_bytes": available,
        "required_MemAvailable_bytes": required,
        "memory_gate_passed": available >= required,
        "SwapUsed_bytes": swap_used,
        "maximum_SwapUsed_bytes": MAX_SWAP_USED_BYTES,
        "swap_gate_passed": swap_used <= MAX_SWAP_USED_BYTES,
        "conflicting_processes": conflicts,
        "conflict_gate_passed": not conflicts,
        "child_thread_count": 1,
        "resource_gate_passed": (
            available >= required
            and swap_used <= MAX_SWAP_USED_BYTES
            and not conflicts
        ),
    }


def enforce_resource_gate(*, future_two_lane: bool = False) -> dict[str, Any]:
    report = inspect_resource_gate(future_two_lane=future_two_lane)
    if not report["resource_gate_passed"]:
        raise FunctionalClearCacheProductionError(
            "memory/swap/conflicting-process resource gate failed: "
            + json.dumps(report, sort_keys=True)
        )
    return report


def require_single_thread_environment() -> dict[str, Any]:
    observed = {key: os.environ.get(key) for key in THREAD_ENVIRONMENT_KEYS}
    if any(value != "1" for value in observed.values()):
        raise FunctionalClearCacheProductionError(
            f"production thread environment must be exactly one: {observed}"
        )
    if os.environ.get("PYTHONDONTWRITEBYTECODE") != "1" or not sys.dont_write_bytecode:
        raise FunctionalClearCacheProductionError(
            "production bytecode-write gate changed"
        )
    return {
        "child_thread_count": 1,
        "thread_environment": observed,
        "bytecode_write_disabled": True,
    }


def _require_run_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or _RUN_ID_RE.fullmatch(value) is None:
        raise FunctionalClearCacheProductionError(f"unsafe {label}")
    return value


def _campaign_directory(campaign_id: str) -> Path:
    return DEFAULT_CAMPAIGN_ROOT / _require_run_id(campaign_id, "campaign_id")


def _require_contained_directory(path: Path, root: Path, label: str) -> Path:
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(root.resolve(strict=True))
        resolved.relative_to(ROOT.resolve(strict=True))
    except (OSError, ValueError) as exc:
        raise FunctionalClearCacheProductionError(
            f"{label} escapes its registered root"
        ) from exc
    if path.is_symlink() or not resolved.is_dir():
        raise FunctionalClearCacheProductionError(f"unsafe {label}")
    return resolved


@contextmanager
def _campaign_execution_lock(campaign_id: str):
    """Hold the campaign-wide exclusive flock for all profile children."""

    directory = _campaign_directory(campaign_id)
    _ensure_directory_fsynced(directory)
    _require_contained_directory(directory, DEFAULT_CAMPAIGN_ROOT, "campaign directory")
    lock_path = directory / ".campaign.lock"
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(lock_path, flags, 0o600)
        _fsync_directory(directory)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(descriptor)
            raise FunctionalClearCacheProductionError(
                f"campaign flock is already held: {campaign_id}"
            ) from exc
        try:
            yield directory
        finally:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
            os.close(descriptor)
    except OSError as exc:
        raise FunctionalClearCacheProductionError(
            f"cannot acquire campaign flock: {exc}"
        ) from exc


@contextmanager
def _unique_profile_run_lock(
    campaign_directory: Path,
    *,
    campaign_id: str,
    campaign_run_id: str,
    profile_id: str,
    campaign_scientific_sha256: str,
    campaign_spec_pin: Mapping[str, Any],
    resource_reservation_pin: Mapping[str, Any],
):
    profile_run_id = f"{_require_run_id(campaign_run_id, 'campaign_run_id')}-{profile_id}"
    run_directory = campaign_directory / "runs" / profile_id / profile_run_id
    _ensure_directory_fsynced(run_directory)
    _require_contained_directory(run_directory, campaign_directory, "profile run directory")
    lock_path = run_directory / ".run.lock"
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(lock_path, flags, 0o600)
    _fsync_directory(run_directory)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise FunctionalClearCacheProductionError(
                f"unique run flock is already held: {profile_run_id}"
            ) from exc
        claim = {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "artifact_type": "Phase3H1H2FullProfileABRunClaim",
            "campaign_id": campaign_id,
            "campaign_run_id": campaign_run_id,
            "profile_run_id": profile_run_id,
            "profile_id": profile_id,
            "authorized_campaign_stage_spec_scientific_sha256": (
                campaign_scientific_sha256
            ),
            "authorized_campaign_spec_pin": dict(campaign_spec_pin),
            "resource_reservation_pin": dict(resource_reservation_pin),
            "immutable_no_resume": True,
        }
        claim_pin = _write_immutable_json(
            run_directory / "00-run-claim.json",
            claim,
            artifact_type="Phase3H1H2FullProfileABRunClaim",
        )
        yield run_directory, profile_run_id, claim_pin
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def _authorized_campaign_spec_snapshot(
    campaign_directory: Path, spec: Mapping[str, Any]
) -> dict[str, Any]:
    if spec["status"] != FULL_AB_AUTHORIZED_STATUS:
        raise FunctionalClearCacheProductionError(
            "campaign snapshot requires execution-authorized StageSpec status"
        )
    path = campaign_directory / "authorized-campaign-spec.json"
    artifact_type = "Phase3H1H2FunctionalClearCacheAuthorizedCampaignSpec"
    if not path.exists():
        return _write_immutable_json(path, spec, artifact_type=artifact_type)
    raw = _read_regular_bytes(path, "authorized campaign StageSpec snapshot")
    expected = canonical_json_bytes(spec)
    if raw != expected:
        raise FunctionalClearCacheProductionError(
            "campaign directory is bound to a different authorized StageSpec"
        )
    return _json_file_pin(path, spec, artifact_type=artifact_type)


def _write_resource_reservation(
    campaign_directory: Path,
    *,
    campaign_id: str,
    campaign_run_id: str,
    profile_plan: Sequence[Sequence[str]],
    resource_gate: Mapping[str, Any],
    campaign_scientific_sha256: str,
) -> dict[str, Any]:
    mode = resource_gate.get("mode")
    expected_mode = "two_lane" if len(profile_plan) == 2 else "standalone_profile"
    if mode != expected_mode or resource_gate.get("resource_gate_passed") is not True:
        raise FunctionalClearCacheProductionError(
            "resource reservation was not preceded by the matching live gate"
        )
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "artifact_type": "Phase3H1H2FullProfileABResourceReservation",
        "campaign_id": campaign_id,
        "campaign_run_id": campaign_run_id,
        "authorized_campaign_stage_spec_scientific_sha256": (
            campaign_scientific_sha256
        ),
        "mode": mode,
        "profile_plan": [list(lane) for lane in profile_plan],
        "required_MemAvailable_bytes": resource_gate["required_MemAvailable_bytes"],
        "observed_MemAvailable_bytes": resource_gate["MemAvailable_bytes"],
        "maximum_SwapUsed_bytes": resource_gate["maximum_SwapUsed_bytes"],
        "observed_SwapUsed_bytes": resource_gate["SwapUsed_bytes"],
        "resource_gate_passed": True,
        "campaign_flock_held_during_all_children": True,
        "reservation_release_is_process_and_flock_scoped": True,
    }
    return _write_immutable_json(
        campaign_directory
        / "reservations"
        / f"{_require_run_id(campaign_run_id, 'campaign_run_id')}.json",
        payload,
        artifact_type="Phase3H1H2FullProfileABResourceReservation",
    )


def _verify_progress_journal_pin(
    raw_pin: Mapping[str, Any],
    *,
    profile_id: str,
    profile_run_id: str,
    campaign_scientific_sha256: str,
    baseline_output_pin: Mapping[str, Any],
    cached_output_pin: Mapping[str, Any],
) -> tuple[tuple[dict[str, Any], ...], dict[str, Any]]:
    pin = dict(_mapping(raw_pin, "profile evidence journal pin"))
    _exact_keys(
        pin,
        {
            "path",
            "raw_sha256",
            "content_sha256",
            "byte_count",
            "event_count",
            "terminal_event_sha256",
            "artifact_type",
        },
        "profile evidence journal pin",
    )
    if pin["artifact_type"] != "Phase3H1H2FullProfileABProgressJournal":
        raise FunctionalClearCacheProductionError("progress journal artifact type changed")
    path = _workspace_path(pin["path"], "profile evidence journal path")
    journal = AppendOnlyProgressJournal(
        path,
        allowed_root=DEFAULT_CAMPAIGN_ROOT,
        run_id=profile_run_id,
        stage_spec_scientific_sha256=campaign_scientific_sha256,
        read_only=True,
    )
    records = journal.verify()
    computed = journal.evidence_pin()
    if computed != pin:
        raise FunctionalClearCacheProductionError(
            "progress journal raw/content/terminal pin changed"
        )
    if (
        len(records) != _PROFILE_EVENT_COUNT
        or sum(row["event"] == "graph_progress" for row in records)
        != _GRAPH_EVENT_COUNT
        or records[0]["event"] != "profile_started"
        or records[-1]["event"] != "profile_complete"
        or any(row["payload"].get("profile_id") != profile_id for row in records)
    ):
        raise FunctionalClearCacheProductionError(
            "full-profile progress chain is not the complete 31-graph closure"
        )
    expected_events = (
        ("profile_started",)
        + ("graph_progress",) * _GRAPH_EVENT_COUNT
        + ProfileProgressRecorder.EVENT_ORDER[1:]
    )
    if tuple(row["event"] for row in records) != expected_events:
        raise FunctionalClearCacheProductionError(
            "full-profile progress events are not in the execution order"
        )
    graph_records = records[1 : 1 + _GRAPH_EVENT_COUNT]
    graph_ids = [row["payload"].get("graph_id") for row in graph_records]
    if (
        [row["payload"].get("graph_ordinal") for row in graph_records]
        != list(range(1, _GRAPH_EVENT_COUNT + 1))
        or any(not isinstance(graph_id, str) or not graph_id for graph_id in graph_ids)
        or len(set(graph_ids)) != _GRAPH_EVENT_COUNT
    ):
        raise FunctionalClearCacheProductionError(
            "full-profile graph progress inventory changed"
        )
    by_event = {row["event"]: row for row in records if row["event"] != "graph_progress"}
    if tuple(by_event) != ProfileProgressRecorder.EVENT_ORDER:
        raise FunctionalClearCacheProductionError(
            "full-profile progress control-event order changed"
        )
    thread_gate = by_event["profile_started"]["payload"].get("thread_gate")
    if (
        not isinstance(thread_gate, dict)
        or thread_gate.get("child_thread_count") != 1
        or thread_gate.get("bytecode_write_disabled") is not True
        or thread_gate.get("thread_environment")
        != {key: "1" for key in THREAD_ENVIRONMENT_KEYS}
        or by_event["profile_started"]["payload"].get("target_unread") is not True
        or by_event["profile_started"]["payload"].get("formal_CAS_written")
        is not False
    ):
        raise FunctionalClearCacheProductionError(
            "full-profile progress thread/target boundary changed"
        )
    if (
        by_event["baseline_reference_ready"]["payload"].get("baseline_output_pin")
        != dict(baseline_output_pin)
        or by_event["cached_batch_cleared"]["payload"].get("cached_output_pin")
        != dict(cached_output_pin)
        or by_event["baseline_reference_ready"]["payload"].get(
            "baseline_equivalence_sha256"
        )
        != baseline_output_pin["content_sha256"]
        or by_event["cached_batch_cleared"]["payload"].get(
            "candidate_equivalence_sha256"
        )
        != cached_output_pin["content_sha256"]
        or by_event["baseline_AB_verified"]["payload"].get(
            "baseline_equivalence_sha256"
        )
        != baseline_output_pin["content_sha256"]
        or by_event["baseline_AB_verified"]["payload"].get(
            "cached_equivalence_sha256"
        )
        != cached_output_pin["content_sha256"]
        or by_event["baseline_AB_verified"]["payload"].get(
            "exact_canonical_bytes_equal"
        )
        is not True
        or by_event["profile_complete"]["payload"].get(
            "candidate_equivalence_sha256"
        )
        != cached_output_pin["content_sha256"]
        or by_event["profile_complete"]["payload"].get(
            "baseline_AB_exact_bytes_equal"
        )
        is not True
        or by_event["profile_complete"]["payload"].get("formal_CAS_written")
        is not False
        or by_event["master_map_ready"]["payload"].get("graph_count")
        != _GRAPH_EVENT_COUNT
        or by_event["master_map_ready"]["payload"].get(
            "complete_31_graph_stream"
        )
        is not True
    ):
        raise FunctionalClearCacheProductionError(
            "progress chain is not bound to the baseline-first/cached-second outputs"
        )
    return records, computed


def _evidence_input_pin(value: Any, label: str) -> tuple[dict[str, Any], dict[str, Any]]:
    if isinstance(value, (str, Path)):
        path = _workspace_path(str(value), f"{label}.path")
        raw = _read_regular_bytes(path, label)
        try:
            payload = json.loads(raw)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise FunctionalClearCacheProductionError(f"{label} is invalid JSON") from exc
        if not isinstance(payload, dict) or canonical_json_bytes(payload) != raw:
            raise FunctionalClearCacheProductionError(f"{label} is not canonical JSON")
        pin = _json_file_pin(
            path,
            payload,
            artifact_type="Phase3H1H2FullProfileABEvidence",
        )
        return payload, pin
    payload, pin = _verify_json_file_pin(
        _mapping(value, label),
        label=label,
        artifact_type="Phase3H1H2FullProfileABEvidence",
    )
    if not isinstance(payload, dict):
        raise FunctionalClearCacheProductionError(f"{label} payload must be a mapping")
    return payload, pin


def verify_full_profile_AB_evidence(
    evidence: Any,
    *,
    expected_profile_id: str | None = None,
    expected_campaign_scientific_sha256: str | None = None,
) -> dict[str, Any]:
    """Read and replay one immutable evidence/output/journal bundle."""

    payload, evidence_pin = _evidence_input_pin(evidence, "full-profile A/B evidence")
    _exact_keys(
        payload,
        {
            "schema_version",
            "stage_id",
            "artifact_type",
            "status",
            "campaign_id",
            "campaign_run_id",
            "profile_run_id",
            "profile_id",
            "authorized_campaign_status",
            "authorized_campaign_stage_spec_scientific_sha256",
            "authorized_campaign_spec_pin",
            "resource_reservation_pin",
            "run_claim_pin",
            "execution_order",
            "baseline_output_pin",
            "cached_output_pin",
            "journal_pin",
            "cache_integrity_sha256",
            "durability_chain",
            "claim_boundary",
        },
        "full-profile A/B evidence payload",
    )
    profile_id = payload["profile_id"]
    campaign_id = _require_run_id(payload["campaign_id"], "evidence campaign_id")
    campaign_run_id = _require_run_id(
        payload["campaign_run_id"], "evidence campaign_run_id"
    )
    expected_profile_run_id = f"{campaign_run_id}-{profile_id}"
    campaign_science = _require_hash(
        payload["authorized_campaign_stage_spec_scientific_sha256"],
        "evidence campaign science root",
    )
    if (
        payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["artifact_type"] != "Phase3H1H2FullProfileABEvidence"
        or payload["status"]
        != "FULL_PROFILE_AB_EXACT_BYTE_EQUIVALENCE_VERIFIED_UNPRIVILEGED"
        or profile_id not in PROFILE_IDS
        or (expected_profile_id is not None and profile_id != expected_profile_id)
        or payload["authorized_campaign_status"] != FULL_AB_AUTHORIZED_STATUS
        or payload["profile_run_id"] != expected_profile_run_id
        or (
            expected_campaign_scientific_sha256 is not None
            and campaign_science != expected_campaign_scientific_sha256
        )
        or payload["execution_order"]
        != ["baseline_reference_fsynced", "cached_candidate_fsynced"]
    ):
        raise FunctionalClearCacheProductionError(
            "full-profile A/B evidence identity/order changed"
        )
    campaign_spec, campaign_spec_pin = _verify_json_file_pin(
        _mapping(payload["authorized_campaign_spec_pin"], "campaign spec pin"),
        label="authorized campaign StageSpec snapshot",
        artifact_type="Phase3H1H2FunctionalClearCacheAuthorizedCampaignSpec",
    )
    if not isinstance(campaign_spec, dict):
        raise FunctionalClearCacheProductionError("campaign StageSpec snapshot changed")
    validate_stage_spec(campaign_spec, verify_registered_evidence=False)
    if (
        campaign_spec["status"] != FULL_AB_AUTHORIZED_STATUS
        or scientific_stage_spec_hash(campaign_spec) != campaign_science
        or campaign_spec_pin != payload["authorized_campaign_spec_pin"]
    ):
        raise FunctionalClearCacheProductionError(
            "evidence is not bound to its authorized campaign science/status"
        )
    baseline_payload, baseline_pin = _verify_json_file_pin(
        _mapping(payload["baseline_output_pin"], "baseline output pin"),
        label=f"{profile_id} baseline output",
        artifact_type="Phase3H1H2FullProfileABBaselineOutput",
    )
    cached_payload, cached_pin = _verify_json_file_pin(
        _mapping(payload["cached_output_pin"], "cached output pin"),
        label=f"{profile_id} cached output",
        artifact_type="Phase3H1H2FullProfileABCachedOutput",
    )
    if (
        not isinstance(baseline_payload, dict)
        or not isinstance(cached_payload, dict)
        or baseline_payload.get("profile_id") != profile_id
        or cached_payload.get("profile_id") != profile_id
        or baseline_payload != cached_payload
        or canonical_json_bytes(baseline_payload) != canonical_json_bytes(cached_payload)
        or baseline_pin["content_sha256"] != cached_pin["content_sha256"]
        or baseline_pin["raw_sha256"] != cached_pin["raw_sha256"]
    ):
        raise FunctionalClearCacheProductionError(
            "baseline/cached output snapshots are not exact canonical-byte equals"
        )
    profile_run_id = _require_run_id(payload["profile_run_id"], "profile_run_id")
    cache_integrity = _require_hash(
        payload["cache_integrity_sha256"], "cache integrity root"
    )
    records, journal_pin = _verify_progress_journal_pin(
        _mapping(payload["journal_pin"], "journal pin"),
        profile_id=profile_id,
        profile_run_id=profile_run_id,
        campaign_scientific_sha256=campaign_science,
        baseline_output_pin=baseline_pin,
        cached_output_pin=cached_pin,
    )
    cached_event = next(
        record for record in records if record["event"] == "cached_batch_cleared"
    )
    if cached_event["payload"].get("cache_integrity_sha256") != cache_integrity:
        raise FunctionalClearCacheProductionError(
            "evidence cache-integrity root differs from the progress chain"
        )
    reservation, reservation_pin = _verify_json_file_pin(
        _mapping(payload["resource_reservation_pin"], "resource reservation pin"),
        label="full-profile A/B resource reservation",
        artifact_type="Phase3H1H2FullProfileABResourceReservation",
    )
    claim, claim_pin = _verify_json_file_pin(
        _mapping(payload["run_claim_pin"], "run claim pin"),
        label="full-profile A/B unique run claim",
        artifact_type="Phase3H1H2FullProfileABRunClaim",
    )
    if not isinstance(reservation, dict) or not isinstance(claim, dict):
        raise FunctionalClearCacheProductionError("run claim/reservation payload changed")
    campaign_directory = _campaign_directory(campaign_id).resolve(strict=True)
    expected_run_directory = (
        campaign_directory / "runs" / profile_id / profile_run_id
    ).resolve(strict=True)
    pinned_run_files = (
        evidence_pin,
        baseline_pin,
        cached_pin,
        journal_pin,
        claim_pin,
    )
    if (
        any(
            _workspace_path(pin["path"], "profile evidence bundle path").parent.resolve()
            != expected_run_directory
            for pin in pinned_run_files
        )
        or _workspace_path(
            campaign_spec_pin["path"], "campaign spec bundle path"
        ).parent.resolve()
        != campaign_directory
        or _workspace_path(
            reservation_pin["path"], "reservation bundle path"
        ).parent.resolve()
        != campaign_directory / "reservations"
        or Path(evidence_pin["path"]).name != "03-profile-evidence.json"
        or Path(baseline_pin["path"]).name != "01-baseline-reference.json"
        or Path(cached_pin["path"]).name != "02-cached-candidate.json"
        or Path(journal_pin["path"]).name != "progress.jsonl"
        or Path(claim_pin["path"]).name != "00-run-claim.json"
        or Path(campaign_spec_pin["path"]).name
        != "authorized-campaign-spec.json"
        or Path(reservation_pin["path"]).name != f"{campaign_run_id}.json"
    ):
        raise FunctionalClearCacheProductionError(
            "evidence bundle paths differ from the campaign/run identity"
        )
    _exact_keys(
        reservation,
        {
            "schema_version",
            "stage_id",
            "artifact_type",
            "campaign_id",
            "campaign_run_id",
            "authorized_campaign_stage_spec_scientific_sha256",
            "mode",
            "profile_plan",
            "required_MemAvailable_bytes",
            "observed_MemAvailable_bytes",
            "maximum_SwapUsed_bytes",
            "observed_SwapUsed_bytes",
            "resource_gate_passed",
            "campaign_flock_held_during_all_children",
            "reservation_release_is_process_and_flock_scoped",
        },
        "resource reservation payload",
    )
    _exact_keys(
        claim,
        {
            "schema_version",
            "stage_id",
            "artifact_type",
            "campaign_id",
            "campaign_run_id",
            "profile_run_id",
            "profile_id",
            "authorized_campaign_stage_spec_scientific_sha256",
            "authorized_campaign_spec_pin",
            "resource_reservation_pin",
            "immutable_no_resume",
        },
        "unique run claim payload",
    )
    plan = reservation.get("profile_plan")
    if (
        not isinstance(plan, list)
        or not plan
        or any(
            not isinstance(lane, list)
            or not lane
            or any(item not in PROFILE_IDS for item in lane)
            for lane in plan
        )
    ):
        raise FunctionalClearCacheProductionError(
            "resource reservation profile plan changed"
        )
    flattened = [item for lane in plan for item in lane]
    expected_required = (
        MIN_TWO_LANE_MEM_AVAILABLE_BYTES
        if reservation.get("mode") == "two_lane"
        else MIN_PROFILE_MEM_AVAILABLE_BYTES
    )
    if (
        payload["campaign_id"] != reservation.get("campaign_id")
        or reservation.get("schema_version") != 1
        or reservation.get("stage_id") != STAGE_ID
        or reservation.get("artifact_type")
        != "Phase3H1H2FullProfileABResourceReservation"
        or payload["campaign_run_id"] != reservation.get("campaign_run_id")
        or campaign_science
        != reservation.get("authorized_campaign_stage_spec_scientific_sha256")
        or reservation.get("required_MemAvailable_bytes") != expected_required
        or type(reservation.get("observed_MemAvailable_bytes")) is not int
        or reservation.get("observed_MemAvailable_bytes") < expected_required
        or reservation.get("maximum_SwapUsed_bytes") != MAX_SWAP_USED_BYTES
        or type(reservation.get("observed_SwapUsed_bytes")) is not int
        or not 0 <= reservation.get("observed_SwapUsed_bytes") <= MAX_SWAP_USED_BYTES
        or reservation.get("resource_gate_passed") is not True
        or reservation.get("campaign_flock_held_during_all_children") is not True
        or reservation.get("reservation_release_is_process_and_flock_scoped")
        is not True
        or (
            reservation.get("mode") == "two_lane"
            and tuple(tuple(lane) for lane in plan) != TWO_LANE_PROFILE_PLAN
        )
        or (
            reservation.get("mode") == "standalone_profile"
            and plan != [[profile_id]]
        )
        or reservation.get("mode") not in {"two_lane", "standalone_profile"}
        or flattened.count(profile_id) != 1
        or claim.get("schema_version") != 1
        or claim.get("stage_id") != STAGE_ID
        or claim.get("artifact_type") != "Phase3H1H2FullProfileABRunClaim"
        or claim.get("profile_id") != profile_id
        or claim.get("profile_run_id") != profile_run_id
        or claim.get("campaign_id") != payload["campaign_id"]
        or claim.get("campaign_run_id") != payload["campaign_run_id"]
        or claim.get("authorized_campaign_spec_pin") != campaign_spec_pin
        or claim.get("resource_reservation_pin") != reservation_pin
        or claim.get("authorized_campaign_stage_spec_scientific_sha256")
        != campaign_science
        or claim.get("immutable_no_resume") is not True
        or claim_pin != payload["run_claim_pin"]
        or records[0]["payload"].get("resource_reservation_pin")
        != reservation_pin
    ):
        raise FunctionalClearCacheProductionError(
            "evidence run claim/resource reservation binding changed"
        )
    expected_durability = {
        "campaign_and_unique_run_flocks_held": True,
        "authorized_campaign_snapshot_file_and_parent_fsync": True,
        "resource_reservation_file_and_parent_fsync": True,
        "unique_run_claim_file_and_parent_fsync": True,
        "journal_each_event_file_fsync": True,
        "journal_parent_directory_fsync": True,
        "baseline_output_file_and_parent_fsync": True,
        "cached_output_file_and_parent_fsync": True,
        "evidence_file_and_parent_fsync": True,
    }
    expected_claim = {
        "baseline_first_cached_second_exact_bytes_equal": True,
        "target_or_benchmark_imported": False,
        "formal_CAS_written": False,
        "active_successor_changed": False,
    }
    if payload["durability_chain"] != expected_durability or payload[
        "claim_boundary"
    ] != expected_claim:
        raise FunctionalClearCacheProductionError(
            "evidence durability or claim boundary changed"
        )
    return {
        "profile_id": profile_id,
        "campaign_id": payload["campaign_id"],
        "campaign_run_id": payload["campaign_run_id"],
        "campaign_scientific_sha256": campaign_science,
        "campaign_spec_pin": campaign_spec_pin,
        "evidence_pin": evidence_pin,
        "baseline_output_pin": baseline_pin,
        "cached_output_pin": cached_pin,
        "journal_pin": journal_pin,
        "cache_integrity_sha256": cache_integrity,
        "progress_event_count": len(records),
    }


def _run_full_profile_AB_reserved(
    profile_id: str,
    *,
    spec: Mapping[str, Any],
    campaign_id: str,
    campaign_run_id: str,
    run_directory: Path,
    profile_run_id: str,
    campaign_spec_pin: Mapping[str, Any],
    reservation_pin: Mapping[str, Any],
    run_claim_pin: Mapping[str, Any],
    resource_gate: Mapping[str, Any],
    thread_gate: Mapping[str, Any],
    progress_path: str | Path | None,
    authorize_progress_write: bool,
) -> dict[str, Any]:
    campaign_science = scientific_stage_spec_hash(spec)
    derived_progress_path = run_directory / "progress.jsonl"
    if progress_path is not None and Path(progress_path).resolve(strict=False) != (
        derived_progress_path.resolve(strict=False)
    ):
        raise FunctionalClearCacheProductionError(
            "explicit progress path differs from the unique campaign run path"
        )
    journal = AppendOnlyProgressJournal(
        derived_progress_path,
        allowed_root=DEFAULT_CAMPAIGN_ROOT,
        run_id=profile_run_id,
        stage_spec_scientific_sha256=campaign_science,
        allow_write=authorize_progress_write,
    )
    if journal.verify():
        raise FunctionalClearCacheProductionError(
            "full-profile A/B requires a new empty run; evidence never resumes science"
        )
    progress = ProfileProgressRecorder(journal, profile_id)
    progress.emit(
        "profile_started",
        {
            "target_unread": True,
            "formal_CAS_written": False,
            "resource_reservation_pin": dict(reservation_pin),
            "thread_gate": dict(thread_gate),
        },
    )
    master_map = streaming.aggregate_characteristic_zero_masters_no_store(
        profile_id,
        progress_callback=progress.emit_graph_progress,
    )
    output_writer = ProfileABOutputWriter(run_directory)
    report = build_cached_candidate_with_report(
        master_map,
        require_baseline_byte_equivalence=True,
        progress=progress,
        output_writer=output_writer,
    )
    baseline_pin, cached_pin = output_writer.require_complete()
    progress_records = journal.verify()
    if (
        len(progress_records) != _PROFILE_EVENT_COUNT
        or sum(record["event"] == "graph_progress" for record in progress_records)
        != _GRAPH_EVENT_COUNT
        or progress_records[-1]["event"] != "profile_complete"
    ):
        raise FunctionalClearCacheProductionError(
            "full-profile persistent progress closure changed"
        )
    journal_pin = journal.seal()
    evidence_payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "artifact_type": "Phase3H1H2FullProfileABEvidence",
        "status": "FULL_PROFILE_AB_EXACT_BYTE_EQUIVALENCE_VERIFIED_UNPRIVILEGED",
        "campaign_id": campaign_id,
        "campaign_run_id": campaign_run_id,
        "profile_run_id": profile_run_id,
        "profile_id": profile_id,
        "authorized_campaign_status": FULL_AB_AUTHORIZED_STATUS,
        "authorized_campaign_stage_spec_scientific_sha256": campaign_science,
        "authorized_campaign_spec_pin": dict(campaign_spec_pin),
        "resource_reservation_pin": dict(reservation_pin),
        "run_claim_pin": dict(run_claim_pin),
        "execution_order": [
            "baseline_reference_fsynced",
            "cached_candidate_fsynced",
        ],
        "baseline_output_pin": dict(baseline_pin),
        "cached_output_pin": dict(cached_pin),
        "journal_pin": journal_pin,
        "cache_integrity_sha256": report.cache_integrity_sha256,
        "durability_chain": {
            "campaign_and_unique_run_flocks_held": True,
            "authorized_campaign_snapshot_file_and_parent_fsync": True,
            "resource_reservation_file_and_parent_fsync": True,
            "unique_run_claim_file_and_parent_fsync": True,
            "journal_each_event_file_fsync": True,
            "journal_parent_directory_fsync": True,
            "baseline_output_file_and_parent_fsync": True,
            "cached_output_file_and_parent_fsync": True,
            "evidence_file_and_parent_fsync": True,
        },
        "claim_boundary": {
            "baseline_first_cached_second_exact_bytes_equal": True,
            "target_or_benchmark_imported": False,
            "formal_CAS_written": False,
            "active_successor_changed": False,
        },
    }
    evidence_pin = _write_immutable_json(
        run_directory / "03-profile-evidence.json",
        evidence_payload,
        artifact_type="Phase3H1H2FullProfileABEvidence",
    )
    verified = verify_full_profile_AB_evidence(
        evidence_pin,
        expected_profile_id=profile_id,
        expected_campaign_scientific_sha256=campaign_science,
    )
    return {
        "status": evidence_payload["status"],
        "profile_id": profile_id,
        "campaign_id": campaign_id,
        "campaign_run_id": campaign_run_id,
        "evidence_record": evidence_pin,
        "candidate_and_baseline_equivalence_sha256": baseline_pin[
            "content_sha256"
        ],
        "progress_event_count": verified["progress_event_count"],
        "resource_gate": dict(resource_gate),
        "thread_gate": dict(thread_gate),
        "target_or_benchmark_imported": False,
        "formal_CAS_written": False,
        "active_successor_changed": False,
    }


def run_full_profile_AB_unprivileged(
    profile_id: str,
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_full_profile_AB: bool = False,
    authorize_expensive_31_graph: bool = False,
    campaign_id: str | None = None,
    campaign_run_id: str | None = None,
    progress_path: str | Path | None = None,
    progress_run_id: str | None = None,
    authorize_progress_write: bool = False,
) -> dict[str, Any]:
    """Run one 48-GiB-gated immutable profile evidence bundle."""

    spec = load_stage_spec(spec_path)
    if (
        spec["status"] != FULL_AB_AUTHORIZED_STATUS
        or spec["authorization"]["full_profile_AB_authorized"] is not True
        or authorize_full_profile_AB is not True
        or authorize_expensive_31_graph is not True
        or authorize_progress_write is not True
    ):
        raise FunctionalClearCacheProductionError(
            "full-profile A/B is not StageSpec and CLI authorized"
        )
    if profile_id not in PROFILE_IDS:
        raise FunctionalClearCacheProductionError("unknown full-profile A/B profile")
    if campaign_id is None or campaign_run_id is None:
        raise FunctionalClearCacheProductionError(
            "full-profile A/B requires campaign_id and unique campaign_run_id"
        )
    if progress_run_id is not None and progress_run_id != campaign_run_id:
        raise FunctionalClearCacheProductionError(
            "legacy progress_run_id must equal campaign_run_id"
        )
    resource_gate = enforce_resource_gate(future_two_lane=False)
    thread_gate = require_single_thread_environment()
    campaign_science = scientific_stage_spec_hash(spec)
    with _campaign_execution_lock(campaign_id) as campaign_directory:
        campaign_spec_pin = _authorized_campaign_spec_snapshot(
            campaign_directory, spec
        )
        reservation_pin = _write_resource_reservation(
            campaign_directory,
            campaign_id=campaign_id,
            campaign_run_id=campaign_run_id,
            profile_plan=((profile_id,),),
            resource_gate=resource_gate,
            campaign_scientific_sha256=campaign_science,
        )
        with _unique_profile_run_lock(
            campaign_directory,
            campaign_id=campaign_id,
            campaign_run_id=campaign_run_id,
            profile_id=profile_id,
            campaign_scientific_sha256=campaign_science,
            campaign_spec_pin=campaign_spec_pin,
            resource_reservation_pin=reservation_pin,
        ) as (run_directory, profile_run_id, run_claim_pin):
            return _run_full_profile_AB_reserved(
                profile_id,
                spec=spec,
                campaign_id=campaign_id,
                campaign_run_id=campaign_run_id,
                run_directory=run_directory,
                profile_run_id=profile_run_id,
                campaign_spec_pin=campaign_spec_pin,
                reservation_pin=reservation_pin,
                run_claim_pin=run_claim_pin,
                resource_gate=resource_gate,
                thread_gate=thread_gate,
                progress_path=progress_path,
                authorize_progress_write=authorize_progress_write,
            )


def _two_lane_full_profile_AB_worker(
    connection: Connection,
    lane_id: int,
    spec_path: str,
    campaign_id: str,
    campaign_run_id: str,
    campaign_spec_pin: Mapping[str, Any],
    reservation_pin: Mapping[str, Any],
    resource_gate: Mapping[str, Any],
    thread_gate: Mapping[str, Any],
) -> None:
    try:
        spec = load_stage_spec(spec_path)
        if (
            spec["status"] != FULL_AB_AUTHORIZED_STATUS
            or spec["authorization"]["full_profile_AB_authorized"] is not True
        ):
            raise FunctionalClearCacheProductionError(
                "spawned lane lost campaign authorization"
            )
        campaign_directory = _campaign_directory(campaign_id)
        campaign_science = scientific_stage_spec_hash(spec)
        results: list[dict[str, Any]] = []
        for profile_id in TWO_LANE_PROFILE_PLAN[lane_id]:
            with _unique_profile_run_lock(
                campaign_directory,
                campaign_id=campaign_id,
                campaign_run_id=campaign_run_id,
                profile_id=profile_id,
                campaign_scientific_sha256=campaign_science,
                campaign_spec_pin=campaign_spec_pin,
                resource_reservation_pin=reservation_pin,
            ) as (run_directory, profile_run_id, run_claim_pin):
                results.append(
                    _run_full_profile_AB_reserved(
                        profile_id,
                        spec=spec,
                        campaign_id=campaign_id,
                        campaign_run_id=campaign_run_id,
                        run_directory=run_directory,
                        profile_run_id=profile_run_id,
                        campaign_spec_pin=campaign_spec_pin,
                        reservation_pin=reservation_pin,
                        run_claim_pin=run_claim_pin,
                        resource_gate=resource_gate,
                        thread_gate=thread_gate,
                        progress_path=None,
                        authorize_progress_write=True,
                    )
                )
        connection.send({"kind": "lane_complete", "lane_id": lane_id, "results": results})
    except BaseException as exc:
        connection.send(
            {
                "kind": "lane_error",
                "lane_id": lane_id,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        )
    finally:
        connection.close()


def run_two_lane_full_profile_AB_unprivileged(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_full_profile_AB: bool = False,
    authorize_expensive_31_graph: bool = False,
    authorize_two_lane_spawn: bool = False,
    authorize_progress_write: bool = False,
    campaign_id: str | None = None,
    campaign_run_id: str | None = None,
) -> dict[str, Any]:
    """Run all four profiles in two spawned, sequential-per-lane workers."""

    spec = load_stage_spec(spec_path)
    if (
        spec["status"] != FULL_AB_AUTHORIZED_STATUS
        or spec["authorization"]["full_profile_AB_authorized"] is not True
        or authorize_full_profile_AB is not True
        or authorize_expensive_31_graph is not True
        or authorize_two_lane_spawn is not True
        or authorize_progress_write is not True
    ):
        raise FunctionalClearCacheProductionError(
            "two-lane full-profile A/B is not fully StageSpec/CLI authorized"
        )
    if campaign_id is None or campaign_run_id is None:
        raise FunctionalClearCacheProductionError(
            "two-lane A/B requires campaign_id and unique campaign_run_id"
        )
    _require_run_id(campaign_id, "campaign_id")
    _require_run_id(campaign_run_id, "campaign_run_id")
    resource_gate = enforce_resource_gate(future_two_lane=True)
    thread_gate = require_single_thread_environment()
    campaign_science = scientific_stage_spec_hash(spec)
    context = multiprocessing.get_context("spawn")
    if context.get_start_method() != "spawn":
        raise FunctionalClearCacheProductionError(
            "two-lane A/B requires the spawn multiprocessing context"
        )
    with _campaign_execution_lock(campaign_id) as campaign_directory:
        campaign_spec_pin = _authorized_campaign_spec_snapshot(
            campaign_directory, spec
        )
        reservation_pin = _write_resource_reservation(
            campaign_directory,
            campaign_id=campaign_id,
            campaign_run_id=campaign_run_id,
            profile_plan=TWO_LANE_PROFILE_PLAN,
            resource_gate=resource_gate,
            campaign_scientific_sha256=campaign_science,
        )
        parent_connections: dict[int, Connection] = {}
        processes: dict[int, multiprocessing.Process] = {}
        try:
            for lane_id in (0, 1):
                parent, child = context.Pipe(duplex=False)
                process = context.Process(
                    target=_two_lane_full_profile_AB_worker,
                    args=(
                        child,
                        lane_id,
                        str(spec_path),
                        campaign_id,
                        campaign_run_id,
                        dict(campaign_spec_pin),
                        dict(reservation_pin),
                        dict(resource_gate),
                        dict(thread_gate),
                    ),
                    name=f"phase3-h1-h2-cache-AB-lane-{lane_id}",
                )
                process.start()
                child.close()
                parent_connections[lane_id] = parent
                processes[lane_id] = process
            open_connections = dict(parent_connections)
            lane_results: dict[int, Sequence[Mapping[str, Any]]] = {}
            while open_connections:
                ready = wait(tuple(open_connections.values()), timeout=5.0)
                if not ready:
                    for lane_id, process in processes.items():
                        if lane_id not in lane_results and process.exitcode is not None:
                            raise FunctionalClearCacheProductionError(
                                f"two-lane A/B worker exited early: lane={lane_id}, "
                                f"exitcode={process.exitcode}"
                            )
                    continue
                for connection in ready:
                    lane_id = next(
                        key
                        for key, candidate in open_connections.items()
                        if candidate is connection
                    )
                    try:
                        message = _mapping(connection.recv(), "two-lane worker message")
                    except EOFError as exc:
                        raise FunctionalClearCacheProductionError(
                            f"two-lane worker closed early: lane={lane_id}"
                        ) from exc
                    if message.get("lane_id") != lane_id:
                        raise FunctionalClearCacheProductionError(
                            "two-lane worker identity changed"
                        )
                    if message.get("kind") == "lane_error":
                        raise FunctionalClearCacheProductionError(
                            f"two-lane worker failed: {message.get('error_type')}: "
                            f"{message.get('error')}"
                        )
                    if message.get("kind") != "lane_complete":
                        raise FunctionalClearCacheProductionError(
                            "two-lane worker message kind changed"
                        )
                    results = _sequence(message.get("results"), "two-lane results")
                    if tuple(row.get("profile_id") for row in results) != (
                        TWO_LANE_PROFILE_PLAN[lane_id]
                    ):
                        raise FunctionalClearCacheProductionError(
                            "two-lane profile sequence changed"
                        )
                    lane_results[lane_id] = results
                    connection.close()
                    open_connections.pop(lane_id)
            for process in processes.values():
                process.join(timeout=30.0)
            if tuple(processes[index].exitcode for index in (0, 1)) != (0, 0):
                raise FunctionalClearCacheProductionError(
                    "two-lane A/B worker exit codes changed"
                )
        except BaseException:
            for process in processes.values():
                if process.is_alive():
                    process.terminate()
            for process in processes.values():
                process.join(timeout=30.0)
                if process.is_alive():
                    process.kill()
                    process.join(timeout=30.0)
            raise
        finally:
            for connection in parent_connections.values():
                connection.close()
        by_profile = {
            row["profile_id"]: row
            for lane_id in (0, 1)
            for row in lane_results[lane_id]
        }
        evidence_records = [
            by_profile[profile_id]["evidence_record"] for profile_id in PROFILE_IDS
        ]
        combined = combine_full_profile_AB_evidence(
            evidence_records,
            expected_campaign_scientific_sha256=campaign_science,
        )
        return {
            "status": "FULL_FOUR_PROFILE_AB_EVIDENCE_READY_FOR_REGISTRATION",
            "campaign_id": campaign_id,
            "campaign_run_id": campaign_run_id,
            "two_lane_profile_plan": [list(lane) for lane in TWO_LANE_PROFILE_PLAN],
            "resource_gate": resource_gate,
            "resource_reservation_pin": reservation_pin,
            "evidence_records": evidence_records,
            **combined,
            "formal_CAS_written": False,
            "active_successor_changed": False,
        }


def combine_full_profile_AB_evidence(
    evidence_records: Sequence[Any],
    *,
    expected_campaign_scientific_sha256: str | None = None,
) -> dict[str, Any]:
    """Read four actual bundles and recompute the ordered registration root."""

    records = _sequence(evidence_records, "full-profile A/B evidence records")
    if len(records) != len(PROFILE_IDS):
        raise FunctionalClearCacheProductionError(
            "full-profile A/B evidence requires four records"
        )
    normalized: list[dict[str, Any]] = []
    shared_science: str | None = expected_campaign_scientific_sha256
    shared_campaign_id: str | None = None
    shared_spec_pin: Mapping[str, Any] | None = None
    for profile_id, raw in zip(PROFILE_IDS, records, strict=True):
        verified = verify_full_profile_AB_evidence(
            raw,
            expected_profile_id=profile_id,
            expected_campaign_scientific_sha256=shared_science,
        )
        if shared_science is None:
            shared_science = verified["campaign_scientific_sha256"]
        if shared_campaign_id is None:
            shared_campaign_id = verified["campaign_id"]
            shared_spec_pin = verified["campaign_spec_pin"]
        if (
            verified["campaign_scientific_sha256"] != shared_science
            or verified["campaign_id"] != shared_campaign_id
            or verified["campaign_spec_pin"] != shared_spec_pin
        ):
            raise FunctionalClearCacheProductionError(
                f"full-profile campaign binding changed for {profile_id}"
            )
        normalized.append(
            {
                "profile_id": profile_id,
                "evidence_raw_sha256": verified["evidence_pin"]["raw_sha256"],
                "evidence_content_sha256": verified["evidence_pin"][
                    "content_sha256"
                ],
                "baseline_and_cached_output_raw_sha256": verified[
                    "baseline_output_pin"
                ]["raw_sha256"],
                "baseline_and_cached_output_content_sha256": verified[
                    "baseline_output_pin"
                ]["content_sha256"],
                "journal_raw_sha256": verified["journal_pin"]["raw_sha256"],
                "journal_content_sha256": verified["journal_pin"][
                    "content_sha256"
                ],
                "journal_terminal_event_sha256": verified["journal_pin"][
                    "terminal_event_sha256"
                ],
                "cache_integrity_sha256": verified["cache_integrity_sha256"],
            }
        )
    payload = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "authorized_campaign_stage_spec_scientific_sha256": shared_science,
        "authorized_campaign_id": shared_campaign_id,
        "authorized_campaign_spec_raw_sha256": shared_spec_pin["raw_sha256"],
        "authorized_campaign_spec_content_sha256": shared_spec_pin[
            "content_sha256"
        ],
        "profile_order": list(PROFILE_IDS),
        "profiles": normalized,
        "all_four_actual_evidence_and_journals_reverified_read_only": True,
        "all_four_exact_baseline_cached_bytes_equal": True,
        "target_or_benchmark_imported": False,
        "formal_CAS_written": False,
        "active_successor_changed": False,
    }
    return {
        "payload": payload,
        "full_four_profile_AB_root_sha256": canonical_json_hash(payload),
    }


def status(*, spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    return {
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "scientific_stage_spec_sha256": scientific_stage_spec_hash(spec),
        "baseline_clear_calls_per_profile": BASELINE_CLEAR_CALLS_PER_PROFILE,
        "cached_ordered_batch_label_count": len(EXPECTED_BATCH_LABELS),
        "full_profile_AB_authorized": spec["authorization"][
            "full_profile_AB_authorized"
        ],
        "full_profile_AB_verified": spec["claim_boundary"][
            "full_profile_AB_verified"
        ],
        "full_four_profile_AB_root_sha256": spec["validation_contract"][
            "full_four_profile_AB_root_sha256"
        ],
        "authorized_campaign_stage_spec_scientific_sha256": spec[
            "validation_contract"
        ]["authorized_campaign_stage_spec_scientific_sha256"],
        "registered_evidence_record_count": len(
            spec["validation_contract"]["full_profile_AB_evidence_records"]
        ),
        "registration_reverified_from_evidence": spec["validation_contract"][
            "registration_reverified_from_evidence"
        ],
        "active_successor_cached_path_authorized": spec["authorization"][
            "active_successor_cached_path_authorized"
        ],
        "formal_artifact_write_authorized": spec["authorization"][
            "formal_artifact_write_authorized"
        ],
        "target_or_benchmark_imported": False,
        "formal_CAS_written": False,
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


__all__ = [
    "AppendOnlyProgressJournal",
    "BASELINE_CLEAR_CALLS_PER_PROFILE",
    "CachedFunctionalCandidateBuild",
    "DEFAULT_CAMPAIGN_ROOT",
    "DEFAULT_PROGRESS_ROOT",
    "DEFAULT_SPEC_PATH",
    "EXPECTED_BATCH_LABELS",
    "FULL_AB_AUTHORIZED_STATUS",
    "FULL_AB_REGISTERED_STATUS",
    "FunctionalClearCacheProductionError",
    "POLE_LABELS",
    "PreparedFunctionalBatch",
    "ProfileFunctionalClearCache",
    "ProfileABOutputWriter",
    "ProfileProgressRecorder",
    "STAGE_ID",
    "STATUS",
    "build_cached_candidate_with_report",
    "build_candidate_from_prepared_batch",
    "build_functional_laurent_candidate_cached",
    "compare_clear_batch_with_baseline",
    "combine_full_profile_AB_evidence",
    "enforce_resource_gate",
    "functional_candidate_equivalence_payload",
    "inspect_resource_gate",
    "load_stage_spec",
    "prepare_functional_clear_batch",
    "require_single_thread_environment",
    "run_full_profile_AB_unprivileged",
    "run_two_lane_full_profile_AB_unprivileged",
    "run_real_H1_lightweight_equivalence",
    "run_synthetic_batch_equivalence",
    "scientific_stage_spec_hash",
    "status",
    "synthetic_probe_inputs",
    "real_H1_registered_denominator_probe_inputs",
    "validate_stage_spec",
    "verify_full_profile_AB_evidence",
]
