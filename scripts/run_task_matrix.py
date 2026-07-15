#!/usr/bin/env python3
"""Run independent local commands with bounded process and thread parallelism."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import queue
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from perf_doctor import format_cpu_list, parse_cpu_list


THREAD_LIMIT_ENV = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _cpu_groups(cpu_set: str, cpus_per_task: int) -> list[list[int]]:
    cpus = parse_cpu_list(cpu_set)
    if cpus_per_task < 1:
        raise ValueError("cpus_per_task must be positive")
    return [
        cpus[index : index + cpus_per_task]
        for index in range(0, len(cpus), cpus_per_task)
        if len(cpus[index : index + cpus_per_task]) == cpus_per_task
    ]


def run_matrix(
    manifest: dict[str, Any],
    config: dict[str, Any],
    profile_name: str,
    root: Path,
    log_dir: Path,
    workers_override: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    profiles = config.get("profiles", {})
    if profile_name not in profiles:
        raise ValueError(f"unknown performance profile: {profile_name}")
    profile = profiles[profile_name]
    tasks = manifest.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("manifest.tasks must be a non-empty list")
    task_ids = [str(task.get("id", "")) for task in tasks]
    if any(not task_id for task_id in task_ids) or len(set(task_ids)) != len(task_ids):
        raise ValueError("task ids must be non-empty and unique")
    if any(re.fullmatch(r"[A-Za-z0-9_.-]+", task_id) is None for task_id in task_ids):
        raise ValueError("task ids may contain only letters, digits, dot, underscore, and dash")

    groups = _cpu_groups(str(profile["cpu_set"]), int(profile.get("cpus_per_task", 1)))
    requested_workers = int(workers_override or profile["workers"])
    workers = min(requested_workers, len(groups), len(tasks))
    if workers < 1:
        raise ValueError("no CPU groups available")
    available_groups: queue.Queue[list[int]] = queue.Queue()
    for group in groups[:workers]:
        available_groups.put(group)
    taskset = shutil.which("taskset") if profile.get("pin", True) else None
    if not dry_run:
        log_dir.mkdir(parents=True, exist_ok=True)

    def execute(index_and_task: tuple[int, dict[str, Any]]) -> dict[str, Any]:
        index, task = index_and_task
        argv = task.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
            raise ValueError(f"task {task_ids[index]} has invalid argv")
        cpu_group = available_groups.get()
        try:
            command = list(argv)
            if taskset:
                command = [taskset, "-c", format_cpu_list(cpu_group), *command]
            cwd_value = Path(task.get("cwd", "."))
            cwd = cwd_value if cwd_value.is_absolute() else root / cwd_value
            env = os.environ.copy()
            env.update(THREAD_LIMIT_ENV)
            env.update({str(k): str(v) for k, v in profile.get("env", {}).items()})
            env.update({str(k): str(v) for k, v in task.get("env", {}).items()})
            log_path = log_dir / f"{task_ids[index]}.log"
            if dry_run:
                return {
                    "id": task_ids[index],
                    "index": index,
                    "argv": command,
                    "cwd": str(cwd),
                    "cpu_set": format_cpu_list(cpu_group),
                    "returncode": None,
                    "elapsed_seconds": 0.0,
                    "log": str(log_path),
                }
            started = time.monotonic()
            with log_path.open("w", encoding="utf-8") as log:
                completed = subprocess.run(
                    command,
                    cwd=cwd,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=False,
                    text=True,
                )
            return {
                "id": task_ids[index],
                "index": index,
                "argv": command,
                "cwd": str(cwd),
                "cpu_set": format_cpu_list(cpu_group),
                "returncode": completed.returncode,
                "elapsed_seconds": round(time.monotonic() - started, 6),
                "log": str(log_path),
            }
        finally:
            available_groups.put(cpu_group)

    started = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(execute, enumerate(tasks)))
    results.sort(key=lambda result: result["index"])
    return {
        "schema_version": 1,
        "profile": profile_name,
        "workers": workers,
        "dry_run": dry_run,
        "elapsed_seconds": round(time.monotonic() - started, 6),
        "all_passed": all(result["returncode"] in (None, 0) for result in results),
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--config", type=Path, default=Path("config/local_performance.json"))
    parser.add_argument("--profile", default="balanced")
    parser.add_argument("--workers", type=int)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--log-dir", type=Path, default=Path("artifacts/performance/logs"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    result = run_matrix(
        _load_json(args.manifest),
        _load_json(args.config),
        args.profile,
        args.root.resolve(),
        args.log_dir,
        args.workers,
        args.dry_run,
    )
    text = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0 if result["all_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
