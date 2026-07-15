"""Blind reconstruction certificate for the current B1--B6 formula shape.

This module deliberately proves only uniqueness *inside* the 72-column
formula-shaped ansatz declared by :mod:`autobcj_minireplay.current_formula`.
It does not claim completeness of a general local power-counting ansatz.

The scientific data flow is

``direct raw T1 rows -> unique modular solve -> sealed fresh T2 holdout``.

No known numerator or recorded coefficient table is imported anywhere in
this dependency closure.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import isqrt
from pathlib import Path
from typing import Any, Mapping, Sequence

from .artifact_dag import (
    BundleValidationError,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .current_formula import (
    CURRENT_FORMULA_BASIS_ASSUMPTIONS,
    CURRENT_FORMULA_BASIS_DEFINITIONS,
    CURRENT_FORMULA_COLUMN_NAMES,
    Q_COLUMN_NAMES,
    current_formula_cut_row,
    current_formula_dimension_cut_row,
)
from .linear_algebra import rank_mod_prime, solve_affine_mod
from .rational_reconstruction import (
    rational_mod,
    reconstruct_rational_vector,
)
from .stage04i.dimension_cut import (
    T2_BACKEND_ID,
    build_dimension_cut_sample,
)
from .stage04i.dimensions import DimensionProfile
from .stage04i.full_cut import (
    T1_BACKEND_ID,
    build_full_cut_sample,
    hash_full_cut_row,
)


FORMULA_RECONSTRUCTION_SCHEMA = "autobcj.current-formula-reconstruction.v1"
UNIQUE_STATUS = "UNIQUE_WITHIN_FORMULA_SHAPED_ANSATZ"
NON_COMPLETENESS_DISCLAIMER = (
    "This proves uniqueness only in the declared current B1--B6 formula-shaped "
    "72-column ansatz; it is not a completeness proof for a general full ansatz."
)

# Frozen independently here rather than imported from the legacy full-Q module.
CUT_TOPOLOGIES: tuple[tuple[int, ...], ...] = (
    (1, 1, 1, 1, 1),
    (2, 1, 1, 1),
    (1, 2, 1, 1),
    (1, 1, 2, 1),
    (1, 1, 1, 2),
    (1, 2, 2),
    (2, 1, 2),
    (2, 2, 1),
    (1, 1, 3),
    (1, 3, 1),
    (3, 1, 1),
    (2, 3),
    (3, 2),
)

RAW_ARTIFACT_PATH = "raw/current_formula_training_rows.json"
SOLVE_ARTIFACT_PATH = "solve/current_formula_coefficients.json"
HOLDOUT_ARTIFACT_PATH = "certificates/current_formula_holdout.json"
STAGE_SPEC_ARTIFACT_PATH = "spec/current_formula_reconstruction.json"
MANIFEST_PATH = "bundle_manifest.json"


class FormulaReconstructionError(BundleValidationError):
    """A malformed or scientifically invalid formula reconstruction bundle."""


@dataclass(frozen=True, slots=True)
class TrainingConfig:
    """Deterministic mixed-topology T1 training schedule."""

    prime: int = 1_000_003
    dimension: int = 6
    samples_per_topology: int = 7
    external_seed_base: int = 10_000
    cut_seed_base: int = 20_000
    backend_id: str = T1_BACKEND_ID

    def __post_init__(self) -> None:
        if self.prime != 1_000_003:
            raise ValueError("the certified training prime is fixed to 1000003")
        if self.dimension < 4 or self.dimension % 2:
            raise ValueError("training dimension must be an even integer >= 4")
        if self.samples_per_topology < 7:
            raise ValueError("at least seven independent samples per topology are required")
        if self.backend_id != T1_BACKEND_ID:
            raise ValueError("training targets must use the T1 backend")


@dataclass(frozen=True, slots=True)
class HoldoutSuite:
    """One all-topology sealed validation suite."""

    prime: int
    external_seed_base: int
    cut_seed_base: int
    dimension: int | None = 6
    profile: DimensionProfile | None = None
    backend_id: str = T2_BACKEND_ID

    def __post_init__(self) -> None:
        if self.prime in (1_000_003,) or self.prime <= 2:
            raise ValueError("holdout prime must be fresh and greater than two")
        if (self.dimension is None) == (self.profile is None):
            raise ValueError("provide exactly one of dimension or split profile")
        if self.dimension is not None and (
            self.dimension < 4 or self.dimension % 2
        ):
            raise ValueError("holdout dimension must be an even integer >= 4")
        if self.backend_id != T2_BACKEND_ID:
            raise ValueError("sealed holdouts must use the independent T2 backend")


DEFAULT_HOLDOUT_SUITES: tuple[HoldoutSuite, ...] = (
    HoldoutSuite(
        prime=1_000_033,
        external_seed_base=310_000,
        cut_seed_base=410_000,
    ),
    HoldoutSuite(
        prime=1_000_037,
        external_seed_base=510_000,
        cut_seed_base=610_000,
    ),
    HoldoutSuite(
        prime=1_000_037,
        external_seed_base=710_000,
        cut_seed_base=810_000,
        dimension=None,
        profile=DimensionProfile(4, 6, 6, 8),
    ),
)


def _validate_stage_spec(spec: Mapping[str, Any]) -> None:
    """Validate the immutable schedule fields that define this certificate."""

    _require(isinstance(spec, Mapping), "formula StageSpec must be a mapping")
    _require(
        spec.get("stage_id") == "current-formula-blind-reconstruction",
        "unexpected formula StageSpec stage_id",
    )
    _require(spec.get("schema_version") == 1, "unsupported formula StageSpec version")
    _require(spec.get("claim") == UNIQUE_STATUS, "formula StageSpec claim mismatch")
    scope = spec.get("scope")
    _require(
        isinstance(scope, str)
        and "72-column" in scope
        and "not a completeness claim" in scope,
        "formula StageSpec must state the restricted non-completeness scope",
    )
    target_contract = spec.get("raw_target_contract")
    _require(
        isinstance(target_contract, Mapping)
        and target_contract.get("training_source") == "full_cut"
        and target_contract.get("training_backend") == T1_BACKEND_ID
        and target_contract.get("holdout_sources") == ["full_cut", "dimension_cut"]
        and target_contract.get("holdout_backend") == T2_BACKEND_ID
        and "no known-sector subtraction" in target_contract.get("target_definition", ""),
        "formula StageSpec raw-target contract mismatch",
    )
    training = spec.get("training")
    _require(
        isinstance(training, Mapping)
        and training.get("prime") == 1_000_003
        and training.get("dimension") == 6
        and training.get("samples_per_topology") >= 7
        and training.get("seed_schedule")
        == "external=base+2*serial; cut=base+3*serial",
        "formula StageSpec training schedule mismatch",
    )
    topologies = spec.get("cut_topologies")
    _require(
        isinstance(topologies, list)
        and [tuple(topology) for topology in topologies] == list(CUT_TOPOLOGIES),
        "formula StageSpec cut topology order mismatch",
    )
    solve = spec.get("solve_contract")
    _require(
        isinstance(solve, Mapping)
        and solve.get("column_count") == 72
        and solve.get("required_rank") == 72
        and solve.get("required_augmented_rank") == 72
        and solve.get("required_nullity") == 0
        and "extended-Euclidean" in solve.get("reconstruction", ""),
        "formula StageSpec solve contract mismatch",
    )
    suites = spec.get("holdout_suites")
    _require(isinstance(suites, list) and len(suites) >= 3, "holdout suites are incomplete")
    _require(
        {suite.get("prime") for suite in suites} >= {1_000_033, 1_000_037},
        "fresh validation primes are missing from the StageSpec",
    )
    separated = [suite for suite in suites if suite.get("source") == "dimension_cut"]
    _require(
        any(
            suite.get("profile", {}).get("D_loop") == 6
            and suite.get("profile", {}).get("D_spin") in (8, 10)
            for suite in separated
        ),
        "separated D_loop=6, D_spin=8/10 StageSpec suite is missing",
    )
    artifact_contract = spec.get("artifact_contract")
    _require(
        isinstance(artifact_contract, Mapping)
        and artifact_contract.get("chain")
        == [
            "effective_stage_spec",
            "raw_training_rows",
            "unique_solution",
            "sealed_holdout",
        ],
        "formula StageSpec artifact chain mismatch",
    )


def _effective_stage_spec(spec: Mapping[str, Any]) -> dict[str, Any]:
    _validate_stage_spec(spec)
    _require(
        "basis_definitions" not in spec,
        "caller StageSpec must not override production basis definitions",
    )
    # make_artifact performs the strict JSON clone.  All nested values here are
    # already JSON-native because StageSpec is loaded from YAML/JSON.
    effective = dict(spec)
    effective["basis_definitions"] = CURRENT_FORMULA_BASIS_DEFINITIONS
    return effective


def make_stage_spec_artifact(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Freeze the caller-provided StageSpec plus production basis semantics."""

    effective = _effective_stage_spec(spec)
    digest = canonical_json_hash(effective)
    return make_artifact(
        artifact_type="current_formula_effective_stage_spec",
        spec_hash=digest,
        payload=effective,
    )


def _training_from_spec(spec: Mapping[str, Any]) -> TrainingConfig:
    training = spec["training"]
    return TrainingConfig(
        prime=training["prime"],
        dimension=training["dimension"],
        samples_per_topology=training["samples_per_topology"],
        external_seed_base=training["external_seed_base"],
        cut_seed_base=training["cut_seed_base"],
        backend_id=spec["raw_target_contract"]["training_backend"],
    )


def _holdouts_from_spec(spec: Mapping[str, Any]) -> tuple[HoldoutSuite, ...]:
    backend = spec["raw_target_contract"]["holdout_backend"]
    suites = []
    for raw in spec["holdout_suites"]:
        if raw["source"] == "full_cut":
            suites.append(
                HoldoutSuite(
                    prime=raw["prime"],
                    external_seed_base=raw["external_seed_base"],
                    cut_seed_base=raw["cut_seed_base"],
                    dimension=raw["dimension"],
                    backend_id=backend,
                )
            )
        elif raw["source"] == "dimension_cut":
            profile = raw["profile"]
            suites.append(
                HoldoutSuite(
                    prime=raw["prime"],
                    external_seed_base=raw["external_seed_base"],
                    cut_seed_base=raw["cut_seed_base"],
                    dimension=None,
                    profile=DimensionProfile(
                        profile["D_mom_ext"],
                        profile["D_pol_ext"],
                        profile["D_loop"],
                        profile["D_spin"],
                    ),
                    backend_id=backend,
                )
            )
        else:  # guarded by _validate_stage_spec's source contract
            raise FormulaReconstructionError("unknown holdout source in StageSpec")
    return tuple(suites)


def _basis_payload() -> dict[str, Any]:
    names = list(CURRENT_FORMULA_COLUMN_NAMES)
    assumptions = list(CURRENT_FORMULA_BASIS_ASSUMPTIONS)
    definitions = CURRENT_FORMULA_BASIS_DEFINITIONS
    return {
        "column_count": len(names),
        "column_names": names,
        "q_column_names": list(Q_COLUMN_NAMES),
        "assumptions": assumptions,
        "definitions": definitions,
        "basis_hash": canonical_json_hash(
            {
                "column_names": names,
                "assumptions": assumptions,
                "definitions": definitions,
            }
        ),
    }


def _equation_science(record: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key != "equation_hash"}


def _finish_equation_record(record: dict[str, Any]) -> dict[str, Any]:
    record["equation_hash"] = canonical_json_hash(_equation_science(record))
    return record


def _full_equation_record(
    *,
    prime: int,
    dimension: int,
    topology: Sequence[int],
    external_seed: int,
    cut_seed: int,
    backend_id: str,
) -> dict[str, Any]:
    sample = build_full_cut_sample(
        prime=prime,
        dimension=dimension,
        topology=topology,
        external_seed=external_seed,
        cut_seed=cut_seed,
        backend_id=backend_id,
    )
    row = current_formula_cut_row(sample)
    record: dict[str, Any] = {
        "source": "full_cut",
        "prime": prime,
        "profile": {"kind": "single_ambient", "dimension": dimension},
        "topology": list(sample.topology),
        "seeds": {"external": external_seed, "cut": cut_seed},
        "backend_id": backend_id,
        "kinematics_hash": sample.kinematics_hash,
        "lineage": {},
        "row": list(row),
        "row_hash": hash_full_cut_row(row, prime),
        "target": sample.target,
    }
    return _finish_equation_record(record)


def _dimension_equation_record(
    *,
    prime: int,
    profile: DimensionProfile,
    topology: Sequence[int],
    external_seed: int,
    cut_seed: int,
    backend_id: str,
) -> dict[str, Any]:
    sample = build_dimension_cut_sample(
        prime=prime,
        profile=profile,
        topology=topology,
        external_seed=external_seed,
        cut_seed=cut_seed,
        backend_id=backend_id,
    )
    row = current_formula_dimension_cut_row(sample)
    record: dict[str, Any] = {
        "source": "dimension_cut",
        "prime": prime,
        "profile": {
            "kind": "split",
            "D_mom_ext": profile.D_mom_ext,
            "D_pol_ext": profile.D_pol_ext,
            "D_loop": profile.D_loop,
            "D_spin": profile.D_spin,
        },
        "topology": list(sample.kinematics.topology),
        "seeds": {"external": external_seed, "cut": cut_seed},
        "backend_id": backend_id,
        "kinematics_hash": sample.kinematics_hash,
        "lineage": {
            "profile_hash": sample.profile_hash,
            "seed_hash": sample.seed_hash,
            "backend_hash": sample.backend_hash,
            "sample_hash": sample.sample_hash,
        },
        "row": list(row),
        "row_hash": hash_full_cut_row(row, prime),
        "target": sample.target,
    }
    return _finish_equation_record(record)


def _collect_with_retry(
    builder: Any,
    *,
    topology: tuple[int, ...],
    external_seed: int,
    cut_seed: int,
    max_attempts: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    """Skip only singular finite-field kinematics, preserving seed lineage."""

    for attempt in range(max_attempts):
        try:
            return builder(
                topology=topology,
                external_seed=external_seed + 101 * attempt,
                cut_seed=cut_seed + 211 * attempt,
                **kwargs,
            )
        except (ZeroDivisionError, RuntimeError):
            continue
    raise FormulaReconstructionError(
        f"failed to collect a nonsingular equation for topology {topology}"
    )


def collect_training_records(
    config: TrainingConfig = TrainingConfig(),
) -> list[dict[str, Any]]:
    """Collect direct raw T1 equations without consulting any solution."""

    equations: list[dict[str, Any]] = []
    for round_index in range(config.samples_per_topology):
        for topology_index, topology in enumerate(CUT_TOPOLOGIES):
            serial = round_index * len(CUT_TOPOLOGIES) + topology_index
            equations.append(
                _collect_with_retry(
                    _full_equation_record,
                    prime=config.prime,
                    dimension=config.dimension,
                    topology=topology,
                    external_seed=config.external_seed_base + 2 * serial,
                    cut_seed=config.cut_seed_base + 3 * serial,
                    backend_id=config.backend_id,
                )
            )
    return equations


def make_training_artifact(
    stage_spec_artifact: Mapping[str, Any],
) -> dict[str, Any]:
    _require(
        stage_spec_artifact["artifact_type"]
        == "current_formula_effective_stage_spec",
        "training requires the effective StageSpec artifact",
    )
    _require(
        stage_spec_artifact["spec_hash"]
        == canonical_json_hash(stage_spec_artifact["payload"]),
        "effective StageSpec hash does not match its payload",
    )
    _validate_stage_spec(stage_spec_artifact["payload"])
    config = _training_from_spec(stage_spec_artifact["payload"])
    equations = collect_training_records(config)
    rows = [equation["row"] for equation in equations]
    targets = [equation["target"] for equation in equations]
    row_hashes = [equation["row_hash"] for equation in equations]
    payload = {
        "schema": FORMULA_RECONSTRUCTION_SCHEMA,
        "kind": "raw_training_system",
        "basis": _basis_payload(),
        "training_config": {
            "prime": config.prime,
            "dimension": config.dimension,
            "samples_per_topology": config.samples_per_topology,
            "external_seed_base": config.external_seed_base,
            "cut_seed_base": config.cut_seed_base,
            "backend_id": config.backend_id,
        },
        "equation_count": len(equations),
        "equations": equations,
        "row_hashes_hash": canonical_json_hash(row_hashes),
        "row_matrix_hash": canonical_json_hash(rows),
        "target_vector_hash": canonical_json_hash(targets),
    }
    return make_artifact(
        artifact_type="current_formula_raw_training_system",
        spec_hash=stage_spec_artifact["spec_hash"],
        payload=payload,
        upstream_hashes=[stage_spec_artifact["content_hash"]],
    )


def _coefficient_records(
    fractions: Sequence[tuple[int, int]],
) -> list[dict[str, Any]]:
    return [
        {"name": name, "numerator": numerator, "denominator": denominator}
        for name, (numerator, denominator) in zip(
            CURRENT_FORMULA_COLUMN_NAMES, fractions
        )
    ]


def make_solve_artifact(
    raw_artifact: Mapping[str, Any],
    *,
    backend: str = "auto",
) -> dict[str, Any]:
    """Solve the raw system and reconstruct exact rationals answer-blind."""

    _verify_raw_payload(raw_artifact["payload"], recompute_raw=False)
    payload = raw_artifact["payload"]
    equations = payload["equations"]
    prime = payload["training_config"]["prime"]
    rows = [equation["row"] for equation in equations]
    targets = [equation["target"] for equation in equations]
    solution, kernel, pivots = solve_affine_mod(
        rows,
        targets,
        prime,
        len(CURRENT_FORMULA_COLUMN_NAMES),
        backend=backend,  # type: ignore[arg-type]
    )
    rank = rank_mod_prime(rows, prime, backend=backend)  # type: ignore[arg-type]
    augmented_rank = rank_mod_prime(
        [row + [target] for row, target in zip(rows, targets)],
        prime,
        backend=backend,  # type: ignore[arg-type]
    )
    if rank != 72 or augmented_rank != 72 or kernel:
        raise FormulaReconstructionError(
            "training system did not certify a unique 72-column solution"
        )
    fractions = reconstruct_rational_vector(solution, prime)
    if any(
        rational_mod(numerator, denominator, prime) != residue
        for (numerator, denominator), residue in zip(fractions, solution)
    ):
        raise FormulaReconstructionError("rational reconstruction failed congruence")
    coefficients = _coefficient_records(fractions)
    coefficient_hash = canonical_json_hash(coefficients)
    reconstruction_bound = isqrt((prime - 1) // 2)
    scientific = {
        "schema": FORMULA_RECONSTRUCTION_SCHEMA,
        "kind": "unique_coefficient_solution",
        "status": UNIQUE_STATUS,
        "scope_disclaimer": NON_COMPLETENESS_DISCLAIMER,
        "prime": prime,
        "row_count": len(rows),
        "column_count": len(CURRENT_FORMULA_COLUMN_NAMES),
        "basis_hash": payload["basis"]["basis_hash"],
        "row_hashes_hash": payload["row_hashes_hash"],
        "row_matrix_hash": payload["row_matrix_hash"],
        "target_vector_hash": payload["target_vector_hash"],
        "rank": rank,
        "augmented_rank": augmented_rank,
        "nullity": len(kernel),
        "pivot_columns": pivots,
        "kernel_basis_mod_prime": kernel,
        "coefficients_mod_prime": solution,
        "coefficients": coefficients,
        "q_coefficients": [
            record for record in coefficients if record["name"] in Q_COLUMN_NAMES
        ],
        "coefficient_hash": coefficient_hash,
        "rational_reconstruction": {
            "algorithm": "bounded_extended_euclidean",
            "numerator_bound": reconstruction_bound,
            "denominator_bound": reconstruction_bound,
            "uniqueness_inequality": "2*A*B < modulus",
            "uniqueness_certified": (
                2 * reconstruction_bound * reconstruction_bound < prime
            ),
        },
        "training_residual_hash": canonical_json_hash(
            [
                (sum(value * coefficient for value, coefficient in zip(row, solution)) - target)
                % prime
                for row, target in zip(rows, targets)
            ]
        ),
    }
    return make_artifact(
        artifact_type="current_formula_unique_solution",
        spec_hash=raw_artifact["spec_hash"],
        payload=scientific,
        upstream_hashes=[raw_artifact["content_hash"]],
    )


def collect_holdout_records(
    suites: Sequence[HoldoutSuite] = DEFAULT_HOLDOUT_SUITES,
) -> list[dict[str, Any]]:
    """Collect fresh T2 targets only after the solve artifact exists."""

    records: list[dict[str, Any]] = []
    for suite_index, suite in enumerate(suites):
        for topology_index, topology in enumerate(CUT_TOPOLOGIES):
            serial = suite_index * len(CUT_TOPOLOGIES) + topology_index
            common = {
                "prime": suite.prime,
                "topology": topology,
                "external_seed": suite.external_seed_base + 5 * serial,
                "cut_seed": suite.cut_seed_base + 7 * serial,
                "backend_id": suite.backend_id,
            }
            if suite.profile is None:
                assert suite.dimension is not None
                record = _collect_with_retry(
                    _full_equation_record,
                    dimension=suite.dimension,
                    **common,
                )
            else:
                record = _collect_with_retry(
                    _dimension_equation_record,
                    profile=suite.profile,
                    **common,
                )
            records.append(record)
    return records


def _exact_coefficients_from_solve(
    solve_artifact: Mapping[str, Any],
) -> tuple[tuple[int, int], ...]:
    records = solve_artifact["payload"]["coefficients"]
    return tuple(
        (int(record["numerator"]), int(record["denominator"]))
        for record in records
    )


def _evaluate_exact_on_record(
    fractions: Sequence[tuple[int, int]], equation: Mapping[str, Any]
) -> int:
    prime = equation["prime"]
    modular = [
        rational_mod(numerator, denominator, prime)
        for numerator, denominator in fractions
    ]
    return sum(
        value * coefficient for value, coefficient in zip(equation["row"], modular)
    ) % prime


def make_holdout_artifact(
    solve_artifact: Mapping[str, Any],
    *,
    suites: Sequence[HoldoutSuite] = DEFAULT_HOLDOUT_SUITES,
) -> dict[str, Any]:
    """Seal fresh-prime/T2 equations downstream of the solved coefficients."""

    fractions = _exact_coefficients_from_solve(solve_artifact)
    equations = collect_holdout_records(suites)
    checks = []
    for equation in equations:
        observed = _evaluate_exact_on_record(fractions, equation)
        residual = (observed - equation["target"]) % equation["prime"]
        checks.append(
            {
                "equation_hash": equation["equation_hash"],
                "observed": observed,
                "residual": residual,
            }
        )
    passed = sum(check["residual"] == 0 for check in checks)
    if passed != len(checks):
        raise FormulaReconstructionError(
            f"sealed holdout failed: {passed}/{len(checks)} equations passed"
        )
    suite_payload = []
    offset = 0
    for suite in suites:
        subset = equations[offset : offset + len(CUT_TOPOLOGIES)]
        offset += len(CUT_TOPOLOGIES)
        suite_payload.append(
            {
                "prime": suite.prime,
                "backend_id": suite.backend_id,
                "profile": subset[0]["profile"],
                "topologies": [list(topology) for topology in CUT_TOPOLOGIES],
                "equation_hashes_hash": canonical_json_hash(
                    [equation["equation_hash"] for equation in subset]
                ),
            }
        )
    payload = {
        "schema": FORMULA_RECONSTRUCTION_SCHEMA,
        "kind": "sealed_holdout",
        "sealed": True,
        "status": UNIQUE_STATUS,
        "scope_disclaimer": NON_COMPLETENESS_DISCLAIMER,
        "coefficient_hash": solve_artifact["payload"]["coefficient_hash"],
        "basis_hash": solve_artifact["payload"]["basis_hash"],
        "suites": suite_payload,
        "equation_count": len(equations),
        "equations": equations,
        "checks": checks,
        "checked": len(checks),
        "passed": passed,
        "all_passed": passed == len(checks),
    }
    return make_artifact(
        artifact_type="current_formula_sealed_holdout",
        spec_hash=solve_artifact["spec_hash"],
        payload=payload,
        upstream_hashes=[solve_artifact["content_hash"]],
    )


def build_formula_reconstruction_bundle(
    output_dir: str | Path,
    *,
    spec: Mapping[str, Any],
    backend: str = "auto",
) -> dict[str, Any]:
    """Build and write the complete raw->solve->holdout artifact DAG."""

    stage_spec = make_stage_spec_artifact(spec)
    raw = make_training_artifact(stage_spec)
    solve = make_solve_artifact(raw, backend=backend)
    holdout = make_holdout_artifact(
        solve,
        suites=_holdouts_from_spec(stage_spec["payload"]),
    )
    artifacts = {
        STAGE_SPEC_ARTIFACT_PATH: stage_spec,
        RAW_ARTIFACT_PATH: raw,
        SOLVE_ARTIFACT_PATH: solve,
        HOLDOUT_ARTIFACT_PATH: holdout,
    }
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=stage_spec["spec_hash"],
        root_hashes=[holdout["content_hash"]],
    )
    root = Path(output_dir)
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    manifest_path = write_artifact(root / MANIFEST_PATH, manifest)
    return {
        "status": UNIQUE_STATUS,
        "scope_disclaimer": NON_COMPLETENESS_DISCLAIMER,
        "manifest_path": str(manifest_path),
        "manifest_hash": manifest["content_hash"],
        "coefficient_hash": solve["payload"]["coefficient_hash"],
        "rank": solve["payload"]["rank"],
        "augmented_rank": solve["payload"]["augmented_rank"],
        "nullity": solve["payload"]["nullity"],
        "holdout_checked": holdout["payload"]["checked"],
    }


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FormulaReconstructionError(message)


def _verify_equation_record(
    record: Mapping[str, Any], *, recompute_raw: bool
) -> None:
    required = {
        "source",
        "prime",
        "profile",
        "topology",
        "seeds",
        "backend_id",
        "kinematics_hash",
        "lineage",
        "row",
        "row_hash",
        "target",
        "equation_hash",
    }
    _require(isinstance(record, Mapping) and set(record) == required, "invalid equation shape")
    prime = record["prime"]
    row = record["row"]
    _require(isinstance(prime, int) and prime > 2, "invalid equation prime")
    _require(isinstance(row, list) and len(row) == 72, "equation row must have 72 columns")
    _require(all(isinstance(value, int) and 0 <= value < prime for value in row), "noncanonical row entry")
    _require(record["row_hash"] == hash_full_cut_row(row, prime), "row hash mismatch")
    _require(
        record["equation_hash"] == canonical_json_hash(_equation_science(record)),
        "equation hash mismatch",
    )
    topology = tuple(record["topology"])
    _require(topology in CUT_TOPOLOGIES, "unknown cut topology")
    _require(
        isinstance(record["target"], int) and 0 <= record["target"] < prime,
        "noncanonical raw target",
    )
    if not recompute_raw:
        return
    seeds = record["seeds"]
    if record["source"] == "full_cut":
        profile = record["profile"]
        _require(set(profile) == {"kind", "dimension"}, "invalid ambient profile")
        fresh = _full_equation_record(
            prime=prime,
            dimension=profile["dimension"],
            topology=topology,
            external_seed=seeds["external"],
            cut_seed=seeds["cut"],
            backend_id=record["backend_id"],
        )
    elif record["source"] == "dimension_cut":
        profile_payload = record["profile"]
        _require(
            set(profile_payload)
            == {"kind", "D_mom_ext", "D_pol_ext", "D_loop", "D_spin"},
            "invalid split profile",
        )
        profile = DimensionProfile(
            profile_payload["D_mom_ext"],
            profile_payload["D_pol_ext"],
            profile_payload["D_loop"],
            profile_payload["D_spin"],
        )
        fresh = _dimension_equation_record(
            prime=prime,
            profile=profile,
            topology=topology,
            external_seed=seeds["external"],
            cut_seed=seeds["cut"],
            backend_id=record["backend_id"],
        )
    else:
        raise FormulaReconstructionError("unknown raw equation source")
    _require(dict(record) == fresh, "raw row/target recomputation mismatch")


def _verify_raw_payload(
    payload: Mapping[str, Any],
    *,
    recompute_raw: bool,
    stage_spec: Mapping[str, Any] | None = None,
) -> None:
    _require(payload["schema"] == FORMULA_RECONSTRUCTION_SCHEMA, "raw schema mismatch")
    _require(payload["kind"] == "raw_training_system", "raw artifact kind mismatch")
    _require(payload["basis"] == _basis_payload(), "formula basis payload mismatch")
    config = payload["training_config"]
    _require(config["prime"] == 1_000_003, "training prime is not 1000003")
    _require(config["backend_id"] == T1_BACKEND_ID, "training backend is not T1")
    _require(config["samples_per_topology"] >= 7, "training schedule is too small")
    if stage_spec is not None:
        expected_config = _training_from_spec(stage_spec)
        _require(
            config
            == {
                "prime": expected_config.prime,
                "dimension": expected_config.dimension,
                "samples_per_topology": expected_config.samples_per_topology,
                "external_seed_base": expected_config.external_seed_base,
                "cut_seed_base": expected_config.cut_seed_base,
                "backend_id": expected_config.backend_id,
            },
            "raw training schedule differs from the effective StageSpec",
        )
    equations = payload["equations"]
    _require(payload["equation_count"] == len(equations), "training equation count mismatch")
    for equation in equations:
        _verify_equation_record(equation, recompute_raw=recompute_raw)
        _require(equation["source"] == "full_cut", "training equation did not use full_cut")
        _require(equation["prime"] == 1_000_003, "mixed training primes")
        _require(equation["backend_id"] == T1_BACKEND_ID, "non-T1 training equation")
    if stage_spec is not None:
        expected_config = _training_from_spec(stage_spec)
        for index, equation in enumerate(equations):
            topology = CUT_TOPOLOGIES[index % len(CUT_TOPOLOGIES)]
            _require(
                tuple(equation["topology"]) == topology
                and equation["profile"]
                == {"kind": "single_ambient", "dimension": expected_config.dimension}
                and equation["seeds"]
                == {
                    "external": expected_config.external_seed_base + 2 * index,
                    "cut": expected_config.cut_seed_base + 3 * index,
                },
                "training equation differs from the StageSpec seed/topology schedule",
            )
    topology_counts = Counter(tuple(equation["topology"]) for equation in equations)
    _require(
        topology_counts
        == Counter({topology: config["samples_per_topology"] for topology in CUT_TOPOLOGIES}),
        "training topology coverage mismatch",
    )
    seed_pairs = {
        (equation["seeds"]["external"], equation["seeds"]["cut"])
        for equation in equations
    }
    _require(len(seed_pairs) == len(equations), "training seeds are not independent")
    rows = [equation["row"] for equation in equations]
    targets = [equation["target"] for equation in equations]
    row_hashes = [equation["row_hash"] for equation in equations]
    _require(payload["row_hashes_hash"] == canonical_json_hash(row_hashes), "row hash-list mismatch")
    _require(payload["row_matrix_hash"] == canonical_json_hash(rows), "row matrix hash mismatch")
    _require(payload["target_vector_hash"] == canonical_json_hash(targets), "target vector hash mismatch")


def _verify_solve_payload(
    solve: Mapping[str, Any], raw: Mapping[str, Any]
) -> tuple[tuple[int, int], ...]:
    payload = solve["payload"]
    raw_payload = raw["payload"]
    equations = raw_payload["equations"]
    rows = [equation["row"] for equation in equations]
    targets = [equation["target"] for equation in equations]
    prime = 1_000_003
    solution, kernel, pivots = solve_affine_mod(rows, targets, prime, 72)
    rank = rank_mod_prime(rows, prime)
    augmented_rank = rank_mod_prime(
        [row + [target] for row, target in zip(rows, targets)], prime
    )
    _require(payload["schema"] == FORMULA_RECONSTRUCTION_SCHEMA, "solve schema mismatch")
    _require(payload["kind"] == "unique_coefficient_solution", "solve kind mismatch")
    _require(payload["status"] == UNIQUE_STATUS, "solve status overclaims or differs")
    _require(payload["scope_disclaimer"] == NON_COMPLETENESS_DISCLAIMER, "scope disclaimer mismatch")
    _require(payload["prime"] == prime, "stored solve prime mismatch")
    _require(payload["row_count"] == len(rows), "stored solve row count mismatch")
    _require(payload["column_count"] == 72, "stored solve column count mismatch")
    _require((rank, augmented_rank, len(kernel)) == (72, 72, 0), "system is not uniquely solvable")
    _require(payload["rank"] == rank, "stored rank mismatch")
    _require(payload["augmented_rank"] == augmented_rank, "stored augmented rank mismatch")
    _require(payload["nullity"] == len(kernel), "stored nullity mismatch")
    _require(payload["pivot_columns"] == pivots, "stored pivots mismatch")
    _require(payload["kernel_basis_mod_prime"] == kernel, "stored kernel mismatch")
    _require(payload["coefficients_mod_prime"] == solution, "stored modular solution mismatch")
    expected_lineage = {
        "basis_hash": raw_payload["basis"]["basis_hash"],
        "row_hashes_hash": raw_payload["row_hashes_hash"],
        "row_matrix_hash": raw_payload["row_matrix_hash"],
        "target_vector_hash": raw_payload["target_vector_hash"],
    }
    for name, expected in expected_lineage.items():
        _require(payload[name] == expected, f"solve {name} lineage mismatch")
    fractions = reconstruct_rational_vector(solution, prime)
    reconstruction_bound = isqrt((prime - 1) // 2)
    _require(
        payload["rational_reconstruction"]
        == {
            "algorithm": "bounded_extended_euclidean",
            "numerator_bound": reconstruction_bound,
            "denominator_bound": reconstruction_bound,
            "uniqueness_inequality": "2*A*B < modulus",
            "uniqueness_certified": True,
        },
        "rational reconstruction bound certificate mismatch",
    )
    records = _coefficient_records(fractions)
    _require(payload["coefficients"] == records, "exact rational reconstruction mismatch")
    _require(
        payload["q_coefficients"]
        == [record for record in records if record["name"] in Q_COLUMN_NAMES],
        "exact Q coefficient subset mismatch",
    )
    _require(payload["coefficient_hash"] == canonical_json_hash(records), "coefficient hash mismatch")
    residuals = [
        (sum(value * coefficient for value, coefficient in zip(row, solution)) - target)
        % prime
        for row, target in zip(rows, targets)
    ]
    _require(not any(residuals), "training residual is nonzero")
    _require(
        payload["training_residual_hash"] == canonical_json_hash(residuals),
        "training residual hash mismatch",
    )
    return fractions


def _verify_holdout_payload(
    holdout: Mapping[str, Any],
    solve: Mapping[str, Any],
    fractions: Sequence[tuple[int, int]],
    *,
    recompute_raw: bool,
    stage_spec: Mapping[str, Any],
) -> None:
    payload = holdout["payload"]
    _require(payload["schema"] == FORMULA_RECONSTRUCTION_SCHEMA, "holdout schema mismatch")
    _require(payload["kind"] == "sealed_holdout", "holdout kind mismatch")
    _require(payload["sealed"] is True, "holdout is not sealed")
    _require(payload["status"] == UNIQUE_STATUS, "holdout status mismatch")
    _require(payload["scope_disclaimer"] == NON_COMPLETENESS_DISCLAIMER, "holdout scope mismatch")
    _require(
        payload["coefficient_hash"] == solve["payload"]["coefficient_hash"],
        "holdout coefficient dependency mismatch",
    )
    _require(payload["basis_hash"] == solve["payload"]["basis_hash"], "holdout basis mismatch")
    equations = payload["equations"]
    checks = payload["checks"]
    _require(payload["equation_count"] == len(equations), "holdout equation count mismatch")
    _require(len(checks) == len(equations), "holdout check count mismatch")
    expected_suites = _holdouts_from_spec(stage_spec)
    _require(len(payload["suites"]) == len(expected_suites), "holdout suite count mismatch")
    _require(
        len(equations) == len(expected_suites) * len(CUT_TOPOLOGIES),
        "holdout equation count differs from the StageSpec schedule",
    )
    for suite_index, suite in enumerate(expected_suites):
        for topology_index, topology in enumerate(CUT_TOPOLOGIES):
            serial = suite_index * len(CUT_TOPOLOGIES) + topology_index
            equation = equations[serial]
            expected_profile: dict[str, Any]
            expected_source: str
            if suite.profile is None:
                expected_source = "full_cut"
                expected_profile = {
                    "kind": "single_ambient",
                    "dimension": suite.dimension,
                }
            else:
                expected_source = "dimension_cut"
                expected_profile = {
                    "kind": "split",
                    "D_mom_ext": suite.profile.D_mom_ext,
                    "D_pol_ext": suite.profile.D_pol_ext,
                    "D_loop": suite.profile.D_loop,
                    "D_spin": suite.profile.D_spin,
                }
            _require(
                equation["source"] == expected_source
                and equation["prime"] == suite.prime
                and equation["profile"] == expected_profile
                and tuple(equation["topology"]) == topology
                and equation["backend_id"] == suite.backend_id
                and equation["seeds"]
                == {
                    "external": suite.external_seed_base + 5 * serial,
                    "cut": suite.cut_seed_base + 7 * serial,
                },
                "holdout equation differs from the StageSpec seed/profile schedule",
            )
    recomputed_checks = []
    for equation in equations:
        _verify_equation_record(equation, recompute_raw=recompute_raw)
        _require(equation["backend_id"] == T2_BACKEND_ID, "holdout equation is not T2")
        observed = _evaluate_exact_on_record(fractions, equation)
        recomputed_checks.append(
            {
                "equation_hash": equation["equation_hash"],
                "observed": observed,
                "residual": (observed - equation["target"]) % equation["prime"],
            }
        )
    _require(checks == recomputed_checks, "holdout checks do not recompute")
    passed = sum(check["residual"] == 0 for check in recomputed_checks)
    _require(payload["checked"] == len(checks), "holdout checked count mismatch")
    _require(payload["passed"] == passed, "holdout passed count mismatch")
    _require(payload["all_passed"] is True and passed == len(checks), "holdout residual failure")

    by_signature: dict[tuple[int, str], set[tuple[int, ...]]] = {}
    has_separated = False
    for equation in equations:
        profile = equation["profile"]
        signature = (equation["prime"], canonical_json_hash(profile))
        by_signature.setdefault(signature, set()).add(tuple(equation["topology"]))
        if profile["kind"] == "split":
            has_separated |= profile["D_loop"] == 6 and profile["D_spin"] in (8, 10)
    for prime in (1_000_033, 1_000_037):
        _require(
            any(key[0] == prime and topologies == set(CUT_TOPOLOGIES)
                for key, topologies in by_signature.items()),
            f"fresh-prime all-topology coverage missing for {prime}",
        )
    _require(has_separated, "D_loop=6, D_spin=8/10 separated holdout missing")

    # Suite summaries are derived rather than trusted.
    for suite in payload["suites"]:
        matching = [
            equation for equation in equations
            if equation["prime"] == suite["prime"]
            and equation["backend_id"] == suite["backend_id"]
            and equation["profile"] == suite["profile"]
        ]
        _require(
            {tuple(equation["topology"]) for equation in matching}
            == set(CUT_TOPOLOGIES),
            "holdout suite topology summary mismatch",
        )
        _require(
            suite["equation_hashes_hash"]
            == canonical_json_hash([equation["equation_hash"] for equation in matching]),
            "holdout suite hash mismatch",
        )


def verify_formula_reconstruction_bundle(
    manifest_path: str | Path,
    *,
    expected_manifest_hash: str | None = None,
    recompute_raw: bool = True,
) -> dict[str, Any]:
    """Strictly verify hashes, dependencies, solve, residuals, and holdouts."""

    manifest_path = Path(manifest_path)
    dag = verify_bundle_manifest(
        manifest_path, expected_manifest_hash=expected_manifest_hash
    )
    manifest = read_artifact(manifest_path)
    members = {member["path"]: member for member in manifest["payload"]["members"]}
    expected_paths = {
        STAGE_SPEC_ARTIFACT_PATH,
        RAW_ARTIFACT_PATH,
        SOLVE_ARTIFACT_PATH,
        HOLDOUT_ARTIFACT_PATH,
    }
    _require(set(members) == expected_paths, "formula bundle member set mismatch")
    root = manifest_path.parent
    stage_spec = read_artifact(root / STAGE_SPEC_ARTIFACT_PATH)
    raw = read_artifact(root / RAW_ARTIFACT_PATH)
    solve = read_artifact(root / SOLVE_ARTIFACT_PATH)
    holdout = read_artifact(root / HOLDOUT_ARTIFACT_PATH)
    _require(
        stage_spec["artifact_type"] == "current_formula_effective_stage_spec",
        "effective StageSpec artifact type mismatch",
    )
    _require(stage_spec["upstream_hashes"] == [], "StageSpec unexpectedly has dependencies")
    _require(
        stage_spec["spec_hash"] == canonical_json_hash(stage_spec["payload"]),
        "effective StageSpec hash does not match its payload",
    )
    _validate_stage_spec(stage_spec["payload"])
    _require(
        stage_spec["payload"].get("basis_definitions")
        == CURRENT_FORMULA_BASIS_DEFINITIONS,
        "effective StageSpec basis definitions mismatch production semantics",
    )
    _require(
        raw["artifact_type"] == "current_formula_raw_training_system"
        and solve["artifact_type"] == "current_formula_unique_solution"
        and holdout["artifact_type"] == "current_formula_sealed_holdout",
        "formula artifact type mismatch",
    )
    _require(
        raw["upstream_hashes"] == [stage_spec["content_hash"]],
        "raw dependency is not exactly the effective StageSpec",
    )
    _require(
        solve["upstream_hashes"] == [raw["content_hash"]],
        "solve dependency is not exactly the raw system",
    )
    _require(
        holdout["upstream_hashes"] == [solve["content_hash"]],
        "holdout dependency is not exactly the solve",
    )
    _require(
        manifest["payload"]["root_hashes"] == [holdout["content_hash"]],
        "bundle root is not exactly the sealed holdout",
    )
    _verify_raw_payload(
        raw["payload"],
        recompute_raw=recompute_raw,
        stage_spec=stage_spec["payload"],
    )
    fractions = _verify_solve_payload(solve, raw)
    _verify_holdout_payload(
        holdout,
        solve,
        fractions,
        recompute_raw=recompute_raw,
        stage_spec=stage_spec["payload"],
    )
    return {
        "status": "PASS",
        "claim": UNIQUE_STATUS,
        "scope_disclaimer": NON_COMPLETENESS_DISCLAIMER,
        "manifest_hash": dag.manifest_hash,
        "artifact_count": dag.artifact_count,
        "rank": 72,
        "augmented_rank": 72,
        "nullity": 0,
        "coefficient_hash": solve["payload"]["coefficient_hash"],
        "holdout_checked": holdout["payload"]["checked"],
        "raw_recomputed": recompute_raw,
    }


__all__ = [
    "CUT_TOPOLOGIES",
    "DEFAULT_HOLDOUT_SUITES",
    "FORMULA_RECONSTRUCTION_SCHEMA",
    "FormulaReconstructionError",
    "HOLDOUT_ARTIFACT_PATH",
    "HoldoutSuite",
    "MANIFEST_PATH",
    "NON_COMPLETENESS_DISCLAIMER",
    "RAW_ARTIFACT_PATH",
    "SOLVE_ARTIFACT_PATH",
    "STAGE_SPEC_ARTIFACT_PATH",
    "TrainingConfig",
    "UNIQUE_STATUS",
    "build_formula_reconstruction_bundle",
    "collect_holdout_records",
    "collect_training_records",
    "make_holdout_artifact",
    "make_solve_artifact",
    "make_stage_spec_artifact",
    "make_training_artifact",
    "verify_formula_reconstruction_bundle",
]
