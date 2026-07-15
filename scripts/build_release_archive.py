#!/usr/bin/env python3
"""Build an atomic, deterministic, paper-free AutobcjFind tarball after preflight."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import os
import stat
import sys
import tarfile
import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import BinaryIO, Sequence


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts import release_preflight as policy  # noqa: E402
from scripts.generate_release_manifest import (  # noqa: E402
    MANIFEST_NAME,
    ManifestError,
    collect_manifest_entries,
    render_manifest,
)
from scripts.verify_release_manifest import VerificationError, verify_archive  # noqa: E402


class ArchiveBuildError(RuntimeError):
    """The archive could not be built without weakening release guarantees."""


def _validate_prefix(prefix: str) -> str:
    if (
        not prefix
        or prefix in {".", ".."}
        or "/" in prefix
        or "\\" in prefix
        or any(ord(character) < 32 or ord(character) == 127 for character in prefix)
    ):
        raise ArchiveBuildError("archive prefix must be one safe path component")
    return prefix


def _archive_compression(output: Path) -> bool:
    lowered = output.name.lower()
    if lowered.endswith(".tar.gz") or lowered.endswith(".tgz"):
        return True
    if lowered.endswith(".tar"):
        return False
    raise ArchiveBuildError("archive output must end in .tar, .tar.gz, or .tgz")


def _tar_info(name: str, size: int, mode: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name=name)
    info.size = size
    info.mode = mode
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    info.mtime = 0
    info.type = tarfile.REGTYPE
    return info


def _add_bytes(archive: tarfile.TarFile, name: str, data: bytes, mode: int) -> None:
    try:
        archive.addfile(_tar_info(name, len(data), mode), io.BytesIO(data))
    except (OSError, tarfile.TarError, ValueError) as error:
        raise ArchiveBuildError("payload path cannot be represented safely in the tar format") from error


def _read_stable_payload(path: Path, expected_hash: str, expected_size: int) -> tuple[bytes, int]:
    flags = os.O_RDONLY
    flags |= getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        raise ArchiveBuildError("payload file cannot be opened without following links") from error
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ArchiveBuildError("payload changed into a symlink or non-regular file")
        if before.st_size != expected_size or before.st_size >= policy.MAX_FILE_BYTES:
            raise ArchiveBuildError("payload size changed after manifest generation")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(policy.MAX_FILE_BYTES)
        after = os.fstat(descriptor)
        try:
            current = path.lstat()
        except OSError as error:
            raise ArchiveBuildError("payload path changed while the archive was being built") from error
        identity_before = (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
        )
        identity_after = (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        )
        identity_current = (
            current.st_dev,
            current.st_ino,
            current.st_size,
            current.st_mtime_ns,
        )
        if identity_before != identity_after or identity_before != identity_current:
            raise ArchiveBuildError("payload changed while the archive was being built")
        if hashlib.sha256(data).hexdigest() != expected_hash:
            raise ArchiveBuildError("payload checksum changed after manifest generation")
        mode = 0o755 if before.st_mode & 0o111 else 0o644
        return data, mode
    finally:
        os.close(descriptor)


def _open_tar_writer(stack: ExitStack, destination: Path, compressed: bool) -> tarfile.TarFile:
    raw: BinaryIO = stack.enter_context(destination.open("wb"))
    target: BinaryIO
    if compressed:
        target = stack.enter_context(
            gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=raw, mtime=0)
        )
    else:
        target = raw
    return stack.enter_context(
        tarfile.open(fileobj=target, mode="w", format=tarfile.USTAR_FORMAT)
    )


def build_release_archive(
    root: Path,
    output: Path,
    *,
    prefix: str = "AutobcjFind",
    overwrite: bool = False,
) -> Path:
    """Build and self-verify an archive without writing inside the source tree."""

    if root.absolute().is_symlink():
        raise ArchiveBuildError("source repository root must not be a symlink")
    root = root.resolve()
    lexical_output = output.absolute()
    if lexical_output.is_symlink():
        raise ArchiveBuildError("archive output must not be a symlink")
    output = lexical_output.parent.resolve() / lexical_output.name
    prefix = _validate_prefix(prefix)
    compressed = _archive_compression(output)
    if policy._is_relative_to(output, root):
        raise ArchiveBuildError("archive output must be outside the source repository")
    if not output.parent.is_dir():
        raise ArchiveBuildError("archive output directory does not exist")
    if output.exists() and not overwrite:
        raise ArchiveBuildError("archive output already exists; pass overwrite=True explicitly")

    # The existing scanner is deliberately the first repository-content operation.
    findings = policy.scan_repository(root)
    if findings:
        raise ArchiveBuildError("release preflight failed:\n" + policy.render_findings(findings))

    try:
        entries = collect_manifest_entries(root, run_preflight=False)
        manifest = render_manifest(entries).encode("utf-8")
    except ManifestError as error:
        raise ArchiveBuildError(str(error)) from error

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.name}.", suffix=".tmp", dir=output.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with ExitStack() as stack:
            archive = _open_tar_writer(stack, temporary, compressed)
            _add_bytes(archive, f"{prefix}/{MANIFEST_NAME}", manifest, 0o644)
            for entry in entries:
                data, mode = _read_stable_payload(root / entry.path, entry.sha256, entry.size)
                _add_bytes(archive, f"{prefix}/{entry.path}", data, mode)
        os.chmod(temporary, 0o644)
        try:
            verify_archive(temporary, expected_prefix=prefix)
        except VerificationError as error:
            raise ArchiveBuildError("new archive failed its own manifest verification") from error
        os.replace(temporary, output)
        return output
    finally:
        if temporary.exists():
            temporary.unlink()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=REPOSITORY_ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prefix", default="AutobcjFind")
    parser.add_argument("--force", action="store_true", help="atomically replace an existing output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        output = build_release_archive(
            args.root,
            args.output,
            prefix=args.prefix,
            overwrite=args.force,
        )
    except ArchiveBuildError as error:
        print(f"release archive build failed: {error}", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
