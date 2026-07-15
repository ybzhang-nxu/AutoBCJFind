#!/usr/bin/env python3
"""Fail closed when a proposed AutobcjFind release contains local-only material.

The scanner reports only a relative file path, an optional line number, and a fixed
finding description. It never prints a matched credential or local path.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, Sequence


MAX_FILE_BYTES = 20 * 1024 * 1024

ALLOWED_TOP_LEVEL_DIRECTORIES = frozenset(
    {
        ".github",
        "agents",
        "config",
        "docs",
        "examples",
        "ibp",
        "release",
        "schemas",
        "scripts",
        "skills",
        "specs",
        "src",
        "tests",
    }
)

ALLOWED_TOP_LEVEL_FILES = frozenset(
    {
        ".gitattributes",
        ".gitignore",
        "AGENTS.md",
        "CITATION.cff",
        "CODE_OF_CONDUCT.md",
        "CONTRIBUTING.md",
        "Dockerfile",
        "Makefile",
        "MANIFEST.sha256",
        "README.md",
        "README.rst",
        "SECURITY.md",
        "THIRD_PARTY.md",
        "environment.yml",
        "environment.yaml",
        "mypy.ini",
        "pyproject.toml",
        "pytest.ini",
        "ruff.toml",
        "setup.cfg",
        "setup.py",
        "tox.ini",
        "uv.lock",
    }
)

LICENSE_FILENAMES = frozenset(
    {
        "COPYING",
        "COPYING.md",
        "COPYING.txt",
        "LICENSE",
        "LICENSE.md",
        "LICENSE.txt",
    }
)

REQUIRED_POLICY_FILES = frozenset(
    {".gitignore", "CITATION.cff", "SECURITY.md", "THIRD_PARTY.md"}
)

LOCAL_ONLY_PATHS = frozenset({Path("config/local_performance.json")})

REQUIREMENT_FILE_RE = re.compile(r"requirements(?:-[A-Za-z0-9_.-]+)?\.txt\Z")

GENERATED_OR_VENDOR_DIRECTORY_NAMES = frozenset(
    {
        ".eggs",
        ".hypothesis",
        ".mypy_cache",
        ".nox",
        ".pytest_cache",
        ".ruff_cache",
        ".tools",
        ".tox",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "third-party",
        "third_party",
        "vendor",
        "venv",
    }
)

SENSITIVE_FILENAMES = frozenset(
    {
        ".env",
        ".netrc",
        ".npmrc",
        ".pypirc",
        "credentials",
        "credentials.json",
        "id_dsa",
        "id_ed25519",
        "id_ecdsa",
        "id_rsa",
        "secrets.json",
    }
)

CACHE_OR_LOG_SUFFIXES = (
    ".log",
    ".pyc",
    ".pyo",
    ".stderr",
    ".stdout",
)

ARCHIVE_SUFFIXES = (
    ".7z",
    ".bz2",
    ".deb",
    ".dmg",
    ".egg",
    ".gz",
    ".msi",
    ".rar",
    ".rpm",
    ".tar",
    ".tar.bz2",
    ".tar.gz",
    ".tar.xz",
    ".tgz",
    ".whl",
    ".xz",
    ".zip",
)

BINARY_SUFFIXES = (
    ".a",
    ".bin",
    ".class",
    ".dll",
    ".dylib",
    ".elf",
    ".exe",
    ".lib",
    ".o",
    ".obj",
    ".so",
)

PAPER_PAYLOAD_SUFFIXES = frozenset({".bib", ".bst", ".cls", ".pdf", ".sty", ".tex"})

RELEASE_CERTIFICATE_ROOT = Path("release/certificates")
EXCLUDED_PAYLOAD_ROOTS = (Path("release/paper"),)
DECLARED_AFFINE_JSON_ROOTS = (
    Path("release/affine-family/qds-affine-cas/LayeredQDsAffineLiftCleanReplay"),
    Path("release/affine-family/qds-affine-cas/LayeredQDsAffineLiftManifest"),
    Path("release/affine-family/qds-affine-cas/LayeredQDsAffineSparseRationalVector"),
)
DECLARED_RATIONAL_VECTOR_ROOT = DECLARED_AFFINE_JSON_ROOTS[-1]
DECLARED_RATIONAL_VECTOR_TYPE = "LayeredQDsAffineSparseRationalVector"


@dataclass(frozen=True, order=True)
class Finding:
    """A non-sensitive release-policy failure."""

    code: str
    path: Path
    line: int | None
    message: str

    def render(self) -> str:
        location = _redacted_display_path(self.path)
        if self.line is not None:
            location = f"{location}:{self.line}"
        return f"[{self.code}] {location}: {self.message}"


@dataclass(frozen=True)
class ContentRule:
    code: str
    pattern: re.Pattern[str]
    message: str


LOCAL_PATH_RULES = (
    ContentRule(
        "absolute-local-path",
        re.compile(r"(?<![A-Za-z0-9_])/(?:home|Users)/[A-Za-z0-9._-]+(?:/|\b)"),
        "user-specific absolute path detected; matched value suppressed",
    ),
    ContentRule(
        "absolute-local-path",
        re.compile(r"(?<![A-Za-z0-9_])/(?:tmp|var/tmp|private/(?:tmp|var)|mnt|media)(?:/[A-Za-z0-9._-]+)+"),
        "machine-local scratch or mount path detected; matched value suppressed",
    ),
    ContentRule(
        "absolute-local-path",
        re.compile(r"(?<![A-Za-z0-9_])/(?:usr/local|opt)(?:/[A-Za-z0-9._+-]+)+"),
        "machine-local installation path detected; matched value suppressed",
    ),
    ContentRule(
        "absolute-local-path",
        re.compile(r"(?i)(?<![A-Za-z0-9_])[A-Z]:\\(?:Users|Temp|Program Files)\\[^\s\"']+"),
        "Windows machine-local path detected; matched value suppressed",
    ),
    ContentRule(
        "absolute-local-path",
        re.compile(r"(?i)file://(?:localhost)?/[^\s\"']+"),
        "local file URI detected; matched value suppressed",
    ),
)

CREDENTIAL_RULES = (
    ContentRule(
        "possible-private-key",
        re.compile(r"-----BEGIN[ \t]+(?:RSA[ \t]+|EC[ \t]+|DSA[ \t]+|OPENSSH[ \t]+)?PRIVATE[ \t]+KEY-----"),
        "possible private key detected; value suppressed",
    ),
    ContentRule(
        "possible-provider-credential",
        re.compile(
            r"(?:AKIA|ASIA)[0-9A-Z]{16}"
            r"|github_pat_[A-Za-z0-9_]{20,}"
            r"|gh[pousr]_[A-Za-z0-9]{30,}"
            r"|sk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}"
            r"|AIza[0-9A-Za-z_-]{35}"
            r"|xox[baprs]-[A-Za-z0-9-]{20,}"
            r"|sk_live_[A-Za-z0-9]{16,}"
        ),
        "possible provider credential detected; value suppressed",
    ),
    ContentRule(
        "possible-literal-credential",
        re.compile(
            r"(?i)(?:api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|"
            r"password|passwd)\s*[:=]\s*[\"'][^\"'\s$<>{}]{8,}[\"']"
        ),
        "possible literal credential assignment detected; value suppressed",
    ),
    ContentRule(
        "possible-credential-url",
        re.compile(r"(?i)https?://[^\s/:@]+:[^\s/@]+@[^\s/]+"),
        "possible credential-bearing URL detected; value suppressed",
    ),
)

ALL_CONTENT_RULES = LOCAL_PATH_RULES + CREDENTIAL_RULES

EXECUTABLE_MAGICS = (
    b"\x7fELF",
    b"MZ",
    b"\xca\xfe\xba\xbe",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"!<arch>\n",
)


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _is_excluded_payload_path(path: Path) -> bool:
    return any(_is_relative_to(path, root) for root in EXCLUDED_PAYLOAD_ROOTS)


def _is_allowed_top_level_file(name: str) -> bool:
    return (
        name in ALLOWED_TOP_LEVEL_FILES
        or name in LICENSE_FILENAMES
        or REQUIREMENT_FILE_RE.fullmatch(name) is not None
    )


def _is_generated_or_vendor_directory(name: str) -> bool:
    lowered = name.lower()
    return (
        lowered in GENERATED_OR_VENDOR_DIRECTORY_NAMES
        or lowered.endswith(".egg-info")
        or lowered.endswith(".dist-info")
    )


def _redacted_display_path(path: Path) -> str:
    """Return a relative path while suppressing credential-like path components."""

    rendered: list[str] = []
    for component in path.parts:
        if any(rule.pattern.search(component) for rule in CREDENTIAL_RULES):
            rendered.append("<redacted-name>")
        else:
            rendered.append(component)
    return Path(*rendered).as_posix()


def _release_policy_finding(relative: Path) -> Finding | None:
    if not relative.parts or relative.parts[0] != "release":
        return None

    if _is_excluded_payload_path(relative):
        return Finding(
            "paper-payload-not-allowed",
            relative,
            None,
            "the manuscript PDF and LaTeX tree are maintained outside the GitHub release payload",
        )

    suffix = relative.suffix.lower()
    if _is_relative_to(relative, RELEASE_CERTIFICATE_ROOT) and suffix == ".json":
        return None

    if any(_is_relative_to(relative, root) for root in DECLARED_AFFINE_JSON_ROOTS) and suffix == ".json":
        return None

    return Finding(
        "undeclared-release-file",
        relative,
        None,
        "file is outside the declared release certificate and rational-vector namespaces",
    )


def _iter_allowlisted_files(root: Path, findings: list[Finding]) -> Iterator[tuple[Path, Path]]:
    """Yield ``(absolute, relative)`` files without entering non-release directories."""

    try:
        entries = sorted(root.iterdir(), key=lambda item: item.name)
    except OSError:
        findings.append(Finding("unreadable-root", Path("."), None, "repository root cannot be read"))
        return

    for entry in entries:
        name = entry.name
        relative = Path(name)
        if name == ".git":
            continue
        if entry.is_symlink():
            findings.append(
                Finding("symlink-not-allowed", relative, None, "release inputs must be regular files or directories")
            )
            continue
        if entry.is_file():
            if not _is_allowed_top_level_file(name):
                findings.append(
                    Finding("top-level-not-allowlisted", relative, None, "top-level file is not a declared release input")
                )
                continue
            yield entry, relative
            continue
        if not entry.is_dir():
            findings.append(Finding("special-file-not-allowed", relative, None, "special filesystem entry detected"))
            continue
        if _is_generated_or_vendor_directory(name):
            findings.append(
                Finding("generated-or-vendor-directory", relative, None, "generated, environment, or vendor directory detected")
            )
            continue
        if name not in ALLOWED_TOP_LEVEL_DIRECTORIES:
            findings.append(
                Finding("top-level-not-allowlisted", relative, None, "top-level directory is not a declared release input")
            )
            continue

        for current, directory_names, file_names in os.walk(entry, followlinks=False):
            current_path = Path(current)
            kept_directories: list[str] = []
            for directory_name in sorted(directory_names):
                directory_path = current_path / directory_name
                directory_relative = directory_path.relative_to(root)
                if _is_excluded_payload_path(directory_relative):
                    continue
                if directory_path.is_symlink():
                    findings.append(
                        Finding(
                            "symlink-not-allowed",
                            directory_relative,
                            None,
                            "release inputs must not contain directory symlinks",
                        )
                    )
                elif _is_generated_or_vendor_directory(directory_name):
                    findings.append(
                        Finding(
                            "generated-or-vendor-directory",
                            directory_relative,
                            None,
                            "generated, environment, or vendor directory detected",
                        )
                    )
                else:
                    kept_directories.append(directory_name)
            directory_names[:] = kept_directories

            for file_name in sorted(file_names):
                absolute = current_path / file_name
                relative = absolute.relative_to(root)
                if relative in LOCAL_ONLY_PATHS or _is_excluded_payload_path(relative):
                    continue
                if absolute.is_symlink():
                    findings.append(
                        Finding("symlink-not-allowed", relative, None, "release inputs must not contain file symlinks")
                    )
                elif absolute.is_file():
                    yield absolute, relative
                else:
                    findings.append(
                        Finding("special-file-not-allowed", relative, None, "special filesystem entry detected")
                    )


def _first_matching_line(text: str, pattern: re.Pattern[str]) -> int | None:
    for number, line in enumerate(text.splitlines(), start=1):
        if pattern.search(line):
            return number
    return None


def _scan_declared_rational_vector(data: bytes, relative: Path) -> list[Finding]:
    if not _is_relative_to(relative, DECLARED_RATIONAL_VECTOR_ROOT):
        return []
    try:
        document = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [
            Finding(
                "invalid-rational-vector",
                relative,
                None,
                "declared rational vector is not valid UTF-8 JSON",
            )
        ]
    if not isinstance(document, dict) or document.get("artifact_type") != DECLARED_RATIONAL_VECTOR_TYPE:
        return [
            Finding(
                "invalid-rational-vector",
                relative,
                None,
                "declared rational vector has an unexpected artifact type",
            )
        ]
    return []


def _scan_file(absolute: Path, relative: Path) -> list[Finding]:
    findings: list[Finding] = []
    lowered_name = relative.name.lower()
    lowered_path = relative.as_posix().lower()

    if lowered_name in SENSITIVE_FILENAMES or lowered_name.startswith(".env."):
        findings.append(
            Finding("sensitive-file", relative, None, "credential-bearing filename is not a release input")
        )

    if any(part.lower().endswith((".egg-info", ".dist-info")) for part in relative.parts):
        findings.append(
            Finding("generated-package-metadata", relative, None, "generated package metadata detected")
        )

    if lowered_path.endswith(CACHE_OR_LOG_SUFFIXES):
        findings.append(Finding("cache-or-log-file", relative, None, "cache or log file detected"))
    if lowered_path.endswith(ARCHIVE_SUFFIXES):
        findings.append(Finding("archive-file", relative, None, "archive or binary package detected"))
    if lowered_path.endswith(BINARY_SUFFIXES):
        findings.append(Finding("vendor-binary", relative, None, "compiled binary or library detected"))

    release_finding = _release_policy_finding(relative)
    if release_finding is not None:
        findings.append(release_finding)

    if relative.suffix.lower() in PAPER_PAYLOAD_SUFFIXES:
        findings.append(
            Finding(
                "paper-payload-not-allowed",
                relative,
                None,
                "PDF and LaTeX files are not part of the GitHub release payload",
            )
        )
        return findings

    try:
        size = absolute.stat().st_size
    except OSError:
        findings.append(Finding("unreadable-file", relative, None, "file metadata cannot be read"))
        return findings

    if size >= MAX_FILE_BYTES:
        findings.append(
            Finding("oversized-file", relative, None, "file must be smaller than 20 MiB")
        )
        return findings

    try:
        data = absolute.read_bytes()
    except OSError:
        findings.append(Finding("unreadable-file", relative, None, "file content cannot be read"))
        return findings

    if any(data.startswith(magic) for magic in EXECUTABLE_MAGICS):
        findings.append(Finding("vendor-binary", relative, None, "executable or object-file signature detected"))
        return findings

    if b"\x00" in data:
        findings.append(Finding("binary-file", relative, None, "unapproved binary data detected"))
        return findings

    findings.extend(_scan_declared_rational_vector(data, relative))

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        findings.append(Finding("non-utf8-file", relative, None, "release text must be UTF-8"))
        return findings

    for rule in ALL_CONTENT_RULES:
        line = _first_matching_line(text, rule.pattern)
        if line is not None:
            findings.append(Finding(rule.code, relative, line, rule.message))
    return findings


def scan_repository(root: Path, *, require_policy_files: bool = True) -> list[Finding]:
    """Scan an allowlisted repository root and return non-sensitive findings."""

    root = root.resolve()
    findings: list[Finding] = []
    if not root.is_dir():
        return [Finding("invalid-root", Path("."), None, "scan root is not a directory")]

    if require_policy_files:
        for name in sorted(REQUIRED_POLICY_FILES):
            if not (root / name).is_file():
                findings.append(Finding("missing-policy-file", Path(name), None, "required release policy file is missing"))
        if not any((root / name).is_file() for name in LICENSE_FILENAMES):
            findings.append(
                Finding(
                    "missing-license",
                    Path("LICENSE"),
                    None,
                    "maintainers must choose and add a project license before release",
                )
            )

    for absolute, relative in _iter_allowlisted_files(root, findings):
        findings.extend(_scan_file(absolute, relative))

    return sorted(set(findings))


def render_findings(findings: Iterable[Finding]) -> str:
    """Render findings without matched source text or credential values."""

    return "\n".join(finding.render() for finding in sorted(set(findings)))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="allowlisted repository root (default: parent of this script directory)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    findings = scan_repository(args.root)
    if findings:
        print(f"release preflight failed with {len(findings)} finding(s):")
        print(render_findings(findings))
        return 1
    print("release preflight passed: allowlist, size, path, credential, cache, and binary checks are clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
