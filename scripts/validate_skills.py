#!/usr/bin/env python3
"""Validate the repository's portable Codex skill packages."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import yaml


NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


def validate_skill(path: Path) -> list[str]:
    findings: list[str] = []
    name = path.name
    if NAME_RE.fullmatch(name) is None:
        findings.append(f"{name}: directory name is not kebab-case")
    skill_file = path / "SKILL.md"
    if not skill_file.is_file():
        return findings + [f"{name}: missing SKILL.md"]
    text = skill_file.read_text(encoding="utf-8")
    match = FRONTMATTER_RE.match(text)
    if match is None:
        return findings + [f"{name}: missing YAML frontmatter"]
    try:
        metadata = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        return findings + [f"{name}: invalid frontmatter: {exc}"]
    if not isinstance(metadata, dict) or set(metadata) != {"name", "description"}:
        findings.append(f"{name}: frontmatter must contain only name and description")
    else:
        if metadata["name"] != name:
            findings.append(f"{name}: frontmatter name does not match directory")
        if not isinstance(metadata["description"], str) or not metadata["description"].strip():
            findings.append(f"{name}: description must be non-empty")
    if "TODO" in text or "[TODO" in text:
        findings.append(f"{name}: placeholder text remains")

    interface_file = path / "agents" / "openai.yaml"
    if not interface_file.is_file():
        return findings + [f"{name}: missing agents/openai.yaml"]
    try:
        interface_document = yaml.safe_load(interface_file.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return findings + [f"{name}: invalid agents/openai.yaml: {exc}"]
    interface = interface_document.get("interface") if isinstance(interface_document, dict) else None
    required = {"display_name", "short_description", "default_prompt"}
    if not isinstance(interface, dict) or not required.issubset(interface):
        findings.append(f"{name}: openai.yaml is missing interface fields")
    elif f"${name}" not in str(interface["default_prompt"]):
        findings.append(f"{name}: default_prompt must explicitly invoke ${name}")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("skills"))
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        parser.error(f"skill root does not exist: {root}")
    skills = sorted(path for path in root.iterdir() if path.is_dir())
    findings = [finding for path in skills for finding in validate_skill(path)]
    if findings:
        for finding in findings:
            print(finding)
        return 1
    print(f"validated {len(skills)} skill packages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
