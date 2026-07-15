from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.release_preflight import (  # noqa: E402
    DECLARED_RATIONAL_VECTOR_TYPE,
    MAX_FILE_BYTES,
    render_findings,
    scan_repository,
)


def _write_policy_files(root: Path) -> None:
    for name in (".gitignore", "CITATION.cff", "LICENSE", "SECURITY.md", "THIRD_PARTY.md"):
        (root / name).write_text("release policy fixture\n", encoding="utf-8")


def _finding_codes(root: Path) -> set[str]:
    return {finding.code for finding in scan_repository(root)}


class ReleasePreflightTests(unittest.TestCase):
    def test_clean_allowlisted_tree_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_policy_files(root)
            source = root / "src" / "example"
            source.mkdir(parents=True)
            (source / "module.py").write_text("VALUE = 7\n", encoding="utf-8")
            self.assertEqual(scan_repository(root), [])

    def test_missing_license_is_reported_without_choosing_one(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_policy_files(root)
            (root / "LICENSE").unlink()
            self.assertIn("missing-license", _finding_codes(root))

    def test_twenty_mib_or_larger_file_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_policy_files(root)
            data = root / "docs" / "too-large.txt"
            data.parent.mkdir()
            with data.open("wb") as stream:
                stream.seek(MAX_FILE_BYTES - 1)
                stream.write(b"x")
            self.assertIn("oversized-file", _finding_codes(root))

    def test_local_path_and_secret_are_reported_but_never_echoed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_policy_files(root)
            source = root / "src" / "fixture.txt"
            source.parent.mkdir()
            local_path = "/" + "home" + "/researcher/private/work"
            token = "gh" + "p_" + ("A" * 36)
            source.write_text(
                "input = " + repr(local_path) + "\ncredential = " + repr(token) + "\n",
                encoding="utf-8",
            )
            findings = scan_repository(root)
            codes = {finding.code for finding in findings}
            rendered = render_findings(findings)
            self.assertIn("absolute-local-path", codes)
            self.assertIn("possible-provider-credential", codes)
            self.assertNotIn(local_path, rendered)
            self.assertNotIn(token, rendered)

    def test_cache_archive_package_metadata_and_binary_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_policy_files(root)
            source = root / "src"
            source.mkdir()
            (source / "trace.log").write_text("log\n", encoding="utf-8")
            (source / "bundle.zip").write_bytes(b"not an archive")
            package_metadata = source / "example.egg-info"
            package_metadata.mkdir()
            (package_metadata / "PKG-INFO").write_text("generated\n", encoding="utf-8")
            (source / "renamed-tool").write_bytes(b"\x7fELF" + b"\x00" * 16)
            codes = _finding_codes(root)
            self.assertIn("archive-file", codes)
            self.assertIn("cache-or-log-file", codes)
            self.assertIn("generated-or-vendor-directory", codes)
            self.assertIn("vendor-binary", codes)

    def test_out_of_band_paper_tree_is_skipped_and_declared_vector_is_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_policy_files(root)
            paper = root / "release" / "paper" / "draft.pdf"
            paper.parent.mkdir(parents=True)
            paper.write_bytes(b"%PDF-1.4\n%%EOF\n")
            paper_source = paper.parent / "source" / "main.tex"
            paper_source.parent.mkdir()
            paper_source.write_text("\\documentclass{article}\n", encoding="utf-8")
            vector = (
                root
                / "release"
                / "affine-family"
                / "qds-affine-cas"
                / "LayeredQDsAffineSparseRationalVector"
                / "fixture.json"
            )
            vector.parent.mkdir(parents=True)
            vector.write_text(
                json.dumps(
                    {
                        "artifact_type": DECLARED_RATIONAL_VECTOR_TYPE,
                        "payload": {"sparse_entries": []},
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(scan_repository(root), [])

    def test_pdf_latex_and_undeclared_release_json_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_policy_files(root)
            outside_pdf = root / "docs" / "copied-paper.pdf"
            outside_pdf.parent.mkdir()
            outside_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
            outside_tex = root / "docs" / "copied-paper.tex"
            outside_tex.write_text("\\documentclass{article}\n", encoding="utf-8")
            undeclared = root / "release" / "scratch" / "dump.json"
            undeclared.parent.mkdir(parents=True)
            undeclared.write_text("{}\n", encoding="utf-8")
            codes = _finding_codes(root)
            self.assertIn("paper-payload-not-allowed", codes)
            self.assertIn("undeclared-release-file", codes)


if __name__ == "__main__":
    unittest.main()
