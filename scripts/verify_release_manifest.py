#!/usr/bin/env python3
"""Verify a paper-free AutobcjFind release directory or deterministic tar archive."""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
import tarfile
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Sequence


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts import release_preflight as policy  # noqa: E402
from scripts.generate_release_manifest import (  # noqa: E402
    HASH_CHUNK_BYTES,
    MANIFEST_NAME,
    ManifestError,
    ManifestEntry,
    hash_regular_file,
    normalize_payload_path,
    parse_manifest,
    validate_payload_path,
)


MAX_ARCHIVE_MEMBERS = 100_000
MAX_ARCHIVE_PAYLOAD_BYTES = 2 * 1024 * 1024 * 1024


class VerificationError(RuntimeError):
    """A release manifest, directory, or archive failed closed."""


def _read_limited(path: Path) -> bytes:
    try:
        metadata = path.lstat()
    except OSError as error:
        raise VerificationError("manifest cannot be inspected") from error
    if not stat.S_ISREG(metadata.st_mode):
        raise VerificationError("manifest must be a regular file, not a symlink")
    if metadata.st_size >= policy.MAX_FILE_BYTES:
        raise VerificationError("manifest must be smaller than 20 MiB")
    try:
        return path.read_bytes()
    except OSError as error:
        raise VerificationError("manifest cannot be read") from error


def _hash_stream(stream: BinaryIO, expected_size: int) -> str:
    digest = hashlib.sha256()
    consumed = 0
    while True:
        block = stream.read(HASH_CHUNK_BYTES)
        if not block:
            break
        consumed += len(block)
        if consumed > expected_size:
            raise VerificationError("archive member exceeds its declared size")
        digest.update(block)
    if consumed != expected_size:
        raise VerificationError("archive member is truncated")
    return digest.hexdigest()


def _enumerate_directory_payload(root: Path, manifest: Path) -> dict[str, Path]:
    payload: dict[str, Path] = {}
    for current, directories, files in os.walk(root, followlinks=False):
        current_path = Path(current)
        for directory in list(directories):
            path = current_path / directory
            if path.is_symlink():
                raise VerificationError("release directory contains a symlink")
        for filename in files:
            absolute = current_path / filename
            if absolute == manifest:
                continue
            if absolute.is_symlink() or not absolute.is_file():
                raise VerificationError("release directory contains a non-regular file")
            try:
                relative = absolute.relative_to(root).as_posix()
                relative = validate_payload_path(relative)
            except (ValueError, ManifestError) as error:
                raise VerificationError("release directory contains a non-allowlisted path") from error
            if relative in payload:
                raise VerificationError("release directory contains duplicate canonical paths")
            payload[relative] = absolute
    return payload


def verify_directory(root: Path, manifest_path: Path | None = None) -> tuple[ManifestEntry, ...]:
    if root.absolute().is_symlink():
        raise VerificationError("release root must not be a symlink")
    root = root.resolve()
    if not root.is_dir():
        raise VerificationError("release root is not a directory")
    unresolved_manifest = manifest_path or (root / MANIFEST_NAME)
    if not unresolved_manifest.is_absolute():
        unresolved_manifest = root / unresolved_manifest
    if unresolved_manifest.is_symlink():
        raise VerificationError("directory manifest must not be a symlink")
    manifest = unresolved_manifest.resolve()
    if manifest.parent != root:
        raise VerificationError("directory manifest must be at the release root")

    try:
        entries = parse_manifest(_read_limited(manifest))
    except ManifestError as error:
        raise VerificationError(str(error)) from error

    preflight_findings = policy.scan_repository(root)
    preflight_findings = [
        finding
        for finding in preflight_findings
        if not (
            finding.code == "top-level-not-allowlisted"
            and finding.path == Path(MANIFEST_NAME)
        )
    ]
    if preflight_findings:
        raise VerificationError(
            "release directory preflight failed:\n" + policy.render_findings(preflight_findings)
        )

    payload = _enumerate_directory_payload(root, manifest)
    expected = {entry.path: entry for entry in entries}
    if set(payload) != set(expected):
        raise VerificationError("manifest and release-directory file sets differ")
    for path, absolute in sorted(payload.items()):
        try:
            checksum, size = hash_regular_file(absolute)
        except ManifestError as error:
            raise VerificationError(str(error)) from error
        if size >= policy.MAX_FILE_BYTES:
            raise VerificationError("release payload member must be smaller than 20 MiB")
        if checksum != expected[path].sha256:
            raise VerificationError("release payload checksum mismatch")
    return entries


def _canonical_archive_name(value: str) -> PurePosixPath:
    if not value or "\\" in value or any(
        ord(character) < 32 or ord(character) == 127 for character in value
    ):
        raise VerificationError("archive member name is empty or non-canonical")
    candidate = PurePosixPath(value)
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
        raise VerificationError("archive member path is absolute or contains traversal")
    if candidate.as_posix() != value:
        raise VerificationError("archive member path is not canonical POSIX form")
    return candidate


def verify_archive(
    archive_path: Path, *, expected_prefix: str | None = None
) -> tuple[ManifestEntry, ...]:
    lexical_archive = archive_path.absolute()
    if lexical_archive.is_symlink():
        raise VerificationError("archive must be a regular file, not a symlink")
    archive_path = lexical_archive.resolve()
    try:
        archive_metadata = archive_path.lstat()
    except OSError as error:
        raise VerificationError("archive cannot be inspected") from error
    if not stat.S_ISREG(archive_metadata.st_mode):
        raise VerificationError("archive must be a regular file, not a symlink")

    members: list[tarfile.TarInfo] = []
    try:
        with tarfile.open(archive_path, mode="r:*") as archive:
            seen_names: set[str] = set()
            prefix: str | None = None
            manifest_member: tarfile.TarInfo | None = None
            payload_members: dict[str, tarfile.TarInfo] = {}
            total_size = 0

            for member in archive:
                if len(members) >= MAX_ARCHIVE_MEMBERS:
                    raise VerificationError("archive contains too many members")
                members.append(member)
                canonical = _canonical_archive_name(member.name)
                if member.name in seen_names:
                    raise VerificationError("archive contains duplicate member names")
                seen_names.add(member.name)
                if not member.isfile():
                    raise VerificationError("archive contains a link, directory, or special member")
                if member.size >= policy.MAX_FILE_BYTES:
                    raise VerificationError("archive member must be smaller than 20 MiB")
                total_size += member.size
                if total_size > MAX_ARCHIVE_PAYLOAD_BYTES:
                    raise VerificationError("archive uncompressed payload exceeds the total-size limit")
                if len(canonical.parts) < 2:
                    raise VerificationError("archive members must share one top-level directory")
                member_prefix = canonical.parts[0]
                if prefix is None:
                    prefix = member_prefix
                elif member_prefix != prefix:
                    raise VerificationError("archive contains multiple top-level prefixes")
                if expected_prefix is not None and member_prefix != expected_prefix:
                    raise VerificationError("archive prefix does not match the expected release name")

                relative = PurePosixPath(*canonical.parts[1:]).as_posix()
                if relative == MANIFEST_NAME:
                    if manifest_member is not None:
                        raise VerificationError("archive contains multiple manifests")
                    manifest_member = member
                else:
                    try:
                        relative = validate_payload_path(relative)
                    except ManifestError as error:
                        raise VerificationError("archive contains a non-allowlisted payload path") from error
                    if relative in payload_members:
                        raise VerificationError("archive contains duplicate canonical payload paths")
                    payload_members[relative] = member

            if manifest_member is None:
                raise VerificationError("archive does not contain MANIFEST.sha256")
            manifest_stream = archive.extractfile(manifest_member)
            if manifest_stream is None:
                raise VerificationError("archive manifest cannot be read")
            manifest_data = manifest_stream.read(policy.MAX_FILE_BYTES)
            if len(manifest_data) != manifest_member.size:
                raise VerificationError("archive manifest is truncated")
            try:
                entries = parse_manifest(manifest_data)
            except ManifestError as error:
                raise VerificationError(str(error)) from error

            expected = {entry.path: entry for entry in entries}
            if set(payload_members) != set(expected):
                raise VerificationError("manifest and archive payload file sets differ")
            for path, member in sorted(payload_members.items()):
                stream = archive.extractfile(member)
                if stream is None:
                    raise VerificationError("archive payload member cannot be read")
                if _hash_stream(stream, member.size) != expected[path].sha256:
                    raise VerificationError("archive payload checksum mismatch")
            return entries
    except (tarfile.TarError, OSError) as error:
        if isinstance(error, VerificationError):
            raise
        raise VerificationError("archive is unreadable or malformed") from error


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", type=Path, help="release directory containing MANIFEST.sha256")
    source.add_argument("--archive", type=Path, help="release .tar or .tar.gz archive")
    parser.add_argument("--manifest", type=Path, help="manifest path for --root mode")
    parser.add_argument("--expected-prefix", help="required top-level archive directory")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.archive is not None:
            if args.manifest is not None:
                raise VerificationError("--manifest is valid only with --root")
            entries = verify_archive(args.archive, expected_prefix=args.expected_prefix)
        else:
            if args.expected_prefix is not None:
                raise VerificationError("--expected-prefix is valid only with --archive")
            entries = verify_directory(args.root, args.manifest)
    except VerificationError as error:
        print(f"release verification failed: {error}", file=sys.stderr)
        return 1
    print(f"release verification passed: {len(entries)} payload file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
