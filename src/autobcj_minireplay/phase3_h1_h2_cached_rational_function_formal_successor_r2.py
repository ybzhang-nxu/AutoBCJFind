"""Evidence-gated cached R2 successor for the Phase-3 H1/H2 theorem.

R2 does not promote the cache merely because a digest is present in YAML.  On
every inspect/build/replay entry it loads the production cache StageSpec with
its registered verifier and, once four bundles exist, replays those bundles
and recomputes their ordered root.  A separate R2 promotion record must then
authorize integration.  Until both gates pass every operation is read-only.

The scientific change from R1 is intentionally mechanical: inside each fresh
spawn lane only ``build_functional_laurent_candidate`` is replaced by
``build_functional_laurent_candidate_cached``.  Candidate payloads, transfer
objects, parent freeze, post-freeze target comparison, and the formal
manifest-last / clean-append / public-zero-write state machine are inherited
unchanged from R1 and the formal helper.
"""

from __future__ import annotations

import argparse
import ast
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import resource
import stat as stat_module
import sys
import traceback
from typing import Any, Callable, Iterator, Mapping, Sequence

import yaml

from .artifact_dag import (
    ArtifactValidationError,
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
)
from . import phase3_h1_h2_functional_clear_cache_production as cache
from . import phase3_h1_h2_rational_function_formal as formal
from . import phase3_h1_h2_rational_function_formal_successor as r1


REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = REPO_ROOT.parent
DEFAULT_SPEC_PATH = (
    REPO_ROOT
    / "specs/phase3_h1_h2_cached_rational_function_formal_successor_r2_5pt.yaml"
)
CACHE_SPEC_PATH = cache.DEFAULT_SPEC_PATH
R1_SPEC_PATH = r1.DEFAULT_SPEC_PATH
DEFAULT_OUTPUT_ROOT = formal.DEFAULT_OUTPUT_ROOT
DEFAULT_ATTESTATION_ROOT = (
    REPO_ROOT
    / "artifacts/phase3-h1-h2-cached-rational-function-formal-successor-r2-attestations"
)

STAGE_ID = "5pt-phase3-h1-h2-cached-rational-function-formal-successor-r2-v1"
BLOCKED_STATUS = "CACHE_EVIDENCE_AND_R2_INTEGRATION_AUTHORIZATION_BLOCKED_NO_STORE"
READY_STATUS = "REGISTERED_CACHE_EVIDENCE_CACHED_PATH_R2_AUTHORIZED"
REGISTERED_STATUS = "CACHED_FORMAL_SUCCESSOR_R2_ROOTS_REGISTERED"
PUBLIC_READY_STATUS = "CACHED_FORMAL_SUCCESSOR_R2_PUBLIC_ZERO_WRITE_READY"
SPEC_STATUSES = {
    BLOCKED_STATUS,
    READY_STATUS,
    REGISTERED_STATUS,
    PUBLIC_READY_STATUS,
}

PROMOTION_AWAITING = "AWAITING_REGISTERED_CACHE_EVIDENCE_AND_EXPLICIT_R2_PROMOTION"
PROMOTION_AUTHORIZED = "REGISTERED_CACHE_EVIDENCE_CONSUMED_R2_PATH_AUTHORIZED"
FORMAL_AWAITING = "AWAITING_LIVE_R1_PREDECESSOR_R0"
FORMAL_R2 = "FORMAL_R2_ROOTS_REGISTERED"
FORMAL_PUBLIC_READY = "PUBLIC_ZERO_WRITE_REPLAY_READY"

BUILD_EXECUTION_IDENTITY_TYPE = (
    "Phase3H1H2CachedRationalFunctionFormalBuildExecutionIdentity"
)
REPLAY_EXECUTION_ATTESTATION_TYPE = (
    "Phase3H1H2CachedRationalFunctionFormalReplayExecutionAttestation"
)
ATTESTATION_ROOT_KEYS = (
    "build_execution_identity_sha256",
    "replay_execution_attestation_sha256",
)

TARGET_MODULES = r1.TARGET_MODULES
SUPERSEDED_CALLABLES = (
    "phase3_h1_h2_rational_function_formal_successor._production_lane_worker",
    "phase3_h1_h2_functional_laurent.build_functional_laurent_candidate",
)

EXPECTED_SOURCE_PIN_PATHS = {
    "r1_and_cache_lineage": {
        "artifact_dag": "src/autobcj_minireplay/artifact_dag.py",
        "formal_helper": "src/autobcj_minireplay/phase3_h1_h2_rational_function_formal.py",
        "r1_successor": "src/autobcj_minireplay/phase3_h1_h2_rational_function_formal_successor.py",
        "r1_successor_spec": "specs/phase3_h1_h2_rational_function_formal_successor_5pt.yaml",
        "cache_production": "src/autobcj_minireplay/phase3_h1_h2_functional_clear_cache_production.py",
        "cache_production_spec": "specs/phase3_h1_h2_functional_clear_cache_production_5pt.yaml",
    },
    "transitive_science": {
        "source_theorem": "src/autobcj_minireplay/phase3_h1_h2_current_formula_rational_function_theorem.py",
        "source_streaming": "src/autobcj_minireplay/phase3_h1_h2_current_formula_streaming.py",
        "source_uncached_functional": "src/autobcj_minireplay/phase3_h1_h2_functional_laurent.py",
        "postfreeze_target_adapter": "src/autobcj_minireplay/phase3_h1_h2_bdk_chart_target.py",
        "postfreeze_all_plus_target": "src/autobcj_minireplay/all_plus_benchmark.py",
        "postfreeze_single_minus_target": "src/autobcj_minireplay/single_minus_bdk_target.py",
    },
    "r2_stage_sources": {
        "r2_module": "src/autobcj_minireplay/phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
        "r2_cli": "scripts/build_phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
        "r2_test": "tests/test_phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
        "r2_documentation": "docs/PHASE3_H1_H2_CACHED_RATIONAL_FUNCTION_FORMAL_SUCCESSOR_R2.md",
    },
}
POSTFREEZE_TARGET_PIN_NAMES = {
    "postfreeze_target_adapter",
    "postfreeze_all_plus_target",
    "postfreeze_single_minus_target",
}


class Phase3H1H2CachedFormalSuccessorR2Error(RuntimeError):
    """A cache-evidence, integration, source, or exact R2 boundary changed."""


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
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "unhashable StageSpec YAML key rejected"
            ) from exc
        if duplicate:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"duplicate StageSpec YAML key rejected: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(k, str) for k in value):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise Phase3H1H2CachedFormalSuccessorR2Error(f"{label} must be a sequence")
    return value


def _exact_keys(value: Any, expected: set[str], label: str) -> Mapping[str, Any]:
    result = _mapping(value, label)
    if set(result) != expected:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"{label} keys changed: {sorted(result)}"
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
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"{label} must be a lowercase SHA-256"
        )
    return value


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _canonical_artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    """Encode an R2 attestation as exact compact canonical JSON plus LF."""

    try:
        verify_artifact(artifact)
    except ArtifactValidationError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"invalid R2 attestation envelope: {exc}"
        ) from exc
    if set(artifact) != {
        "schema_version",
        "artifact_type",
        "spec_hash",
        "payload",
        "upstream_hashes",
        "content_hash",
    }:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 attestation contains missing or unhashed envelope fields"
        )
    return canonical_json_bytes(dict(artifact)) + b"\n"


@dataclass(frozen=True, slots=True)
class R2ProcessIdentity:
    """A non-injectable Linux kernel/process and executable-content identity."""

    pid: int
    boot_id: str
    process_start_ticks: int
    proc_cmdline_raw_hex: str
    proc_cmdline_raw_sha256: str
    proc_cmdline_argv: tuple[str, ...]
    python_executable_path: str
    python_executable_file_sha256: str
    module_entry_path: str
    module_entry_file_sha256: str
    cli_entry_path: str
    cli_entry_file_sha256: str


def _process_identity_payload(identity: R2ProcessIdentity) -> dict[str, Any]:
    payload = asdict(identity)
    payload["proc_cmdline_argv"] = list(identity.proc_cmdline_argv)
    return payload


def _current_process_identity() -> R2ProcessIdentity:
    """Read the real current PID/start/cmdline; callers cannot supply an ID."""

    pid = os.getpid()
    try:
        raw_stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        close_paren = raw_stat.rfind(")")
        if close_paren < 0:
            raise ValueError("missing /proc stat comm terminator")
        tail = raw_stat[close_paren + 2 :].split()
        start_ticks = int(tail[19])  # field 22; ``tail`` begins at field 3.
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="ascii"
        ).strip()
        cmdline_raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        argv_raw = cmdline_raw.rstrip(b"\0").split(b"\0") if cmdline_raw else []
        argv = tuple(os.fsdecode(value) for value in argv_raw)
        executable = Path(f"/proc/{pid}/exe").resolve(strict=True)
        module_entry_path = EXPECTED_SOURCE_PIN_PATHS["r2_stage_sources"][
            "r2_module"
        ]
        cli_entry_path = EXPECTED_SOURCE_PIN_PATHS["r2_stage_sources"]["r2_cli"]
        module_entry = (REPO_ROOT / module_entry_path).resolve(strict=True)
        cli_entry = (REPO_ROOT / cli_entry_path).resolve(strict=True)
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"cannot capture real R2 process identity: {exc}"
        ) from exc
    if not boot_id or start_ticks <= 0 or not cmdline_raw or not argv:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "real R2 process identity is incomplete"
        )
    return R2ProcessIdentity(
        pid=pid,
        boot_id=boot_id,
        process_start_ticks=start_ticks,
        proc_cmdline_raw_hex=cmdline_raw.hex(),
        proc_cmdline_raw_sha256=sha256(cmdline_raw).hexdigest(),
        proc_cmdline_argv=argv,
        python_executable_path=executable.as_posix(),
        python_executable_file_sha256=_sha256_file(executable),
        module_entry_path=module_entry_path,
        module_entry_file_sha256=_sha256_file(module_entry),
        cli_entry_path=cli_entry_path,
        cli_entry_file_sha256=_sha256_file(cli_entry),
    )


def _validate_process_identity(value: Any, label: str) -> R2ProcessIdentity:
    record = _exact_keys(
        value,
        {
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
        },
        label,
    )
    raw_hex = record["proc_cmdline_raw_hex"]
    try:
        raw_cmdline = bytes.fromhex(raw_hex)
    except (TypeError, ValueError) as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"{label} cmdline is not exact raw hex"
        ) from exc
    argv = tuple(_sequence(record["proc_cmdline_argv"], f"{label} argv"))
    decoded = tuple(
        os.fsdecode(value)
        for value in (raw_cmdline.rstrip(b"\0").split(b"\0") if raw_cmdline else [])
    )
    module_path = EXPECTED_SOURCE_PIN_PATHS["r2_stage_sources"]["r2_module"]
    cli_path = EXPECTED_SOURCE_PIN_PATHS["r2_stage_sources"]["r2_cli"]
    executable_path = Path(record["python_executable_path"])
    try:
        executable_lstat = executable_path.lstat()
        executable_matches = (
            not stat_module.S_ISLNK(executable_lstat.st_mode)
            and stat_module.S_ISREG(executable_lstat.st_mode)
            and _sha256_file(executable_path)
            == record["python_executable_file_sha256"]
        )
    except OSError:
        executable_matches = False
    if (
        type(record["pid"]) is not int
        or record["pid"] <= 0
        or not isinstance(record["boot_id"], str)
        or not record["boot_id"]
        or type(record["process_start_ticks"]) is not int
        or record["process_start_ticks"] <= 0
        or not isinstance(raw_hex, str)
        or not raw_cmdline
        or sha256(raw_cmdline).hexdigest() != record["proc_cmdline_raw_sha256"]
        or decoded != argv
        or not all(isinstance(argument, str) for argument in argv)
        or not isinstance(record["python_executable_path"], str)
        or not Path(record["python_executable_path"]).is_absolute()
        or not _is_sha256(record["python_executable_file_sha256"])
        or not executable_matches
        or record["module_entry_path"] != module_path
        or not _is_sha256(record["module_entry_file_sha256"])
        or record["cli_entry_path"] != cli_path
        or not _is_sha256(record["cli_entry_file_sha256"])
        or _sha256_file(REPO_ROOT / module_path)
        != record["module_entry_file_sha256"]
        or _sha256_file(REPO_ROOT / cli_path) != record["cli_entry_file_sha256"]
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"{label} is not an exact R2 kernel/entry identity"
        )
    return R2ProcessIdentity(
        pid=record["pid"],
        boot_id=record["boot_id"],
        process_start_ticks=record["process_start_ticks"],
        proc_cmdline_raw_hex=raw_hex,
        proc_cmdline_raw_sha256=record["proc_cmdline_raw_sha256"],
        proc_cmdline_argv=argv,
        python_executable_path=record["python_executable_path"],
        python_executable_file_sha256=record["python_executable_file_sha256"],
        module_entry_path=record["module_entry_path"],
        module_entry_file_sha256=record["module_entry_file_sha256"],
        cli_entry_path=record["cli_entry_path"],
        cli_entry_file_sha256=record["cli_entry_file_sha256"],
    )


def _kernel_process_key(identity: R2ProcessIdentity) -> tuple[str, int, int]:
    return identity.boot_id, identity.pid, identity.process_start_ticks


def _entry_content_key(identity: R2ProcessIdentity) -> tuple[str, str, str]:
    return (
        identity.python_executable_file_sha256,
        identity.module_entry_file_sha256,
        identity.cli_entry_file_sha256,
    )


def _strong_tree_snapshot(
    root: Path, *, require_exact_modes: bool = True
) -> dict[str, dict[str, Any]]:
    """Walk one tree through no-follow dirfds and bind every inode/byte."""

    root = root.absolute()
    try:
        parent_lstat = root.parent.lstat()
        resolved_parent = root.parent.resolve(strict=True)
    except OSError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"artifact root parent is unavailable: {exc}"
        ) from exc
    if (
        stat_module.S_ISLNK(parent_lstat.st_mode)
        or not stat_module.S_ISDIR(parent_lstat.st_mode)
        or resolved_parent != root.parent
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "artifact root parent/ancestor path must be a real non-symlink directory"
        )
    if not root.exists():
        if root.is_symlink():
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "artifact root may not be a dangling symlink"
            )
        return {}
    try:
        root_lstat = root.lstat()
    except OSError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"cannot stat artifact root: {exc}"
        ) from exc
    if stat_module.S_ISLNK(root_lstat.st_mode) or not stat_module.S_ISDIR(
        root_lstat.st_mode
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "artifact root must be a real directory"
        )
    directory_flags = (
        os.O_RDONLY
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    file_flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )

    def directory_record(entry: os.stat_result) -> dict[str, Any]:
        return {
            "kind": "directory",
            "mode": stat_module.S_IMODE(entry.st_mode),
            "uid": entry.st_uid,
            "gid": entry.st_gid,
            "nlink": entry.st_nlink,
            "device": entry.st_dev,
            "inode": entry.st_ino,
            "size_bytes": entry.st_size,
            "mtime_ns": entry.st_mtime_ns,
            "ctime_ns": entry.st_ctime_ns,
        }

    output: dict[str, dict[str, Any]] = {}

    def walk(fd: int, logical: str, entry: os.stat_result) -> None:
        directory = directory_record(entry)
        if require_exact_modes and directory["mode"] != 0o755:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"artifact directory mode is not exact 0755: {logical}"
            )
        output[logical] = directory
        try:
            names = sorted(os.listdir(fd))
        except OSError as exc:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"cannot enumerate artifact directory {logical}: {exc}"
            ) from exc
        for name in names:
            if not name or name in {".", ".."} or "/" in name or "\0" in name:
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"unsafe artifact entry name: {name!r}"
                )
            child_logical = name if logical == "." else f"{logical}/{name}"
            pure = PurePosixPath(child_logical)
            if "__pycache__" in pure.parts or pure.suffix.lower() in {
                ".pyc",
                ".pyo",
            }:
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"bytecode/cache artifact entry forbidden: {child_logical}"
                )
            try:
                child_lstat = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except OSError as exc:
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"cannot stat artifact entry {child_logical}: {exc}"
                ) from exc
            if stat_module.S_ISLNK(child_lstat.st_mode):
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"artifact symlink forbidden: {child_logical}"
                )
            if stat_module.S_ISDIR(child_lstat.st_mode):
                try:
                    child_fd = os.open(name, directory_flags, dir_fd=fd)
                except OSError as exc:
                    raise Phase3H1H2CachedFormalSuccessorR2Error(
                        f"cannot open artifact directory {child_logical}: {exc}"
                    ) from exc
                try:
                    opened = os.fstat(child_fd)
                    if (opened.st_dev, opened.st_ino) != (
                        child_lstat.st_dev,
                        child_lstat.st_ino,
                    ):
                        raise Phase3H1H2CachedFormalSuccessorR2Error(
                            f"artifact directory raced: {child_logical}"
                        )
                    walk(child_fd, child_logical, opened)
                finally:
                    os.close(child_fd)
            elif stat_module.S_ISREG(child_lstat.st_mode):
                try:
                    child_fd = os.open(name, file_flags, dir_fd=fd)
                except OSError as exc:
                    raise Phase3H1H2CachedFormalSuccessorR2Error(
                        f"cannot open artifact file {child_logical}: {exc}"
                    ) from exc
                try:
                    opened = os.fstat(child_fd)
                    if (opened.st_dev, opened.st_ino) != (
                        child_lstat.st_dev,
                        child_lstat.st_ino,
                    ):
                        raise Phase3H1H2CachedFormalSuccessorR2Error(
                            f"artifact file raced: {child_logical}"
                        )
                    digest = sha256()
                    size = 0
                    while True:
                        block = os.read(child_fd, 1 << 20)
                        if not block:
                            break
                        digest.update(block)
                        size += len(block)
                    mode = stat_module.S_IMODE(opened.st_mode)
                    if require_exact_modes and mode != 0o644:
                        raise Phase3H1H2CachedFormalSuccessorR2Error(
                            f"artifact file mode is not exact 0644: {child_logical}"
                        )
                    if opened.st_nlink != 1:
                        raise Phase3H1H2CachedFormalSuccessorR2Error(
                            f"artifact file link count changed: {child_logical}"
                        )
                    output[child_logical] = {
                        "kind": "file",
                        "mode": mode,
                        "uid": opened.st_uid,
                        "gid": opened.st_gid,
                        "nlink": opened.st_nlink,
                        "device": opened.st_dev,
                        "inode": opened.st_ino,
                        "size_bytes": size,
                        "mtime_ns": opened.st_mtime_ns,
                        "ctime_ns": opened.st_ctime_ns,
                        "raw_sha256": digest.hexdigest(),
                    }
                finally:
                    os.close(child_fd)
            else:
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"non-regular artifact entry forbidden: {child_logical}"
                )

    try:
        root_fd = os.open(root, directory_flags)
    except OSError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"cannot open artifact root without following links: {exc}"
        ) from exc
    try:
        root_opened = os.fstat(root_fd)
        if (root_opened.st_dev, root_opened.st_ino) != (
            root_lstat.st_dev,
            root_lstat.st_ino,
        ):
            raise Phase3H1H2CachedFormalSuccessorR2Error("artifact root raced")
        walk(root_fd, ".", root_opened)
    finally:
        os.close(root_fd)
    return dict(sorted(output.items()))


def _snapshot_sha256(snapshot: Mapping[str, Any]) -> str:
    return canonical_json_hash(dict(snapshot))


def _preflight_empty_artifact_root(
    root: Path, *, require_exact_modes: bool, label: str
) -> dict[str, dict[str, Any]]:
    """Require an absent or genuinely empty real root without creating it."""

    snapshot = _strong_tree_snapshot(
        root, require_exact_modes=require_exact_modes
    )
    if snapshot and set(snapshot) != {"."}:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"{label} preflight requires an absent or exact empty real root"
        )
    return snapshot


def _prepare_real_root(root: Path) -> tuple[int, int]:
    """Create/open a real exact-0755 root and return parent/root dirfds."""

    root = root.absolute()
    try:
        parent_lstat = root.parent.lstat()
        if root.parent.resolve(strict=True) != root.parent:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "artifact root parent path may not traverse symlinks"
            )
    except OSError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"artifact root parent is unavailable: {exc}"
        ) from exc
    if stat_module.S_ISLNK(parent_lstat.st_mode) or not stat_module.S_ISDIR(
        parent_lstat.st_mode
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "artifact root parent must be a real directory"
        )
    flags = (
        os.O_RDONLY
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    parent_fd: int | None = None
    root_fd: int | None = None
    try:
        parent_fd = os.open(root.parent, flags)
        opened_parent = os.fstat(parent_fd)
        if (opened_parent.st_dev, opened_parent.st_ino) != (
            parent_lstat.st_dev,
            parent_lstat.st_ino,
        ):
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "artifact root parent raced"
            )
        created = False
        try:
            os.mkdir(root.name, 0o700, dir_fd=parent_fd)
            created = True
        except FileExistsError:
            pass
        root_fd = os.open(root.name, flags, dir_fd=parent_fd)
        if created:
            os.fchmod(root_fd, 0o755)
            os.fsync(root_fd)
            os.fsync(parent_fd)
        root_stat = os.fstat(root_fd)
        if (
            not stat_module.S_ISDIR(root_stat.st_mode)
            or stat_module.S_IMODE(root_stat.st_mode) != 0o755
        ):
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "artifact root mode must be exact 0755"
            )
        result = parent_fd, root_fd
        parent_fd = None
        root_fd = None
        return result
    except Phase3H1H2CachedFormalSuccessorR2Error:
        raise
    except OSError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"cannot prepare artifact root through dirfds: {exc}"
        ) from exc
    finally:
        if root_fd is not None:
            os.close(root_fd)
        if parent_fd is not None:
            os.close(parent_fd)


def _write_create_once(path: Path, data: bytes) -> None:
    """Publish one 0644 file via fsynced temp+hardlink and no-follow dirfds."""

    path = path.absolute()
    root = path.parent.parent
    if path.name in {"", ".", ".."} or path.parent.name in {"", ".", ".."}:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"unsafe R2 attestation path: {path}"
        )
    flags = (
        os.O_RDONLY
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    outer_fd: int | None = None
    root_fd: int | None = None
    parent_fd: int | None = None
    descriptor: int | None = None
    temporary_name: str | None = None
    try:
        outer_fd, root_fd = _prepare_real_root(root)
        root_stat = os.fstat(root_fd)
        created = False
        try:
            os.mkdir(path.parent.name, 0o700, dir_fd=root_fd)
            created = True
        except FileExistsError:
            pass
        parent_fd = os.open(path.parent.name, flags, dir_fd=root_fd)
        if created:
            os.fchmod(parent_fd, 0o755)
            os.fsync(parent_fd)
            os.fsync(root_fd)
        parent_stat = os.fstat(parent_fd)
        if (
            not stat_module.S_ISDIR(parent_stat.st_mode)
            or stat_module.S_IMODE(parent_stat.st_mode) != 0o755
            or (parent_stat.st_uid, parent_stat.st_gid)
            != (root_stat.st_uid, root_stat.st_gid)
        ):
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "R2 attestation member directory metadata changed"
            )
        try:
            os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"create-once R2 attestation already exists: {path}"
            )
        temporary_name = f".{path.name}.tmp-{os.getpid()}-{os.urandom(16).hex()}"
        create_flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0)
        )
        descriptor = os.open(temporary_name, create_flags, 0o600, dir_fd=parent_fd)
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
        os.unlink(temporary_name, dir_fd=parent_fd)
        temporary_name = None
        os.fsync(parent_fd)
    except Phase3H1H2CachedFormalSuccessorR2Error:
        raise
    except OSError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"cannot atomically publish R2 attestation {path}: {exc}"
        ) from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if temporary_name is not None and parent_fd is not None:
            try:
                os.unlink(temporary_name, dir_fd=parent_fd)
                os.fsync(parent_fd)
            except OSError:
                pass
        if parent_fd is not None:
            os.close(parent_fd)
        if root_fd is not None:
            os.close(root_fd)
        if outer_fd is not None:
            os.close(outer_fd)


def _attestation_path(root: Path, artifact: Mapping[str, Any]) -> Path:
    return root / artifact["artifact_type"] / f"{artifact['content_hash']}.json"


def _read_exact_attestation(path: Path, expected_hash: str) -> dict[str, Any]:
    try:
        entry = path.lstat()
    except OSError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"cannot stat R2 attestation {path}: {exc}"
        ) from exc
    if (
        stat_module.S_ISLNK(entry.st_mode)
        or not stat_module.S_ISREG(entry.st_mode)
        or stat_module.S_IMODE(entry.st_mode) != 0o644
        or entry.st_nlink != 1
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"R2 attestation is not a real exact-0644 singleton: {path}"
        )
    try:
        artifact = read_artifact(path, expected_content_hash=expected_hash)
    except ArtifactValidationError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"R2 attestation envelope changed: {exc}"
        ) from exc
    if path.read_bytes() != _canonical_artifact_bytes(artifact):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"R2 attestation is not compact canonical JSON+LF: {path}"
        )
    return artifact


def _repo_path(logical: str) -> Path:
    if (
        not isinstance(logical, str)
        or not logical
        or logical.startswith("/")
        or "\\" in logical
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error("unsafe source-pin path")
    pure = PurePosixPath(logical)
    if (
        pure.as_posix() != logical
        or ".." in pure.parts
        or "__pycache__" in pure.parts
        or pure.suffix in {".pyc", ".pyo"}
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"bytecode or noncanonical source-pin path: {logical}"
        )
    path = (REPO_ROOT / logical).resolve(strict=False)
    try:
        path.relative_to(REPO_ROOT.resolve())
    except ValueError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"source-pin path escapes repository: {logical}"
        ) from exc
    return path


def _validated_formal_roots(value: Any) -> dict[str, str]:
    roots = _exact_keys(value, set(formal.ROOT_KEYS), "registered formal roots")
    return {
        key: _require_sha256(roots[key], f"registered formal root {key}")
        for key in formal.ROOT_KEYS
    }


def _shared_paths(
    root: Path, roots: Mapping[str, str], *, include_clean: bool
) -> tuple[Path, ...]:
    return formal.formal_paths(root, roots, include_clean=include_clean)


def _expected_tree_entries(paths: Sequence[Path], root: Path) -> set[str]:
    files = {path.relative_to(root).as_posix() for path in paths}
    directories: set[str] = set()
    for logical in files:
        parts = PurePosixPath(logical).parts[:-1]
        for depth in range(1, len(parts) + 1):
            directories.add(PurePosixPath(*parts[:depth]).as_posix())
    return {".", *directories, *files}


def _shared_file_records(
    snapshot: Mapping[str, Mapping[str, Any]],
    paths: Sequence[Path],
    root: Path,
    artifacts: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path, artifact in zip(paths, artifacts):
        logical = path.relative_to(root).as_posix()
        record = snapshot.get(logical)
        if record is None or record.get("kind") != "file":
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"legacy shared formal file missing from strong tree: {logical}"
            )
        records.append(
            {
                "relative_path": logical,
                "artifact_type": artifact["artifact_type"],
                "content_hash": artifact["content_hash"],
                "mode": record["mode"],
                "uid": record["uid"],
                "gid": record["gid"],
                "nlink": record["nlink"],
                "device": record["device"],
                "inode": record["inode"],
                "size_bytes": record["size_bytes"],
                "mtime_ns": record["mtime_ns"],
                "ctime_ns": record["ctime_ns"],
                "raw_sha256": record["raw_sha256"],
            }
        )
    return records


def _validate_shared_tree(
    root: Path,
    registered_roots: Mapping[str, Any],
    *,
    include_clean: bool,
) -> tuple[
    dict[str, dict[str, Any]], tuple[dict[str, Any], ...], list[dict[str, Any]]
]:
    """Verify exact legacy bytes/roots and a strong, closed tree inventory."""

    roots = _validated_formal_roots(registered_roots)
    paths = _shared_paths(root, roots, include_clean=include_clean)
    # Legacy shared objects deliberately retain the shared helper's observed
    # modes (normally mkstemp/hardlink 0600).  The strong record binds those
    # modes exactly; only the new successor attestation tree mandates 0755/0644.
    snapshot = _strong_tree_snapshot(root, require_exact_modes=False)
    expected_entries = _expected_tree_entries(paths, root)
    if set(snapshot) != expected_entries:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "legacy shared formal tree inventory changed: "
            f"extra={sorted(set(snapshot) - expected_entries)}, "
            f"missing={sorted(expected_entries - set(snapshot))}"
        )
    root_record = snapshot["."]
    for logical, record in snapshot.items():
        if record["uid"] != root_record["uid"] or record["gid"] != root_record["gid"]:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"legacy shared formal ownership changed: {logical}"
            )
    keys = formal.ROOT_KEYS if include_clean else formal.SCIENCE_ROOT_KEYS
    artifacts: list[dict[str, Any]] = []
    for path, key in zip(paths, keys):
        try:
            artifact = read_artifact(path, expected_content_hash=roots[key])
        except ArtifactValidationError as exc:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"legacy shared formal artifact changed: {exc}"
            ) from exc
        if "metadata" in artifact or path.read_bytes() != formal.artifact_bytes(artifact):
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"legacy shared formal raw bytes/metadata changed: {path}"
            )
        artifacts.append(artifact)
    try:
        if include_clean:
            formal._validate_complete_chain(artifacts)
        else:
            formal.validate_science_artifact_chain(artifacts)
    except formal.Phase3H1H2FormalError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"legacy shared formal science changed: {exc}"
        ) from exc
    records = _shared_file_records(snapshot, paths, root, artifacts)
    return snapshot, tuple(artifacts), records


def _validate_attestation_inventory(
    root: Path, expected_hashes: Mapping[str, str]
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    expected_types = {
        "build_execution_identity_sha256": BUILD_EXECUTION_IDENTITY_TYPE,
        "replay_execution_attestation_sha256": REPLAY_EXECUTION_ATTESTATION_TYPE,
    }
    if not expected_hashes or not set(expected_hashes).issubset(expected_types):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 attestation inventory selector changed"
        )
    paths: list[Path] = []
    by_key: dict[str, dict[str, Any]] = {}
    for key, digest in expected_hashes.items():
        value = _require_sha256(digest, f"registered {key}")
        path = root / expected_types[key] / f"{value}.json"
        paths.append(path)
    snapshot = _strong_tree_snapshot(root)
    expected_entries = _expected_tree_entries(paths, root)
    if set(snapshot) != expected_entries:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 attestation tree inventory changed: "
            f"extra={sorted(set(snapshot) - expected_entries)}, "
            f"missing={sorted(expected_entries - set(snapshot))}"
        )
    root_record = snapshot["."]
    for logical, record in snapshot.items():
        if record["uid"] != root_record["uid"] or record["gid"] != root_record["gid"]:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"R2 attestation ownership changed: {logical}"
            )
    for key, digest in expected_hashes.items():
        artifact_type = expected_types[key]
        path = root / artifact_type / f"{digest}.json"
        artifact = _read_exact_attestation(path, digest)
        if artifact["artifact_type"] != artifact_type:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"R2 attestation type changed for {key}"
            )
        by_key[key] = artifact
    return snapshot, by_key


def _make_build_execution_identity(
    *,
    spec_hash: str,
    registered_roots: Mapping[str, str],
    registered_no_store_total_root_sha256: str,
    prefix_snapshot: Mapping[str, Any],
    prefix_records: Sequence[Mapping[str, Any]],
    synthetic_protocol_fixture: bool,
) -> dict[str, Any]:
    identity = _current_process_identity()
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "execution_role": "registered_shared_three_object_prefix_creator",
        "process_identity": _process_identity_payload(identity),
        "captured_from_linux_procfs": True,
        "registered_shared_roots": dict(registered_roots),
        "registered_no_store_total_root_sha256": (
            registered_no_store_total_root_sha256
        ),
        "shared_prefix_object_count": 3,
        "shared_prefix_raw_file_records": list(prefix_records),
        "shared_prefix_raw_file_records_sha256": canonical_json_hash(
            list(prefix_records)
        ),
        "shared_prefix_strong_tree_sha256": _snapshot_sha256(prefix_snapshot),
        "legacy_shared_science_objects_and_roots_unchanged": True,
        "synthetic_protocol_fixture": synthetic_protocol_fixture,
    }
    return make_artifact(
        artifact_type=BUILD_EXECUTION_IDENTITY_TYPE,
        spec_hash=spec_hash,
        payload={**core, "execution_identity_sha256": canonical_json_hash(core)},
        upstream_hashes=[
            registered_roots[key] for key in formal.SCIENCE_ROOT_KEYS
        ],
    )


def _validate_build_execution_identity(
    artifact: Mapping[str, Any], *, spec_hash: str
) -> tuple[R2ProcessIdentity, Mapping[str, Any]]:
    try:
        verify_artifact(artifact)
    except ArtifactValidationError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"build execution identity envelope changed: {exc}"
        ) from exc
    payload = _exact_keys(
        artifact.get("payload"),
        {
            "schema_version",
            "stage_id",
            "execution_role",
            "process_identity",
            "captured_from_linux_procfs",
            "registered_shared_roots",
            "registered_no_store_total_root_sha256",
            "shared_prefix_object_count",
            "shared_prefix_raw_file_records",
            "shared_prefix_raw_file_records_sha256",
            "shared_prefix_strong_tree_sha256",
            "legacy_shared_science_objects_and_roots_unchanged",
            "synthetic_protocol_fixture",
            "execution_identity_sha256",
        },
        "build execution identity payload",
    )
    roots = _validated_formal_roots(payload["registered_shared_roots"])
    records = list(
        _sequence(
            payload["shared_prefix_raw_file_records"],
            "build shared-prefix records",
        )
    )
    identity = _validate_process_identity(
        payload["process_identity"], "build process identity"
    )
    core = {
        key: value for key, value in payload.items() if key != "execution_identity_sha256"
    }
    if (
        artifact.get("artifact_type") != BUILD_EXECUTION_IDENTITY_TYPE
        or artifact.get("spec_hash") != spec_hash
        or artifact.get("upstream_hashes")
        != sorted({roots[key] for key in formal.SCIENCE_ROOT_KEYS})
        or payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["execution_role"]
        != "registered_shared_three_object_prefix_creator"
        or payload["captured_from_linux_procfs"] is not True
        or not _is_sha256(payload["registered_no_store_total_root_sha256"])
        or payload["shared_prefix_object_count"] != 3
        or len(records) != 3
        or payload["shared_prefix_raw_file_records_sha256"]
        != canonical_json_hash(records)
        or not _is_sha256(payload["shared_prefix_strong_tree_sha256"])
        or payload["legacy_shared_science_objects_and_roots_unchanged"] is not True
        or type(payload["synthetic_protocol_fixture"]) is not bool
        or payload["execution_identity_sha256"] != canonical_json_hash(core)
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "build execution identity content changed"
        )
    return identity, payload


def _publish_build_execution_identity(
    *,
    output_root: Path,
    attestation_root: Path,
    registered_roots: Mapping[str, Any],
    registered_no_store_total_root_sha256: str,
    stage_spec_scientific_sha256: str,
    synthetic_protocol_fixture: bool = False,
) -> dict[str, Any]:
    """Publish the typed build identity only after the exact prefix exists."""

    roots = _validated_formal_roots(registered_roots)
    no_store = _require_sha256(
        registered_no_store_total_root_sha256,
        "registered no-store total root",
    )
    _preflight_empty_artifact_root(
        attestation_root,
        require_exact_modes=True,
        label="R2 successor attestation root",
    )
    snapshot, artifacts, records = _validate_shared_tree(
        output_root, roots, include_clean=False
    )
    if artifacts[-1]["payload"]["no_store_total_root_sha256"] != no_store:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "legacy shared prefix no-store root changed"
        )
    artifact = _make_build_execution_identity(
        spec_hash=_require_sha256(
            stage_spec_scientific_sha256, "R2 scientific StageSpec hash"
        ),
        registered_roots=roots,
        registered_no_store_total_root_sha256=no_store,
        prefix_snapshot=snapshot,
        prefix_records=records,
        synthetic_protocol_fixture=synthetic_protocol_fixture,
    )
    _write_create_once(
        _attestation_path(attestation_root, artifact),
        _canonical_artifact_bytes(artifact),
    )
    _validate_attestation_inventory(
        attestation_root,
        {"build_execution_identity_sha256": artifact["content_hash"]},
    )
    if _strong_tree_snapshot(
        output_root, require_exact_modes=False
    ) != snapshot:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "publishing the build identity changed legacy shared prefix metadata"
        )
    return artifact


@dataclass(frozen=True, slots=True)
class R2AttestedReplayState:
    output_root: Path
    attestation_root: Path
    registered_roots: Mapping[str, str]
    registered_no_store_total_root_sha256: str
    stage_spec_scientific_sha256: str
    build_artifact: Mapping[str, Any]
    build_identity: R2ProcessIdentity
    replay_identity: R2ProcessIdentity
    prefix_snapshot: Mapping[str, Any]
    prefix_records: tuple[Mapping[str, Any], ...]
    synthetic_protocol_fixture: bool


def _begin_attested_replay(
    *,
    output_root: Path,
    attestation_root: Path,
    registered_roots: Mapping[str, Any],
    registered_no_store_total_root_sha256: str,
    stage_spec_scientific_sha256: str,
    build_execution_identity_sha256: str,
    allow_synthetic_protocol_fixture: bool = False,
) -> R2AttestedReplayState:
    roots = _validated_formal_roots(registered_roots)
    no_store = _require_sha256(
        registered_no_store_total_root_sha256,
        "registered no-store total root",
    )
    spec_hash = _require_sha256(
        stage_spec_scientific_sha256, "R2 scientific StageSpec hash"
    )
    _, stored = _validate_attestation_inventory(
        attestation_root,
        {"build_execution_identity_sha256": build_execution_identity_sha256},
    )
    build_artifact = stored["build_execution_identity_sha256"]
    build_identity, payload = _validate_build_execution_identity(
        build_artifact, spec_hash=spec_hash
    )
    if (
        payload["registered_shared_roots"] != roots
        or payload["registered_no_store_total_root_sha256"] != no_store
        or (
            payload["synthetic_protocol_fixture"]
            and not allow_synthetic_protocol_fixture
        )
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "registered build identity lineage or synthetic boundary changed"
        )
    prefix_snapshot, artifacts, records = _validate_shared_tree(
        output_root, roots, include_clean=False
    )
    if (
        artifacts[-1]["payload"]["no_store_total_root_sha256"] != no_store
        or _snapshot_sha256(prefix_snapshot)
        != payload["shared_prefix_strong_tree_sha256"]
        or records != payload["shared_prefix_raw_file_records"]
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "shared three-object prefix changed after build attestation"
        )
    replay_identity = _current_process_identity()
    if _kernel_process_key(replay_identity) == _kernel_process_key(build_identity):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "fresh R2 replay must use a genuinely different kernel process identity"
        )
    if _entry_content_key(replay_identity) != _entry_content_key(build_identity):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "build/replay Python executable, module, or CLI content differs"
        )
    return R2AttestedReplayState(
        output_root=output_root,
        attestation_root=attestation_root,
        registered_roots=roots,
        registered_no_store_total_root_sha256=no_store,
        stage_spec_scientific_sha256=spec_hash,
        build_artifact=build_artifact,
        build_identity=build_identity,
        replay_identity=replay_identity,
        prefix_snapshot=prefix_snapshot,
        prefix_records=tuple(records),
        synthetic_protocol_fixture=payload["synthetic_protocol_fixture"],
    )


def _make_replay_execution_attestation(
    state: R2AttestedReplayState,
    *,
    complete_snapshot: Mapping[str, Any],
    complete_records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    core = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "execution_role": "fresh_shared_four_object_replay_attestor",
        "build_execution_identity_sha256": state.build_artifact["content_hash"],
        "build_process_identity": _process_identity_payload(state.build_identity),
        "replay_process_identity": _process_identity_payload(state.replay_identity),
        "registered_shared_roots": dict(state.registered_roots),
        "registered_no_store_total_root_sha256": (
            state.registered_no_store_total_root_sha256
        ),
        "shared_prefix_object_count": 3,
        "shared_complete_object_count": 4,
        "shared_prefix_raw_file_records_sha256": canonical_json_hash(
            list(state.prefix_records)
        ),
        "shared_complete_raw_file_records": list(complete_records),
        "shared_complete_raw_file_records_sha256": canonical_json_hash(
            list(complete_records)
        ),
        "shared_prefix_strong_tree_before_sha256": _snapshot_sha256(
            state.prefix_snapshot
        ),
        "shared_complete_strong_tree_after_sha256": _snapshot_sha256(
            complete_snapshot
        ),
        "fresh_full_scientific_recomputation_byte_identical": True,
        "fresh_replay_executed_in_different_kernel_process": True,
        "build_and_replay_entry_content_identical": True,
        "legacy_shared_science_objects_and_roots_unchanged": True,
        "synthetic_protocol_fixture": state.synthetic_protocol_fixture,
    }
    return make_artifact(
        artifact_type=REPLAY_EXECUTION_ATTESTATION_TYPE,
        spec_hash=state.stage_spec_scientific_sha256,
        payload={**core, "replay_attestation_sha256": canonical_json_hash(core)},
        upstream_hashes=[
            state.build_artifact["content_hash"],
            *[state.registered_roots[key] for key in formal.ROOT_KEYS],
        ],
    )


def _validate_replay_execution_attestation(
    artifact: Mapping[str, Any],
    *,
    build_artifact: Mapping[str, Any],
    spec_hash: str,
) -> tuple[R2ProcessIdentity, R2ProcessIdentity, Mapping[str, Any]]:
    try:
        verify_artifact(artifact)
    except ArtifactValidationError as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"replay execution attestation envelope changed: {exc}"
        ) from exc
    payload = _exact_keys(
        artifact.get("payload"),
        {
            "schema_version",
            "stage_id",
            "execution_role",
            "build_execution_identity_sha256",
            "build_process_identity",
            "replay_process_identity",
            "registered_shared_roots",
            "registered_no_store_total_root_sha256",
            "shared_prefix_object_count",
            "shared_complete_object_count",
            "shared_prefix_raw_file_records_sha256",
            "shared_complete_raw_file_records",
            "shared_complete_raw_file_records_sha256",
            "shared_prefix_strong_tree_before_sha256",
            "shared_complete_strong_tree_after_sha256",
            "fresh_full_scientific_recomputation_byte_identical",
            "fresh_replay_executed_in_different_kernel_process",
            "build_and_replay_entry_content_identical",
            "legacy_shared_science_objects_and_roots_unchanged",
            "synthetic_protocol_fixture",
            "replay_attestation_sha256",
        },
        "replay execution attestation payload",
    )
    build_identity, build_payload = _validate_build_execution_identity(
        build_artifact, spec_hash=spec_hash
    )
    stored_build = _validate_process_identity(
        payload["build_process_identity"], "replay-stored build process identity"
    )
    replay_identity = _validate_process_identity(
        payload["replay_process_identity"], "replay process identity"
    )
    roots = _validated_formal_roots(payload["registered_shared_roots"])
    complete_records = list(
        _sequence(
            payload["shared_complete_raw_file_records"],
            "replay complete raw records",
        )
    )
    core = {
        key: value for key, value in payload.items() if key != "replay_attestation_sha256"
    }
    expected_upstreams = sorted(
        {
            build_artifact["content_hash"],
            *[roots[key] for key in formal.ROOT_KEYS],
        }
    )
    if (
        artifact.get("artifact_type") != REPLAY_EXECUTION_ATTESTATION_TYPE
        or artifact.get("spec_hash") != spec_hash
        or artifact.get("upstream_hashes") != expected_upstreams
        or payload["schema_version"] != 1
        or payload["stage_id"] != STAGE_ID
        or payload["execution_role"] != "fresh_shared_four_object_replay_attestor"
        or payload["build_execution_identity_sha256"]
        != build_artifact["content_hash"]
        or stored_build != build_identity
        or _kernel_process_key(replay_identity) == _kernel_process_key(build_identity)
        or _entry_content_key(replay_identity) != _entry_content_key(build_identity)
        or roots != build_payload["registered_shared_roots"]
        or payload["registered_no_store_total_root_sha256"]
        != build_payload["registered_no_store_total_root_sha256"]
        or payload["shared_prefix_object_count"] != 3
        or payload["shared_complete_object_count"] != 4
        or payload["shared_prefix_raw_file_records_sha256"]
        != build_payload["shared_prefix_raw_file_records_sha256"]
        or len(complete_records) != 4
        or payload["shared_complete_raw_file_records_sha256"]
        != canonical_json_hash(complete_records)
        or payload["shared_prefix_strong_tree_before_sha256"]
        != build_payload["shared_prefix_strong_tree_sha256"]
        or not _is_sha256(payload["shared_complete_strong_tree_after_sha256"])
        or payload["fresh_full_scientific_recomputation_byte_identical"] is not True
        or payload["fresh_replay_executed_in_different_kernel_process"] is not True
        or payload["build_and_replay_entry_content_identical"] is not True
        or payload["legacy_shared_science_objects_and_roots_unchanged"] is not True
        or payload["synthetic_protocol_fixture"]
        is not build_payload["synthetic_protocol_fixture"]
        or payload["replay_attestation_sha256"] != canonical_json_hash(core)
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "replay execution attestation content changed"
        )
    return build_identity, replay_identity, payload


def _finish_attested_replay(state: R2AttestedReplayState) -> dict[str, Any]:
    """Bind the just-appended legacy Clean and atomically publish replay proof."""

    if not isinstance(state, R2AttestedReplayState):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "a live R2 attested-replay state is required"
        )
    current = _current_process_identity()
    if _kernel_process_key(current) != _kernel_process_key(state.replay_identity):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 replay state crossed a process boundary"
        )
    snapshot, artifacts, records = _validate_shared_tree(
        state.output_root, state.registered_roots, include_clean=True
    )
    if (
        artifacts[-2]["payload"]["no_store_total_root_sha256"]
        != state.registered_no_store_total_root_sha256
        or records[:3] != list(state.prefix_records)
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "legacy shared prefix changed while terminal Clean was appended"
        )
    artifact = _make_replay_execution_attestation(
        state, complete_snapshot=snapshot, complete_records=records
    )
    _write_create_once(
        _attestation_path(state.attestation_root, artifact),
        _canonical_artifact_bytes(artifact),
    )
    _validate_attestation_inventory(
        state.attestation_root,
        {
            "build_execution_identity_sha256": state.build_artifact["content_hash"],
            "replay_execution_attestation_sha256": artifact["content_hash"],
        },
    )
    if _strong_tree_snapshot(
        state.output_root, require_exact_modes=False
    ) != snapshot:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "publishing replay attestation changed legacy shared metadata"
        )
    return artifact


def _validate_attestation_closure(
    *,
    output_root: Path,
    attestation_root: Path,
    registered_roots: Mapping[str, Any],
    registered_no_store_total_root_sha256: str,
    stage_spec_scientific_sha256: str,
    build_execution_identity_sha256: str,
    replay_execution_attestation_sha256: str,
    allow_synthetic_protocol_fixture: bool = False,
) -> dict[str, Any]:
    """Read and validate both typed roots plus both current trees, zero-write."""

    roots = _validated_formal_roots(registered_roots)
    no_store = _require_sha256(
        registered_no_store_total_root_sha256,
        "registered no-store total root",
    )
    spec_hash = _require_sha256(
        stage_spec_scientific_sha256, "R2 scientific StageSpec hash"
    )
    shared_before = _strong_tree_snapshot(output_root, require_exact_modes=False)
    attest_before, stored = _validate_attestation_inventory(
        attestation_root,
        {
            "build_execution_identity_sha256": build_execution_identity_sha256,
            "replay_execution_attestation_sha256": (
                replay_execution_attestation_sha256
            ),
        },
    )
    build_artifact = stored["build_execution_identity_sha256"]
    replay_artifact = stored["replay_execution_attestation_sha256"]
    build_identity, build_payload = _validate_build_execution_identity(
        build_artifact, spec_hash=spec_hash
    )
    _, replay_identity, replay_payload = _validate_replay_execution_attestation(
        replay_artifact, build_artifact=build_artifact, spec_hash=spec_hash
    )
    snapshot, artifacts, records = _validate_shared_tree(
        output_root, roots, include_clean=True
    )
    if (
        build_payload["synthetic_protocol_fixture"]
        or replay_payload["synthetic_protocol_fixture"]
    ) and not allow_synthetic_protocol_fixture:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "synthetic R2 protocol fixtures cannot enter promotion"
        )
    if (
        build_payload["registered_shared_roots"] != roots
        or replay_payload["registered_shared_roots"] != roots
        or build_payload["registered_no_store_total_root_sha256"] != no_store
        or replay_payload["registered_no_store_total_root_sha256"] != no_store
        or artifacts[-2]["payload"]["no_store_total_root_sha256"] != no_store
        or records[:3] != build_payload["shared_prefix_raw_file_records"]
        or records != replay_payload["shared_complete_raw_file_records"]
        or _snapshot_sha256(snapshot)
        != replay_payload["shared_complete_strong_tree_after_sha256"]
        or build_payload["synthetic_protocol_fixture"]
        is not replay_payload["synthetic_protocol_fixture"]
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 typed attestation closure or shared-tree binding changed"
        )
    public_identity = _current_process_identity()
    if (
        _entry_content_key(public_identity) != _entry_content_key(build_identity)
        or _entry_content_key(public_identity) != _entry_content_key(replay_identity)
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "public verifier entry/executable content differs from build/replay"
        )
    if _kernel_process_key(public_identity) in {
        _kernel_process_key(build_identity),
        _kernel_process_key(replay_identity),
    }:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "public verifier must be a third, genuinely different kernel process"
        )
    shared_after = _strong_tree_snapshot(output_root, require_exact_modes=False)
    attest_after = _strong_tree_snapshot(attestation_root)
    if shared_before != snapshot or snapshot != shared_after or attest_before != attest_after:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 public attestation verification was not strong-tree zero-write"
        )
    closure = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "candidate_maps_sha256": roots["candidate_maps_sha256"],
        "clean_replay_sha256": roots["clean_replay_sha256"],
        "build_execution_identity_sha256": build_artifact["content_hash"],
        "replay_execution_attestation_sha256": replay_artifact["content_hash"],
        "shared_complete_strong_tree_sha256": _snapshot_sha256(snapshot),
        "attestation_complete_strong_tree_sha256": _snapshot_sha256(attest_after),
        "build_replay_kernel_identities_distinct": True,
        "build_replay_public_kernel_identities_pairwise_distinct": True,
        "entry_and_executable_content_identical": True,
        "legacy_shared_four_object_science_reverified": True,
        "public_two_tree_zero_write": True,
        "synthetic_protocol_fixture": build_payload["synthetic_protocol_fixture"],
    }
    return {
        **closure,
        "attestation_closure_sha256": canonical_json_hash(closure),
        "public_verifier_process_identity_sha256": canonical_json_hash(
            _process_identity_payload(public_identity)
        ),
    }


def _source_pin_records(spec: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    groups = _mapping(spec["source_pins"], "source_pins")
    if set(groups) != set(EXPECTED_SOURCE_PIN_PATHS):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "source pin group inventory changed"
        )
    records: dict[str, Mapping[str, Any]] = {}
    for group_name, raw_group in groups.items():
        group = _mapping(raw_group, f"source_pins.{group_name}")
        expected_group = EXPECTED_SOURCE_PIN_PATHS[group_name]
        if set(group) != set(expected_group):
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"source_pins.{group_name} inventory changed"
            )
        for name, raw_record in group.items():
            record = _exact_keys(
                raw_record,
                {"path", "raw_sha256"},
                f"source_pins.{group_name}.{name}",
            )
            logical = record["path"]
            if not isinstance(logical, str):
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"invalid source-pin path: {logical!r}"
                )
            pure = PurePosixPath(logical)
            if "__pycache__" in pure.parts or pure.suffix in {".pyc", ".pyo"}:
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"bytecode source pin forbidden: {name}"
                )
            if logical != expected_group[name]:
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"noncanonical source-pin path: {name}"
                )
            if expected_group[name].endswith(".py") and pure.suffix != ".py":
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"Python source pin required: {name}"
                )
            if logical in records:
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"duplicate or invalid source-pin path: {logical!r}"
                )
            _require_sha256(record["raw_sha256"], f"source pin {name}")
            records[logical] = record
    return records


def _audit_python_source(path: Path, *, name: str) -> None:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"cannot audit Python source pin {name}: {exc}"
        ) from exc
    if name in POSTFREEZE_TARGET_PIN_NAMES:
        return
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
            or normalized == forbidden.rsplit(".", 1)[-1]
            or normalized.endswith("." + forbidden.rsplit(".", 1)[-1])
            for forbidden in TARGET_MODULES
        ):
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"pre-freeze target import in source pin {name}: {imported}"
            )


def _verify_source_pins(spec: Mapping[str, Any]) -> None:
    names_by_path = {
        path: name
        for group in EXPECTED_SOURCE_PIN_PATHS.values()
        for name, path in group.items()
    }
    for logical, record in _source_pin_records(spec).items():
        path = _repo_path(logical)
        if path.is_symlink() or not path.is_file():
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"pinned source is absent or unsafe: {logical}"
            )
        if _sha256_file(path) != record["raw_sha256"]:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"pinned source changed: {logical}"
            )
        if path.suffix == ".py":
            _audit_python_source(path, name=names_by_path[logical])


def _scientific_spec_view(spec: Mapping[str, Any]) -> dict[str, Any]:
    view = _plain(dict(spec))
    view["status"] = BLOCKED_STATUS
    promotion = view["promotion_registry"]
    promotion.update(
        {
            "state": PROMOTION_AWAITING,
            "cached_path_integration_authorized": False,
            "registered_live_cache_gate_sha256": "UNREGISTERED",
            "cache_evidence_consumed_after_live_reverification": False,
        }
    )
    registration = view["formal_registration"]
    registration.update(
        {
            "state": FORMAL_AWAITING,
            "registered_no_store_total_root_sha256": "UNREGISTERED",
            "registered_roots": {
                key: "UNREGISTERED" for key in formal.ROOT_KEYS
            },
            "registered_attestation_roots": {
                key: "UNREGISTERED" for key in ATTESTATION_ROOT_KEYS
            },
            "formal_artifact_write_authorized": False,
            "clean_append_authorized": False,
        }
    )
    claims = view["claim_boundary"]
    claims.update(
        {
            "cached_successor_path_active": False,
            "cache_evidence_reverified_live": False,
            "formal_CAS_written": False,
            "successor_scoped_identity_attestation_complete": False,
            "public_zero_write_replay_complete": False,
        }
    )
    return view


def stage_spec_scientific_hash(spec: Mapping[str, Any]) -> str:
    return canonical_json_hash(_scientific_spec_view(spec))


def validate_stage_spec(spec: Mapping[str, Any], *, verify_pins: bool = True) -> None:
    _exact_keys(
        spec,
        {
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "lineage",
            "pretarget_upstream_roots",
            "cache_registration_gate",
            "worker_substitution_contract",
            "runtime_import_gate",
            "resource_gate",
            "formal_protocol",
            "artifact_plan",
            "promotion_registry",
            "formal_registration",
            "claim_boundary",
        },
        "R2 StageSpec",
    )
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["status"] not in SPEC_STATUSES
        or spec["scope"]
        != "evidence_gated_drop_in_cached_H1_H2_rational_function_formal_successor"
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error("R2 StageSpec identity changed")
    records = _source_pin_records(spec)
    required_paths = {
        "src/autobcj_minireplay/phase3_h1_h2_rational_function_formal_successor.py",
        "src/autobcj_minireplay/phase3_h1_h2_functional_clear_cache_production.py",
        "specs/phase3_h1_h2_functional_clear_cache_production_5pt.yaml",
        "src/autobcj_minireplay/phase3_h1_h2_current_formula_streaming.py",
        "src/autobcj_minireplay/phase3_h1_h2_functional_laurent.py",
        "src/autobcj_minireplay/phase3_h1_h2_bdk_chart_target.py",
        "src/autobcj_minireplay/all_plus_benchmark.py",
        "src/autobcj_minireplay/single_minus_bdk_target.py",
        "src/autobcj_minireplay/phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
        "scripts/build_phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
        "tests/test_phase3_h1_h2_cached_rational_function_formal_successor_r2.py",
        "docs/PHASE3_H1_H2_CACHED_RATIONAL_FUNCTION_FORMAL_SUCCESSOR_R2.md",
    }
    if not required_paths.issubset(records):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 direct/transitive source pin closure is incomplete"
        )
    if verify_pins:
        _verify_source_pins(spec)

    lineage = _exact_keys(
        spec["lineage"],
        {
            "r1_stage_id",
            "r1_stage_spec_scientific_sha256",
            "cache_stage_id",
            "r1_files_remain_unmodified",
            "cache_predecessor_files_remain_unmodified",
        },
        "lineage",
    )
    if (
        lineage["r1_stage_id"] != r1.STAGE_ID
        or lineage["cache_stage_id"] != cache.STAGE_ID
        or not _is_sha256(lineage["r1_stage_spec_scientific_sha256"])
        or lineage["r1_files_remain_unmodified"] is not True
        or lineage["cache_predecessor_files_remain_unmodified"] is not True
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error("R2 lineage changed")
    upstreams = list(_sequence(spec["pretarget_upstream_roots"], "upstream roots"))
    if len(upstreams) != 6 or len(set(upstreams)) != 6 or not all(
        _is_sha256(value) for value in upstreams
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 requires the six exact R1 pretarget upstream roots"
        )

    cache_gate = _mapping(spec["cache_registration_gate"], "cache gate")
    if cache_gate != {
        "production_spec_path": "specs/phase3_h1_h2_functional_clear_cache_production_5pt.yaml",
        "required_registered_status": cache.FULL_AB_REGISTERED_STATUS,
        "required_profile_order": list(formal.PROFILE_IDS),
        "required_immutable_evidence_bundle_count": 4,
        "registered_verifier": "verify_full_profile_AB_evidence",
        "ordered_root_recomputer": "combine_full_profile_AB_evidence",
        "require_full_31_graph_profile_AB_executed": True,
        "require_full_profile_AB_verified": True,
        "require_registration_reverified_from_evidence": True,
        "require_execution_authorization_consumed_false": True,
        "require_predecessor_active_successor_authorization_false": True,
        "naked_hash_or_self_report_accepted": False,
        "verify_on_every_inspect_build_and_replay": True,
        "writes_before_both_cache_and_R2_promotion_gates": 0,
    }:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "registered cache-evidence gate changed"
        )
    substitution = _mapping(
        spec["worker_substitution_contract"], "worker substitution contract"
    )
    if substitution != {
        "old_callable": "phase3_h1_h2_functional_laurent.build_functional_laurent_candidate",
        "new_callable": "phase3_h1_h2_functional_clear_cache_production.build_functional_laurent_candidate_cached",
        "input_type": "MasterLaurentMapResult",
        "output_type": "FunctionalLaurentCandidate",
        "candidate_transfer_payload_unchanged": True,
        "R1_profile_lane_order_unchanged": True,
        "R1_exact_candidate_and_comparison_contracts_unchanged": True,
        "uncached_fallback_forbidden": True,
        "cache_bypass_forbidden": True,
        "target_unread_until_parent_freeze": True,
    }:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "mechanical cached-worker substitution changed"
        )
    imports = _mapping(spec["runtime_import_gate"], "runtime import gate")
    if imports != {
        "forbidden_target_modules_before_parent_freeze": list(TARGET_MODULES),
        "forbidden_superseded_callables": list(SUPERSEDED_CALLABLES),
        "fresh_parent_required": True,
        "fresh_spawn_children_required": True,
    }:
        raise Phase3H1H2CachedFormalSuccessorR2Error("runtime import gate changed")
    resources = _mapping(spec["resource_gate"], "resource gate")
    if resources != {
        "start_method": "spawn",
        "lane_plan": [list(lane) for lane in formal.TWO_LANE_PROFILE_PLAN],
        "child_thread_count": 1,
        "minimum_MemAvailable_bytes": cache.MIN_TWO_LANE_MEM_AVAILABLE_BYTES,
        "maximum_SwapUsed_bytes": cache.MAX_SWAP_USED_BYTES,
        "conflicting_process_tokens": list(cache.CONFLICT_PROCESS_TOKENS),
        "resource_gate_checked_after_evidence_before_spawn": True,
        "failure_persistent_write_count": 0,
    }:
        raise Phase3H1H2CachedFormalSuccessorR2Error("R2 resource gate changed")
    protocol = _mapping(spec["formal_protocol"], "formal protocol")
    if protocol != {
        "states": [
            "discover_no_store_R2",
            "registered_build_three_objects_then_publish_build_identity",
            "fresh_replay_append_terminal_clean_then_publish_replay_attestation",
            "fresh_public_validate_science_two_attestations_two_trees_zero_write",
        ],
        "discovery_persistent_write_count": 0,
        "registered_build_shared_object_count": 3,
        "registered_build_attestation_write_count": 1,
        "fresh_replay_shared_clean_write_count": 1,
        "fresh_replay_attestation_write_count": 1,
        "public_replay_write_count": 0,
        "fresh_target_unread_recomputation_each_state": True,
        "R1_formal_helper_state_machine_reused": True,
        "shared_four_science_objects_and_roots_unchanged": True,
        "same_kernel_process_build_and_replay_forbidden": True,
        "public_kernel_process_distinct_from_build_and_replay": True,
        "output_roots_absent_or_exact_empty_real_0755_before_execution": True,
        "output_root_parents_and_ancestors_real_non_symlink": True,
        "output_roots_rechecked_after_recomputation_before_write_or_claim": True,
        "attestation_canonical_encoding": "compact_JSON_plus_LF",
        "attestation_tree_required_directory_mode": "0755",
        "attestation_tree_required_file_mode": "0644",
        "public_two_tree_strong_zero_write_required": True,
    }:
        raise Phase3H1H2CachedFormalSuccessorR2Error("formal protocol changed")
    artifacts = _mapping(spec["artifact_plan"], "artifact plan")
    if artifacts != {
        "formal_root": "artifacts/phase3-h1-h2-current-formula-rational-function-theorem",
        "attestation_root": "artifacts/phase3-h1-h2-cached-rational-function-formal-successor-r2-attestations",
        "object_order": [
            "Phase3H1H2RationalChartDegreeContract",
            "Phase3H1H2CurrentFormulaRationalCandidateMaps",
            "Phase3H1H2BDKRationalFunctionComparison",
            "Phase3H1H2RationalFunctionTheoremCleanReplay",
        ],
        "attestation_object_order": [
            BUILD_EXECUTION_IDENTITY_TYPE,
            REPLAY_EXECUTION_ATTESTATION_TYPE,
        ],
    }:
        raise Phase3H1H2CachedFormalSuccessorR2Error("artifact plan changed")

    promotion = _exact_keys(
        spec["promotion_registry"],
        {
            "state",
            "cached_path_integration_authorized",
            "registered_live_cache_gate_sha256",
            "cache_evidence_consumed_after_live_reverification",
        },
        "promotion registry",
    )
    if promotion["state"] == PROMOTION_AWAITING:
        if promotion != {
            "state": PROMOTION_AWAITING,
            "cached_path_integration_authorized": False,
            "registered_live_cache_gate_sha256": "UNREGISTERED",
            "cache_evidence_consumed_after_live_reverification": False,
        }:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "blocked R2 promotion registry contains premature authority"
            )
    elif promotion["state"] == PROMOTION_AUTHORIZED:
        if (
            promotion["cached_path_integration_authorized"] is not True
            or promotion["cache_evidence_consumed_after_live_reverification"] is not True
            or not _is_sha256(promotion["registered_live_cache_gate_sha256"])
        ):
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "authorized R2 promotion registry is incomplete"
            )
    else:
        raise Phase3H1H2CachedFormalSuccessorR2Error("unknown R2 promotion state")

    registration = _exact_keys(
        spec["formal_registration"],
        {
            "state",
            "registered_no_store_total_root_sha256",
            "registered_roots",
            "registered_attestation_roots",
            "formal_artifact_write_authorized",
            "clean_append_authorized",
        },
        "formal registration",
    )
    roots = _exact_keys(
        registration["registered_roots"], set(formal.ROOT_KEYS), "formal roots"
    )
    attestation_roots = _exact_keys(
        registration["registered_attestation_roots"],
        set(ATTESTATION_ROOT_KEYS),
        "R2 attestation roots",
    )
    if registration["state"] == FORMAL_AWAITING:
        if (
            registration["registered_no_store_total_root_sha256"] != "UNREGISTERED"
            or any(value != "UNREGISTERED" for value in roots.values())
            or any(value != "UNREGISTERED" for value in attestation_roots.values())
            or registration["formal_artifact_write_authorized"] is not False
            or registration["clean_append_authorized"] is not False
        ):
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "awaiting formal registry contains premature roots or writes"
            )
    elif registration["state"] in {FORMAL_R2, FORMAL_PUBLIC_READY}:
        build_attestation = attestation_roots["build_execution_identity_sha256"]
        replay_attestation = attestation_roots[
            "replay_execution_attestation_sha256"
        ]
        attestation_state_is_monotonic = (
            build_attestation == "UNREGISTERED"
            and replay_attestation == "UNREGISTERED"
        ) or (
            _is_sha256(build_attestation)
            and replay_attestation == "UNREGISTERED"
        ) or (
            _is_sha256(build_attestation) and _is_sha256(replay_attestation)
        )
        public_attestations_complete = _is_sha256(
            build_attestation
        ) and _is_sha256(replay_attestation)
        if (
            not _is_sha256(registration["registered_no_store_total_root_sha256"])
            or not all(_is_sha256(value) for value in roots.values())
            or registration["formal_artifact_write_authorized"] is not True
            or registration["clean_append_authorized"] is not True
            or not attestation_state_is_monotonic
            or (
                registration["state"] == FORMAL_PUBLIC_READY
                and not public_attestations_complete
            )
        ):
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                "registered formal R2 roots or authorities are incomplete"
            )
    else:
        raise Phase3H1H2CachedFormalSuccessorR2Error("unknown formal R2 state")

    claims = _mapping(spec["claim_boundary"], "claim boundary")
    if set(claims) != {
        "code_ready",
        "cached_successor_path_active",
        "cache_evidence_reverified_live",
        "target_or_benchmark_imported_before_freeze",
        "formal_CAS_written",
        "successor_scoped_identity_attestation_complete",
        "H1_H2_function_theorem_complete_via_cached_path",
        "scientific_full_numerator_certificate",
        "public_zero_write_replay_complete",
    }:
        raise Phase3H1H2CachedFormalSuccessorR2Error("claim boundary keys changed")
    if (
        claims["code_ready"] is not True
        or claims["cached_successor_path_active"]
        is not promotion["cached_path_integration_authorized"]
        or claims["cache_evidence_reverified_live"]
        is not promotion["cache_evidence_consumed_after_live_reverification"]
        or claims["target_or_benchmark_imported_before_freeze"] is not False
        or claims["formal_CAS_written"] is not False
        or claims["successor_scoped_identity_attestation_complete"]
        is not (
            _is_sha256(
                registration["registered_attestation_roots"][
                    "build_execution_identity_sha256"
                ]
            )
            and _is_sha256(
                registration["registered_attestation_roots"][
                    "replay_execution_attestation_sha256"
                ]
            )
        )
        or claims["H1_H2_function_theorem_complete_via_cached_path"] is not False
        or claims["scientific_full_numerator_certificate"] is not False
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error("claim boundary overclaims")
    expected_state = {
        BLOCKED_STATUS: (PROMOTION_AWAITING, FORMAL_AWAITING, False),
        READY_STATUS: (PROMOTION_AUTHORIZED, FORMAL_AWAITING, False),
        REGISTERED_STATUS: (PROMOTION_AUTHORIZED, FORMAL_R2, False),
        PUBLIC_READY_STATUS: (
            PROMOTION_AUTHORIZED,
            FORMAL_PUBLIC_READY,
            True,
        ),
    }[spec["status"]]
    if (
        promotion["state"] != expected_state[0]
        or registration["state"] != expected_state[1]
        or claims["public_zero_write_replay_complete"] is not expected_state[2]
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 status, promotion, formal registry, and public claim disagree"
        )


def load_stage_spec(
    path: str | Path = DEFAULT_SPEC_PATH, *, verify_pins: bool = True
) -> dict[str, Any]:
    try:
        parsed = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"cannot load R2 StageSpec: {exc}"
        ) from exc
    spec = _plain(dict(_mapping(parsed, "R2 StageSpec")))
    validate_stage_spec(spec, verify_pins=verify_pins)
    return spec


def _artifact_root_signature(root: Path) -> dict[str, Any]:
    if not root.exists():
        return {"exists": False, "file_count": 0, "files": []}
    if root.is_symlink() or not root.is_dir():
        return {"exists": True, "unsafe": True, "file_count": -1, "files": []}
    files = sorted(path for path in root.rglob("*") if path.is_file())
    return {
        "exists": True,
        "file_count": len(files),
        "files": [
            {
                "path": path.relative_to(root).as_posix(),
                "size": path.stat().st_size,
                "raw_sha256": _sha256_file(path),
            }
            for path in files
        ],
    }


def _cache_static_blockers(cache_spec: Mapping[str, Any]) -> list[str]:
    blockers: list[str] = []
    validation = _mapping(cache_spec["validation_contract"], "cache validation")
    authorization = _mapping(cache_spec["authorization"], "cache authorization")
    claims = _mapping(cache_spec["claim_boundary"], "cache claims")
    evidence = validation.get("full_profile_AB_evidence_records")
    evidence_count = len(evidence) if isinstance(evidence, list) else -1
    if cache_spec.get("status") != cache.FULL_AB_REGISTERED_STATUS:
        blockers.append("cache_status_not_FULL_AB_REGISTERED")
    if validation.get("full_31_graph_profile_AB_executed") is not True:
        blockers.append("full_31_graph_profile_AB_executed_false")
    if claims.get("full_profile_AB_verified") is not True:
        blockers.append("full_profile_AB_verified_false")
    if validation.get("registration_reverified_from_evidence") is not True:
        blockers.append("registration_reverified_from_evidence_false")
    if evidence_count != len(formal.PROFILE_IDS):
        blockers.append(
            f"registered_evidence_bundle_count_{evidence_count}_expected_{len(formal.PROFILE_IDS)}"
        )
    if not _is_sha256(validation.get("full_four_profile_AB_root_sha256")):
        blockers.append("full_four_profile_AB_root_unregistered")
    if not _is_sha256(
        validation.get("authorized_campaign_stage_spec_scientific_sha256")
    ):
        blockers.append("authorized_campaign_scientific_root_unregistered")
    if authorization.get("full_profile_AB_authorized") is not False:
        blockers.append("cache_execution_authorization_not_consumed_false")
    if authorization.get("active_successor_cached_path_authorized") is not False:
        blockers.append("predecessor_active_successor_authorization_not_false")
    return blockers


def verify_registered_cache_evidence_live(
    cache_spec_path: str | Path = CACHE_SPEC_PATH,
) -> dict[str, Any]:
    """Invoke the production registered verifier and recompute all four bundles."""

    cache_path = Path(cache_spec_path)
    cache_spec = cache.load_stage_spec(cache_path)
    blockers = _cache_static_blockers(cache_spec)
    if blockers:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "registered cache evidence is unavailable: " + ",".join(blockers)
        )
    validation = cache_spec["validation_contract"]
    # load_stage_spec already replays registered evidence; this explicit second
    # call makes R2's no-bare-hash dependency independently observable and keeps
    # every R2 command bound to the current immutable files.
    combined = cache.combine_full_profile_AB_evidence(
        validation["full_profile_AB_evidence_records"],
        expected_campaign_scientific_sha256=validation[
            "authorized_campaign_stage_spec_scientific_sha256"
        ],
    )
    live_root = combined["full_four_profile_AB_root_sha256"]
    registered_root = validation["full_four_profile_AB_root_sha256"]
    if live_root != registered_root:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "live four-bundle root differs from cache registration"
        )
    evidence_records = validation["full_profile_AB_evidence_records"]
    gate_payload = {
        "schema_version": 1,
        "cache_stage_id": cache.STAGE_ID,
        "cache_spec_raw_sha256": _sha256_file(cache_path),
        "cache_stage_spec_scientific_sha256": cache.scientific_stage_spec_hash(
            cache_spec
        ),
        "authorized_campaign_stage_spec_scientific_sha256": validation[
            "authorized_campaign_stage_spec_scientific_sha256"
        ],
        "profile_order": list(formal.PROFILE_IDS),
        "immutable_evidence_bundle_count": len(evidence_records),
        "live_recomputed_full_four_profile_AB_root_sha256": live_root,
        "production_registered_verifier_invoked": True,
        "all_four_evidence_bundles_replayed_read_only": True,
        "cache_execution_authorization_consumed_false": True,
        "predecessor_active_successor_authorization_false": True,
        "formal_CAS_written": False,
    }
    return {
        "cache_spec": cache_spec,
        "combined": combined,
        "gate_payload": gate_payload,
        "live_cache_gate_sha256": canonical_json_hash(gate_payload),
    }


def inspect(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    cache_spec_path: str | Path = CACHE_SPEC_PATH,
    include_resource_gate: bool = True,
) -> dict[str, Any]:
    """Report exact evidence/integration blockers without creating any path."""

    spec = load_stage_spec(spec_path)
    output_root = _repo_path(spec["artifact_plan"]["formal_root"])
    attestation_root = _repo_path(spec["artifact_plan"]["attestation_root"])
    before = _artifact_root_signature(output_root)
    attestation_before = _artifact_root_signature(attestation_root)
    cache_spec: Mapping[str, Any] | None = None
    evidence_blockers: list[str] = []
    live_gate: dict[str, Any] | None = None
    try:
        cache_spec = cache.load_stage_spec(cache_spec_path)
        evidence_blockers.extend(_cache_static_blockers(cache_spec))
        if not evidence_blockers:
            live_gate = verify_registered_cache_evidence_live(cache_spec_path)
    except Exception as exc:
        evidence_blockers.append(
            f"cache_registered_verifier_failed:{type(exc).__name__}:{exc}"
        )
    if evidence_blockers and "live_four_bundle_reverification_not_runnable" not in evidence_blockers:
        evidence_blockers.append("live_four_bundle_reverification_not_runnable")

    promotion = spec["promotion_registry"]
    integration_blockers: list[str] = []
    if promotion["cached_path_integration_authorized"] is not True:
        integration_blockers.append("r2_cached_path_integration_authorized_false")
    if not _is_sha256(promotion["registered_live_cache_gate_sha256"]):
        integration_blockers.append("r2_registered_live_cache_gate_sha256_unregistered")
    elif live_gate is None:
        integration_blockers.append("r2_registered_live_cache_gate_cannot_be_reverified")
    elif (
        promotion["registered_live_cache_gate_sha256"]
        != live_gate["live_cache_gate_sha256"]
    ):
        integration_blockers.append("r2_registered_live_cache_gate_sha256_mismatch")
    if promotion["cache_evidence_consumed_after_live_reverification"] is not True:
        integration_blockers.append(
            "r2_cache_evidence_consumed_after_live_reverification_false"
        )
    registration = spec["formal_registration"]
    formal_blockers: list[str] = []
    if registration["state"] == FORMAL_AWAITING:
        formal_blockers.append("formal_R2_roots_unregistered")
    registered_attestations = registration["registered_attestation_roots"]
    if not _is_sha256(
        registered_attestations["build_execution_identity_sha256"]
    ):
        formal_blockers.append("R2_build_execution_identity_unregistered")
    if not _is_sha256(
        registered_attestations["replay_execution_attestation_sha256"]
    ):
        formal_blockers.append("R2_replay_execution_attestation_unregistered")
    try:
        r1_spec = r1.load_stage_spec(R1_SPEC_PATH)
        if not _is_sha256(
            r1_spec["registration"]["predecessor_no_store_observation_sha256"]
        ):
            formal_blockers.append("live_R1_predecessor_R0_unregistered")
    except Exception as exc:
        formal_blockers.append(f"live_R1_registry_invalid:{type(exc).__name__}:{exc}")

    resource_report = (
        cache.inspect_resource_gate(future_two_lane=True)
        if include_resource_gate
        else None
    )
    execution_blockers: list[str] = []
    if resource_report is not None:
        if not resource_report["memory_gate_passed"]:
            execution_blockers.append("two_lane_MemAvailable_below_96GiB")
        if not resource_report["swap_gate_passed"]:
            execution_blockers.append("SwapUsed_above_1MiB")
        if not resource_report["conflict_gate_passed"]:
            execution_blockers.append("conflicting_heavy_process_present")
    after = _artifact_root_signature(output_root)
    attestation_after = _artifact_root_signature(attestation_root)
    if after != before or attestation_after != attestation_before:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "read-only R2 inspect changed a formal or attestation root"
        )
    return {
        "stage_id": STAGE_ID,
        "status": spec["status"],
        "stage_spec_scientific_sha256": stage_spec_scientific_hash(spec),
        "cache_status": None if cache_spec is None else cache_spec["status"],
        "cache_evidence_blockers": evidence_blockers,
        "r2_integration_blockers": integration_blockers,
        "formal_registration_blockers": formal_blockers,
        "execution_blockers": execution_blockers,
        "live_cache_gate_sha256": (
            None if live_gate is None else live_gate["live_cache_gate_sha256"]
        ),
        "registered_cache_stage_spec_validator_invoked": True,
        "four_bundle_registered_verifier_invoked": live_gate is not None,
        "naked_hash_or_self_report_accepted": False,
        "cached_path_ready": not evidence_blockers and not integration_blockers,
        "resource_gate": resource_report,
        "artifact_root": str(output_root),
        "artifact_root_absent": before["exists"] is False,
        "artifact_file_count": before["file_count"],
        "attestation_root": str(attestation_root),
        "attestation_root_absent": attestation_before["exists"] is False,
        "attestation_file_count": attestation_before["file_count"],
        "persistent_writes_performed": 0,
        "filesystem_writes_performed": False,
        "formal_CAS_written": False,
    }


def require_cached_path_ready(
    spec: Mapping[str, Any], *, cache_spec_path: str | Path = CACHE_SPEC_PATH
) -> dict[str, Any]:
    """Fail closed before resource/spawn/output actions unless both gates match."""

    live = verify_registered_cache_evidence_live(cache_spec_path)
    promotion = spec["promotion_registry"]
    if (
        promotion["state"] != PROMOTION_AUTHORIZED
        or promotion["cached_path_integration_authorized"] is not True
        or promotion["cache_evidence_consumed_after_live_reverification"] is not True
        or promotion["registered_live_cache_gate_sha256"]
        != live["live_cache_gate_sha256"]
    ):
        raise formal.FormalRegistrationPending(
            "cached R2 path requires explicit promotion bound to the live four-bundle verifier root"
        )
    return live


@contextmanager
def _forbid_uncached_candidate_fallback(
    baseline_module: Any = cache.baseline,
) -> Iterator[None]:
    """Make any accidental call to the superseded candidate entry point fatal."""

    original = baseline_module.build_functional_laurent_candidate

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "uncached candidate fallback is forbidden in R2"
        )

    baseline_module.build_functional_laurent_candidate = forbidden
    try:
        yield
    finally:
        baseline_module.build_functional_laurent_candidate = original


def _build_cached_candidate_drop_in(
    master_map: Any,
    *,
    cached_builder: Callable[[Any], Any] = cache.build_functional_laurent_candidate_cached,
    baseline_module: Any = cache.baseline,
) -> Any:
    """The sole R1-to-R2 worker substitution, exposed for bounded mock tests."""

    loaded = [name for name in TARGET_MODULES if name in sys.modules]
    if loaded:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"target imported before cached candidate freeze: {loaded}"
        )
    with _forbid_uncached_candidate_fallback(baseline_module):
        candidate = cached_builder(master_map)
    if not getattr(candidate, "eligible_for_candidate_freeze", False):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "cached functional candidate is incomplete"
        )
    return candidate


def _cached_production_lane_worker(connection: Any, lane_id: int) -> None:
    """R1 worker with exactly one mechanical candidate-builder replacement."""

    try:
        sys.dont_write_bytecode = True
        thread_count = r1._child_thread_count()
        if lane_id not in (0, 1):
            raise Phase3H1H2CachedFormalSuccessorR2Error("invalid spawn lane id")
        streaming = __import__(
            "autobcj_minireplay.phase3_h1_h2_current_formula_streaming",
            fromlist=["unused"],
        )
        loaded = [name for name in TARGET_MODULES if name in sys.modules]
        if loaded:
            raise Phase3H1H2CachedFormalSuccessorR2Error(
                f"spawn lane imported target before candidate freeze: {loaded}"
            )
        for lane_position, profile_id in enumerate(formal.TWO_LANE_PROFILE_PLAN[lane_id]):
            master_map = streaming.aggregate_characteristic_zero_masters_no_store(
                profile_id
            )
            candidate = _build_cached_candidate_drop_in(master_map)
            fraction = candidate.candidate_fraction
            payload = fraction.payload()
            candidate_sha256 = canonical_json_hash(payload)
            summary = {
                "profile_id": profile_id,
                "candidate_sha256": candidate_sha256,
                "numerator_term_count": payload["numerator_term_count"],
                "denominator_term_count": payload["denominator_term_count"],
                "all_poles_and_logs_zero": True,
                "P5_valuation_at_least_one": True,
                "full_31_graph_stream_complete": True,
                "source_union_count": master_map.source_union_count,
                "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
            loaded = [name for name in TARGET_MODULES if name in sys.modules]
            if loaded:
                raise Phase3H1H2CachedFormalSuccessorR2Error(
                    f"spawn lane opened target during {profile_id}: {loaded}"
                )
            connection.send(
                {
                    "kind": "profile_ready",
                    "lane_id": lane_id,
                    "lane_position": lane_position,
                    "record": {
                        "lane_id": lane_id,
                        "lane_position": lane_position,
                        "profile_id": profile_id,
                        "candidate": payload,
                        "summary": summary,
                        "child_thread_count": thread_count,
                        "target_modules_loaded": False,
                        "formal_CAS_written": False,
                    },
                    "transfer": {
                        "profile_id": profile_id,
                        **r1._candidate_transfer(fraction, candidate_sha256),
                    },
                }
            )
            del fraction, candidate, master_map
            r1._release_allocator_pages()
        connection.send(
            {
                "kind": "lane_complete",
                "lane_id": lane_id,
                "target_modules_loaded": False,
                "formal_CAS_written": False,
            }
        )
    except BaseException as exc:
        try:
            connection.send(
                {
                    "kind": "lane_error",
                    "lane_id": lane_id,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "traceback": traceback.format_exc(limit=20),
                    "target_modules_loaded": any(
                        name in sys.modules for name in TARGET_MODULES
                    ),
                    "formal_CAS_written": False,
                }
            )
        except Exception:
            pass
        raise
    finally:
        connection.close()


def run_cached_two_lane_theorem_no_store(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    cache_spec_path: str | Path = CACHE_SPEC_PATH,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    progress: Callable[[str], None] | None = None,
) -> r1.TwoLaneTheoremResult:
    """Fresh cached four-profile build, parent freeze, then exact comparison."""

    spec = load_stage_spec(spec_path)
    require_cached_path_ready(spec, cache_spec_path=cache_spec_path)
    if not (
        authorize_two_lane_spawn
        and authorize_full_stream
        and authorize_post_freeze_target
    ):
        raise formal.FormalRegistrationPending(
            "cached R2 requires explicit spawn, full-stream, and post-freeze-target authorization"
        )
    loaded = [name for name in TARGET_MODULES if name in sys.modules]
    if loaded:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            f"fresh parent required; targets already loaded: {loaded}"
        )
    cache.require_single_thread_environment()
    resource_gate = cache.enforce_resource_gate(future_two_lane=True)
    collection = r1._collect_spawned_lanes(
        _cached_production_lane_worker, progress=progress
    )
    merged = formal.merge_two_lane_profile_results(collection.lane_records)
    if tuple(row["profile_id"] for row in merged) != formal.PROFILE_IDS:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "parent did not receive the canonical four-profile order"
        )
    exact_candidates: dict[str, Any] = {}
    candidate_payloads: dict[str, Mapping[str, Any]] = {}
    summaries: list[Mapping[str, Any]] = []
    for record in merged:
        profile_id = record["profile_id"]
        candidate = r1.reconstruct_candidate_from_transfer(
            record, collection.transfers[profile_id]
        )
        exact_candidates[profile_id] = candidate
        candidate_payloads[profile_id] = _plain(dict(record["candidate"]))
        summaries.append(_plain(dict(record["summary"])))
    theorem = __import__(
        "autobcj_minireplay.phase3_h1_h2_current_formula_rational_function_theorem",
        fromlist=["unused"],
    )
    if any(name in sys.modules for name in TARGET_MODULES):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "target loaded before parent candidate freeze"
        )
    freeze = theorem.freeze_candidate_maps(exact_candidates, r1._FREEZE_EVIDENCE)
    comparison = theorem.compare_after_freeze(freeze)
    if (
        comparison.get("candidate_freeze_sha256") != freeze.content_hash
        or comparison.get("target_modules_imported_only_after_candidate_freeze") is not True
        or comparison.get("current_formula_H1_H2_function_identity") is not True
        or len(comparison.get("comparisons", ())) != 4
        or any(row.get("exact_zero") is not True for row in comparison["comparisons"])
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "cached post-freeze target comparison is incomplete"
        )
    memory_gate = {
        "start_method": "spawn",
        "required_MemAvailable_bytes": resource_gate["required_MemAvailable_bytes"],
        "observed_MemAvailable_bytes": resource_gate["MemAvailable_bytes"],
        "maximum_SwapUsed_bytes": resource_gate["maximum_SwapUsed_bytes"],
        "observed_SwapUsed_bytes": resource_gate["SwapUsed_bytes"],
        "conflict_gate_passed": resource_gate["conflict_gate_passed"],
        "actual_spawn_lane_count": 2,
        "child_thread_count": 1,
        "child_exitcodes": list(collection.child_exitcodes),
        "parent_received_four_target_unread_results_before_freeze": True,
        "parent_imported_targets_only_after_freeze": True,
        "cached_builder_only": True,
        "uncached_fallback_used": False,
    }
    return r1.TwoLaneTheoremResult(
        candidate_maps=candidate_payloads,
        profile_summaries=tuple(summaries),
        candidate_freeze_sha256=freeze.content_hash,
        comparison=_plain(dict(comparison)),
        memory_gate=memory_gate,
        completed_profile_order=collection.completed_profile_order,
    )


def _snapshot_files(
    spec: Mapping[str, Any], spec_path: Path
) -> tuple[dict[str, Path], str]:
    files = {
        f"autobcj-minireplay/{logical}": _repo_path(logical)
        for logical in _source_pin_records(spec)
    }
    active = spec_path.resolve(strict=True)
    active_logical = active.relative_to(WORKSPACE_ROOT.resolve()).as_posix()
    files[active_logical] = active
    return dict(sorted(files.items())), active_logical


def _live_r1_predecessor_root(spec: Mapping[str, Any]) -> str:
    r1_spec = r1.load_stage_spec(R1_SPEC_PATH)
    if (
        r1.stage_spec_scientific_hash(r1_spec)
        != spec["lineage"]["r1_stage_spec_scientific_sha256"]
    ):
        raise formal.FormalRegistrationPending("live R1 scientific lineage changed")
    root = r1_spec["registration"]["predecessor_no_store_observation_sha256"]
    if not _is_sha256(root):
        raise formal.FormalRegistrationPending(
            "live successor's immutable predecessor is not registered"
        )
    return root


@dataclass(frozen=True, slots=True)
class LiveCachedFormalR2Result:
    artifacts: formal.FormalScienceArtifacts
    theorem: r1.TwoLaneTheoremResult
    stage_spec_scientific_sha256: str
    input_snapshots_sha256: str
    input_snapshot_count: int


def compute_live_formal_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    cache_spec_path: str | Path = CACHE_SPEC_PATH,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    require_registered_R2: bool = False,
    progress: Callable[[str], None] | None = None,
) -> LiveCachedFormalR2Result:
    path = Path(spec_path)
    spec = load_stage_spec(path)
    cache_gate_before = require_cached_path_ready(
        spec, cache_spec_path=cache_spec_path
    )
    predecessor_root = _live_r1_predecessor_root(spec)
    if require_registered_R2 and spec["formal_registration"]["state"] not in {
        FORMAL_R2,
        FORMAL_PUBLIC_READY,
    }:
        raise formal.FormalRegistrationPending("formal R2 roots are not registered")
    files, active_spec = _snapshot_files(spec, path)
    before = formal.capture_file_snapshots(files)
    science = stage_spec_scientific_hash(spec)
    normalized = formal.registration_normalized_snapshot_commitment(
        before,
        active_spec_path=active_spec,
        stage_spec_scientific_sha256=science,
    )
    source_spec = r1._load_source_stage_spec()
    evidence = r1._contract_evidence(source_spec)
    theorem = run_cached_two_lane_theorem_no_store(
        path,
        cache_spec_path=cache_spec_path,
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        progress=progress,
    )
    cache_gate_after = require_cached_path_ready(
        spec, cache_spec_path=cache_spec_path
    )
    if (
        cache_gate_after["live_cache_gate_sha256"]
        != cache_gate_before["live_cache_gate_sha256"]
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "registered cache evidence changed during live R2 recomputation"
        )
    after = formal.capture_file_snapshots(files)
    if after != before:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "R2 input bytes, sizes, or mtimes changed during recomputation"
        )
    registered_no_store = (
        spec["formal_registration"]["registered_no_store_total_root_sha256"]
        if require_registered_R2
        else None
    )
    artifacts = formal.make_formal_artifacts(
        stage_spec_scientific_sha256=science,
        input_snapshots_sha256=normalized,
        contract_evidence=evidence,
        pretarget_upstream_hashes=spec["pretarget_upstream_roots"],
        predecessor_no_store_observation_sha256=predecessor_root,
        candidate_maps=theorem.candidate_maps,
        candidate_evidence=r1._FREEZE_EVIDENCE,
        candidate_freeze_sha256=theorem.candidate_freeze_sha256,
        profile_summaries=theorem.profile_summaries,
        post_freeze_comparison=theorem.comparison,
        registered_no_store_total_root_sha256=registered_no_store,
    )
    if require_registered_R2 and not formal.registered_all_roots_match(
        spec["formal_registration"]["registered_roots"], artifacts
    ):
        raise formal.FormalRegistrationPending(
            "live cached R2 roots differ from the registered roots"
        )
    return LiveCachedFormalR2Result(
        artifacts=artifacts,
        theorem=theorem,
        stage_spec_scientific_sha256=science,
        input_snapshots_sha256=normalized,
        input_snapshot_count=len(before),
    )


def _expected_output_root(spec: Mapping[str, Any]) -> Path:
    return _repo_path(spec["artifact_plan"]["formal_root"])


def _expected_attestation_root(spec: Mapping[str, Any]) -> Path:
    return _repo_path(spec["artifact_plan"]["attestation_root"])


def _require_exact_root(value: str | Path, expected: Path, label: str) -> Path:
    root = Path(value)
    if root.is_symlink() or expected.is_symlink():
        raise Phase3H1H2CachedFormalSuccessorR2Error(f"{label} may not be a symlink")
    if root.resolve(strict=False) != expected.resolve(strict=False):
        raise Phase3H1H2CachedFormalSuccessorR2Error(f"{label} changed")
    return root


def discover_no_store_R2(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    cache_spec_path: str | Path = CACHE_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    attestation_root: str | Path = DEFAULT_ATTESTATION_ROOT,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    require_cached_path_ready(spec, cache_spec_path=cache_spec_path)
    root = _require_exact_root(
        output_root, _expected_output_root(spec), "R2 shared formal root"
    )
    identity_root = _require_exact_root(
        attestation_root,
        _expected_attestation_root(spec),
        "R2 successor attestation root",
    )
    shared_before = _preflight_empty_artifact_root(
        root,
        require_exact_modes=True,
        label="zero-write R2 discovery shared root",
    )
    attestation_before = _preflight_empty_artifact_root(
        identity_root,
        require_exact_modes=True,
        label="zero-write R2 discovery attestation root",
    )
    live = compute_live_formal_artifacts(
        spec_path,
        cache_spec_path=cache_spec_path,
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        progress=progress,
    )
    if (
        _preflight_empty_artifact_root(
            root,
            require_exact_modes=True,
            label="zero-write R2 discovery shared root",
        )
        != shared_before
        or _preflight_empty_artifact_root(
            identity_root,
            require_exact_modes=True,
            label="zero-write R2 discovery attestation root",
        )
        != attestation_before
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "zero-write R2 discovery changed an output root"
        )
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": "CACHED_FORMAL_SUCCESSOR_R2_DISCOVERED_ZERO_WRITE",
        "stage_spec_scientific_sha256": live.stage_spec_scientific_sha256,
        "input_snapshots_sha256": live.input_snapshots_sha256,
        "input_snapshot_count": live.input_snapshot_count,
        "candidate_freeze_sha256": live.theorem.candidate_freeze_sha256,
        "profile_summaries": list(live.theorem.profile_summaries),
        "post_freeze_comparison": live.theorem.comparison,
        "two_lane_execution": live.theorem.memory_gate,
        "registered_no_store_total_root_sha256": (
            live.artifacts.no_store_total_root_sha256
        ),
        "registered_roots": formal.formal_registration_roots(live.artifacts),
        "persistent_artifact_count": 0,
        "filesystem_writes_performed": False,
        "formal_CAS_written": False,
    }


def build_registered_three_objects(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    cache_spec_path: str | Path = CACHE_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    attestation_root: str | Path = DEFAULT_ATTESTATION_ROOT,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    authorize_formal_write: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    require_cached_path_ready(spec, cache_spec_path=cache_spec_path)
    if spec["formal_registration"]["state"] != FORMAL_R2:
        raise formal.FormalRegistrationPending("three-object build requires registered R2 roots")
    attestation_roots = spec["formal_registration"]["registered_attestation_roots"]
    if any(value != "UNREGISTERED" for value in attestation_roots.values()):
        raise formal.FormalRegistrationPending(
            "three-object build requires both R2 attestation roots unregistered"
        )
    shared_root = _require_exact_root(
        output_root, _expected_output_root(spec), "R2 shared formal root"
    )
    identity_root = _require_exact_root(
        attestation_root,
        _expected_attestation_root(spec),
        "R2 successor attestation root",
    )
    # Both independent roots are admitted before expensive recomputation and,
    # crucially, before the legacy shared helper can perform its first write.
    shared_empty_before = _preflight_empty_artifact_root(
        shared_root,
        require_exact_modes=True,
        label="R2 shared formal root",
    )
    attestation_empty_before = _preflight_empty_artifact_root(
        identity_root,
        require_exact_modes=True,
        label="R2 successor attestation root",
    )
    live = compute_live_formal_artifacts(
        spec_path,
        cache_spec_path=cache_spec_path,
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        require_registered_R2=True,
        progress=progress,
    )
    if (
        _preflight_empty_artifact_root(
            shared_root,
            require_exact_modes=True,
            label="R2 shared formal root",
        )
        != shared_empty_before
        or _preflight_empty_artifact_root(
            identity_root,
            require_exact_modes=True,
            label="R2 successor attestation root",
        )
        != attestation_empty_before
    ):
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "an R2 output root changed during registered recomputation"
        )
    result = formal.write_registered_root_last(
        live.artifacts,
        registered_roots=spec["formal_registration"]["registered_roots"],
        output_root=shared_root,
        expected_output_root=_expected_output_root(spec),
        cli_authorized=authorize_formal_write,
        stage_spec_authorized=spec["formal_registration"][
            "formal_artifact_write_authorized"
        ],
    )
    build_identity = _publish_build_execution_identity(
        output_root=shared_root,
        attestation_root=identity_root,
        registered_roots=spec["formal_registration"]["registered_roots"],
        registered_no_store_total_root_sha256=spec["formal_registration"][
            "registered_no_store_total_root_sha256"
        ],
        stage_spec_scientific_sha256=live.stage_spec_scientific_sha256,
    )
    return {
        **result,
        "status": "FORMAL_THREE_OBJECT_BUILD_AND_R2_BUILD_IDENTITY_WRITTEN",
        "shared_science_object_count": 3,
        "successor_attestation_object_count": 1,
        "artifact_write_count": 4,
        "build_execution_identity_sha256": build_identity["content_hash"],
        "replay_execution_attestation_sha256": "UNREGISTERED",
        "two_lane_execution": live.theorem.memory_gate,
    }


def replay_and_append_terminal_clean(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    cache_spec_path: str | Path = CACHE_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    attestation_root: str | Path = DEFAULT_ATTESTATION_ROOT,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    authorize_clean_append: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    require_cached_path_ready(spec, cache_spec_path=cache_spec_path)
    if spec["formal_registration"]["state"] != FORMAL_R2:
        raise formal.FormalRegistrationPending("clean append requires registered R2 roots")
    roots = spec["formal_registration"]["registered_roots"]
    attestation_roots = spec["formal_registration"]["registered_attestation_roots"]
    if (
        not _is_sha256(attestation_roots["build_execution_identity_sha256"])
        or attestation_roots["replay_execution_attestation_sha256"]
        != "UNREGISTERED"
    ):
        raise formal.FormalRegistrationPending(
            "clean append requires one registered build identity and no replay attestation"
        )
    shared_root = _require_exact_root(
        output_root, _expected_output_root(spec), "R2 shared formal root"
    )
    identity_root = _require_exact_root(
        attestation_root,
        _expected_attestation_root(spec),
        "R2 successor attestation root",
    )
    attested_state = _begin_attested_replay(
        output_root=shared_root,
        attestation_root=identity_root,
        registered_roots=roots,
        registered_no_store_total_root_sha256=spec["formal_registration"][
            "registered_no_store_total_root_sha256"
        ],
        stage_spec_scientific_sha256=stage_spec_scientific_hash(spec),
        build_execution_identity_sha256=attestation_roots[
            "build_execution_identity_sha256"
        ],
    )
    state = formal.begin_clean_append_replay(
        roots["comparison_sha256"],
        registered_roots=roots,
        registered_no_store_total_root_sha256=spec["formal_registration"][
            "registered_no_store_total_root_sha256"
        ],
        output_root=shared_root,
        expected_output_root=_expected_output_root(spec),
    )
    live = compute_live_formal_artifacts(
        spec_path,
        cache_spec_path=cache_spec_path,
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        require_registered_R2=True,
        progress=progress,
    )
    shared_result = formal.replay_and_append_clean(
        state,
        live.artifacts,
        cli_authorized=authorize_clean_append,
        stage_spec_authorized=spec["formal_registration"]["clean_append_authorized"],
    )
    replay_attestation = _finish_attested_replay(attested_state)
    return {
        **shared_result,
        "status": "CLEAN_REPLAY_AND_R2_REPLAY_ATTESTATION_APPENDED",
        "shared_clean_write_count": 1,
        "successor_attestation_write_count": 1,
        "artifact_write_count": 2,
        "build_execution_identity_sha256": attestation_roots[
            "build_execution_identity_sha256"
        ],
        "replay_execution_attestation_sha256": replay_attestation[
            "content_hash"
        ],
        "public_zero_write_replay_required_for_promotion": True,
    }


def public_zero_write_replay(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    cache_spec_path: str | Path = CACHE_SPEC_PATH,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    attestation_root: str | Path = DEFAULT_ATTESTATION_ROOT,
    authorize_two_lane_spawn: bool = False,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    require_cached_path_ready(spec, cache_spec_path=cache_spec_path)
    if spec["formal_registration"]["state"] not in {FORMAL_R2, FORMAL_PUBLIC_READY}:
        raise formal.FormalRegistrationPending("public replay requires registered R2 roots")
    roots = spec["formal_registration"]["registered_roots"]
    attestation_roots = spec["formal_registration"]["registered_attestation_roots"]
    if not all(_is_sha256(attestation_roots[key]) for key in ATTESTATION_ROOT_KEYS):
        raise formal.FormalRegistrationPending(
            "public replay requires both registered R2 attestation roots"
        )
    shared_root = _require_exact_root(
        output_root, _expected_output_root(spec), "R2 shared formal root"
    )
    identity_root = _require_exact_root(
        attestation_root,
        _expected_attestation_root(spec),
        "R2 successor attestation root",
    )
    shared_before = _strong_tree_snapshot(shared_root, require_exact_modes=False)
    attest_before = _strong_tree_snapshot(identity_root)
    state = formal.begin_zero_write_replay(
        roots["comparison_sha256"],
        registered_roots=roots,
        registered_no_store_total_root_sha256=spec["formal_registration"][
            "registered_no_store_total_root_sha256"
        ],
        output_root=shared_root,
        expected_output_root=_expected_output_root(spec),
    )
    live = compute_live_formal_artifacts(
        spec_path,
        cache_spec_path=cache_spec_path,
        authorize_two_lane_spawn=authorize_two_lane_spawn,
        authorize_full_stream=authorize_full_stream,
        authorize_post_freeze_target=authorize_post_freeze_target,
        require_registered_R2=True,
        progress=progress,
    )
    shared_result = formal.finish_zero_write_replay(state, live.artifacts)
    closure = _validate_attestation_closure(
        output_root=shared_root,
        attestation_root=identity_root,
        registered_roots=roots,
        registered_no_store_total_root_sha256=spec["formal_registration"][
            "registered_no_store_total_root_sha256"
        ],
        stage_spec_scientific_sha256=live.stage_spec_scientific_sha256,
        build_execution_identity_sha256=attestation_roots[
            "build_execution_identity_sha256"
        ],
        replay_execution_attestation_sha256=attestation_roots[
            "replay_execution_attestation_sha256"
        ],
    )
    shared_after = _strong_tree_snapshot(shared_root, require_exact_modes=False)
    attest_after = _strong_tree_snapshot(identity_root)
    if shared_before != shared_after or attest_before != attest_after:
        raise Phase3H1H2CachedFormalSuccessorR2Error(
            "public R2 recomputation changed the shared or attestation tree"
        )
    return {
        **shared_result,
        "status": "CACHED_FORMAL_SUCCESSOR_R2_PUBLIC_ATTESTED_ZERO_WRITE_READY",
        **closure,
        "artifact_write_count": 0,
        "shared_tree_snapshot_before_sha256": _snapshot_sha256(shared_before),
        "shared_tree_snapshot_after_sha256": _snapshot_sha256(shared_after),
        "attestation_tree_snapshot_before_sha256": _snapshot_sha256(attest_before),
        "attestation_tree_snapshot_after_sha256": _snapshot_sha256(attest_after),
        "successor_scoped_identity_attestation_complete": True,
        "promotion_ready": True,
    }


def successor_promotion_attestation_closure(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    attestation_root: str | Path = DEFAULT_ATTESTATION_ROOT,
) -> dict[str, Any]:
    """Only downstream promotion/gauge API: naked shared roots are insufficient."""

    spec = load_stage_spec(spec_path)
    if (
        spec["status"] != PUBLIC_READY_STATUS
        or spec["formal_registration"]["state"] != FORMAL_PUBLIC_READY
        or spec["claim_boundary"]["successor_scoped_identity_attestation_complete"]
        is not True
        or spec["claim_boundary"]["public_zero_write_replay_complete"] is not True
    ):
        raise formal.FormalRegistrationPending(
            "R2 promotion requires the public typed-attestation closure"
        )
    roots = spec["formal_registration"]["registered_roots"]
    attestations = spec["formal_registration"]["registered_attestation_roots"]
    return _validate_attestation_closure(
        output_root=_require_exact_root(
            output_root, _expected_output_root(spec), "R2 shared formal root"
        ),
        attestation_root=_require_exact_root(
            attestation_root,
            _expected_attestation_root(spec),
            "R2 successor attestation root",
        ),
        registered_roots=roots,
        registered_no_store_total_root_sha256=spec["formal_registration"][
            "registered_no_store_total_root_sha256"
        ],
        stage_spec_scientific_sha256=stage_spec_scientific_hash(spec),
        build_execution_identity_sha256=attestations[
            "build_execution_identity_sha256"
        ],
        replay_execution_attestation_sha256=attestations[
            "replay_execution_attestation_sha256"
        ],
    )


def _progress_to_stderr(profile_id: str) -> None:
    print(
        json.dumps(
            {"event": "target_unread_cached_profile_complete", "profile_id": profile_id},
            sort_keys=True,
        ),
        file=sys.stderr,
        flush=True,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "inspect",
            "discover-no-store-R2",
            "build-registered-three",
            "replay-append-clean",
            "public-zero-write-replay",
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--cache-spec", type=Path, default=CACHE_SPEC_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument(
        "--attestation-root", type=Path, default=DEFAULT_ATTESTATION_ROOT
    )
    parser.add_argument("--authorize-two-lane-spawn", action="store_true")
    parser.add_argument("--authorize-full-stream", action="store_true")
    parser.add_argument("--authorize-post-freeze-target", action="store_true")
    parser.add_argument("--authorize-formal-write", action="store_true")
    parser.add_argument("--authorize-clean-append", action="store_true")
    arguments = parser.parse_args(argv)
    sys.dont_write_bytecode = True
    if arguments.command == "inspect":
        result = inspect(arguments.spec, cache_spec_path=arguments.cache_spec)
    else:
        common = {
            "spec_path": arguments.spec,
            "cache_spec_path": arguments.cache_spec,
            "output_root": arguments.output_root,
            "attestation_root": arguments.attestation_root,
            "authorize_two_lane_spawn": arguments.authorize_two_lane_spawn,
            "authorize_full_stream": arguments.authorize_full_stream,
            "authorize_post_freeze_target": arguments.authorize_post_freeze_target,
            "progress": _progress_to_stderr,
        }
        if arguments.command == "discover-no-store-R2":
            readiness = inspect(
                arguments.spec,
                cache_spec_path=arguments.cache_spec,
                include_resource_gate=True,
            )
            if not readiness["cached_path_ready"]:
                result = {
                    **readiness,
                    "ok": True,
                    "command": "discover-no-store-R2",
                    "blocked_no_store": True,
                    "discovery_executed": False,
                }
            else:
                result = discover_no_store_R2(**common)
        elif arguments.command == "build-registered-three":
            result = build_registered_three_objects(
                **common, authorize_formal_write=arguments.authorize_formal_write
            )
        elif arguments.command == "replay-append-clean":
            result = replay_and_append_terminal_clean(
                **common, authorize_clean_append=arguments.authorize_clean_append
            )
        else:
            result = public_zero_write_replay(**common)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    "BLOCKED_STATUS",
    "CACHE_SPEC_PATH",
    "BUILD_EXECUTION_IDENTITY_TYPE",
    "REPLAY_EXECUTION_ATTESTATION_TYPE",
    "ATTESTATION_ROOT_KEYS",
    "DEFAULT_ATTESTATION_ROOT",
    "DEFAULT_OUTPUT_ROOT",
    "DEFAULT_SPEC_PATH",
    "FORMAL_AWAITING",
    "FORMAL_PUBLIC_READY",
    "FORMAL_R2",
    "LiveCachedFormalR2Result",
    "PROMOTION_AUTHORIZED",
    "PROMOTION_AWAITING",
    "Phase3H1H2CachedFormalSuccessorR2Error",
    "PUBLIC_READY_STATUS",
    "READY_STATUS",
    "REGISTERED_STATUS",
    "STAGE_ID",
    "build_registered_three_objects",
    "compute_live_formal_artifacts",
    "discover_no_store_R2",
    "inspect",
    "load_stage_spec",
    "main",
    "public_zero_write_replay",
    "replay_and_append_terminal_clean",
    "require_cached_path_ready",
    "run_cached_two_lane_theorem_no_store",
    "stage_spec_scientific_hash",
    "successor_promotion_attestation_closure",
    "validate_stage_spec",
    "verify_registered_cache_evidence_live",
]
