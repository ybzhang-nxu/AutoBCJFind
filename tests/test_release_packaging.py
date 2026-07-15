from __future__ import annotations

import hashlib
import io
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.build_release_archive import (  # noqa: E402
    ArchiveBuildError,
    build_release_archive,
)
from scripts.generate_release_manifest import (  # noqa: E402
    MANIFEST_NAME,
    ManifestError,
    collect_manifest_entries,
    parse_manifest,
    render_manifest,
    validate_payload_path,
)
from scripts.release_preflight import MAX_FILE_BYTES  # noqa: E402
from scripts.verify_release_manifest import (  # noqa: E402
    VerificationError,
    verify_archive,
    verify_directory,
)


def _make_clean_repository(root: Path) -> None:
    for name in (".gitignore", "CITATION.cff", "LICENSE", "SECURITY.md", "THIRD_PARTY.md"):
        (root / name).write_text("release fixture\n", encoding="utf-8")
    source = root / "src" / "example"
    source.mkdir(parents=True)
    executable = source / "run.py"
    executable.write_text("print('exact replay')\n", encoding="utf-8")
    executable.chmod(0o755)
    (root / "docs").mkdir()
    (root / "docs" / "method.md").write_text("# Method\n", encoding="utf-8")
    (root / "config").mkdir()
    (root / "config" / "local_performance.example.json").write_text(
        "{}\n", encoding="utf-8"
    )
    (root / "config" / "local_performance.json").write_text(
        "{}\n", encoding="utf-8"
    )


def _add_tar_bytes(archive: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mtime = 0
    archive.addfile(info, io.BytesIO(data))


def _write_out_of_band_paper(root: Path) -> None:
    source = root / "release" / "paper" / "source"
    source.mkdir(parents=True)
    (source / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    (root / "release" / "paper" / "draft.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")


class ReleasePackagingTests(unittest.TestCase):
    def test_manifest_generation_and_directory_verification_detect_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            _make_clean_repository(root)
            manifest = render_manifest(collect_manifest_entries(root))
            (root / "config" / "local_performance.json").unlink()
            (root / MANIFEST_NAME).write_text(manifest, encoding="utf-8")
            entries = verify_directory(root)
            self.assertGreater(len(entries), 0)
            (root / "docs" / "method.md").write_text("tampered\n", encoding="utf-8")
            with self.assertRaises(VerificationError):
                verify_directory(root)

    def test_directory_release_rejects_out_of_band_paper_tree(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            _make_clean_repository(root)
            _write_out_of_band_paper(root)
            manifest = render_manifest(collect_manifest_entries(root))
            self.assertNotIn("release/paper/", manifest)
            (root / "config" / "local_performance.json").unlink()
            (root / MANIFEST_NAME).write_text(manifest, encoding="utf-8")
            with self.assertRaises(VerificationError):
                verify_directory(root)

    def test_tar_and_tar_gz_are_deterministic_and_self_verifying(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "repo"
            root.mkdir()
            _make_clean_repository(root)
            _write_out_of_band_paper(root)
            for suffix in (".tar", ".tar.gz"):
                first = base / f"first{suffix}"
                second = base / f"second{suffix}"
                build_release_archive(root, first)
                os.utime(root / "docs" / "method.md", None)
                build_release_archive(root, second)
                self.assertEqual(first.read_bytes(), second.read_bytes())
                entries = verify_archive(first, expected_prefix="AutobcjFind")
                paths = {entry.path for entry in entries}
                self.assertGreater(len(entries), 0)
                self.assertIn("config/local_performance.example.json", paths)
                self.assertNotIn("config/local_performance.json", paths)
                self.assertFalse(any(path.startswith("release/paper/") for path in paths))
                paper_suffixes = {".bib", ".bst", ".cls", ".pdf", ".sty", ".tex"}
                self.assertFalse(
                    any(Path(path).suffix.lower() in paper_suffixes for path in paths)
                )

    def test_builder_runs_preflight_and_never_writes_inside_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "repo"
            root.mkdir()
            _make_clean_repository(root)
            local_path = "/" + "tmp" + "/private-release-input"
            (root / "docs" / "method.md").write_text(local_path + "\n", encoding="utf-8")
            outside = base / "release.tar"
            with self.assertRaises(ArchiveBuildError):
                build_release_archive(root, outside)
            self.assertFalse(outside.exists())
            with self.assertRaises(ArchiveBuildError):
                build_release_archive(root, root / "release.tar")
            with self.assertRaises(ManifestError):
                validate_payload_path("config/local_performance.json")
            with self.assertRaises(ManifestError):
                validate_payload_path("release/paper/draft.pdf")
            with self.assertRaises(ManifestError):
                validate_payload_path("release/paper/source/main.tex")
            with self.assertRaises(ManifestError):
                validate_payload_path("docs/copied-paper.pdf")
            with self.assertRaises(ManifestError):
                validate_payload_path("docs/copied-paper.tex")
            self.assertEqual(
                validate_payload_path("config/local_performance.example.json"),
                "config/local_performance.example.json",
            )

    def test_manifest_parser_rejects_traversal_duplicates_and_unsorted_paths(self) -> None:
        digest = "0" * 64
        with self.assertRaises(ManifestError):
            parse_manifest(f"{digest}  ../escape\n")
        with self.assertRaises(ManifestError):
            parse_manifest(f"{digest}  docs/a\n{digest}  docs/a\n")
        with self.assertRaises(ManifestError):
            parse_manifest(f"{digest}  src/z\n{digest}  docs/a\n")
        with self.assertRaises(ManifestError):
            parse_manifest(f"{digest}  release/paper/draft.pdf\n")
        with self.assertRaises(ManifestError):
            parse_manifest(f"{digest}  docs/copied-paper.tex\n")

    def test_archive_verifier_rejects_traversal_symlink_and_nonallowlist(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            cases = {
                "traversal.tar": "AutobcjFind/../escape.txt",
                "nonallowlist.tar": "AutobcjFind/artifacts/leak.txt",
                "paper-pdf.tar": "AutobcjFind/release/paper/draft.pdf",
                "paper-tex.tar": "AutobcjFind/release/paper/source/main.tex",
            }
            for filename, member_name in cases.items():
                archive_path = base / filename
                with tarfile.open(archive_path, "w") as archive:
                    _add_tar_bytes(archive, "AutobcjFind/MANIFEST.sha256", b"")
                    _add_tar_bytes(archive, member_name, b"leak")
                with self.assertRaises(VerificationError):
                    verify_archive(archive_path)

            symlink_archive = base / "symlink.tar"
            with tarfile.open(symlink_archive, "w") as archive:
                _add_tar_bytes(archive, "AutobcjFind/MANIFEST.sha256", b"")
                info = tarfile.TarInfo("AutobcjFind/src/link")
                info.type = tarfile.SYMTYPE
                info.linkname = "../../outside"
                archive.addfile(info)
            with self.assertRaises(VerificationError):
                verify_archive(symlink_archive)

    def test_oversized_directory_member_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "repo"
            root.mkdir()
            _make_clean_repository(root)
            huge = root / "docs" / "huge.dat"
            with huge.open("wb") as stream:
                stream.seek(MAX_FILE_BYTES - 1)
                stream.write(b"x")
            checksum = hashlib.sha256(b"").hexdigest()
            manifest = f"{checksum}  docs/huge.dat\n"
            (root / MANIFEST_NAME).write_text(manifest, encoding="utf-8")
            with self.assertRaises(VerificationError):
                verify_directory(root)

            oversized_archive = base / "oversized.tar"
            info = tarfile.TarInfo("AutobcjFind/docs/huge.dat")
            info.size = MAX_FILE_BYTES
            info.mtime = 0
            with oversized_archive.open("wb") as stream:
                stream.write(info.tobuf(format=tarfile.USTAR_FORMAT))
                stream.write(b"\x00" * 1024)
            with self.assertRaises(VerificationError):
                verify_archive(oversized_archive)


if __name__ == "__main__":
    unittest.main()
