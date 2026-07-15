"""Run and strictly verify the Kira 3.1 massless five-point rank probe.

The output-independent acceptance contract checks stability across two seed
depths; it contains no expected rank or expected master list.  The resulting
certificate is deliberately scoped to the same-D scalar family.  Kira's
unshifted pentagon is *not* silently identified with the shifted-D pentagon in
the canonical integral-basis proposal.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .integral_basis import (
    IntegralBasisSpec,
    build_kira_integralfamilies_config,
    build_kira_kinematics_config,
    build_kira_rank_probe_jobs,
    load_integral_basis_spec,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = REPOSITORY_ROOT / "specs" / "integral_basis_5pt.yaml"
DEFAULT_PROJECT_PATH = REPOSITORY_ROOT / "ibp" / "kira_5pt_rank_probe"
DEFAULT_ARTIFACT_ROOT = REPOSITORY_ROOT / "artifacts"
DEFAULT_KIRA_WRAPPER = Path(
    os.environ.get("AUTOBCJFIND_KIRA_WRAPPER", shutil.which("kira") or "kira")
)
DEFAULT_KIRA_BINARY = Path(
    os.environ.get("AUTOBCJFIND_KIRA_BINARY", str(DEFAULT_KIRA_WRAPPER))
)

FAMILY = "pentagon_adjacent_5pt"
PROBE_INPUTS = (
    "config/integralfamilies.yaml",
    "config/kinematics.yaml",
    "jobs.yaml",
)
SPEC_ARTIFACT_PATH = "ibp/kira_5pt_rank_probe/dag/integral_basis_spec.json"
INPUT_ARTIFACT_PATH = "ibp/kira_5pt_rank_probe/dag/probe_inputs.json"
OUTPUT_ARTIFACT_PATH = "ibp/kira_5pt_rank_probe/dag/probe_outputs.json"
CERTIFICATE_PATH = "certificates/KiraFivePointSameDRankCertificate.json"
MANIFEST_NAME = "kira_5pt_rank_bundle.json"

_PROFILE_ID_RE = re.compile(r"[a-z0-9][a-z0-9_-]*\Z")
_MASTER_RE = re.compile(
    r"(?P<family>[A-Za-z_][A-Za-z0-9_]*)"
    r"\[(?P<indices>[+-]?\d+(?:\s*,\s*[+-]?\d+){4})\]"
    r"\s*#\s*(?P<sector>\d+)\s*\Z"
)
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


class KiraRankProbeError(ValueError):
    """Raised when the probe inputs, run, output, or certificate are invalid."""


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise KiraRankProbeError(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def _read_yaml(path: Path) -> Mapping[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise KiraRankProbeError(f"cannot read YAML {path}: {exc}") from exc
    if not isinstance(value, Mapping):
        raise KiraRankProbeError(f"{path} must contain a YAML mapping")
    return value


def _require_int(value: Any, name: str, *, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise KiraRankProbeError(f"{name} must be an integer >= {minimum}")
    return value


def validate_probe_profiles_mapping(value: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and detach an output-independent seed-stability contract."""

    try:
        payload = json.loads(json.dumps(dict(value), allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise KiraRankProbeError(f"probe profiles must be JSON-like: {exc}") from exc
    if set(payload) != {
        "schema_version",
        "probe_id",
        "family",
        "acceptance",
        "profiles",
    }:
        raise KiraRankProbeError("profiles.yaml has an invalid top-level shape")
    if payload["schema_version"] != 1 or payload["family"] != FAMILY:
        raise KiraRankProbeError("unsupported Kira rank-probe profile schema or family")
    acceptance = payload["acceptance"]
    if not isinstance(acceptance, Mapping) or set(acceptance) != {
        "expected_master_rank",
        "expected_master_list",
        "require_equal_rank_across_profiles",
        "require_equal_master_list_across_profiles",
        "require_multiple_seed_depths",
        "require_multiple_integral_orderings",
    }:
        raise KiraRankProbeError("rank-probe acceptance contract has an invalid shape")
    if acceptance["expected_master_rank"] is not None or acceptance["expected_master_list"] is not None:
        raise KiraRankProbeError("rank-probe acceptance must not prescribe Kira's output")
    if acceptance["require_equal_rank_across_profiles"] is not True:
        raise KiraRankProbeError("rank-probe profiles must require rank stability")
    if acceptance["require_equal_master_list_across_profiles"] is not True:
        raise KiraRankProbeError("same-ordering seed profiles must require master-list stability")
    if acceptance["require_multiple_seed_depths"] is not True:
        raise KiraRankProbeError("rank-probe acceptance must require multiple seed depths")
    if acceptance["require_multiple_integral_orderings"] is not True:
        raise KiraRankProbeError("rank-probe acceptance must require multiple integral orderings")

    raw_profiles = payload["profiles"]
    if not isinstance(raw_profiles, list) or len(raw_profiles) < 2:
        raise KiraRankProbeError("at least two seed profiles are required")
    seen: set[str] = set()
    profiles: list[dict[str, Any]] = []
    for position, raw in enumerate(raw_profiles):
        if not isinstance(raw, Mapping) or set(raw) != {
            "profile_id",
            "r",
            "s",
            "d",
            "integral_ordering",
            "parallel_workers",
        }:
            raise KiraRankProbeError(f"profiles[{position}] has an invalid shape")
        profile_id = raw["profile_id"]
        if not isinstance(profile_id, str) or _PROFILE_ID_RE.fullmatch(profile_id) is None:
            raise KiraRankProbeError(f"profiles[{position}].profile_id is invalid")
        if profile_id in seen:
            raise KiraRankProbeError(f"duplicate profile_id: {profile_id}")
        seen.add(profile_id)
        profile = {
            "profile_id": profile_id,
            "r": _require_int(raw["r"], f"{profile_id}.r", minimum=5),
            "s": _require_int(raw["s"], f"{profile_id}.s", minimum=0),
            "d": _require_int(raw["d"], f"{profile_id}.d", minimum=0),
            "integral_ordering": _require_int(
                raw["integral_ordering"], f"{profile_id}.integral_ordering", minimum=1
            ),
            "parallel_workers": _require_int(
                raw["parallel_workers"], f"{profile_id}.parallel_workers", minimum=1
            ),
        }
        if profile["integral_ordering"] > 8:
            raise KiraRankProbeError("Kira integral_ordering must be between 1 and 8")
        profiles.append(profile)
    if len({(profile["r"], profile["s"], profile["d"]) for profile in profiles}) < 2:
        raise KiraRankProbeError("rank probe requires at least two distinct seed depths")
    if len({profile["integral_ordering"] for profile in profiles}) < 2:
        raise KiraRankProbeError("rank probe requires at least two distinct Kira integral orderings")
    payload["acceptance"] = dict(acceptance)
    payload["profiles"] = profiles
    return payload


def load_probe_profiles(path: str | Path) -> dict[str, Any]:
    """Load the output-independent seed-stability contract."""

    return validate_probe_profiles_mapping(_read_yaml(Path(path)))


def parse_kira_masters(text: str, *, family: str = FAMILY) -> list[dict[str, Any]]:
    """Parse Kira's text master list and validate sector comments exactly."""

    if not isinstance(text, str):
        raise KiraRankProbeError("Kira masters content must be text")
    masters: list[dict[str, Any]] = []
    seen_indices: set[tuple[int, ...]] = set()
    seen_sectors: set[int] = set()
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        match = _MASTER_RE.fullmatch(line)
        if match is None:
            raise KiraRankProbeError(f"malformed Kira master line {line_number}: {raw_line!r}")
        if match.group("family") != family:
            raise KiraRankProbeError(
                f"Kira master line {line_number} uses unexpected family {match.group('family')!r}"
            )
        indices = tuple(int(item.strip()) for item in match.group("indices").split(","))
        sector = int(match.group("sector"))
        derived_sector = sum(1 << index for index, power in enumerate(indices) if power > 0)
        if sector != derived_sector:
            raise KiraRankProbeError(
                f"Kira master line {line_number} sector {sector} disagrees with indices ({derived_sector})"
            )
        if sector <= 0:
            raise KiraRankProbeError(f"Kira master line {line_number} has no positive denominator")
        if indices in seen_indices:
            raise KiraRankProbeError(f"duplicate Kira master indices on line {line_number}")
        if sector in seen_sectors:
            raise KiraRankProbeError(f"multiple scalar masters in sector {sector} are outside this probe schema")
        seen_indices.add(indices)
        seen_sectors.add(sector)
        masters.append(
            {
                "family": family,
                "indices": list(indices),
                "sector": sector,
                "positive_propagator_count": sum(power > 0 for power in indices),
            }
        )
    if not masters:
        raise KiraRankProbeError("Kira masters file is empty")
    return masters


def _parse_log_counts(text: str) -> dict[str, int]:
    patterns = {
        "reported_master_count": r"Number of master integrals:\s*(\d+)",
        "nontrivial_sector_count": r"Non trivial sectors in total:\s*(\d+)",
        "trivial_sector_count": r"Trivial sectors in total:\s*(\d+)",
        "mandatory_integral_count": r"length of mandatory list:\s*(\d+)",
    }
    result: dict[str, int] = {}
    for key, pattern in patterns.items():
        matches = re.findall(pattern, text)
        if not matches:
            raise KiraRankProbeError(f"Kira log is missing {key}")
        if len(set(matches)) != 1:
            raise KiraRankProbeError(f"Kira log contains inconsistent values for {key}")
        result[key] = int(matches[-1])
    return result


def _validate_source_project(spec: IntegralBasisSpec, project_path: Path, profiles: Mapping[str, Any]) -> None:
    expected = {
        "config/integralfamilies.yaml": build_kira_integralfamilies_config(spec),
        "config/kinematics.yaml": build_kira_kinematics_config(spec),
        "jobs.yaml": build_kira_rank_probe_jobs(spec, **{
            key: profiles["profiles"][0][key] for key in ("r", "s", "d")
        }),
    }
    for relative, value in expected.items():
        observed = _read_yaml(project_path / relative)
        if observed != value:
            raise KiraRankProbeError(f"checked-in Kira input {relative} differs from the pure adapter")


def _write_yaml(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(dict(value), sort_keys=False), encoding="utf-8")


def _run_one_profile(
    *,
    spec: IntegralBasisSpec,
    project_path: Path,
    artifact_root: Path,
    profile: Mapping[str, Any],
    kira_wrapper: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    profile_id = str(profile["profile_id"])
    run_root = artifact_root / "ibp" / "kira_5pt_rank_probe" / "runs" / profile_id
    if run_root.exists():
        shutil.rmtree(run_root)
    (run_root / "config").mkdir(parents=True)
    shutil.copyfile(project_path / "config" / "integralfamilies.yaml", run_root / "config" / "integralfamilies.yaml")
    shutil.copyfile(project_path / "config" / "kinematics.yaml", run_root / "config" / "kinematics.yaml")
    jobs = build_kira_rank_probe_jobs(
        spec,
        r=int(profile["r"]),
        s=int(profile["s"]),
        d=int(profile["d"]),
    )
    _write_yaml(run_root / "jobs.yaml", jobs)

    command = [
        str(kira_wrapper),
        f"--parallel={profile['parallel_workers']}",
        f"--integral_ordering={profile['integral_ordering']}",
        "jobs.yaml",
    ]
    completed = subprocess.run(
        command,
        cwd=run_root,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    (run_root / "stdout.log").write_text(completed.stdout, encoding="utf-8")
    if completed.returncode != 0:
        raise KiraRankProbeError(
            f"Kira profile {profile_id} failed with exit code {completed.returncode}; "
            f"see {run_root / 'stdout.log'}"
        )

    masters_path = run_root / "results" / FAMILY / "masters"
    kira_log_path = run_root / "kira.log"
    try:
        masters_text = masters_path.read_text(encoding="utf-8")
        kira_log = kira_log_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise KiraRankProbeError(f"Kira profile {profile_id} did not produce readable output: {exc}") from exc
    masters = parse_kira_masters(masters_text)
    log_counts = _parse_log_counts(kira_log)
    if log_counts["reported_master_count"] != len(masters):
        raise KiraRankProbeError(f"Kira profile {profile_id} log/master-file count mismatch")

    relative_run = run_root.relative_to(artifact_root).as_posix()
    input_files = {
        relative: _sha256_file(run_root / relative)
        for relative in PROBE_INPUTS
    }
    input_record = {
        "profile_id": profile_id,
        "profile": dict(profile),
        "command": command,
        "input_files_sha256": input_files,
        "input_bundle_sha256": canonical_json_hash(input_files),
        "run_root": relative_run,
    }
    output_files = {
        "masters": _sha256_file(masters_path),
        "kira_log": _sha256_file(kira_log_path),
        "stdout_log": _sha256_file(run_root / "stdout.log"),
    }
    output_record = {
        "profile_id": profile_id,
        "run_root": relative_run,
        "exit_code": completed.returncode,
        "masters_path": f"{relative_run}/results/{FAMILY}/masters",
        "kira_log_path": f"{relative_run}/kira.log",
        "stdout_log_path": f"{relative_run}/stdout.log",
        "output_files_sha256": output_files,
        "output_bundle_sha256": canonical_json_hash(output_files),
        "log_counts": log_counts,
        "master_rank": len(masters),
        "masters": masters,
    }
    return input_record, output_record


def _topology_name(positive_count: int) -> str:
    return {5: "pentagon", 4: "box", 3: "triangle", 2: "bubble", 1: "tadpole"}.get(
        positive_count, f"positive_count_{positive_count}"
    )


def derive_rank_certificate(
    spec: IntegralBasisSpec,
    profiles_payload: Mapping[str, Any],
    input_runs: Sequence[Mapping[str, Any]],
    output_runs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Derive the scoped certificate without assuming a numerical rank."""

    profile_ids = [profile["profile_id"] for profile in profiles_payload["profiles"]]
    if [record.get("profile_id") for record in input_runs] != profile_ids:
        raise KiraRankProbeError("input-run order does not match profiles.yaml")
    if [record.get("profile_id") for record in output_runs] != profile_ids:
        raise KiraRankProbeError("output-run order does not match profiles.yaml")
    ranks = [record.get("master_rank") for record in output_runs]
    if any(isinstance(rank, bool) or not isinstance(rank, int) or rank <= 0 for rank in ranks):
        raise KiraRankProbeError("output master ranks must be positive integers")
    if len(set(ranks)) != 1:
        raise KiraRankProbeError(f"Kira same-D rank is not stable across seed profiles: {ranks}")
    master_lists = [record.get("masters") for record in output_runs]
    if any(not isinstance(masters, list) for masters in master_lists):
        raise KiraRankProbeError("output runs must contain parsed master lists")
    canonical_lists = [canonical_json_hash(masters) for masters in master_lists]
    if len(set(canonical_lists)) != 1:
        raise KiraRankProbeError("Kira master list is not stable across the declared profiles")

    masters = master_lists[0]
    topology_counts: dict[str, int] = {}
    observed_indices: set[tuple[int, ...]] = set()
    for master in masters:
        indices = tuple(master["indices"])
        observed_indices.add(indices)
        topology = _topology_name(master["positive_propagator_count"])
        topology_counts[topology] = topology_counts.get(topology, 0) + 1

    same_d_candidates: dict[tuple[int, ...], str] = {}
    shifted_candidates: list[str] = []
    for master in spec["candidate_masters"]["masters"]:
        if master["shifted"]:
            shifted_candidates.append(master["id"])
        else:
            same_d_candidates[tuple(master["powers"])] = master["id"]
    matched_ids = [same_d_candidates[key] for key in same_d_candidates if key in observed_indices]
    not_selected_ids = [same_d_candidates[key] for key in same_d_candidates if key not in observed_indices]
    extra_indices = [list(key) for key in sorted(observed_indices - set(same_d_candidates))]
    unshifted_pentagon = (1, 1, 1, 1, 1) in observed_indices

    profile_evidence = []
    for input_record, output_record in zip(input_runs, output_runs):
        profile_evidence.append(
            {
                "profile_id": input_record["profile_id"],
                "seed_limits": {
                    key: input_record["profile"][key] for key in ("r", "s", "d")
                },
                "integral_ordering": input_record["profile"]["integral_ordering"],
                "parallel_workers": input_record["profile"]["parallel_workers"],
                "command": input_record["command"],
                "input_bundle_sha256": input_record["input_bundle_sha256"],
                "master_output_sha256": output_record["output_files_sha256"]["masters"],
                "master_rank": output_record["master_rank"],
                "master_list_sha256": canonical_json_hash(output_record["masters"]),
            }
        )

    seed_depths = {(profile["r"], profile["s"], profile["d"]) for profile in profiles_payload["profiles"]}
    integral_orderings = {profile["integral_ordering"] for profile in profiles_payload["profiles"]}
    return {
        "schema_version": 1,
        "certificate_id": "KiraFivePointSameDRankCertificate-v1",
        "status": "SAME_D_SCALAR_RANK_PROBE_SEED_AND_ORDERING_STABLE",
        "scope": {
            "family": FAMILY,
            "dimension": "D_loop",
            "integral_class": "scalar five-denominator family and recursive subsectors",
            "backend": "Kira 3.1 run_initiate master discovery",
        },
        "acceptance_contract": {
            "expected_master_rank": None,
            "expected_master_list": None,
            "rank_stability_required": True,
            "master_list_stability_required": True,
            "multiple_seed_depths_required": True,
            "multiple_integral_orderings_required": True,
        },
        "profile_evidence": profile_evidence,
        "same_D_scalar_master_rank": ranks[0],
        "same_D_scalar_masters": masters,
        "topology_master_counts": dict(sorted(topology_counts.items())),
        "candidate_comparison": {
            "candidate_total_count": len(spec.candidate_master_ids),
            "candidate_same_D_count": len(same_d_candidates),
            "observed_same_D_rank": ranks[0],
            "matched_same_D_candidate_ids": matched_ids,
            "same_D_candidate_ids_not_selected_as_kira_masters": not_selected_ids,
            "kira_master_indices_not_in_same_D_candidate_list": extra_indices,
            "shifted_D_candidate_ids_excluded_from_same_D_comparison": shifted_candidates,
            "relation_boundary": (
                "candidate_total and observed_same_D_rank are not ranks in the same declared basis: "
                "the candidate uses a shifted-D pentagon, while this Kira probe uses an unshifted "
                "same-D pentagon"
            ),
            "not_selected_triangle_interpretation": (
                "not selected as a Kira master in this IBP basis; this is not a claim that the "
                "triangle integral vanishes"
            ),
            "explicit_triangle_reduction_relations_computed": False,
        },
        "dimension_shift_boundary": {
            "same_D_unshifted_pentagon_present": unshifted_pentagon,
            "shifted_D_pentagon_tested_by_this_probe": False,
            "dimension_shift_recurrence_certified": False,
            "unshifted_to_shifted_pentagon_replacement_certified": False,
            "canonical_shifted_basis_promoted": False,
        },
        "reduction_boundary": {
            "triangular_reduction_run": False,
            "back_substitution_run": False,
            "explicit_reduction_coefficients_published": False,
            "overcomplete_to_canonical_map_status": "BLOCKED_PENDING_DIMENSION_SHIFT_AND_REDUCTION",
        },
        "independent_confirmation_boundary": {
            "multiple_seed_depths_run": len(seed_depths) > 1,
            "multiple_integral_orderings_run": len(integral_orderings) > 1,
            "independent_IBP_reducer_run": False,
            "requirements_before_canonical_basis_promotion": [
                "dimension recurrence relating the same-D unshifted pentagon to the declared shifted-D basis",
                "explicit reduction coefficients for non-master candidate sectors",
                "an independent IBP reducer cross-check for backend independence",
            ],
        },
    }


def _binary_provenance(kira_wrapper: Path, kira_binary: Path) -> dict[str, Any]:
    if not kira_wrapper.is_file() or not kira_binary.is_file():
        raise KiraRankProbeError("the pinned Kira wrapper or backend binary is missing")
    version = subprocess.run(
        [str(kira_wrapper), "--version"],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
    ).stdout.strip()
    if "Kira version: 3.1" not in version:
        raise KiraRankProbeError(f"unexpected Kira version output: {version!r}")
    return {
        "wrapper_path": str(kira_wrapper),
        "wrapper_sha256": _sha256_file(kira_wrapper),
        "binary_path": str(kira_binary),
        "binary_sha256": _sha256_file(kira_binary),
        "version_output": version,
    }


def run_kira_rank_probe(
    *,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    project_path: str | Path = DEFAULT_PROJECT_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    kira_wrapper: str | Path = DEFAULT_KIRA_WRAPPER,
    kira_binary: str | Path = DEFAULT_KIRA_BINARY,
) -> dict[str, Any]:
    """Run all seed profiles and write a content-addressed certificate bundle."""

    spec = load_integral_basis_spec(spec_path)
    project = Path(project_path).resolve()
    root = Path(artifact_root).resolve()
    profiles_path = project / "profiles.yaml"
    profiles = load_probe_profiles(profiles_path)
    _validate_source_project(spec, project, profiles)
    backend = _binary_provenance(Path(kira_wrapper).resolve(), Path(kira_binary).resolve())
    pinned_hash = spec["ibp_backend"]["primary"]["binary_sha256"]
    if backend["binary_sha256"] != pinned_hash:
        raise KiraRankProbeError("live Kira backend binary hash differs from the integral-basis spec")

    input_runs: list[dict[str, Any]] = []
    output_runs: list[dict[str, Any]] = []
    for profile in profiles["profiles"]:
        input_record, output_record = _run_one_profile(
            spec=spec,
            project_path=project,
            artifact_root=root,
            profile=profile,
            kira_wrapper=Path(kira_wrapper).resolve(),
        )
        input_runs.append(input_record)
        output_runs.append(output_record)

    certificate_payload = derive_rank_certificate(spec, profiles, input_runs, output_runs)
    spec_artifact = make_artifact(
        artifact_type="IntegralBasisSpec",
        spec_hash=spec.stable_hash,
        payload={"integral_basis_spec": spec.to_dict()},
    )
    input_artifact = make_artifact(
        artifact_type="KiraFivePointRankProbeInputs",
        spec_hash=spec.stable_hash,
        payload={
            "probe_profiles": profiles,
            "backend": backend,
            "runs": input_runs,
        },
        upstream_hashes=[spec_artifact["content_hash"]],
    )
    output_artifact = make_artifact(
        artifact_type="KiraFivePointRankProbeOutputs",
        spec_hash=spec.stable_hash,
        payload={"runs": output_runs},
        upstream_hashes=[input_artifact["content_hash"]],
    )
    certificate = make_artifact(
        artifact_type="KiraFivePointSameDRankCertificate",
        spec_hash=spec.stable_hash,
        payload=certificate_payload,
        upstream_hashes=[output_artifact["content_hash"]],
    )
    artifacts = {
        SPEC_ARTIFACT_PATH: spec_artifact,
        INPUT_ARTIFACT_PATH: input_artifact,
        OUTPUT_ARTIFACT_PATH: output_artifact,
        CERTIFICATE_PATH: certificate,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=spec.stable_hash,
        root_hashes=[certificate["content_hash"]],
        metadata={"runner": "autobcj_minireplay.kira_rank_probe"},
    )
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    manifest_path = write_artifact(root / MANIFEST_NAME, manifest)
    verified = verify_kira_rank_probe_bundle(manifest_path)
    return {
        "manifest_path": str(manifest_path),
        "manifest_hash": manifest["content_hash"],
        **verified,
    }


def _resolve_raw_file(root: Path, relative: Any) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise KiraRankProbeError("raw output path must be a POSIX relative path")
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != relative:
        raise KiraRankProbeError(f"unsafe raw output path: {relative!r}")
    resolved_root = root.resolve()
    try:
        candidate = (root / pure).resolve(strict=True)
    except OSError as exc:
        raise KiraRankProbeError(f"missing raw probe file {relative}: {exc}") from exc
    if not candidate.is_relative_to(resolved_root):
        raise KiraRankProbeError(f"raw probe path escapes artifact root: {relative!r}")
    return candidate


def verify_kira_rank_probe_bundle(
    manifest_path: str | Path = DEFAULT_ARTIFACT_ROOT / MANIFEST_NAME,
    *,
    check_runtime: bool = True,
) -> dict[str, Any]:
    """Strictly verify DAG hashes, raw files, parsed masters, and semantics."""

    manifest = Path(manifest_path).resolve()
    root = manifest.parent
    graph = verify_bundle_manifest(manifest, bundle_root=root)
    spec_artifact = read_artifact(root / SPEC_ARTIFACT_PATH)
    input_artifact = read_artifact(root / INPUT_ARTIFACT_PATH)
    output_artifact = read_artifact(root / OUTPUT_ARTIFACT_PATH)
    certificate = read_artifact(root / CERTIFICATE_PATH)
    expected_types = (
        (spec_artifact, "IntegralBasisSpec"),
        (input_artifact, "KiraFivePointRankProbeInputs"),
        (output_artifact, "KiraFivePointRankProbeOutputs"),
        (certificate, "KiraFivePointSameDRankCertificate"),
    )
    for artifact, expected in expected_types:
        if artifact["artifact_type"] != expected:
            raise KiraRankProbeError(f"expected artifact type {expected}, found {artifact['artifact_type']}")

    spec_payload = spec_artifact["payload"]
    if set(spec_payload) != {"integral_basis_spec"}:
        raise KiraRankProbeError("integral-basis artifact payload has an invalid shape")
    spec = IntegralBasisSpec.from_mapping(spec_payload["integral_basis_spec"])
    if spec.stable_hash != spec_artifact["spec_hash"] or spec.stable_hash != certificate["spec_hash"]:
        raise KiraRankProbeError("integral-basis spec hash differs across the bundle")
    if input_artifact["upstream_hashes"] != [spec_artifact["content_hash"]]:
        raise KiraRankProbeError("probe input artifact has an invalid dependency")
    if output_artifact["upstream_hashes"] != [input_artifact["content_hash"]]:
        raise KiraRankProbeError("probe output artifact has an invalid dependency")
    if certificate["upstream_hashes"] != [output_artifact["content_hash"]]:
        raise KiraRankProbeError("rank certificate has an invalid dependency")

    input_payload = input_artifact["payload"]
    if set(input_payload) != {"probe_profiles", "backend", "runs"}:
        raise KiraRankProbeError("probe input artifact payload has an invalid shape")
    profiles = input_payload["probe_profiles"]
    validated_profiles = validate_probe_profiles_mapping(profiles)
    if validated_profiles != profiles:
        raise KiraRankProbeError("embedded probe profiles are not canonical")
    backend = input_payload["backend"]
    if not isinstance(backend, Mapping):
        raise KiraRankProbeError("probe backend provenance must be a mapping")
    for hash_key in ("wrapper_sha256", "binary_sha256"):
        if not isinstance(backend.get(hash_key), str) or _SHA256_RE.fullmatch(backend[hash_key]) is None:
            raise KiraRankProbeError(f"backend {hash_key} is invalid")
    if backend.get("binary_sha256") != spec["ibp_backend"]["primary"]["binary_sha256"]:
        raise KiraRankProbeError("certified Kira binary hash differs from the integral-basis spec")
    if "Kira version: 3.1" not in str(backend.get("version_output")):
        raise KiraRankProbeError("certified Kira version is not 3.1")
    if check_runtime:
        live = _binary_provenance(Path(backend["wrapper_path"]), Path(backend["binary_path"]))
        if live != backend:
            raise KiraRankProbeError("live Kira runtime differs from certified provenance")

    input_runs = input_payload["runs"]
    output_runs = output_artifact["payload"].get("runs")
    if not isinstance(input_runs, list) or not isinstance(output_runs, list):
        raise KiraRankProbeError("probe input/output runs must be arrays")
    if len(input_runs) != len(profiles["profiles"]) or len(output_runs) != len(input_runs):
        raise KiraRankProbeError("probe profile/input/output run counts disagree")

    for profile, input_record, output_record in zip(profiles["profiles"], input_runs, output_runs):
        profile_id = profile["profile_id"]
        if input_record.get("profile_id") != profile_id or output_record.get("profile_id") != profile_id:
            raise KiraRankProbeError("probe profile identifiers disagree")
        if input_record.get("profile") != profile:
            raise KiraRankProbeError(f"embedded run profile differs for {profile_id}")
        run_root = input_record.get("run_root")
        if output_record.get("run_root") != run_root:
            raise KiraRankProbeError(f"input/output run roots disagree for {profile_id}")
        expected_command = [
            backend["wrapper_path"],
            f"--parallel={profile['parallel_workers']}",
            f"--integral_ordering={profile['integral_ordering']}",
            "jobs.yaml",
        ]
        if input_record.get("command") != expected_command:
            raise KiraRankProbeError(f"recorded command differs from the profile for {profile_id}")

        expected_inputs = {
            "config/integralfamilies.yaml": build_kira_integralfamilies_config(spec),
            "config/kinematics.yaml": build_kira_kinematics_config(spec),
            "jobs.yaml": build_kira_rank_probe_jobs(
                spec, r=profile["r"], s=profile["s"], d=profile["d"]
            ),
        }
        recorded_hashes = input_record.get("input_files_sha256")
        if not isinstance(recorded_hashes, Mapping) or set(recorded_hashes) != set(PROBE_INPUTS):
            raise KiraRankProbeError(f"input hashes have an invalid shape for {profile_id}")
        for relative, expected_yaml in expected_inputs.items():
            raw_path = _resolve_raw_file(root, f"{run_root}/{relative}")
            if _sha256_file(raw_path) != recorded_hashes[relative]:
                raise KiraRankProbeError(f"raw Kira input hash mismatch for {profile_id}/{relative}")
            if _read_yaml(raw_path) != expected_yaml:
                raise KiraRankProbeError(f"raw Kira input semantics mismatch for {profile_id}/{relative}")
        if input_record.get("input_bundle_sha256") != canonical_json_hash(dict(recorded_hashes)):
            raise KiraRankProbeError(f"input bundle hash mismatch for {profile_id}")

        masters_path = _resolve_raw_file(root, output_record.get("masters_path"))
        kira_log_path = _resolve_raw_file(root, output_record.get("kira_log_path"))
        stdout_path = _resolve_raw_file(root, output_record.get("stdout_log_path"))
        output_hashes = output_record.get("output_files_sha256")
        if not isinstance(output_hashes, Mapping) or set(output_hashes) != {"masters", "kira_log", "stdout_log"}:
            raise KiraRankProbeError(f"output hashes have an invalid shape for {profile_id}")
        live_output_hashes = {
            "masters": _sha256_file(masters_path),
            "kira_log": _sha256_file(kira_log_path),
            "stdout_log": _sha256_file(stdout_path),
        }
        if dict(output_hashes) != live_output_hashes:
            raise KiraRankProbeError(f"raw Kira output hash mismatch for {profile_id}")
        if output_record.get("output_bundle_sha256") != canonical_json_hash(live_output_hashes):
            raise KiraRankProbeError(f"output bundle hash mismatch for {profile_id}")
        parsed = parse_kira_masters(masters_path.read_text(encoding="utf-8"))
        log_counts = _parse_log_counts(kira_log_path.read_text(encoding="utf-8"))
        if output_record.get("masters") != parsed:
            raise KiraRankProbeError(f"parsed master payload mismatch for {profile_id}")
        if output_record.get("master_rank") != len(parsed):
            raise KiraRankProbeError(f"master rank mismatch for {profile_id}")
        if output_record.get("log_counts") != log_counts or log_counts["reported_master_count"] != len(parsed):
            raise KiraRankProbeError(f"Kira log counts mismatch for {profile_id}")
        if output_record.get("exit_code") != 0:
            raise KiraRankProbeError(f"certified Kira run {profile_id} did not exit successfully")

    derived = derive_rank_certificate(spec, profiles, input_runs, output_runs)
    if certificate["payload"] != derived:
        raise KiraRankProbeError("rank certificate payload differs from the raw-derived result")
    return {
        "artifact_count": graph.artifact_count,
        "manifest_hash": graph.manifest_hash,
        "certificate_hash": certificate["content_hash"],
        "status": derived["status"],
        "same_D_scalar_master_rank": derived["same_D_scalar_master_rank"],
        "shifted_D_basis_certified": derived["dimension_shift_boundary"]["canonical_shifted_basis_promoted"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="verify existing outputs without running Kira")
    parser.add_argument("--artifact-root", type=Path, default=DEFAULT_ARTIFACT_ROOT)
    args = parser.parse_args(argv)
    if args.verify_only:
        result = verify_kira_rank_probe_bundle(args.artifact_root / MANIFEST_NAME)
    else:
        result = run_kira_rank_probe(artifact_root=args.artifact_root)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    "KiraRankProbeError",
    "derive_rank_certificate",
    "load_probe_profiles",
    "main",
    "parse_kira_masters",
    "run_kira_rank_probe",
    "validate_probe_profiles_mapping",
    "verify_kira_rank_probe_bundle",
]
