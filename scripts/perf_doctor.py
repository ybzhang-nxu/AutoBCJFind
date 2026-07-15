#!/usr/bin/env python3
"""Report local compute resources without changing host configuration."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable


def parse_cpu_list(value: str) -> list[int]:
    cpus: set[int] = set()
    for part in value.strip().split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_text, end_text = part.split("-", 1)
            start, end = int(start_text), int(end_text)
            if end < start:
                raise ValueError(f"invalid CPU range: {part}")
            cpus.update(range(start, end + 1))
        else:
            cpus.add(int(part))
    return sorted(cpus)


def format_cpu_list(cpus: Iterable[int]) -> str:
    values = sorted(set(int(cpu) for cpu in cpus))
    if not values:
        return ""
    ranges: list[str] = []
    start = previous = values[0]
    for value in values[1:]:
        if value == previous + 1:
            previous = value
            continue
        ranges.append(str(start) if start == previous else f"{start}-{previous}")
        start = previous = value
    ranges.append(str(start) if start == previous else f"{start}-{previous}")
    return ",".join(ranges)


def _read(path: Path, default: str = "") -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return default


def _first_line(command: list[str], timeout: float = 5.0) -> str | None:
    try:
        completed = subprocess.run(
            command,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    output = completed.stdout.strip().splitlines()
    return output[0] if output else None


def _cpu_topology() -> dict[str, Any]:
    affinity = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else list(
        range(os.cpu_count() or 1)
    )
    affinity_set = set(affinity)
    physical_by_core: dict[tuple[int, int], int] = {}
    cpu_root = Path("/sys/devices/system/cpu")
    for cpu_dir in cpu_root.glob("cpu[0-9]*"):
        match = re.fullmatch(r"cpu(\d+)", cpu_dir.name)
        if not match:
            continue
        cpu = int(match.group(1))
        if cpu not in affinity_set:
            continue
        topology = cpu_dir / "topology"
        core_text = _read(topology / "core_id")
        package_text = _read(topology / "physical_package_id", "0")
        if not core_text:
            continue
        key = (int(package_text), int(core_text))
        physical_by_core[key] = min(cpu, physical_by_core.get(key, cpu))
    physical = sorted(physical_by_core.values()) or affinity

    l3_groups: set[tuple[int, ...]] = set()
    for cpu in physical:
        cache_root = cpu_root / f"cpu{cpu}" / "cache"
        for index in cache_root.glob("index*"):
            if _read(index / "level") != "3":
                continue
            shared = set(parse_cpu_list(_read(index / "shared_cpu_list")))
            group = tuple(sorted(shared.intersection(physical)))
            if group:
                l3_groups.add(group)
    cpu_model = "unknown"
    for line in _read(Path("/proc/cpuinfo")).splitlines():
        if line.lower().startswith("model name"):
            cpu_model = line.split(":", 1)[1].strip()
            break
    return {
        "model": cpu_model,
        "logical_cpus": len(affinity),
        "physical_cores": len(physical),
        "affinity": format_cpu_list(affinity),
        "physical_cpu_ids": format_cpu_list(physical),
        "smt_threads_per_core": max(1, len(affinity) // max(1, len(physical))),
        "l3_groups": [format_cpu_list(group) for group in sorted(l3_groups)],
    }


def _memory() -> dict[str, Any]:
    values: dict[str, int] = {}
    for line in _read(Path("/proc/meminfo")).splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        fields = rest.split()
        if fields and fields[0].isdigit():
            values[key] = int(fields[0])
    gib = 1024 * 1024
    return {
        "total_gib": round(values.get("MemTotal", 0) / gib, 2),
        "available_gib": round(values.get("MemAvailable", 0) / gib, 2),
        "swap_total_gib": round(values.get("SwapTotal", 0) / gib, 2),
        "swap_free_gib": round(values.get("SwapFree", 0) / gib, 2),
        "hugepages_total": values.get("HugePages_Total", 0),
    }


def _cgroup() -> dict[str, str]:
    relative = "/"
    for line in _read(Path("/proc/self/cgroup")).splitlines():
        if line.startswith("0::"):
            relative = line.split("::", 1)[1]
            break
    cgroup_root = Path("/sys/fs/cgroup")
    root = cgroup_root / relative.lstrip("/")

    def inherited(name: str, default: str = "unknown") -> str:
        current = root
        while True:
            value = _read(current / name)
            if value:
                return value
            if current == cgroup_root or cgroup_root not in current.parents:
                return default
            current = current.parent

    return {
        "path": str(root),
        "cpu_max": inherited("cpu.max"),
        "memory_max": inherited("memory.max"),
        "cpuset": inherited("cpuset.cpus.effective"),
    }


def _tool(path_or_name: str, version_args: list[str] | None = None) -> dict[str, Any]:
    candidate = Path(path_or_name)
    resolved = str(candidate) if candidate.is_file() else shutil.which(path_or_name)
    if not resolved:
        return {"available": False, "path": None, "version": None}
    args = version_args if version_args is not None else ["--version"]
    return {
        "available": True,
        "path": resolved,
        "version": _first_line([resolved, *args]),
    }


def build_report(root: Path) -> dict[str, Any]:
    cpu = _cpu_topology()
    memory = _memory()
    disk = shutil.disk_usage(root)
    physical = int(cpu["physical_cores"])
    logical = int(cpu["logical_cpus"])
    reserve = min(12, max(4, physical // 8))
    balanced = max(1, physical - reserve)
    memory_bound = min(24, physical)
    budget = max(
        1,
        int(
            min(
                0.76 * float(memory["total_gib"]),
                max(1.0, float(memory["available_gib"]) - 20.0),
            )
        ),
    )

    modules = {
        name: importlib.util.find_spec(name) is not None
        for name in ("flint", "sympy", "pytest", "xdist", "psutil")
    }
    tools = {
        "python": {
            "available": True,
            "path": sys.executable,
            "version": platform.python_version(),
        },
        "rustc": _tool("rustc"),
        "julia": _tool("julia"),
        "wolframscript": _tool("wolframscript"),
        "nvcc": _tool("nvcc"),
        "nvidia_smi": _tool("nvidia-smi"),
        "docker": _tool("docker"),
    }
    gpu = None
    nvidia_smi = tools["nvidia_smi"].get("path")
    if nvidia_smi:
        gpu = _first_line(
            [
                str(nvidia_smi),
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader",
            ]
        )

    warnings: list[str] = []
    if disk.free < 200 * 1024**3:
        warnings.append("workspace disk has less than 200 GiB free")
    if float(memory["swap_total_gib"]) < 16:
        warnings.append("swap is small; treat swap activity as an overcommit failure")
    if not modules["flint"]:
        warnings.append("python-flint is unavailable in the selected interpreter")

    return {
        "schema_version": 1,
        "root": str(root.resolve()),
        "host": {
            "os": platform.platform(),
            "cpu": cpu,
            "memory": memory,
            "cgroup": _cgroup(),
            "load_average": list(os.getloadavg()),
            "disk": {
                "total_gib": round(disk.total / 1024**3, 2),
                "free_gib": round(disk.free / 1024**3, 2),
            },
            "gpu": gpu,
        },
        "python_modules": modules,
        "tools": tools,
        "recommended": {
            "balanced_process_workers": balanced,
            "max_physical_workers": physical,
            "small_task_smt_workers": logical,
            "memory_bound_workers": memory_bound,
            "memory_budget_gib": budget,
            "blas_threads_per_process": 1,
            "l3_worker_groups": cpu["l3_groups"],
        },
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args(argv)
    report = build_report(args.root)
    text = json.dumps(
        report,
        ensure_ascii=False,
        indent=None if args.compact else 2,
        sort_keys=True,
    ) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
