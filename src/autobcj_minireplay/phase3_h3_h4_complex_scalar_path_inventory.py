"""Answer-blind ten-path complex scalar inventory for the Phase-3 H3/H4 gate.

The layer is intentionally independent of every H3/H4 Laurent-coefficient
producer.  It rebuilds five complex-generic and five physical ``+i0`` paths
from registered, content-addressed kinematic artifacts and evaluates only the
five one-mass boxes and five massless bubbles.  No amplitude target, numerator,
MI coefficient vector, shifted pentagon, or formal artifact is read or written.
"""

from __future__ import annotations

import ast
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
import multiprocessing
from pathlib import Path
import re
import shutil
import time
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash, read_artifact
from . import complex_scalar_laurent as scalar


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/phase3_h3_h4_complex_scalar_path_inventory_5pt.yaml"

STAGE_ID = "5pt-phase3-h3-h4-complex-scalar-path-inventory-v1"
VERIFIED_STATUS = "PHASE3_H3_H4_COMPLEX_SCALAR_PATH_INVENTORY_VERIFIED"
DIAGNOSTIC_STATUS = "PHASE3_H3_H4_COMPLEX_SCALAR_PATH_INVENTORY_DIAGNOSTIC"
READY_STATUS = "PHASE3_H3_H4_COMPLEX_SCALAR_PATH_INVENTORY_READY_NOT_EXECUTED"

INVARIANT_ORDER = ("s12", "s23", "s34", "s45", "s51")
UNIQUE_POINT_IDS = tuple(f"complex_generic_{index}" for index in range(5)) + tuple(
    f"physical_2to3_request_{index}" for index in range(5)
)
PARITY_ALIASES = (
    ("complex_generic_0_parity_conjugate", "complex_generic_0"),
    ("complex_generic_1_parity_conjugate", "complex_generic_1"),
)
LEDGER_POINT_IDS = (
    "complex_generic_0",
    "complex_generic_1",
    "complex_generic_2",
    "complex_generic_3",
    "complex_generic_4",
    "complex_generic_0_parity_conjugate",
    "complex_generic_1_parity_conjugate",
    "physical_2to3_request_0",
    "physical_2to3_request_1",
    "physical_2to3_request_2",
    "physical_2to3_request_3",
    "physical_2to3_request_4",
)
MASTER_ORDER = (
    "B4_hat1",
    "B4_hat2",
    "B4_hat3",
    "B4_hat4",
    "B4_hat5",
    "U2_13",
    "U2_24",
    "U2_35",
    "U2_14",
    "U2_25",
)
BOX_KINEMATICS = {
    "B4_hat1": ("s23", "s34", "s51"),
    "B4_hat2": ("s34", "s45", "s12"),
    "B4_hat3": ("s45", "s51", "s23"),
    "B4_hat4": ("s51", "s12", "s34"),
    "B4_hat5": ("s12", "s23", "s45"),
}
BUBBLE_KINEMATICS = {
    "U2_13": "s12",
    "U2_24": "s23",
    "U2_35": "s34",
    "U2_14": "s45",
    "U2_25": "s51",
}

_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")


class ComplexScalarPathInventoryError(RuntimeError):
    """Raised when an input pin, path gate, backend, or scope contract changes."""


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        value = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ComplexScalarPathInventoryError(f"cannot load StageSpec: {exc}") from exc
    if not isinstance(value, Mapping):
        raise ComplexScalarPathInventoryError("StageSpec must be a mapping")
    return json.loads(canonical_json_bytes(dict(value)).decode("utf-8"))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("source_pins", None)
    return canonical_json_hash(scientific)


def source_pin_records(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "source_kind": kind,
            "path": spec["source_pins"][f"{kind}_path"],
            "sha256": spec["source_pins"][f"{kind}_sha256"],
        }
        for kind in ("module", "cli", "test", "documentation")
    ]


def _literal_assignment(path: Path, name: str) -> Any:
    """Read a stable constant without importing the source module."""

    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise ComplexScalarPathInventoryError(f"cannot parse pinned source {path}: {exc}") from exc
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            try:
                return ast.literal_eval(node.value)
            except (ValueError, TypeError) as exc:
                raise ComplexScalarPathInventoryError(
                    f"{path}:{name} is no longer a literal"
                ) from exc
    raise ComplexScalarPathInventoryError(f"{path} does not define {name}")


def _validate_mapping_sources(spec: Mapping[str, Any]) -> None:
    mapping = spec["master_kinematics_contract"]
    expected = {
        "master_order": list(MASTER_ORDER),
        "box_kinematics": {key: list(value) for key, value in BOX_KINEMATICS.items()},
        "bubble_kinematics": dict(BUBBLE_KINEMATICS),
        "shifted_pentagon_included": False,
    }
    if mapping != expected:
        raise ComplexScalarPathInventoryError("frozen master/kinematics mapping changed")

    upstream = spec["upstream_pins"]
    basis_path = ROOT / upstream["integral_basis_spec_path"]
    stable_path = ROOT / upstream["stable_pole_gate_source_path"]
    for path, digest, label in (
        (basis_path, upstream["integral_basis_spec_sha256"], "IntegralBasisSpec"),
        (stable_path, upstream["stable_pole_gate_source_sha256"], "stable pole gate"),
    ):
        if not path.is_file() or _sha256_file(path) != digest:
            raise ComplexScalarPathInventoryError(f"{label} source pin changed")

    try:
        basis = yaml.safe_load(basis_path.read_text(encoding="utf-8"))
        candidate = basis["candidate_masters"]["masters"]
        canonical = basis["ibp_ordering"]["canonical_master_order"]
    except (OSError, UnicodeError, yaml.YAMLError, KeyError, TypeError) as exc:
        raise ComplexScalarPathInventoryError("cannot reconstruct IntegralBasisSpec order") from exc
    non_p5 = [row["id"] for row in candidate if row["id"] in MASTER_ORDER]
    canonical_non_p5 = [master for master in canonical if master in MASTER_ORDER]
    if non_p5 != list(MASTER_ORDER) or canonical_non_p5 != list(MASTER_ORDER):
        raise ComplexScalarPathInventoryError("IntegralBasisSpec non-P5 order changed")
    if _literal_assignment(stable_path, "BOX_KINEMATICS") != BOX_KINEMATICS:
        raise ComplexScalarPathInventoryError("stable box kinematics changed")
    if _literal_assignment(stable_path, "BUBBLE_KINEMATICS") != BUBBLE_KINEMATICS:
        raise ComplexScalarPathInventoryError("stable bubble kinematics changed")


def validate_stage_spec(spec: Mapping[str, Any], *, allow_draft: bool = False) -> None:
    required = {
        "schema_version",
        "stage_id",
        "scope",
        "upstream_pins",
        "master_kinematics_contract",
        "path_contract",
        "numerical_contract",
        "crosscheck_contract",
        "execution_contract",
        "read_boundary",
        "claim_boundary",
        "source_pins",
    }
    if set(spec) != required:
        raise ComplexScalarPathInventoryError("StageSpec root fields changed")
    if (
        spec["schema_version"] != 1
        or spec["stage_id"] != STAGE_ID
        or spec["scope"] != "ten_unique_paths_times_ten_nonP5_scalar_masters_only"
    ):
        raise ComplexScalarPathInventoryError("StageSpec identity changed")
    _validate_mapping_sources(spec)

    path_contract = spec["path_contract"]
    if path_contract != {
        "invariant_order": list(INVARIANT_ORDER),
        "unique_point_order": list(UNIQUE_POINT_IDS),
        "ledger_point_order": list(LEDGER_POINT_IDS),
        "complex_euclidean_origin": ["-101", "-103", "-107", "-109", "-113"],
        "complex_imaginary_lift_eta": ["2", "3", "5", "7", "11"],
        "formula": "(1-x)*E+x*P+i*eta*x*(1-x)",
        "parity_aliases": [
            {"point_id": alias, "scalar_vector_reuse_of": base}
            for alias, base in PARITY_ALIASES
        ],
    }:
        raise ComplexScalarPathInventoryError("path contract changed")
    numerical = spec["numerical_contract"]
    if (
        numerical.get("backend") != "python-flint-acb"
        or numerical.get("backend_version") != "0.8.0"
        or numerical.get("primary_bits") != 192
        or numerical.get("repeat_bits") != 224
        or numerical.get("goal_bits") != 150
        or numerical.get("minimum_relative_accuracy_bits") != 140
        or numerical.get("process_start_method") != "spawn"
        or numerical.get("maximum_workers") != 48
        or numerical.get("canonical_output_order")
        != "point_ordinal_then_master_ordinal"
    ):
        raise ComplexScalarPathInventoryError("numerical contract changed")
    if numerical.get("depth_limit", 0) < 40 or numerical.get("eval_limit", 0) < 200_000:
        raise ComplexScalarPathInventoryError("numerical integration limits weakened")
    try:
        import flint
    except ImportError as exc:
        raise ComplexScalarPathInventoryError("python-flint is unavailable") from exc
    if flint.__version__ != numerical["backend_version"]:
        raise ComplexScalarPathInventoryError("python-flint version changed")

    cross = spec["crosscheck_contract"]
    if cross != {
        "qcdloop_backend": "QCDLoop",
        "qcdloop_version": "2.1.0",
        "qcdloop_precision": "quadruple",
        "qcdloop_relative_tolerance": "1e-28",
        "wolfram_minimum_version": "14.2",
        "wolfram_working_precision": 90,
        "wolfram_accuracy_goal": 55,
        "wolfram_absolute_tolerance": "1e-40",
        "wolfram_process_limit": 2,
        "wolfram_parallel_subkernels": 0,
        "all_available_laurent_slots_required": True,
    }:
        raise ComplexScalarPathInventoryError("crosscheck contract changed")
    if spec["execution_contract"] != {
        "pilot_unique_points": 1,
        "pilot_scalar_jobs": 10,
        "full_unique_points": 10,
        "full_scalar_jobs": 100,
        "exact_path_gates_required_in_pilot": 100,
        "exact_path_gates_required_in_full": 100,
        "no_store": True,
    }:
        raise ComplexScalarPathInventoryError("execution contract changed")
    if spec["read_boundary"] != {
        "candidate_numerator_read": False,
        "H3_H4_laurent_coefficients_read": False,
        "MI_coefficient_vector_read": False,
        "Kira_read": False,
        "external_target_read": False,
        "amplitude_assembled": False,
        "shifted_pentagon_evaluated": False,
        "P5_omission_claimed": False,
        "formal_artifact_write": False,
    }:
        raise ComplexScalarPathInventoryError("read boundary changed")
    if spec["claim_boundary"] != {
        "full_authorized_status": VERIFIED_STATUS,
        "diagnostic_status": DIAGNOSTIC_STATUS,
        "readiness_status": READY_STATUS,
        "all_backends_and_all_100_jobs_required_for_verified": True,
        "partial_coverage_is_diagnostic": True,
        "scalar_path_inventory_only": True,
        "amplitude_claimed": False,
        "P5_claimed": False,
    }:
        raise ComplexScalarPathInventoryError("claim boundary changed")

    upstream = spec["upstream_pins"]
    for key in (
        "scalar_spec_sha256",
        "scalar_spec_scientific_sha256",
        "scalar_module_sha256",
        "scalar_wolfram_sha256",
        "integral_basis_spec_sha256",
        "stable_pole_gate_source_sha256",
    ):
        if _HASH_RE.fullmatch(str(upstream.get(key, ""))) is None:
            raise ComplexScalarPathInventoryError(f"invalid upstream pin {key}")
    for path_key, hash_key in (
        ("scalar_spec_path", "scalar_spec_sha256"),
        ("scalar_module_path", "scalar_module_sha256"),
        ("scalar_wolfram_path", "scalar_wolfram_sha256"),
    ):
        live = ROOT / upstream[path_key]
        if not live.is_file() or _sha256_file(live) != upstream[hash_key]:
            raise ComplexScalarPathInventoryError(f"upstream {path_key} changed")
    scalar_spec = scalar.load_stage_spec(ROOT / upstream["scalar_spec_path"])
    scalar.validate_stage_spec(scalar_spec)
    if scalar.stage_spec_hash(scalar_spec) != upstream["scalar_spec_scientific_sha256"]:
        raise ComplexScalarPathInventoryError("scalar scientific StageSpec pin changed")

    pins = spec["source_pins"]
    expected_pin_keys = {
        f"{kind}_{suffix}"
        for kind in ("module", "cli", "test", "documentation")
        for suffix in ("path", "sha256")
    }
    if set(pins) != expected_pin_keys:
        raise ComplexScalarPathInventoryError("source pin registry changed")
    for record in source_pin_records(spec):
        digest = record["sha256"]
        if digest == "DRAFT":
            if not allow_draft:
                raise ComplexScalarPathInventoryError(
                    f"{record['source_kind']} source pin remains DRAFT"
                )
            continue
        if _HASH_RE.fullmatch(digest) is None:
            raise ComplexScalarPathInventoryError("source pin must be SHA-256 or DRAFT")
        path = ROOT / record["path"]
        if not path.is_file() or _sha256_file(path) != digest:
            raise ComplexScalarPathInventoryError(
                f"live {record['source_kind']} source pin changed"
            )


def _read_pinned_artifact(pin: Mapping[str, Any]) -> dict[str, Any]:
    path = ROOT / pin["path"]
    try:
        artifact = read_artifact(path, expected_content_hash=pin["content_hash"])
    except Exception as exc:
        raise ComplexScalarPathInventoryError(f"pinned artifact failed: {path}: {exc}") from exc
    if artifact["artifact_type"] != pin["artifact_type"]:
        raise ComplexScalarPathInventoryError(f"artifact type changed: {path}")
    if artifact["spec_hash"] != pin["spec_hash"]:
        raise ComplexScalarPathInventoryError(f"artifact StageSpec changed: {path}")
    return artifact


def _adjacent_endpoint(point: Mapping[str, Any]) -> list[str]:
    by_pair = {row["pair"]: row["s_ij"] for row in point["pair_letters"]}
    try:
        return [by_pair[pair] for pair in ("12", "23", "34", "45", "15")]
    except KeyError as exc:
        raise ComplexScalarPathInventoryError("selection point lacks adjacent invariant") from exc


def _frozen_path(
    *, point_id: str, origin: Sequence[str], endpoint: Sequence[str], eta: Sequence[str]
) -> scalar.FrozenPlusI0Path:
    return scalar.FrozenPlusI0Path.from_payload(
        {
            "path_id": point_id,
            "invariant_order": list(INVARIANT_ORDER),
            "euclidean_origin": list(origin),
            "endpoint": list(endpoint),
            "imaginary_lift_eta": list(eta),
            "formula": "(1-x)*E+x*P+i*eta*x*(1-x)",
        }
    )


def load_frozen_path_inventory(
    spec: Mapping[str, Any],
) -> tuple[list[scalar.FrozenPlusI0Path], dict[str, Any]]:
    """Rebuild and independently validate ten paths from pinned artifacts."""

    pins = spec["upstream_pins"]
    selection = _read_pinned_artifact(pins["selection"])
    selection_clean = _read_pinned_artifact(pins["selection_clean"])
    if selection_clean["payload"].get("selection_sha256") != selection["content_hash"]:
        raise ComplexScalarPathInventoryError("selection clean replay does not bind selection")
    selection_payload = selection["payload"]
    base_points = selection_payload["complex_generic_quota"]["base_points"]
    if [row["point_id"] for row in base_points] != list(UNIQUE_POINT_IDS[:5]):
        raise ComplexScalarPathInventoryError("complex base point order changed")
    origin = spec["path_contract"]["complex_euclidean_origin"]
    eta = spec["path_contract"]["complex_imaginary_lift_eta"]
    paths = [
        _frozen_path(
            point_id=row["point_id"],
            origin=origin,
            endpoint=_adjacent_endpoint(row),
            eta=eta,
        )
        for row in base_points
    ]

    parity = selection_payload["parity_quota"]["records"]
    if [(row["point_id"], row["parity_of"]) for row in parity] != list(PARITY_ALIASES):
        raise ComplexScalarPathInventoryError("parity alias order changed")
    by_id = {row["point_id"]: row for row in base_points}
    for row in parity:
        if _adjacent_endpoint(row) != _adjacent_endpoint(by_id[row["parity_of"]]):
            raise ComplexScalarPathInventoryError("parity alias changed scalar invariants")

    physical = _read_pinned_artifact(pins["physical"])
    physical_clean = _read_pinned_artifact(pins["physical_clean"])
    physical_payload = physical["payload"]
    if physical_payload.get("accepted_selection_sha256") != selection["content_hash"]:
        raise ComplexScalarPathInventoryError("physical path artifact binds another selection")
    point_pins = pins["physical_points"]
    if physical_payload.get("point_order") != list(UNIQUE_POINT_IDS[5:]):
        raise ComplexScalarPathInventoryError("physical point order changed")
    if physical_payload.get("point_sha256s") != [row["content_hash"] for row in point_pins]:
        raise ComplexScalarPathInventoryError("physical point roots changed")
    if physical_clean["payload"].get("certificate_sha256") != physical["content_hash"]:
        raise ComplexScalarPathInventoryError("physical clean replay does not bind root")

    physical_revalidation = []
    for ordinal, pin in enumerate(point_pins):
        artifact = _read_pinned_artifact(pin)
        payload = artifact["payload"]
        point_id = payload["point"]["request_id"]
        if point_id != UNIQUE_POINT_IDS[5 + ordinal]:
            raise ComplexScalarPathInventoryError("physical point id/order changed")
        record = payload["plus_i0_path"]
        factors = record["kinematic_factor_records"]
        gram = record["Gram_record"]
        if (
            record["adjacent_invariant_order"] != list(INVARIANT_ORDER)
            or record["kinematic_factor_count"] != 15
            or len(factors) != 15
            or [row["label"] for row in factors]
            != [f"f{index:02d}" for index in range(5, 20)]
            or not all(
                row.get("real_imaginary_have_no_common_complex_root") is True
                and row.get("therefore_no_zero_for_real_x_in_closed_interval") is True
                for row in factors
            )
            or gram.get("real_imaginary_have_no_common_complex_root") is not True
            or gram.get("therefore_no_zero_for_real_x_in_closed_interval") is not True
        ):
            raise ComplexScalarPathInventoryError("physical exact path certificate weakened")
        paths.append(
            _frozen_path(
                point_id=point_id,
                origin=record["Euclidean_origin"],
                endpoint=record["physical_endpoint"],
                eta=record["imaginary_lift_eta"],
            )
        )
        physical_revalidation.append(
            {
                "point_id": point_id,
                "artifact_sha256": artifact["content_hash"],
                "existing_kinematic_factor_count": len(factors),
                "existing_kinematic_factor_roots": [
                    row["polynomial_record_sha256"] for row in factors
                ],
                "existing_Gram_root": gram["polynomial_record_sha256"],
                "existing_certificate_rechecked": True,
            }
        )

    if [path.path_id for path in paths] != list(UNIQUE_POINT_IDS):
        raise ComplexScalarPathInventoryError("unique path order changed")
    evidence = {
        "selection_sha256": selection["content_hash"],
        "selection_clean_sha256": selection_clean["content_hash"],
        "physical_sha256": physical["content_hash"],
        "physical_clean_sha256": physical_clean["content_hash"],
        "physical_point_sha256s": [row["content_hash"] for row in point_pins],
        "physical_upstream_certificates_rechecked": physical_revalidation,
        "complex_path_origin_and_eta_source": "frozen_in_this_registered_StageSpec",
        "H3_H4_laurent_coefficient_upstream_used": False,
    }
    return paths, evidence


def jobs_for_point(point_ordinal: int) -> list[scalar.ScalarJob]:
    if point_ordinal < 0 or point_ordinal >= len(UNIQUE_POINT_IDS):
        raise ComplexScalarPathInventoryError("point ordinal out of range")
    point_id = UNIQUE_POINT_IDS[point_ordinal]
    jobs: list[scalar.ScalarJob] = []
    for master_ordinal, master in enumerate(MASTER_ORDER):
        if master in BOX_KINEMATICS:
            topology = "one_mass_box"
            names = BOX_KINEMATICS[master]
        else:
            topology = "bubble"
            names = (BUBBLE_KINEMATICS[master],)
        jobs.append(
            scalar.ScalarJob(
                ordinal=point_ordinal * len(MASTER_ORDER) + master_ordinal,
                job_id=f"{point_id}::{master}",
                topology=topology,
                invariant_names=tuple(names),
            )
        )
    return jobs


def certify_all_paths(
    paths: Sequence[scalar.FrozenPlusI0Path],
) -> list[dict[str, Any]]:
    output = []
    for point_ordinal, path in enumerate(paths):
        records = [scalar.certify_job_path(path, job) for job in jobs_for_point(point_ordinal)]
        core = {
            "point_ordinal": point_ordinal,
            "point_id": path.path_id,
            "path_sha256": canonical_json_hash(path.as_payload()),
            "ordered_master_ids": list(MASTER_ORDER),
            "ordered_job_certificate_sha256s": [
                row["certificate_sha256"] for row in records
            ],
            "all_ten_scalar_jobs_exactly_nonzero": True,
        }
        output.append({**core, "point_path_gate_sha256": canonical_json_hash(core)})
    if len(output) != 10:
        raise ComplexScalarPathInventoryError("exact path inventory must contain ten paths")
    return output


def _evaluate_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    path = scalar.FrozenPlusI0Path.from_payload(payload["path"])
    job = scalar.ScalarJob.from_payload(payload["job"])
    evaluation = scalar.evaluate_job(
        path,
        job,
        bits=payload["bits"],
        goal_bits=payload["goal_bits"],
        minimum_relative_accuracy_bits=payload["minimum_relative_accuracy_bits"],
        depth_limit=payload["depth_limit"],
        eval_limit=payload["eval_limit"],
    )
    return {
        "point_ordinal": payload["point_ordinal"],
        "master_ordinal": payload["master_ordinal"],
        "point_id": path.path_id,
        "master_id": MASTER_ORDER[payload["master_ordinal"]],
        "evaluation": evaluation,
    }


def evaluate_inventory_jobs(
    paths: Sequence[scalar.FrozenPlusI0Path],
    point_ordinals: Sequence[int],
    *,
    bits: int,
    numerical: Mapping[str, Any],
    max_workers: int,
) -> list[dict[str, Any]]:
    if max_workers < 1 or max_workers > numerical["maximum_workers"]:
        raise ComplexScalarPathInventoryError("workers must be in [1,48]")
    payloads = []
    for point_ordinal in point_ordinals:
        for master_ordinal, job in enumerate(jobs_for_point(point_ordinal)):
            payloads.append(
                {
                    "point_ordinal": point_ordinal,
                    "master_ordinal": master_ordinal,
                    "path": paths[point_ordinal].as_payload(),
                    "job": job.as_payload(),
                    "bits": bits,
                    "goal_bits": numerical["goal_bits"],
                    "minimum_relative_accuracy_bits": numerical[
                        "minimum_relative_accuracy_bits"
                    ],
                    "depth_limit": numerical["depth_limit"],
                    "eval_limit": numerical["eval_limit"],
                }
            )
    if max_workers == 1:
        output = [_evaluate_payload(payload) for payload in payloads]
    else:
        context = multiprocessing.get_context("spawn")
        output = []
        with ProcessPoolExecutor(max_workers=max_workers, mp_context=context) as pool:
            futures = [pool.submit(_evaluate_payload, payload) for payload in payloads]
            for future in as_completed(futures):
                output.append(future.result())
    output.sort(key=lambda row: (row["point_ordinal"], row["master_ordinal"]))
    expected = [
        (point_ordinal, master_ordinal)
        for point_ordinal in point_ordinals
        for master_ordinal in range(len(MASTER_ORDER))
    ]
    if [(row["point_ordinal"], row["master_ordinal"]) for row in output] != expected:
        raise ComplexScalarPathInventoryError("canonical parallel output order changed")
    return output


def _midpoint(payload: Mapping[str, Any]) -> Any:
    import mpmath as mp

    return mp.mpc(payload["real"]["midpoint"], payload["imag"]["midpoint"])


def primary_repeat_consistency(
    primary: Sequence[Mapping[str, Any]], repeat: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    import mpmath as mp

    mp.mp.dps = 100
    rows = []
    for left, right in zip(primary, repeat, strict=True):
        if (left["point_ordinal"], left["master_ordinal"]) != (
            right["point_ordinal"],
            right["master_ordinal"],
        ):
            raise ComplexScalarPathInventoryError("repeat order changed")
        left_eval = left["evaluation"]
        right_eval = right["evaluation"]
        for power, left_value in left_eval["laurent_coefficients"].items():
            right_value = right_eval["laurent_coefficients"][power]
            residual = abs(_midpoint(left_value) - _midpoint(right_value))
            radius = sum(
                max(mp.mpf(value[part]["radius"]) for part in ("real", "imag"))
                for value in (left_value, right_value)
            )
            passed = residual <= 2 * radius
            rows.append(
                {
                    "job_id": left_eval["job_id"],
                    "epsilon_power": int(power),
                    "midpoint_residual": mp.nstr(residual, 50),
                    "combined_rectangle_radius_bound": mp.nstr(2 * radius, 50),
                    "passed": passed,
                }
            )
    if not all(row["passed"] for row in rows):
        raise ComplexScalarPathInventoryError("primary/repeat FLINT balls do not overlap")
    return rows


def _qcd_task(
    path: scalar.FrozenPlusI0Path,
    job: scalar.ScalarJob,
    evaluation: Mapping[str, Any],
    cross: Mapping[str, Any],
) -> dict[str, Any]:
    return scalar.qcdloop_crosscheck(
        path,
        job,
        evaluation,
        relative_tolerance=cross["qcdloop_relative_tolerance"],
        precision=cross["qcdloop_precision"],
    )


def run_qcdloop_inventory_crosschecks(
    paths: Sequence[scalar.FrozenPlusI0Path],
    point_ordinals: Sequence[int],
    repeat: Sequence[Mapping[str, Any]],
    cross: Mapping[str, Any],
    *,
    max_workers: int,
) -> list[dict[str, Any]]:
    requests = []
    by_key = {
        (row["point_ordinal"], row["master_ordinal"]): row["evaluation"] for row in repeat
    }
    for point_ordinal in point_ordinals:
        for master_ordinal, job in enumerate(jobs_for_point(point_ordinal)):
            requests.append(
                (
                    point_ordinal,
                    master_ordinal,
                    paths[point_ordinal],
                    job,
                    by_key[(point_ordinal, master_ordinal)],
                )
            )
    output = []
    with ThreadPoolExecutor(max_workers=min(16, max_workers, len(requests))) as pool:
        future_map = {
            pool.submit(_qcd_task, path, job, evaluation, cross): (p, m)
            for p, m, path, job, evaluation in requests
        }
        for future in as_completed(future_map):
            p, m = future_map[future]
            output.append(
                {"point_ordinal": p, "master_ordinal": m, "result": future.result()}
            )
    output.sort(key=lambda row: (row["point_ordinal"], row["master_ordinal"]))
    return output


def _wolfram_task(
    path: scalar.FrozenPlusI0Path,
    jobs: Sequence[scalar.ScalarJob],
    evaluations: Sequence[Mapping[str, Any]],
    cross: Mapping[str, Any],
) -> dict[str, Any]:
    raw = scalar.run_wolfram_checker(
        path,
        jobs,
        working_precision=cross["wolfram_working_precision"],
        accuracy_goal=cross["wolfram_accuracy_goal"],
        timeout=600.0,
    )
    return scalar.wolfram_crosscheck(
        evaluations,
        raw,
        absolute_tolerance=cross["wolfram_absolute_tolerance"],
        minimum_version=cross["wolfram_minimum_version"],
    )


def run_wolfram_inventory_crosschecks(
    paths: Sequence[scalar.FrozenPlusI0Path],
    point_ordinals: Sequence[int],
    repeat: Sequence[Mapping[str, Any]],
    cross: Mapping[str, Any],
) -> list[dict[str, Any]]:
    by_point: dict[int, list[Mapping[str, Any]]] = {ordinal: [] for ordinal in point_ordinals}
    for row in repeat:
        by_point[row["point_ordinal"]].append(row["evaluation"])
    output = []
    with ThreadPoolExecutor(max_workers=min(2, len(point_ordinals))) as pool:
        future_map = {
            pool.submit(
                _wolfram_task,
                paths[ordinal],
                jobs_for_point(ordinal),
                by_point[ordinal],
                cross,
            ): ordinal
            for ordinal in point_ordinals
        }
        for future in as_completed(future_map):
            ordinal = future_map[future]
            output.append(
                {"point_ordinal": ordinal, "point_id": UNIQUE_POINT_IDS[ordinal], "result": future.result()}
            )
    output.sort(key=lambda row: row["point_ordinal"])
    return output


def _vector_roots(
    point_ordinals: Sequence[int],
    exact_gates: Sequence[Mapping[str, Any]],
    primary: Sequence[Mapping[str, Any]],
    repeat: Sequence[Mapping[str, Any]],
    qcdloop: Sequence[Mapping[str, Any]],
    wolfram: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    output = []
    for ordinal in point_ordinals:
        primary_rows = [row for row in primary if row["point_ordinal"] == ordinal]
        repeat_rows = [row for row in repeat if row["point_ordinal"] == ordinal]
        qcd_rows = [row for row in qcdloop if row["point_ordinal"] == ordinal]
        wolfram_row = next((row for row in wolfram if row["point_ordinal"] == ordinal), None)
        core = {
            "point_ordinal": ordinal,
            "point_id": UNIQUE_POINT_IDS[ordinal],
            "point_path_gate_sha256": exact_gates[ordinal]["point_path_gate_sha256"],
            "master_order": list(MASTER_ORDER),
            "primary_evaluation_sha256s": [
                row["evaluation"]["evaluation_sha256"] for row in primary_rows
            ],
            "repeat_evaluation_sha256s": [
                row["evaluation"]["evaluation_sha256"] for row in repeat_rows
            ],
            "qcdloop_crosscheck_sha256s": [canonical_json_hash(row["result"]) for row in qcd_rows],
            "wolfram_crosscheck_sha256": (
                canonical_json_hash(wolfram_row["result"]) if wolfram_row else None
            ),
        }
        output.append({**core, "scalar_vector_root_sha256": canonical_json_hash(core)})
    return output


def build_reuse_ledger(vector_roots: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    roots = {row["point_id"]: row["scalar_vector_root_sha256"] for row in vector_roots}
    alias_map = dict(PARITY_ALIASES)
    ledger = []
    for ledger_ordinal, point_id in enumerate(LEDGER_POINT_IDS):
        source = alias_map.get(point_id, point_id)
        ledger.append(
            {
                "ledger_ordinal": ledger_ordinal,
                "point_id": point_id,
                "scalar_vector_reuse_of": source if source != point_id else None,
                "scalar_vector_root_sha256": roots.get(source),
                "same_root_as_reuse_source": (
                    roots.get(source) is not None if source != point_id else None
                ),
            }
        )
    if [row["point_id"] for row in ledger] != list(LEDGER_POINT_IDS):
        raise ComplexScalarPathInventoryError("reuse ledger order changed")
    for alias, source in PARITY_ALIASES:
        alias_row = next(row for row in ledger if row["point_id"] == alias)
        source_row = next(row for row in ledger if row["point_id"] == source)
        if alias_row["scalar_vector_root_sha256"] != source_row["scalar_vector_root_sha256"]:
            raise ComplexScalarPathInventoryError("parity scalar-vector root was duplicated")
    return ledger


def build_inventory_certificate(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    mode: str = "pilot",
    max_workers: int = 3,
    include_qcdloop: bool = True,
    include_wolfram: bool = True,
    allow_draft: bool = False,
) -> dict[str, Any]:
    """Build a no-store pilot or full ten-path inventory certificate."""

    started_wall = time.perf_counter()
    started_cpu = time.process_time()
    if mode not in {"pilot", "full"}:
        raise ComplexScalarPathInventoryError("mode must be pilot or full")
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    paths, upstream = load_frozen_path_inventory(spec)

    # Exact gates deliberately precede every floating-point or backend call.
    exact_gates = certify_all_paths(paths)
    point_ordinals = [0] if mode == "pilot" else list(range(10))
    numerical = spec["numerical_contract"]
    primary = evaluate_inventory_jobs(
        paths,
        point_ordinals,
        bits=numerical["primary_bits"],
        numerical=numerical,
        max_workers=max_workers,
    )
    repeat = evaluate_inventory_jobs(
        paths,
        point_ordinals,
        bits=numerical["repeat_bits"],
        numerical=numerical,
        max_workers=max_workers,
    )
    consistency = primary_repeat_consistency(primary, repeat)
    cross = spec["crosscheck_contract"]
    qcdloop = (
        run_qcdloop_inventory_crosschecks(
            paths, point_ordinals, repeat, cross, max_workers=max_workers
        )
        if include_qcdloop
        else []
    )
    wolfram = (
        run_wolfram_inventory_crosschecks(paths, point_ordinals, repeat, cross)
        if include_wolfram
        else []
    )

    vector_roots = _vector_roots(
        point_ordinals, exact_gates, primary, repeat, qcdloop, wolfram
    )
    ledger = build_reuse_ledger(vector_roots)
    registered_sources_enforced = not allow_draft
    full = (
        mode == "full"
        and len(primary) == 100
        and len(repeat) == 100
        and len(qcdloop) == 100
        and len(wolfram) == 10
        and include_qcdloop
        and include_wolfram
        and registered_sources_enforced
    )
    reasons = []
    if mode != "full":
        reasons.append("PILOT_ONE_OF_TEN_UNIQUE_PATHS_ONLY")
    if not include_qcdloop:
        reasons.append("QCDLOOP_CROSSCHECK_NOT_EXECUTED")
    if not include_wolfram:
        reasons.append("WOLFRAM_CROSSCHECK_NOT_EXECUTED")
    if allow_draft:
        reasons.append("DRAFT_SOURCE_PINS_ALLOWED")
    status = VERIFIED_STATUS if full else DIAGNOSTIC_STATUS
    ordered_root_rows = [
        {
            "point_ordinal": ordinal,
            "point_id": UNIQUE_POINT_IDS[ordinal],
            "scalar_vector_root_sha256": next(
                (
                    row["scalar_vector_root_sha256"]
                    for row in vector_roots
                    if row["point_ordinal"] == ordinal
                ),
                None,
            ),
        }
        for ordinal in range(10)
    ]
    scientific = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": status,
        "stage_spec_sha256": stage_spec_hash(spec),
        "source_pin_records": source_pin_records(spec),
        "source_pin_root_sha256": canonical_json_hash(source_pin_records(spec)),
        "upstream_evidence": upstream,
        "master_kinematics_contract": spec["master_kinematics_contract"],
        "ordered_exact_path_gates": exact_gates,
        "ordered_primary_evaluations": primary,
        "ordered_repeat_evaluations": repeat,
        "primary_repeat_consistency": consistency,
        "ordered_qcdloop_crosschecks": qcdloop,
        "ordered_wolfram_crosschecks": wolfram,
        "ordered_unique_scalar_vector_roots": ordered_root_rows,
        "twelve_point_scalar_vector_reuse_ledger": ledger,
        "scalar_vector_inventory_root_sha256": canonical_json_hash(ordered_root_rows),
        "reuse_ledger_root_sha256": canonical_json_hash(ledger),
        "coverage": {
            "mode": mode,
            "exact_path_gates_executed": len(exact_gates) * 10,
            "unique_paths_numerically_evaluated": len(point_ordinals),
            "unique_scalar_jobs_primary": len(primary),
            "unique_scalar_jobs_repeat": len(repeat),
            "qcdloop_jobs": len(qcdloop),
            "wolfram_paths": len(wolfram),
            "full_100_job_inventory_complete": full,
        },
        "crosscheck_execution": {
            "flint_192_and_224_executed": True,
            "qcdloop_all_available_slots_executed": include_qcdloop,
            "wolfram_process_limit": 2,
            "wolfram_parallel_subkernels": 0,
            "wolfram_executed": include_wolfram,
            "registered_source_pins_enforced": registered_sources_enforced,
            "full_verification_conditions_satisfied": full,
            "diagnostic_reasons": reasons,
        },
        "claim_boundary": {
            "status": status,
            "scalar_path_inventory_only": True,
            "partial_coverage_is_not_completion": mode != "full",
            "full_inventory_verified": full,
            "candidate_numerator_read": False,
            "H3_H4_laurent_coefficients_read": False,
            "MI_coefficient_vector_read": False,
            "Kira_read": False,
            "external_target_read": False,
            "amplitude_assembled": False,
            "shifted_pentagon_evaluated": False,
            "P5_omission_claimed": False,
            "formal_artifact_write": False,
        },
    }
    return {
        "ok": full,
        "status": status,
        "mode": f"NO_STORE_{mode.upper()}_COMPLEX_SCALAR_PATH_INVENTORY",
        "certificate_sha256": canonical_json_hash(scientific),
        "certificate": scientific,
        "artifact_write_count": 0,
        "wall_seconds": round(time.perf_counter() - started_wall, 6),
        "parent_process_cpu_seconds": round(time.process_time() - started_cpu, 6),
        "max_workers": max_workers,
    }


def readiness(spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    paths, upstream = load_frozen_path_inventory(spec)
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": READY_STATUS,
        "inventory_executed": False,
        "verified": False,
        "unique_path_count": len(paths),
        "planned_unique_scalar_job_count": 100,
        "stage_spec_sha256": stage_spec_hash(spec),
        "source_pin_root_sha256": canonical_json_hash(source_pin_records(spec)),
        "upstream_evidence_root_sha256": canonical_json_hash(upstream),
        "wolframscript": shutil.which("wolframscript"),
        "formal_artifact_write": False,
        "external_target_read": False,
    }


__all__ = [
    "BOX_KINEMATICS",
    "BUBBLE_KINEMATICS",
    "ComplexScalarPathInventoryError",
    "DEFAULT_SPEC_PATH",
    "DIAGNOSTIC_STATUS",
    "INVARIANT_ORDER",
    "LEDGER_POINT_IDS",
    "MASTER_ORDER",
    "READY_STATUS",
    "UNIQUE_POINT_IDS",
    "VERIFIED_STATUS",
    "build_inventory_certificate",
    "build_reuse_ledger",
    "certify_all_paths",
    "evaluate_inventory_jobs",
    "jobs_for_point",
    "load_frozen_path_inventory",
    "load_stage_spec",
    "readiness",
    "source_pin_records",
    "stage_spec_hash",
    "validate_stage_spec",
]
