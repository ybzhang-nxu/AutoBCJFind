"""Read-only verification and independent reproof of the registered Stage-S tree.

The fast path verifies the exact 209-object formal tree without importing the
generic theorem implementation.  The full path imports that implementation
only after bytecode writes have been disabled, runs its no-store all-207 proof,
rebuilds all formal envelopes in memory, and compares their canonical bytes to
the registered tree.  Neither path has a formal artifact write API.
"""

from __future__ import annotations

import os
import sys

# This module can be imported directly as well as through the CLI.  Set both
# controls before importing project modules so a read-only invocation cannot
# create repository-local ``__pycache__`` files.
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True

import ast  # noqa: E402
from copy import deepcopy  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from hashlib import sha256  # noqa: E402
import importlib  # noqa: E402
import json  # noqa: E402
from pathlib import Path, PurePosixPath  # noqa: E402
import stat  # noqa: E402
from typing import Any, Mapping, Sequence  # noqa: E402

import yaml  # noqa: E402

from .artifact_dag import (  # noqa: E402
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    verify_artifact,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/stage_s_generic_registered_tree_read_only_reproof_5pt.yaml"
)
DEFAULT_GENERIC_SPEC_PATH = ROOT / "specs/stage_s_generic_residual_theorem_5pt.yaml"
DEFAULT_TARGET_ROOT = ROOT / "artifacts/stage-s-generic-residual-theorem"

STAGE_ID = "5pt-stage-s-generic-registered-tree-read-only-reproof-v1"
BLOCKED_STATUS = "STAGE_S_REGISTERED_TREE_READ_ONLY_REPROOF_BLOCKED_UNREGISTERED"
REGISTERED_STATUS = "STAGE_S_REGISTERED_TREE_READ_ONLY_REPROOF_READY"
FAST_VERIFIED_STATUS = "STAGE_S_REGISTERED_TREE_READ_ONLY_VERIFIED"
FULL_REPROVED_STATUS = "STAGE_S_REGISTERED_TREE_FULL_READ_ONLY_REPROVED"

GENERIC_STAGE_ID = "5pt-stage-s-generic-residual-theorem-v1"
GENERIC_STATUS = "S_GENERIC_RESIDUAL_THEOREM_CERTIFIED"
LEDGER_TYPE = "StageSGenericResidualDirectionProofLedger"
CERTIFICATE_TYPE = "StageSGenericResidualTheoremCertificate"
CLEAN_TYPE = "StageSGenericResidualTheoremCleanReplay"
LEDGER_COUNT = 207
TOTAL_OBJECT_COUNT = 209
GLOBAL_ROW_COUNT = 350
ACTIVE_DIRECTION_ROW_INCIDENCE_COUNT = 35_620
DESCRIPTOR_ROW_INCIDENCE_COUNT = 2_613_750
ROUTE_SCALELESS_COUNT = 296
ROUTE_SCALELESS_CLASS_COUNTS = {
    "ADJACENT_MASSLESS_EXTERNAL_BUBBLE_AFTER_LOOP_SHIFT_SCALELESS": 100,
    "MASSLESS_TADPOLE_AFTER_LOOP_SHIFT_SCALELESS": 175,
    "POLYNOMIAL_NO_LOOP_DENOMINATOR_SCALELESS": 21,
}
DRAFT_ROOT = "DRAFT_UNREGISTERED"

SOURCE_PIN_PATHS = {
    "module": (
        "src/autobcj_minireplay/"
        "stage_s_generic_registered_tree_read_only_reproof.py"
    ),
    "script": (
        "scripts/build_stage_s_generic_registered_tree_read_only_reproof.py"
    ),
    "test": (
        "tests/test_stage_s_generic_registered_tree_read_only_reproof.py"
    ),
    "documentation": (
        "docs/STAGE_S_GENERIC_REGISTERED_TREE_READ_ONLY_REPROOF.md"
    ),
    "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
}
ARTIFACT_DAG_SHA256 = (
    "0cf55fe78fbc18c5c414d54c1049c29a4cd8c6d4235d7d8da4e87a79a27138d3"
)

GENERIC_WRITER_SYMBOLS = (
    "_atomic_store_formal_artifact",
    "promote_stage_s_generic_residual_theorem",
    "replay_and_promote_stage_s_generic_residual_theorem",
)
FORBIDDEN_IMPORTED_WRITER_SYMBOLS = (*GENERIC_WRITER_SYMBOLS, "write_artifact")

FILE_SNAPSHOT_FIELDS = (
    "relative_path",
    "dev",
    "inode",
    "mode",
    "nlink",
    "uid",
    "gid",
    "size",
    "mtime_ns",
    "ctime_ns",
    "bytes_sha256",
)
DIRECTORY_SNAPSHOT_FIELDS = (
    "relative_path",
    "dev",
    "inode",
    "mode",
    "nlink",
    "uid",
    "gid",
    "size",
    "mtime_ns",
    "ctime_ns",
)


class StageSRegisteredTreeReadOnlyReproofError(RuntimeError):
    """A registration pin, tree object, snapshot, or no-write boundary changed."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """YAML loader that rejects duplicate keys at every nesting level."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"duplicate YAML key rejected: {key!r}"
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


@dataclass(frozen=True)
class TreeSnapshot:
    """One exact, metadata-complete view of the target tree."""

    root_dev: int
    root_inode: int
    root_mode: int
    root_nlink: int
    root_uid: int
    root_gid: int
    root_size: int
    root_mtime_ns: int
    root_ctime_ns: int
    directories: tuple[dict[str, Any], ...]
    files: tuple[dict[str, Any], ...]
    snapshot_sha256: str


@dataclass(frozen=True)
class VerifiedRegisteredTree:
    """Validated ordered objects and their exact on-disk bytes."""

    ledgers: tuple[dict[str, Any], ...]
    certificate: dict[str, Any]
    clean_replay: dict[str, Any]
    raw_bytes_by_path: Mapping[str, bytes]
    direction_hashes: tuple[str, ...]


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise StageSRegisteredTreeReadOnlyReproofError(f"{label} must be a list")
    return value


def _exact_keys(
    value: Any, expected: Sequence[str], label: str
) -> Mapping[str, Any]:
    result = _mapping(value, label)
    if set(result) != set(expected):
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"{label} keys changed: expected {sorted(expected)}, got {sorted(result)}"
        )
    return result


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and value == value.lower()
        and all(character in "0123456789abcdef" for character in value)
    )


def _require_sha256(value: Any, label: str) -> str:
    if not _is_sha256(value):
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"{label} must be a lowercase SHA-256 digest"
        )
    return value


def _raw_sha256(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"cannot hash source {path}: {exc}"
        ) from exc
    return digest.hexdigest()


def _load_unique_yaml(path: Path) -> tuple[dict[str, Any], str]:
    try:
        raw = path.read_bytes()
        parsed = yaml.load(raw, Loader=_UniqueKeyLoader)
    except StageSRegisteredTreeReadOnlyReproofError:
        raise
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"cannot load unique-key YAML {path}: {exc}"
        ) from exc
    return dict(_mapping(parsed, f"YAML {path}")), sha256(raw).hexdigest()


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize implementation pins, performance tuning, and registration roots."""

    view = deepcopy(dict(spec))
    view.pop("stage_spec_scientific_sha256", None)
    view["status"] = "REGISTRATION_STATE_NORMALIZED"
    view["source_pins"] = {}
    execution = dict(_mapping(view.get("execution"), "execution"))
    execution.pop("default_workers", None)
    view["execution"] = execution
    registry = dict(_mapping(view.get("registered_generic"), "registered_generic"))
    registry["registration_authorized"] = False
    for key in (
        "stage_spec_raw_sha256",
        "stage_spec_scientific_sha256",
        "final_live_proof_capability_sha256",
        "final_all207_global_proof_root_sha256",
        "direction_ledger_artifact_root_sha256",
        "certificate_sha256",
        "clean_replay_sha256",
    ):
        registry[key] = "REGISTRATION_STATE_NORMALIZED"
    view["registered_generic"] = registry
    claim = dict(_mapping(view.get("claim_boundary"), "claim_boundary"))
    claim["status"] = "REGISTRATION_STATE_NORMALIZED"
    claim["registered_tree_available"] = False
    claim["fast_read_only_verification_available"] = False
    claim["full_read_only_reproof_available"] = False
    view["claim_boundary"] = claim
    return view


def scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def generic_scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Independent copy of the registered generic stage's hash normalization."""

    scientific = deepcopy(dict(spec))
    scientific.pop("stage_spec_raw_sha256", None)
    scientific.pop("stage_spec_sha256", None)
    scientific.pop("answer_blind_pre_promotion_qualification", None)
    scientific.pop("formal_promotion_registry", None)
    pins = dict(_mapping(scientific.get("source_pins"), "generic source_pins"))
    scientific["source_pins"] = {
        key: pins[key]
        for key in ("required_python_flint_major_minor", "forbidden_source_tokens")
        if key in pins
    }
    execution = dict(_mapping(scientific.get("execution"), "generic execution"))
    for key in (
        "process_start_method",
        "worker_count",
        "scalar_row_supervisor_count",
        "polarization_worker_count_per_active_row",
        "input_load_worker_count",
        "worker_count_is_performance_only",
        "child_thread_count",
        "deterministic_schedule",
        "second_row_start_minimum_MemAvailable_GiB",
        "hard_throttle_below_MemAvailable_GiB",
        "system_swap_delta_tolerance_kib",
        "hard_throttle_above_system_swap_delta_tolerance",
        "hard_throttle_on_positive_process_tree_swap",
    ):
        execution.pop(key, None)
    scientific["execution"] = execution
    return scientific


def generic_scientific_stage_spec_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(generic_scientific_spec_view(spec))


def audit_static_writer_imports(paths: Sequence[Path]) -> None:
    """Reject static imports or direct calls of every generic formal writer."""

    forbidden = set(FORBIDDEN_IMPORTED_WRITER_SYMBOLS)
    for path in paths:
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
        except (OSError, UnicodeError, SyntaxError) as exc:
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"cannot audit verifier source {path}: {exc}"
            ) from exc
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported = {alias.name for alias in node.names}
                bad = sorted(imported & forbidden)
                if bad:
                    raise StageSRegisteredTreeReadOnlyReproofError(
                        f"forbidden generic writer import in {path}: {bad}"
                    )
            if isinstance(node, ast.Call):
                name: str | None = None
                if isinstance(node.func, ast.Name):
                    name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    name = node.func.attr
                if name in forbidden:
                    raise StageSRegisteredTreeReadOnlyReproofError(
                        f"forbidden generic writer call in {path}: {name}"
                    )


def _audit_source_pins(spec: Mapping[str, Any]) -> None:
    pins = _exact_keys(spec.get("source_pins"), SOURCE_PIN_PATHS, "source_pins")
    for pin_id, expected_path in SOURCE_PIN_PATHS.items():
        pin = _exact_keys(pins[pin_id], ("path", "raw_sha256"), f"pin {pin_id}")
        if pin["path"] != expected_path:
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"source pin path changed for {pin_id}"
            )
        claimed = pin["raw_sha256"]
        if claimed == "DRAFT":
            if spec.get("status") != BLOCKED_STATUS:
                raise StageSRegisteredTreeReadOnlyReproofError(
                    f"draft source pin not permitted for {pin_id}"
                )
            continue
        _require_sha256(claimed, f"source pin {pin_id}")
        actual = _raw_sha256(ROOT / expected_path)
        if actual != claimed:
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"source pin changed for {pin_id}: expected {claimed}, found {actual}"
            )
    artifact_pin = _mapping(pins["artifact_dag"], "artifact DAG pin")
    if artifact_pin["raw_sha256"] not in ("DRAFT", ARTIFACT_DAG_SHA256):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "artifact DAG immutable source hash changed"
        )
    audit_static_writer_imports(
        (ROOT / SOURCE_PIN_PATHS["module"], ROOT / SOURCE_PIN_PATHS["script"])
    )


def _validate_spec(spec: Mapping[str, Any]) -> None:
    expected_top = (
        "schema_version",
        "stage_id",
        "stage_spec_scientific_sha256",
        "status",
        "scope",
        "source_pins",
        "protocol",
        "execution",
        "registered_generic",
        "claim_boundary",
    )
    _exact_keys(spec, expected_top, "StageSpec")
    if spec["schema_version"] != 1 or spec["stage_id"] != STAGE_ID:
        raise StageSRegisteredTreeReadOnlyReproofError("wrong StageSpec identity")
    registry = _exact_keys(
        spec["registered_generic"],
        (
            "registration_authorized",
            "stage_id",
            "stage_spec_path",
            "stage_spec_raw_sha256",
            "stage_spec_scientific_sha256",
            "artifact_root",
            "direction_ledger_type",
            "certificate_type",
            "clean_replay_type",
            "direction_ledger_count",
            "total_object_count",
            "final_live_proof_capability_sha256",
            "final_all207_global_proof_root_sha256",
            "direction_ledger_artifact_root_sha256",
            "certificate_sha256",
            "clean_replay_sha256",
        ),
        "registered_generic",
    )
    fixed_registry = {
        "stage_id": GENERIC_STAGE_ID,
        "stage_spec_path": "specs/stage_s_generic_residual_theorem_5pt.yaml",
        "artifact_root": "artifacts/stage-s-generic-residual-theorem",
        "direction_ledger_type": LEDGER_TYPE,
        "certificate_type": CERTIFICATE_TYPE,
        "clean_replay_type": CLEAN_TYPE,
        "direction_ledger_count": LEDGER_COUNT,
        "total_object_count": TOTAL_OBJECT_COUNT,
    }
    if any(registry.get(key) != value for key, value in fixed_registry.items()):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "registered generic fixed contract changed"
        )
    if type(registry["registration_authorized"]) is not bool:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "registration_authorized must be boolean"
        )
    root_keys = (
        "stage_spec_raw_sha256",
        "stage_spec_scientific_sha256",
        "final_live_proof_capability_sha256",
        "final_all207_global_proof_root_sha256",
        "direction_ledger_artifact_root_sha256",
        "certificate_sha256",
        "clean_replay_sha256",
    )
    if registry["registration_authorized"]:
        for key in root_keys:
            _require_sha256(registry[key], f"registered_generic {key}")
        expected_status = REGISTERED_STATUS
    else:
        if any(registry[key] != DRAFT_ROOT for key in root_keys):
            raise StageSRegisteredTreeReadOnlyReproofError(
                "unregistered generic registry contains a claimed root"
            )
        expected_status = BLOCKED_STATUS
    if spec["status"] != expected_status:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "StageSpec status differs from registration state"
        )
    protocol = _exact_keys(
        spec["protocol"],
        (
            "fast_action",
            "full_action",
            "canonical_file_encoding",
            "target_tree_file_snapshot_fields",
            "target_tree_snapshot_must_be_identical",
            "verify_content_hash",
            "verify_spec_hash",
            "verify_artifact_type",
            "verify_direction_order",
            "verify_clean_payload",
            "full_rebuild_uses_generic_no_store_proof",
            "generic_formal_writer_calls_forbidden",
            "formal_artifact_writes",
            "log_path_must_be_outside_target",
            "python_bytecode_disabled_before_project_import",
        ),
        "protocol",
    )
    expected_protocol = {
        "fast_action": "--verify-tree-read-only",
        "full_action": "--reprove-all207-read-only",
        "canonical_file_encoding": "canonical_json_bytes_plus_single_LF",
        "target_tree_file_snapshot_fields": list(FILE_SNAPSHOT_FIELDS),
        "target_tree_snapshot_must_be_identical": True,
        "verify_content_hash": True,
        "verify_spec_hash": True,
        "verify_artifact_type": True,
        "verify_direction_order": True,
        "verify_clean_payload": True,
        "full_rebuild_uses_generic_no_store_proof": True,
        "generic_formal_writer_calls_forbidden": True,
        "formal_artifact_writes": False,
        "log_path_must_be_outside_target": True,
        "python_bytecode_disabled_before_project_import": True,
    }
    if dict(protocol) != expected_protocol:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "read-only verification protocol changed"
        )
    execution = _exact_keys(
        spec["execution"],
        (
            "default_workers",
            "worker_count_is_performance_only",
            "emit_progress_is_diagnostic_only",
            "full_mode_default",
        ),
        "execution",
    )
    if dict(execution) != {
        "default_workers": 24,
        "worker_count_is_performance_only": True,
        "emit_progress_is_diagnostic_only": True,
        "full_mode_default": False,
    }:
        raise StageSRegisteredTreeReadOnlyReproofError("execution contract changed")
    claim = _exact_keys(
        spec["claim_boundary"],
        (
            "status",
            "registered_tree_available",
            "fast_read_only_verification_available",
            "full_read_only_reproof_available",
            "formal_artifact_writes",
            "generic_replay_called",
            "generic_atomic_store_called",
            "full_recomputation_run_during_code_readiness",
            "full_numerator_certified",
        ),
        "claim_boundary",
    )
    registered = registry["registration_authorized"]
    if (
        claim["status"] != expected_status
        or claim["registered_tree_available"] is not registered
        or claim["fast_read_only_verification_available"] is not registered
        or claim["full_read_only_reproof_available"] is not registered
        or claim["formal_artifact_writes"] is not False
        or claim["generic_replay_called"] is not False
        or claim["generic_atomic_store_called"] is not False
        or claim["full_recomputation_run_during_code_readiness"] is not False
        or claim["full_numerator_certified"] is not False
    ):
        raise StageSRegisteredTreeReadOnlyReproofError("claim boundary changed")


def load_spec(
    path: Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, Any], str, str]:
    spec, raw_hash = _load_unique_yaml(path)
    _validate_spec(spec)
    science = scientific_stage_spec_hash(spec)
    expected_science = spec["stage_spec_scientific_sha256"]
    if expected_science not in ("DRAFT", science):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "StageSpec scientific hash changed"
        )
    _audit_source_pins(spec)
    return spec, raw_hash, science


def _audit_generic_source_pins(generic_spec: Mapping[str, Any]) -> None:
    pins = _mapping(generic_spec.get("source_pins"), "generic source pins")
    path_hash_pairs = (
        ("module_path", "module_sha256"),
        ("script_path", "script_sha256"),
        ("test_path", "test_sha256"),
        ("documentation_path", "documentation_sha256"),
        ("artifact_dag_path", "artifact_dag_sha256"),
    )
    for path_key, hash_key in path_hash_pairs:
        path_value = pins.get(path_key)
        claimed = _require_sha256(pins.get(hash_key), f"generic {hash_key}")
        if not isinstance(path_value, str):
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"generic {path_key} is missing"
            )
        pure = PurePosixPath(path_value)
        if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != path_value:
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"unsafe generic source path: {path_value!r}"
            )
        if _raw_sha256(ROOT / path_value) != claimed:
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"generic source pin changed for {path_value}"
            )


def _load_generic_spec(
    path: Path,
) -> tuple[dict[str, Any], str, str]:
    spec, raw_hash = _load_unique_yaml(path)
    if spec.get("stage_id") != GENERIC_STAGE_ID:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "wrong registered generic StageSpec identity"
        )
    science = generic_scientific_stage_spec_hash(spec)
    expected = spec.get("stage_spec_sha256")
    if expected not in (None, "DRAFT", science):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic StageSpec scientific hash changed"
        )
    return spec, raw_hash, science


def _stat_record(path: Path, relative_path: str, *, directory: bool) -> dict[str, Any]:
    try:
        value = path.lstat()
    except OSError as exc:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"cannot stat target entry {path}: {exc}"
        ) from exc
    expected_kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected_kind(value.st_mode):
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"target entry has forbidden type: {relative_path}"
        )
    return {
        "relative_path": relative_path,
        "dev": value.st_dev,
        "inode": value.st_ino,
        "mode": value.st_mode,
        "nlink": value.st_nlink,
        "uid": value.st_uid,
        "gid": value.st_gid,
        "size": value.st_size,
        "mtime_ns": value.st_mtime_ns,
        "ctime_ns": value.st_ctime_ns,
    }


def _read_file_snapshot(path: Path, relative_path: str) -> dict[str, Any]:
    before = _stat_record(path, relative_path, directory=False)
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    digest = sha256()
    byte_count = 0
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"cannot open target object {relative_path}: {exc}"
        ) from exc
    try:
        opened_before = os.fstat(descriptor)
        if (
            opened_before.st_dev != before["dev"]
            or opened_before.st_ino != before["inode"]
            or opened_before.st_mode != before["mode"]
        ):
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"target object changed while opening: {relative_path}"
            )
        while True:
            block = os.read(descriptor, 1 << 20)
            if not block:
                break
            digest.update(block)
            byte_count += len(block)
        opened_after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    after = _stat_record(path, relative_path, directory=False)
    for key in DIRECTORY_SNAPSHOT_FIELDS[1:]:
        if before[key] != after[key] or before[key] != {
            "dev": opened_after.st_dev,
            "inode": opened_after.st_ino,
            "mode": opened_after.st_mode,
            "nlink": opened_after.st_nlink,
            "uid": opened_after.st_uid,
            "gid": opened_after.st_gid,
            "size": opened_after.st_size,
            "mtime_ns": opened_after.st_mtime_ns,
            "ctime_ns": opened_after.st_ctime_ns,
        }[key]:
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"target object changed while hashing: {relative_path}"
            )
    if byte_count != before["size"]:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"target object size changed while hashing: {relative_path}"
        )
    return {**before, "bytes_sha256": digest.hexdigest()}


def snapshot_target_tree(root: Path) -> TreeSnapshot:
    """Snapshot every target entry without following links or writing bytes."""

    root = root.absolute()
    root_record = _stat_record(root, ".", directory=True)
    directories: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    stack: list[tuple[Path, str]] = [(root, "")]
    while stack:
        directory, prefix = stack.pop()
        try:
            entries = sorted(os.scandir(directory), key=lambda entry: entry.name)
        except OSError as exc:
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"cannot enumerate target directory {directory}: {exc}"
            ) from exc
        child_directories: list[tuple[Path, str]] = []
        for entry in entries:
            relative = f"{prefix}/{entry.name}" if prefix else entry.name
            path = Path(entry.path)
            if entry.is_symlink():
                raise StageSRegisteredTreeReadOnlyReproofError(
                    f"target tree contains a symbolic link: {relative}"
                )
            if entry.is_dir(follow_symlinks=False):
                directories.append(_stat_record(path, relative, directory=True))
                child_directories.append((path, relative))
            elif entry.is_file(follow_symlinks=False):
                files.append(_read_file_snapshot(path, relative))
            else:
                raise StageSRegisteredTreeReadOnlyReproofError(
                    f"target tree contains a non-regular entry: {relative}"
                )
        stack.extend(reversed(child_directories))
    directories.sort(key=lambda item: item["relative_path"])
    files.sort(key=lambda item: item["relative_path"])
    core = {
        "root": root_record,
        "directories": directories,
        "files": files,
    }
    return TreeSnapshot(
        root_dev=root_record["dev"],
        root_inode=root_record["inode"],
        root_mode=root_record["mode"],
        root_nlink=root_record["nlink"],
        root_uid=root_record["uid"],
        root_gid=root_record["gid"],
        root_size=root_record["size"],
        root_mtime_ns=root_record["mtime_ns"],
        root_ctime_ns=root_record["ctime_ns"],
        directories=tuple(directories),
        files=tuple(files),
        snapshot_sha256=canonical_json_hash(core),
    )


def _snapshot_summary(snapshot: TreeSnapshot) -> dict[str, Any]:
    return {
        "snapshot_sha256": snapshot.snapshot_sha256,
        "file_count": len(snapshot.files),
        "directory_count": len(snapshot.directories),
        "file_snapshot_fields": list(FILE_SNAPSHOT_FIELDS),
        "directory_snapshot_fields": list(DIRECTORY_SNAPSHOT_FIELDS),
    }


def _read_canonical_artifact(
    root: Path,
    relative_path: str,
    *,
    expected_hash: str,
    expected_type: str,
    expected_spec_hash: str,
) -> tuple[dict[str, Any], bytes]:
    pure = PurePosixPath(relative_path)
    if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != relative_path:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"unsafe artifact relative path: {relative_path!r}"
        )
    path = root / relative_path
    try:
        raw = path.read_bytes()
        parsed = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"cannot read target artifact {relative_path}: {exc}"
        ) from exc
    artifact = dict(_mapping(parsed, f"artifact {relative_path}"))
    if set(artifact) != {
        "schema_version",
        "artifact_type",
        "spec_hash",
        "payload",
        "upstream_hashes",
        "content_hash",
    }:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"target artifact envelope fields changed: {relative_path}"
        )
    try:
        observed_hash = verify_artifact(artifact)
    except Exception as exc:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"target artifact content verification failed: {relative_path}: {exc}"
        ) from exc
    if (
        observed_hash != expected_hash
        or artifact["content_hash"] != expected_hash
        or artifact["artifact_type"] != expected_type
        or artifact["spec_hash"] != expected_spec_hash
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"target artifact content/spec/type pin changed: {relative_path}"
        )
    expected_bytes = canonical_json_bytes(artifact) + b"\n"
    if raw != expected_bytes:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"target artifact bytes are not canonical JSON plus LF: {relative_path}"
        )
    if pure.name != f"{expected_hash}.json":
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"target artifact filename does not bind content hash: {relative_path}"
        )
    return artifact, raw


def _validate_direction_ledger(
    artifact: Mapping[str, Any],
    *,
    direction_index: int,
    capability_hash: str,
    proof_root: str,
) -> None:
    payload = _exact_keys(
        artifact.get("payload"),
        (
            "schema_version",
            "stage_id",
            "status",
            "live_proof_capability_sha256",
            "all207_global_proof_root_sha256",
            "direction_index",
            "direction_map_sha256",
            "upstream_direction_sha256",
            "non_scaleless_row_count",
            "ordered_direction_row_proofs",
            "ordered_direction_row_proof_sha256s",
            "all_direction_rows_zero",
            "direction_ledger_sha256",
            "coefficient_domain",
            "kinematic_polynomial_variable_order",
            "direction_is_an_external_coefficient_lane",
            "finite_PIT_used",
        ),
        f"direction ledger {direction_index} payload",
    )
    if (
        payload["schema_version"] != 1
        or payload["stage_id"] != GENERIC_STAGE_ID
        or payload["status"] != GENERIC_STATUS
        or payload["live_proof_capability_sha256"] != capability_hash
        or payload["all207_global_proof_root_sha256"] != proof_root
        or payload["direction_index"] != direction_index
        or payload["coefficient_domain"] != "ZZ"
        or payload["kinematic_polynomial_variable_order"]
        != ["s12", "s23", "s34", "s45", "s51"]
        or payload["direction_is_an_external_coefficient_lane"] is not True
        or payload["finite_PIT_used"] is not False
        or payload["all_direction_rows_zero"] is not True
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"direction ledger semantic contract changed at index {direction_index}"
        )
    direction_map = _require_sha256(
        payload["direction_map_sha256"], f"direction {direction_index} map"
    )
    upstream = _require_sha256(
        payload["upstream_direction_sha256"], f"direction {direction_index} upstream"
    )
    entries = _list(
        payload["ordered_direction_row_proofs"],
        f"direction {direction_index} row proofs",
    )
    hashes = _list(
        payload["ordered_direction_row_proof_sha256s"],
        f"direction {direction_index} row hashes",
    )
    if (
        type(payload["non_scaleless_row_count"]) is not int
        or payload["non_scaleless_row_count"] != len(entries)
        or len(entries) != len(hashes)
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"direction ledger row count changed at index {direction_index}"
        )
    entry_keys = (
        "direction_index",
        "direction_map_sha256",
        "upstream_direction_sha256",
        "direction_row_position",
        "scalar_exponent",
        "global_row_index",
        "global_row_proof_sha256",
        "coefficient_lane_index",
        "all_243_ZZ_polynomial_coefficients_zero",
        "direction_row_proof_sha256",
    )
    for position, (entry_value, listed_hash) in enumerate(zip(entries, hashes)):
        entry = _exact_keys(
            entry_value,
            entry_keys,
            f"direction {direction_index} row {position}",
        )
        core = dict(entry)
        claimed = _require_sha256(
            core.pop("direction_row_proof_sha256"),
            f"direction {direction_index} row {position} proof",
        )
        exponent = entry["scalar_exponent"]
        if (
            listed_hash != claimed
            or canonical_json_hash(core) != claimed
            or entry["direction_index"] != direction_index
            or entry["direction_map_sha256"] != direction_map
            or entry["upstream_direction_sha256"] != upstream
            or entry["direction_row_position"] != position
            or not isinstance(exponent, list)
            or len(exponent) != 5
            or any(type(value) is not int for value in exponent)
            or type(entry["global_row_index"]) is not int
            or not 0 <= entry["global_row_index"] < 350
            or not _is_sha256(entry["global_row_proof_sha256"])
            or entry["coefficient_lane_index"] != direction_index
            or entry["all_243_ZZ_polynomial_coefficients_zero"] is not True
        ):
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"direction ledger row order/hash changed at {direction_index}:{position}"
            )
    ledger_core = {
        key: payload[key]
        for key in (
            "direction_index",
            "direction_map_sha256",
            "upstream_direction_sha256",
            "non_scaleless_row_count",
            "ordered_direction_row_proofs",
            "ordered_direction_row_proof_sha256s",
            "all_direction_rows_zero",
        )
    }
    if canonical_json_hash(ledger_core) != payload["direction_ledger_sha256"]:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"direction ledger inner root changed at index {direction_index}"
        )
    if artifact["upstream_hashes"] != sorted({direction_map, upstream}):
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"direction ledger upstream closure changed at index {direction_index}"
        )


def _validate_route_proofs(certificate_payload: Mapping[str, Any]) -> None:
    records = _list(
        certificate_payload["ordered_route_scaleless_proofs"],
        "ordered route-scaleless proofs",
    )
    if len(records) != ROUTE_SCALELESS_COUNT:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "route-scaleless proof count changed"
        )
    class_counts: dict[str, int] = {}
    previous_union_position = -1
    expected_keys = (
        "conservative_union_position",
        "scalar_exponent",
        "route_scaleless_class",
        "positive_denominator_positions_zero_based",
        "negative_numerator_power",
        "massless_external_kinematics",
        "dimensional_regularization_conclusion",
        "route_scaleless_proof_sha256",
    )
    for index, raw_record in enumerate(records):
        record = _exact_keys(raw_record, expected_keys, f"route proof {index}")
        core = dict(record)
        claimed = _require_sha256(
            core.pop("route_scaleless_proof_sha256"), f"route proof {index}"
        )
        union_position = record["conservative_union_position"]
        exponent = record["scalar_exponent"]
        positive = record["positive_denominator_positions_zero_based"]
        class_name = record["route_scaleless_class"]
        if (
            canonical_json_hash(core) != claimed
            or type(union_position) is not int
            or union_position <= previous_union_position
            or not isinstance(exponent, list)
            or len(exponent) != 5
            or any(type(value) is not int for value in exponent)
            or positive != [i for i, value in enumerate(exponent) if value > 0]
            or record["negative_numerator_power"]
            != sum(-value for value in exponent if value < 0)
            or record["massless_external_kinematics"] is not True
            or record["dimensional_regularization_conclusion"] != "SCALELESS_ZERO"
            or class_name
            not in {
                "POLYNOMIAL_NO_LOOP_DENOMINATOR_SCALELESS",
                "MASSLESS_TADPOLE_AFTER_LOOP_SHIFT_SCALELESS",
                "ADJACENT_MASSLESS_EXTERNAL_BUBBLE_AFTER_LOOP_SHIFT_SCALELESS",
            }
        ):
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"route-scaleless proof order/hash changed at position {index}"
            )
        previous_union_position = union_position
        class_counts[class_name] = class_counts.get(class_name, 0) + 1
    expected_counts = ROUTE_SCALELESS_CLASS_COUNTS
    if (
        canonical_json_hash(records)
        != certificate_payload["route_scaleless_proofs_sha256"]
        or dict(sorted(class_counts.items())) != expected_counts
        or certificate_payload["route_scaleless_class_counts"] != expected_counts
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "route-scaleless proof root/class counts changed"
        )


def _validate_certificate(
    certificate: Mapping[str, Any],
    *,
    direction_hashes: Sequence[str],
    registry: Mapping[str, Any],
    generic_spec: Mapping[str, Any],
) -> None:
    payload = _exact_keys(
        certificate.get("payload"),
        (
            "schema_version",
            "stage_id",
            "status",
            "live_proof_capability_sha256",
            "all207_global_proof_root_sha256",
            "global_row_proofs_sha256",
            "direction_ledgers_sha256",
            "direction_ledger_artifact_count",
            "ordered_direction_ledger_artifact_sha256s",
            "direction_ledger_artifact_root_sha256",
            "global_row_count",
            "direction_count",
            "active_direction_row_incidence_count",
            "descriptor_row_incidence_count",
            "route_scaleless_union_count",
            "ordered_route_scaleless_proofs",
            "route_scaleless_proofs_sha256",
            "route_scaleless_class_counts",
            "non_scaleless_union_count",
            "nonzero_generic_residual_coefficient_count",
            "P_LSZ_certificate_sha256",
            "P_LSZ_clean_replay_sha256",
            "all_direct_non_scaleless_coefficients_zero_over_ZZ",
            "all_remaining_direct_rows_are_registered_route_scaleless",
            "all_blocked_support_is_bound_to_upstream_P_LSZ",
            "newton_nodes_actually_evaluated_by_primary_chain",
            "finite_PIT_used",
            "integration_reduction_backend_opened",
            "known_numerator_formula_or_benchmark_consumed",
            "fixed_profile_or_helicity_point_consumed",
            "downstream_coordinate_composition_interface",
        ),
        "generic certificate payload",
    )
    expected_simple = {
        "schema_version": 1,
        "stage_id": GENERIC_STAGE_ID,
        "status": GENERIC_STATUS,
        "live_proof_capability_sha256": registry[
            "final_live_proof_capability_sha256"
        ],
        "all207_global_proof_root_sha256": registry[
            "final_all207_global_proof_root_sha256"
        ],
        "direction_ledger_artifact_count": 207,
        "global_row_count": GLOBAL_ROW_COUNT,
        "direction_count": 207,
        "active_direction_row_incidence_count": ACTIVE_DIRECTION_ROW_INCIDENCE_COUNT,
        "descriptor_row_incidence_count": DESCRIPTOR_ROW_INCIDENCE_COUNT,
        "route_scaleless_union_count": ROUTE_SCALELESS_COUNT,
        "non_scaleless_union_count": 350,
        "nonzero_generic_residual_coefficient_count": 0,
        "all_direct_non_scaleless_coefficients_zero_over_ZZ": True,
        "all_remaining_direct_rows_are_registered_route_scaleless": True,
        "all_blocked_support_is_bound_to_upstream_P_LSZ": True,
        "newton_nodes_actually_evaluated_by_primary_chain": 0,
        "finite_PIT_used": False,
        "integration_reduction_backend_opened": False,
        "known_numerator_formula_or_benchmark_consumed": False,
        "fixed_profile_or_helicity_point_consumed": False,
    }
    if any(payload.get(key) != value for key, value in expected_simple.items()):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic certificate scientific claim changed"
        )
    if (
        payload["ordered_direction_ledger_artifact_sha256s"]
        != list(direction_hashes)
        or payload["direction_ledger_artifact_root_sha256"]
        != canonical_json_hash(list(direction_hashes))
        or payload["direction_ledger_artifact_root_sha256"]
        != registry["direction_ledger_artifact_root_sha256"]
        or not _is_sha256(payload["global_row_proofs_sha256"])
        or not _is_sha256(payload["direction_ledgers_sha256"])
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic certificate direction order/root changed"
        )
    p_lsz = _mapping(generic_spec.get("upstream_P_LSZ"), "generic P_LSZ")
    if (
        payload["P_LSZ_certificate_sha256"] != p_lsz["certificate_sha256"]
        or payload["P_LSZ_clean_replay_sha256"] != p_lsz["clean_replay_sha256"]
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic certificate P_LSZ lineage changed"
        )
    expected_composition = dict(
        _mapping(
            generic_spec.get("downstream_coordinate_composition_interface"),
            "generic downstream composition",
        )
    )
    expected_composition.pop("coordinate_bridge_is_not_consumed_by_this_theorem")
    expected_composition["coordinate_bridge_consumed_for_this_proof"] = False
    if payload["downstream_coordinate_composition_interface"] != expected_composition:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic certificate coordinate-composition boundary changed"
        )
    _validate_route_proofs(payload)
    upstream_stage_a = _mapping(generic_spec["upstream_stage_a"], "upstream stage A")
    residual = _mapping(
        generic_spec["upstream_residual_support"], "upstream residual support"
    )
    expected_upstreams = sorted(
        set(
            [
                upstream_stage_a["batch_sha256"],
                upstream_stage_a["clean_replay_sha256"],
                residual["certificate_sha256"],
                residual["clean_replay_sha256"],
                p_lsz["certificate_sha256"],
                p_lsz["clean_replay_sha256"],
                *direction_hashes,
            ]
        )
    )
    if certificate["upstream_hashes"] != expected_upstreams:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic certificate upstream closure changed"
        )


def _validate_cross_ledger_roots(
    ledgers: Sequence[Mapping[str, Any]],
    certificate: Mapping[str, Any],
    registry: Mapping[str, Any],
) -> None:
    """Reconstruct every root available from the public 207-ledger interface."""

    public_ledgers = []
    global_row_hashes: dict[int, str] = {}
    for direction_index, artifact in enumerate(ledgers):
        payload = _mapping(
            artifact["payload"], f"direction ledger {direction_index} payload"
        )
        public_ledgers.append(
            {
                key: payload[key]
                for key in (
                    "direction_index",
                    "direction_map_sha256",
                    "upstream_direction_sha256",
                    "non_scaleless_row_count",
                    "ordered_direction_row_proofs",
                    "ordered_direction_row_proof_sha256s",
                    "all_direction_rows_zero",
                    "direction_ledger_sha256",
                )
            }
        )
        for entry in payload["ordered_direction_row_proofs"]:
            row_index = entry["global_row_index"]
            row_hash = entry["global_row_proof_sha256"]
            previous = global_row_hashes.setdefault(row_index, row_hash)
            if previous != row_hash:
                raise StageSRegisteredTreeReadOnlyReproofError(
                    f"global row {row_index} has inconsistent proof hashes"
                )
    if sorted(global_row_hashes) != list(range(GLOBAL_ROW_COUNT)):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "public direction ledgers do not cover all ordered global rows"
        )
    certificate_payload = _mapping(certificate["payload"], "certificate payload")
    if canonical_json_hash(public_ledgers) != certificate_payload[
        "direction_ledgers_sha256"
    ]:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "public direction-ledger payload root differs from certificate"
        )
    proof_root_core = {
        "global_row_count": GLOBAL_ROW_COUNT,
        "active_direction_row_incidence_count": (
            ACTIVE_DIRECTION_ROW_INCIDENCE_COUNT
        ),
        "descriptor_row_incidence_count": DESCRIPTOR_ROW_INCIDENCE_COUNT,
        "ordered_global_row_proof_sha256s": [
            global_row_hashes[index] for index in range(GLOBAL_ROW_COUNT)
        ],
        "ordered_direction_ledger_sha256s": [
            ledger["direction_ledger_sha256"] for ledger in public_ledgers
        ],
        "all_350_times_243_times_207_ZZ_polynomial_components_zero": True,
        "newton_nodes_actually_evaluated": 0,
        "finite_PIT_used": False,
    }
    reconstructed = canonical_json_hash(proof_root_core)
    if (
        reconstructed != registry["final_all207_global_proof_root_sha256"]
        or reconstructed != certificate_payload["all207_global_proof_root_sha256"]
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "public direction ledgers do not reconstruct the registered all-207 root"
        )


def expected_clean_payload(registry: Mapping[str, Any]) -> dict[str, Any]:
    """Return the exact payload emitted by the generic clean replay."""

    return {
        "schema_version": 1,
        "stage_id": GENERIC_STAGE_ID,
        "status": GENERIC_STATUS,
        "certificate_sha256": registry["certificate_sha256"],
        "fresh_live_proof_capability_sha256": registry[
            "final_live_proof_capability_sha256"
        ],
        "fresh_all207_global_proof_root_sha256": registry[
            "final_all207_global_proof_root_sha256"
        ],
        "all_350_global_rows_recomputed_exactly": True,
        "all_207_direction_ledgers_rebuilt_byte_identical": True,
        "certificate_rebuilt_byte_identical": True,
        "P_LSZ_certificate_and_clean_replay_live_reopened": True,
        "all_350_times_243_times_207_ZZ_polynomial_components_zero": True,
        "newton_nodes_actually_evaluated_by_primary_chain": 0,
        "finite_PIT_used": False,
        "formal_CAS_root_written_last": True,
    }


def rebuild_clean_artifact(
    generic_spec_hash: str,
    registry: Mapping[str, Any],
    direction_hashes: Sequence[str],
) -> dict[str, Any]:
    """Rebuild the generic clean envelope in memory; this function never stores it."""

    return make_artifact(
        artifact_type=CLEAN_TYPE,
        spec_hash=generic_spec_hash,
        payload=expected_clean_payload(registry),
        upstream_hashes=[registry["certificate_sha256"], *direction_hashes],
    )


def _validate_clean_replay(
    clean: Mapping[str, Any],
    *,
    registry: Mapping[str, Any],
    direction_hashes: Sequence[str],
    generic_spec_hash: str,
) -> None:
    expected = rebuild_clean_artifact(generic_spec_hash, registry, direction_hashes)
    if canonical_json_bytes(clean) != canonical_json_bytes(expected):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic clean replay payload/upstream envelope changed"
        )


def _verify_registered_tree_contents(
    root: Path,
    *,
    registry: Mapping[str, Any],
    generic_spec: Mapping[str, Any],
    generic_spec_hash: str,
    snapshot: TreeSnapshot,
) -> VerifiedRegisteredTree:
    if len(snapshot.files) != TOTAL_OBJECT_COUNT:
        raise StageSRegisteredTreeReadOnlyReproofError(
            f"registered target must contain exactly {TOTAL_OBJECT_COUNT} files"
        )
    expected_directories = sorted((LEDGER_TYPE, CERTIFICATE_TYPE, CLEAN_TYPE))
    observed_directories = [record["relative_path"] for record in snapshot.directories]
    if observed_directories != expected_directories:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "registered target artifact-type directory inventory changed"
        )
    raw_by_path: dict[str, bytes] = {}
    certificate_relative = (
        f"{CERTIFICATE_TYPE}/{registry['certificate_sha256']}.json"
    )
    certificate, certificate_raw = _read_canonical_artifact(
        root,
        certificate_relative,
        expected_hash=registry["certificate_sha256"],
        expected_type=CERTIFICATE_TYPE,
        expected_spec_hash=generic_spec_hash,
    )
    raw_by_path[certificate_relative] = certificate_raw
    certificate_payload = _mapping(certificate["payload"], "certificate payload")
    direction_hashes = _list(
        certificate_payload.get("ordered_direction_ledger_artifact_sha256s"),
        "certificate ordered direction hashes",
    )
    if (
        len(direction_hashes) != LEDGER_COUNT
        or len(set(direction_hashes)) != LEDGER_COUNT
        or any(not _is_sha256(value) for value in direction_hashes)
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "certificate direction artifact order is not 207 unique hashes"
        )
    ledgers: list[dict[str, Any]] = []
    for direction_index, digest in enumerate(direction_hashes):
        relative = f"{LEDGER_TYPE}/{digest}.json"
        artifact, raw = _read_canonical_artifact(
            root,
            relative,
            expected_hash=digest,
            expected_type=LEDGER_TYPE,
            expected_spec_hash=generic_spec_hash,
        )
        _validate_direction_ledger(
            artifact,
            direction_index=direction_index,
            capability_hash=registry["final_live_proof_capability_sha256"],
            proof_root=registry["final_all207_global_proof_root_sha256"],
        )
        ledgers.append(artifact)
        raw_by_path[relative] = raw
    if (
        sum(
            ledger["payload"]["non_scaleless_row_count"] for ledger in ledgers
        )
        != ACTIVE_DIRECTION_ROW_INCIDENCE_COUNT
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "registered direction-ledger incidence total changed"
        )
    _validate_cross_ledger_roots(ledgers, certificate, registry)
    _validate_certificate(
        certificate,
        direction_hashes=direction_hashes,
        registry=registry,
        generic_spec=generic_spec,
    )
    clean_relative = f"{CLEAN_TYPE}/{registry['clean_replay_sha256']}.json"
    clean, clean_raw = _read_canonical_artifact(
        root,
        clean_relative,
        expected_hash=registry["clean_replay_sha256"],
        expected_type=CLEAN_TYPE,
        expected_spec_hash=generic_spec_hash,
    )
    _validate_clean_replay(
        clean,
        registry=registry,
        direction_hashes=direction_hashes,
        generic_spec_hash=generic_spec_hash,
    )
    raw_by_path[clean_relative] = clean_raw
    allowed_paths = set(raw_by_path)
    observed_paths = {record["relative_path"] for record in snapshot.files}
    if observed_paths != allowed_paths:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "registered target contains a missing, extra, or misplaced object"
        )
    file_hash_by_path = {
        record["relative_path"]: record["bytes_sha256"] for record in snapshot.files
    }
    if any(
        file_hash_by_path[path] != sha256(raw).hexdigest()
        for path, raw in raw_by_path.items()
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "artifact bytes differ from the target-tree snapshot"
        )
    return VerifiedRegisteredTree(
        ledgers=tuple(ledgers),
        certificate=certificate,
        clean_replay=clean,
        raw_bytes_by_path=raw_by_path,
        direction_hashes=tuple(direction_hashes),
    )


def _presence_summary(root: Path) -> tuple[bool, int]:
    if not root.exists():
        return True, 0
    if not root.is_dir() or root.is_symlink():
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic artifact root exists but is not a real directory"
        )
    count = 0
    for directory, directory_names, file_names in os.walk(root, followlinks=False):
        base = Path(directory)
        for name in directory_names:
            path = base / name
            if path.is_symlink():
                raise StageSRegisteredTreeReadOnlyReproofError(
                    "generic artifact root contains a symbolic-link directory"
                )
        for name in file_names:
            path = base / name
            if path.is_symlink() or not path.is_file():
                raise StageSRegisteredTreeReadOnlyReproofError(
                    "generic artifact root contains a non-regular file"
                )
            count += 1
    return False, count


def _blocked_readiness(
    spec: Mapping[str, Any],
    own_raw_hash: str,
    own_science_hash: str,
) -> dict[str, Any]:
    registry = _mapping(spec["registered_generic"], "registered_generic")
    generic_path = ROOT / registry["stage_spec_path"]
    generic_spec, observed_raw, observed_science = _load_generic_spec(generic_path)
    promotion = _mapping(
        generic_spec.get("formal_promotion_registry"), "generic promotion registry"
    )
    target = ROOT / registry["artifact_root"]
    root_absent, file_count = _presence_summary(target)
    blockers = []
    if registry["registration_authorized"] is not True:
        blockers.append("READ_ONLY_REPROOF_REGISTRY_UNAUTHORIZED")
    if promotion.get("promotion_authorized") is not True:
        blockers.append("GENERIC_FORMAL_PROMOTION_UNAUTHORIZED")
    if any(
        registry[key] == DRAFT_ROOT
        for key in (
            "stage_spec_raw_sha256",
            "stage_spec_scientific_sha256",
            "final_live_proof_capability_sha256",
            "final_all207_global_proof_root_sha256",
            "direction_ledger_artifact_root_sha256",
            "certificate_sha256",
            "clean_replay_sha256",
        )
    ):
        blockers.append("REGISTERED_GENERIC_ROOTS_NOT_PINNED")
    if file_count:
        blockers.append("GENERIC_ARTIFACT_TREE_PRESENT_BEFORE_REPROOF_REGISTRATION")
    return {
        "ok": False,
        "ready": False,
        "stage_id": STAGE_ID,
        "status": BLOCKED_STATUS,
        "mode": "readiness-inspection",
        "stage_spec_raw_sha256": own_raw_hash,
        "stage_spec_scientific_sha256": own_science_hash,
        "observed_generic_stage_spec_raw_sha256": observed_raw,
        "observed_generic_stage_spec_scientific_sha256": observed_science,
        "blockers": blockers,
        "blocker_count": len(blockers),
        "artifact_root": registry["artifact_root"],
        "artifact_root_absent": root_absent,
        "artifact_file_count": file_count,
        "registered_tree_verification_sha256": None,
        "registered_certificate_sha256": None,
        "registered_clean_replay_sha256": None,
        "target_tree_write_count": 0,
        "formal_CAS_written": False,
        "generic_formal_writer_call_count": 0,
        "python_bytecode_disabled": bool(sys.dont_write_bytecode),
    }


def inspect_readiness(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    """Report an explicit blocked state until all generic roots are registered."""

    spec, raw_hash, science_hash = load_spec(spec_path)
    if spec["registered_generic"]["registration_authorized"] is not True:
        return _blocked_readiness(spec, raw_hash, science_hash)
    return {
        "ok": True,
        "ready": True,
        "stage_id": STAGE_ID,
        "status": REGISTERED_STATUS,
        "mode": "readiness-inspection",
        "stage_spec_raw_sha256": raw_hash,
        "stage_spec_scientific_sha256": science_hash,
        "artifact_root": spec["registered_generic"]["artifact_root"],
        "expected_object_count": TOTAL_OBJECT_COUNT,
        "target_tree_write_count": 0,
        "formal_CAS_written": False,
    }


def _registered_context(
    spec: Mapping[str, Any],
) -> tuple[Mapping[str, Any], dict[str, Any], str, str, Path]:
    registry = _mapping(spec["registered_generic"], "registered_generic")
    if registry["registration_authorized"] is not True:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "registered-tree verification is blocked until generic roots are pinned"
        )
    generic_path = ROOT / registry["stage_spec_path"]
    generic_spec, generic_raw, generic_science = _load_generic_spec(generic_path)
    if (
        generic_raw != registry["stage_spec_raw_sha256"]
        or generic_science != registry["stage_spec_scientific_sha256"]
    ):
        raise StageSRegisteredTreeReadOnlyReproofError(
            "registered generic StageSpec raw/scientific pin changed"
        )
    _audit_generic_source_pins(generic_spec)
    promotion = _mapping(
        generic_spec.get("formal_promotion_registry"), "generic promotion registry"
    )
    if promotion.get("promotion_authorized") is not True:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic formal promotion is not registered"
        )
    comparisons = {
        "final_live_proof_capability_sha256": "final_live_proof_capability_sha256",
        "final_all207_global_proof_root_sha256": (
            "final_all207_global_proof_root_sha256"
        ),
        "direction_ledger_artifact_root_sha256": (
            "direction_ledger_artifact_root_sha256"
        ),
        "certificate_sha256": "certificate_sha256",
        "clean_replay_sha256": "clean_replay_sha256",
    }
    for own_key, generic_key in comparisons.items():
        if registry[own_key] != promotion.get(generic_key):
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"registered generic root differs for {own_key}"
            )
    target = ROOT / registry["artifact_root"]
    return registry, generic_spec, generic_raw, generic_science, target


def _verification_result(
    *,
    mode: str,
    status: str,
    own_raw: str,
    own_science: str,
    generic_raw: str,
    generic_science: str,
    registry: Mapping[str, Any],
    before: TreeSnapshot,
    after: TreeSnapshot,
    verification_core_extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if before != after:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "target tree before/after snapshots are not exactly identical"
        )
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "mode": mode,
        "generic_stage_spec_raw_sha256": generic_raw,
        "generic_stage_spec_scientific_sha256": generic_science,
        "final_live_proof_capability_sha256": registry[
            "final_live_proof_capability_sha256"
        ],
        "final_all207_global_proof_root_sha256": registry[
            "final_all207_global_proof_root_sha256"
        ],
        "direction_ledger_artifact_root_sha256": registry[
            "direction_ledger_artifact_root_sha256"
        ],
        "certificate_sha256": registry["certificate_sha256"],
        "clean_replay_sha256": registry["clean_replay_sha256"],
        "verified_object_count": TOTAL_OBJECT_COUNT,
        "target_tree_snapshot_sha256": before.snapshot_sha256,
        "target_tree_unchanged": True,
        "target_tree_write_count": 0,
        "formal_CAS_written": False,
    }
    if verification_core_extra:
        core.update(dict(verification_core_extra))
    return {
        "ok": True,
        "ready": True,
        "stage_id": STAGE_ID,
        "status": status,
        "mode": mode,
        "stage_spec_raw_sha256": own_raw,
        "stage_spec_scientific_sha256": own_science,
        **core,
        "target_tree_snapshot_before": _snapshot_summary(before),
        "target_tree_snapshot_after": _snapshot_summary(after),
        "registered_tree_verification_sha256": canonical_json_hash(core),
        "python_bytecode_disabled": bool(sys.dont_write_bytecode),
    }


def verify_tree_read_only(
    spec_path: Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    """Fast, independent verification of all registered tree bytes and payloads."""

    spec, own_raw, own_science = load_spec(spec_path)
    if spec["registered_generic"]["registration_authorized"] is not True:
        return _blocked_readiness(spec, own_raw, own_science)
    registry, generic_spec, generic_raw, generic_science, target = (
        _registered_context(spec)
    )
    before = snapshot_target_tree(target)
    _verify_registered_tree_contents(
        target,
        registry=registry,
        generic_spec=generic_spec,
        generic_spec_hash=generic_science,
        snapshot=before,
    )
    after = snapshot_target_tree(target)
    return _verification_result(
        mode="verify-tree-read-only",
        status=FAST_VERIFIED_STATUS,
        own_raw=own_raw,
        own_science=own_science,
        generic_raw=generic_raw,
        generic_science=generic_science,
        registry=registry,
        before=before,
        after=after,
        verification_core_extra={
            "content_spec_type_order_and_clean_payload_verified": True,
            "generic_formal_writer_call_count": 0,
            "byte_identical_rebuilt_object_count": 0,
        },
    )


def _install_writer_guards(generic: Any) -> tuple[dict[str, Any], list[str]]:
    originals: dict[str, Any] = {}
    calls: list[str] = []

    def forbidden_writer(*_args: Any, **_kwargs: Any) -> None:
        calls.append("generic_formal_writer")
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic formal writer was called by read-only reproof"
        )

    for name in GENERIC_WRITER_SYMBOLS:
        if not hasattr(generic, name):
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"generic writer guard target is missing: {name}"
            )
        originals[name] = getattr(generic, name)
        setattr(generic, name, forbidden_writer)
    return originals, calls


def _restore_writer_guards(generic: Any, originals: Mapping[str, Any]) -> None:
    for name, value in originals.items():
        setattr(generic, name, value)


def _compare_rebuilt_objects(
    tree: VerifiedRegisteredTree,
    *,
    direction_artifacts: Sequence[Mapping[str, Any]],
    certificate: Mapping[str, Any],
    clean: Mapping[str, Any],
) -> None:
    if len(direction_artifacts) != LEDGER_COUNT:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "fresh generic build did not reconstruct 207 direction artifacts"
        )
    generated: list[tuple[str, Mapping[str, Any]]] = []
    for index, artifact in enumerate(direction_artifacts):
        digest = tree.direction_hashes[index]
        generated.append((f"{LEDGER_TYPE}/{digest}.json", artifact))
    generated.extend(
        (
            (
                f"{CERTIFICATE_TYPE}/{certificate['content_hash']}.json",
                certificate,
            ),
            (f"{CLEAN_TYPE}/{clean['content_hash']}.json", clean),
        )
    )
    for relative, artifact in generated:
        expected = tree.raw_bytes_by_path.get(relative)
        rebuilt = canonical_json_bytes(dict(artifact)) + b"\n"
        if expected is None or rebuilt != expected:
            raise StageSRegisteredTreeReadOnlyReproofError(
                f"fresh in-memory object is not byte-identical: {relative}"
            )


def reprove_all207_read_only(
    spec_path: Path = DEFAULT_SPEC_PATH,
    *,
    workers: int = 24,
    emit_progress: bool = False,
) -> dict[str, Any]:
    """Run the full generic no-store proof and byte-compare 209 rebuilt objects."""

    if type(workers) is not int or workers <= 0:
        raise StageSRegisteredTreeReadOnlyReproofError("workers must be positive")
    spec, own_raw, own_science = load_spec(spec_path)
    if spec["registered_generic"]["registration_authorized"] is not True:
        return _blocked_readiness(spec, own_raw, own_science)
    registry, generic_spec, generic_raw, generic_science, target = (
        _registered_context(spec)
    )
    before = snapshot_target_tree(target)
    stored_tree = _verify_registered_tree_contents(
        target,
        registry=registry,
        generic_spec=generic_spec,
        generic_spec_hash=generic_science,
        snapshot=before,
    )
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.dont_write_bytecode = True
    generic = importlib.import_module(
        ".stage_s_generic_residual_theorem", package=__package__
    )
    originals, writer_calls = _install_writer_guards(generic)
    try:
        loaded_spec, loaded_raw, loaded_science = generic.load_spec(
            ROOT / registry["stage_spec_path"]
        )
        if (
            loaded_raw != generic_raw
            or loaded_science != generic_science
            or canonical_json_bytes(loaded_spec) != canonical_json_bytes(generic_spec)
        ):
            raise StageSRegisteredTreeReadOnlyReproofError(
                "generic module loaded a different registered StageSpec"
            )
        frozen = generic.load_frozen_inputs(loaded_spec, worker_count=workers)
        weights = generic.load_all207_weight_store(
            loaded_spec, frozen, worker_count=workers
        )
        proof = generic.prove_all207_global_rows_no_store(
            weights, emit_progress=emit_progress
        )
        direction_artifacts, certificate, capability = (
            generic.build_stage_s_generic_residual_artifacts(
                loaded_spec,
                loaded_science,
                frozen,
                weights,
                proof,
            )
        )
        if (
            capability["live_proof_capability_sha256"]
            != registry["final_live_proof_capability_sha256"]
            or capability["all207_global_proof_root_sha256"]
            != registry["final_all207_global_proof_root_sha256"]
            or canonical_json_hash(
                [artifact["content_hash"] for artifact in direction_artifacts]
            )
            != registry["direction_ledger_artifact_root_sha256"]
            or certificate["content_hash"] != registry["certificate_sha256"]
        ):
            raise StageSRegisteredTreeReadOnlyReproofError(
                "fresh no-store proof differs from registered generic roots"
            )
        clean = rebuild_clean_artifact(
            loaded_science,
            registry,
            [artifact["content_hash"] for artifact in direction_artifacts],
        )
        if clean["content_hash"] != registry["clean_replay_sha256"]:
            raise StageSRegisteredTreeReadOnlyReproofError(
                "fresh in-memory clean replay differs from registered root"
            )
        _compare_rebuilt_objects(
            stored_tree,
            direction_artifacts=direction_artifacts,
            certificate=certificate,
            clean=clean,
        )
    finally:
        _restore_writer_guards(generic, originals)
    if writer_calls:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "generic formal writer guard recorded a call"
        )
    after = snapshot_target_tree(target)
    return _verification_result(
        mode="reprove-all207-read-only",
        status=FULL_REPROVED_STATUS,
        own_raw=own_raw,
        own_science=own_science,
        generic_raw=generic_raw,
        generic_science=generic_science,
        registry=registry,
        before=before,
        after=after,
        verification_core_extra={
            "content_spec_type_order_and_clean_payload_verified": True,
            "all_350_global_rows_recomputed_exactly": True,
            "all_207_direction_ledgers_rebuilt_in_memory": True,
            "certificate_rebuilt_in_memory": True,
            "clean_replay_rebuilt_in_memory": True,
            "byte_identical_rebuilt_object_count": TOTAL_OBJECT_COUNT,
            "generic_formal_writer_call_count": 0,
            "workers": workers,
            "emit_progress": bool(emit_progress),
        },
    )


def validate_external_log_path(log_path: Path, target_root: Path) -> Path:
    """Require an optional CLI log to resolve strictly outside the target tree."""

    resolved_log = log_path.expanduser().resolve(strict=False)
    resolved_target = target_root.expanduser().resolve(strict=False)
    try:
        resolved_log.relative_to(resolved_target)
    except ValueError:
        pass
    else:
        raise StageSRegisteredTreeReadOnlyReproofError(
            "log path must be outside the registered target tree"
        )
    if not resolved_log.parent.exists() or not resolved_log.parent.is_dir():
        raise StageSRegisteredTreeReadOnlyReproofError(
            "log parent must already exist outside the target tree"
        )
    return resolved_log


__all__ = [
    "BLOCKED_STATUS",
    "CERTIFICATE_TYPE",
    "CLEAN_TYPE",
    "DEFAULT_SPEC_PATH",
    "DEFAULT_TARGET_ROOT",
    "FAST_VERIFIED_STATUS",
    "FILE_SNAPSHOT_FIELDS",
    "FULL_REPROVED_STATUS",
    "GENERIC_WRITER_SYMBOLS",
    "LEDGER_TYPE",
    "REGISTERED_STATUS",
    "STAGE_ID",
    "StageSRegisteredTreeReadOnlyReproofError",
    "audit_static_writer_imports",
    "expected_clean_payload",
    "generic_scientific_stage_spec_hash",
    "inspect_readiness",
    "load_spec",
    "rebuild_clean_artifact",
    "reprove_all207_read_only",
    "scientific_stage_spec_hash",
    "snapshot_target_tree",
    "validate_external_log_path",
    "verify_tree_read_only",
]
