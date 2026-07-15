#!/usr/bin/env python3
"""Generate a deterministic SHA-256 manifest for the paper-free GitHub release tree."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterable, Sequence


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts import release_preflight as policy  # noqa: E402


MANIFEST_NAME = "MANIFEST.sha256"
HASH_CHUNK_BYTES = 1024 * 1024
MANIFEST_LINE_RE = re.compile(r"([0-9a-f]{64})  (.+)\Z")
LOCAL_ONLY_PAYLOAD_PATHS = frozenset({"config/local_performance.json"})


class ManifestError(RuntimeError):
    """The release payload or manifest violates the packaging policy."""


@dataclass(frozen=True, order=True)
class ManifestEntry:
    path: str
    sha256: str
    size: int = -1


def normalize_payload_path(value: str) -> str:
    """Validate and canonicalize a manifest path without touching the filesystem."""

    if not value or value == MANIFEST_NAME:
        raise ManifestError("manifest paths must name payload files, not the manifest itself")
    if "\\" in value or any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ManifestError("manifest path contains a backslash or control character")
    candidate = PurePosixPath(value)
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
        raise ManifestError("manifest path is absolute, empty, or contains traversal")
    normalized = candidate.as_posix()
    if normalized != value:
        raise ManifestError("manifest path is not in canonical POSIX form")
    return normalized


def validate_payload_path(value: str) -> str:
    """Require a canonical path to fall within the release-preflight allowlist."""

    normalized = normalize_payload_path(value)
    if normalized in LOCAL_ONLY_PAYLOAD_PATHS:
        raise ManifestError("machine-local generated configuration is not a release payload")
    relative = Path(*PurePosixPath(normalized).parts)
    if policy._is_excluded_payload_path(relative):
        raise ManifestError("the separately maintained paper tree is not a release payload")
    if relative.suffix.lower() in policy.PAPER_PAYLOAD_SUFFIXES:
        raise ManifestError("PDF and LaTeX files are not release payloads")
    parts = relative.parts
    first = parts[0]

    if first == ".git":
        raise ManifestError("version-control metadata is not a release payload")
    if len(parts) == 1:
        if not policy._is_allowed_top_level_file(first):
            raise ManifestError("top-level payload file is not allowlisted")
    elif first not in policy.ALLOWED_TOP_LEVEL_DIRECTORIES:
        raise ManifestError("top-level payload directory is not allowlisted")

    if any(policy._is_generated_or_vendor_directory(part) for part in parts):
        raise ManifestError("generated, cache, environment, or vendor directory is not allowlisted")

    lowered_name = relative.name.lower()
    lowered_path = normalized.lower()
    if lowered_name in policy.SENSITIVE_FILENAMES or lowered_name.startswith(".env."):
        raise ManifestError("credential-bearing filename is not allowlisted")
    if lowered_path.endswith(policy.CACHE_OR_LOG_SUFFIXES):
        raise ManifestError("cache or log file is not allowlisted")
    if lowered_path.endswith(policy.ARCHIVE_SUFFIXES):
        raise ManifestError("nested archive or binary package is not allowlisted")
    if lowered_path.endswith(policy.BINARY_SUFFIXES):
        raise ManifestError("compiled binary or library is not allowlisted")

    release_finding = policy._release_policy_finding(relative)
    if release_finding is not None:
        raise ManifestError("path is outside the declared release namespaces")
    return normalized


def _run_preflight(root: Path) -> None:
    findings = policy.scan_repository(root)
    if findings:
        raise ManifestError("release preflight failed:\n" + policy.render_findings(findings))


def collect_payload_files(root: Path, *, run_preflight: bool = True) -> tuple[tuple[Path, str], ...]:
    """Return regular payload files in canonical archive order."""

    root = root.resolve()
    if run_preflight:
        _run_preflight(root)

    iterator_findings: list[policy.Finding] = []
    selected: list[tuple[Path, str]] = []
    for absolute, relative in policy._iter_allowlisted_files(root, iterator_findings):
        raw_relative = relative.as_posix()
        if raw_relative == MANIFEST_NAME or raw_relative in LOCAL_ONLY_PAYLOAD_PATHS:
            continue
        normalized = validate_payload_path(raw_relative)
        selected.append((absolute, normalized))
    if iterator_findings:
        raise ManifestError(
            "release allowlist traversal failed:\n" + policy.render_findings(iterator_findings)
        )

    selected.sort(key=lambda item: item[1])
    paths = [relative for _, relative in selected]
    if len(paths) != len(set(paths)):
        raise ManifestError("release payload contains duplicate canonical paths")
    return tuple(selected)


def hash_regular_file(path: Path) -> tuple[str, int]:
    """Hash one regular file without following a final-component symlink."""

    flags = os.O_RDONLY
    flags |= getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        raise ManifestError("payload file cannot be opened safely") from error

    digest = hashlib.sha256()
    consumed = 0
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ManifestError("payload member is not a regular file")
        if before.st_size >= policy.MAX_FILE_BYTES:
            raise ManifestError("payload file must be smaller than 20 MiB")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            while True:
                block = stream.read(HASH_CHUNK_BYTES)
                if not block:
                    break
                consumed += len(block)
                if consumed >= policy.MAX_FILE_BYTES:
                    raise ManifestError("payload file grew to the 20 MiB limit while hashing")
                digest.update(block)
        after = os.fstat(descriptor)
        if (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise ManifestError("payload file changed while it was being hashed")
        if consumed != before.st_size:
            raise ManifestError("payload file size changed while it was being hashed")
        return digest.hexdigest(), before.st_size
    finally:
        os.close(descriptor)


def collect_manifest_entries(
    root: Path, *, run_preflight: bool = True
) -> tuple[ManifestEntry, ...]:
    entries: list[ManifestEntry] = []
    for absolute, relative in collect_payload_files(root, run_preflight=run_preflight):
        checksum, size = hash_regular_file(absolute)
        entries.append(ManifestEntry(relative, checksum, size))
    return tuple(entries)


def render_manifest(entries: Iterable[ManifestEntry]) -> str:
    ordered = sorted(entries, key=lambda entry: entry.path)
    paths = [validate_payload_path(entry.path) for entry in ordered]
    if len(paths) != len(set(paths)):
        raise ManifestError("manifest contains duplicate paths")
    lines: list[str] = []
    for entry, path in zip(ordered, paths):
        if re.fullmatch(r"[0-9a-f]{64}", entry.sha256) is None:
            raise ManifestError("manifest contains an invalid SHA-256 digest")
        lines.append(f"{entry.sha256}  {path}\n")
    return "".join(lines)


def parse_manifest(data: bytes | str) -> tuple[ManifestEntry, ...]:
    if isinstance(data, bytes):
        if len(data) >= policy.MAX_FILE_BYTES:
            raise ManifestError("manifest must be smaller than 20 MiB")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ManifestError("manifest must be UTF-8") from error
    else:
        text = data

    entries: list[ManifestEntry] = []
    for line in text.splitlines():
        match = MANIFEST_LINE_RE.fullmatch(line)
        if match is None:
            raise ManifestError("manifest line is not canonical SHA-256 format")
        digest, raw_path = match.groups()
        entries.append(ManifestEntry(validate_payload_path(raw_path), digest))

    if not entries:
        raise ManifestError("manifest must contain at least one payload entry")
    paths = [entry.path for entry in entries]
    if paths != sorted(paths):
        raise ManifestError("manifest paths must be sorted")
    if len(paths) != len(set(paths)):
        raise ManifestError("manifest contains duplicate paths")
    return tuple(entries)


def _atomic_write(path: Path, data: bytes, source_root: Path) -> None:
    lexical_path = path.absolute()
    if lexical_path.is_symlink():
        raise ManifestError("manifest output must not be a symlink")
    path = lexical_path.parent.resolve() / lexical_path.name
    if policy._is_relative_to(path, source_root.resolve()):
        raise ManifestError("write the generated manifest outside the source repository")
    if not path.parent.is_dir():
        raise ManifestError("manifest output directory does not exist")
    if path.exists():
        raise ManifestError("manifest output already exists")
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=REPOSITORY_ROOT)
    parser.add_argument(
        "--output",
        type=Path,
        help="write outside the source repository; omit to emit the manifest on stdout",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        manifest = render_manifest(collect_manifest_entries(args.root)).encode("utf-8")
        if args.output is None:
            sys.stdout.buffer.write(manifest)
        else:
            _atomic_write(args.output, manifest, args.root)
            print(args.output)
    except ManifestError as error:
        print(f"manifest generation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
