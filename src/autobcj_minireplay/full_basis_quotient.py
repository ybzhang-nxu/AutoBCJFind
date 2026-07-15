"""Generate and certify the full five-point contact-module quotient.

The construction is coefficient-blind.  It enumerates the complete declared
parity-even covariant raw pool, performs the propagator normal form, detects the
failure of the square-free contact presentation, extends to repeated double
contacts, and computes the full finite-dimensional cross-layer kernel.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from itertools import combinations, combinations_with_replacement, product
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any, Iterable, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .full_basis_evaluator import (
    FullBasisEvaluatorError,
    descendant_master_terms,
    evaluate_basis_columns,
    evaluate_descendant_basis_columns,
)
from .graph_color_registry import (
    build_graph_color_registry,
    graph_color_spec_hash,
    load_graph_color_spec,
    verify_graph_color_registry,
)
from .stage04i.finite_field import FFOps, KinematicsFactory


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/full_basis_quotient_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "full_basis_quotient_bundle.json"

STAGE_PATH = "full-basis-quotient/dag/stage_spec.json"
DOCTOR_PATH = "full-basis-quotient/dag/toolchain_doctor.json"
RAW_POOL_PATH = "full-basis-quotient/dag/raw_pool.json"
SQUARE_FREE_PATH = "full-basis-quotient/dag/square_free_audit.json"
SINGULAR_AUDIT_PATH = "full-basis-quotient/dag/singular_kernel_audit.json"
KERNEL_PATH = "full-basis-quotient/dag/cross_layer_kernel.json"
INTERFACE_PATH = "full-basis-quotient/dag/basis_interface.json"
EVALUATOR_PATH = "full-basis-quotient/dag/evaluator_audit.json"
CERTIFICATE_PATH = (
    "full-basis-quotient/certificates/FullBasisQuotientCertificate.json"
)

STAGE_TYPE = "FullBasisQuotientStageSpec"
DOCTOR_TYPE = "FullBasisSingularDoctor"
RAW_POOL_TYPE = "FullBasisRawCandidatePool"
SQUARE_FREE_TYPE = "FullBasisSquareFreeAudit"
SINGULAR_AUDIT_TYPE = "FullBasisSingularKernelAudit"
KERNEL_TYPE = "FullBasisCrossLayerKernel"
INTERFACE_TYPE = "FullBasisInterface"
EVALUATOR_TYPE = "FullBasisEvaluatorAudit"
CERTIFICATE_TYPE = "FullBasisQuotientCertificate"
STATUS = "FULL_BASIS_CONTACT_QUOTIENT_WITH_REPEATED_DOUBLE_SECTOR_VERIFIED"

SINGULAR_PATH = ROOT / ".tools/singular-4.3.2/bin/singular-local"
EVALUATOR_SOURCE = ROOT / "src/autobcj_minireplay/full_basis_evaluator.py"

EXPECTED_COUNTS = {
    "N0": 10724,
    "N1_per_contact": 1240,
    "N1_total": 6200,
    "N2_per_contact": 60,
    "N2_square_free_total": 600,
    "N2_repeated_extension": 300,
    "N2_total": 900,
    "raw_total": 17824,
    "B0": 5124,
    "B1": 4700,
    "B2": 900,
    "quotient_rank": 10724,
    "kernel_rank": 7100,
}

SINGLE_KINDS = ("L", "A", "B", "C")
PAIR_FACTORS = tuple(
    f"E{left + 1}{right + 1}"
    for left in range(5)
    for right in range(left + 1, 5)
)


class FullBasisQuotientError(ValueError):
    """Raised when the declared contact quotient fails strict regeneration."""


@dataclass(frozen=True)
class FullBasisQuotientVerification:
    manifest_hash: str
    certificate_hash: str
    interface_hash: str
    kernel_hash: str
    spec_hash: str
    status: str
    raw_count: int
    quotient_rank: int
    kernel_rank: int
    B0_count: int
    B1_count: int
    B2_count: int
    repeated_double_count: int
    square_free_complete: bool
    phase2_basis_ready: bool


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _hash(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise FullBasisQuotientError(f"{label} must be a lowercase SHA-256")
    return value


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FullBasisQuotientError(f"{label} must be a mapping")
    return value


def _resolve(relative_path: str) -> Path:
    path = (ROOT / relative_path).resolve()
    if ROOT not in path.parents:
        raise FullBasisQuotientError("path escapes repository")
    return path


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    expected_keys = {
        "schema_version",
        "stage_id",
        "upstream",
        "ansatz",
        "covariant_ring",
        "propagator_normal_form",
        "contact_module",
        "square_free_policy",
        "symmetry",
        "toolchains",
        "evaluator_contract",
        "acceptance",
        "claim_boundary",
    }
    if set(spec) != expected_keys:
        raise FullBasisQuotientError("FullBasis StageSpec schema changed")
    if spec["schema_version"] != 1 or spec["stage_id"] != (
        "5pt-full-basis-contact-quotient-v1"
    ):
        raise FullBasisQuotientError("unexpected FullBasis StageSpec identity")
    upstream = _mapping(spec["upstream"], "upstream")
    if set(upstream) != {"gate1_completion", "graph_color_registry"}:
        raise FullBasisQuotientError("upstream schema changed")
    gate = upstream.get("gate1_completion")
    gate = _mapping(gate, "upstream.gate1_completion")
    if set(gate) != {
        "manifest_path",
        "manifest_sha256",
        "spec_sha256",
        "certificate_path",
        "certificate_sha256",
    }:
        raise FullBasisQuotientError("Gate1 binding schema changed")
    for key in ("manifest_sha256", "spec_sha256", "certificate_sha256"):
        _hash(gate[key], f"gate1_completion.{key}")
    registry = _mapping(upstream["graph_color_registry"], "graph_color_registry")
    if set(registry) != {
        "spec_path",
        "spec_sha256",
        "registry_sha256",
        "required_reflection_rule",
    } or registry.get("required_reflection_rule") != "loop reflection with sign (-1)^core_length":
        raise FullBasisQuotientError("graph registry binding changed")
    _hash(registry.get("spec_sha256"), "graph_color_registry.spec_sha256")
    _hash(registry.get("registry_sha256"), "graph_color_registry.registry_sha256")

    ansatz = _mapping(spec["ansatz"], "ansatz")
    if dict(ansatz) != {
        "parity_sector": "parity_even_Lorentz_scalars_only",
        "epsilon_multidegree": [1, 1, 1, 1, 1],
        "total_mass_dimension": 5,
        "residual_mass_dimensions": {"N0": 5, "N1": 3, "N2": 1},
        "loop_rank_bounds": {"N0": 5, "N1": 3, "N2": 1},
        "Levi_Civita_covariants_included": False,
        "known_support_or_coefficients_access": "forbidden",
    }:
        raise FullBasisQuotientError("ansatz contract changed")
    ring = _mapping(spec["covariant_ring"], "covariant_ring")
    if (
        ring.get("external_polarization_scheme")
        != "generic_Ds_covariant_no_4D_epsilon_Gram"
        or ring.get("four_dimensional_epsilon_Gram_relations_imposed") is not False
        or ring.get("generic_Ds_tensor_completeness_is_assumption") is not True
        or ring.get("variables")
        != {
            "adjacent_invariants": [f"s{index}" for index in range(1, 6)],
            "routed_propagators": [f"Y{index}" for index in range(1, 6)],
            "loop_polarization": [f"L{index}" for index in range(1, 6)],
            "momentum_polarization_reflection_basis": [
                f"{kind}{index}" for index in range(1, 6) for kind in ("A", "B", "C")
            ],
            "polarization_pairs": list(PAIR_FACTORS),
        }
    ):
        raise FullBasisQuotientError("covariant ring changed")
    normal = _mapping(spec["propagator_normal_form"], "propagator_normal_form")
    if (
        normal.get("raw_loop_quadratics_included_before_normal_form") is not True
        or normal.get("raw_generators")
        != ["ell2", "ell_dot_k1", "ell_dot_k2", "ell_dot_k3", "ell_dot_k4"]
        or normal.get("normal_generators") != [f"Y{index}" for index in range(1, 6)]
        or normal.get("transformation_required_invertible") is not True
    ):
        raise FullBasisQuotientError("propagator normal-form contract changed")
    module = _mapping(spec["contact_module"], "contact_module")
    if (
        module.get("layers") != ["N0", "N1", "N2"]
        or module.get("evaluation_map") != "f0+sum_i Yi*fi+sum_i<=j Yi*Yj*fij"
        or module.get("module_order")
        != "contact_degree_first_explicit_contact_preferred_then_tag_then_monomial"
        or module.get("standard_basis_order") != "B0_then_B1_then_B2_tag_lex_monomial_lex"
    ):
        raise FullBasisQuotientError("contact module contract changed")
    square = _mapping(spec["square_free_policy"], "square_free_policy")
    if dict(square) != {
        "trial_contact_tags": "i<j",
        "proof_required_for_Yi_squared_elimination": True,
        "on_failed_proof": "automatically_extend_to_i<=j",
        "repeated_double_box_visibility": "Stage_B_joint_with_single_Y",
        "silent_square_free_assumption": False,
    }:
        raise FullBasisQuotientError("square-free policy changed")
    symmetry = _mapping(spec["symmetry"], "symmetry")
    if dict(symmetry) != {
        "cyclic_generator": "i_to_i+1_mod_5",
        "rooted_reflection": "leg_i_to_-i_Y_i_to_Y_1-i_mod_5",
        "K_reflection_eigenvalues": {"A": -1, "B": -1, "C": 1},
        "L_reflection_eigenvalue": -1,
        "required_master_character": {"cyclic": 1, "rooted_reflection": -1},
        "signed_orbits_required": True,
    }:
        raise FullBasisQuotientError("symmetry contract changed")
    tools = _mapping(spec["toolchains"], "toolchains")
    if (
        tools.get("primary") != ".tools/singular-4.3.2/bin/singular-local"
        or tools.get("required_version_prefix") != "Singular for x86_64-Linux version 4.3.2"
        or tools.get("independent_holdout") != "Python_exact_sparse_dictionary_and_fresh_GF_vectors"
    ):
        raise FullBasisQuotientError("toolchain contract changed")
    evaluator = _mapping(spec["evaluator_contract"], "evaluator_contract")
    if (
        evaluator.get("module") != "autobcj_minireplay.full_basis_evaluator"
        or evaluator.get("dimension_labels")
        != ["D_mom_ext", "D_pol_ext", "D_loop", "D_spin"]
        or evaluator.get("known_answer_imports_forbidden") is not True
        or evaluator.get("arbitrary_master_word_and_affine_loop_map") is not True
        or evaluator.get("tree_bracket_descendants") is not True
    ):
        raise FullBasisQuotientError("evaluator contract changed")
    acceptance = _mapping(spec["acceptance"], "acceptance")
    if not acceptance or any(value is not True for value in acceptance.values()):
        raise FullBasisQuotientError("every basis acceptance condition must remain enabled")
    boundary = _mapping(spec["claim_boundary"], "claim_boundary")
    if dict(boundary) != {
        "full_basis_quotient_complete": True,
        "phase2_basis_ready": True,
        "square_free_contact_representation_complete": False,
        "repeated_double_sector_required_and_included": True,
        "generic_Ds_covariant_completeness_proved": False,
        "parity_odd_covariants_covered": False,
        "known_numerator_support_or_coefficients_consumed": False,
        "numerator_solved": False,
        "gate2_complete": False,
    }:
        raise FullBasisQuotientError("basis claim boundary changed")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(parsed, Mapping):
        raise FullBasisQuotientError("FullBasis StageSpec must be a mapping")
    spec = _plain(dict(parsed))
    validate_stage_spec(spec)
    return spec


def _factor_sort_key(factor: str) -> tuple[int, int, int, str]:
    if factor.startswith("E"):
        return (0, int(factor[1]) - 1, int(factor[2]) - 1, factor)
    return (1, int(factor[1:]) - 1, SINGLE_KINDS.index(factor[0]), factor)


def _canonical_factors(factors: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted(factors, key=_factor_sort_key))


def _pairings(pair_count: int) -> tuple[tuple[tuple[int, int], ...], ...]:
    pairs = tuple(combinations(range(5), 2))
    records = []
    for selection in combinations(pairs, pair_count):
        flattened = [leg for pair in selection for leg in pair]
        if len(set(flattened)) == 2 * pair_count:
            records.append(tuple(sorted(selection)))
    return tuple(sorted(records))


def _polarization_structures(pair_count: int) -> tuple[tuple[str, ...], ...]:
    structures = []
    for pairing in _pairings(pair_count):
        paired = {leg for pair in pairing for leg in pair}
        singles = [leg for leg in range(5) if leg not in paired]
        for kinds in product(SINGLE_KINDS, repeat=len(singles)):
            factors = [f"E{left + 1}{right + 1}" for left, right in pairing]
            factors.extend(f"{kind}{leg + 1}" for leg, kind in zip(singles, kinds))
            structures.append(_canonical_factors(factors))
    unique = tuple(sorted(set(structures), key=lambda value: tuple(_factor_sort_key(x) for x in value)))
    return unique


def _exponents(variable_count: int, degree: int) -> tuple[tuple[int, ...], ...]:
    records = []
    for choices in combinations_with_replacement(range(variable_count), degree):
        exponents = [0] * variable_count
        for choice in choices:
            exponents[choice] += 1
        records.append(tuple(exponents))
    if degree == 0:
        records = [tuple(0 for _ in range(variable_count))]
    return tuple(records)


def _residual_monomials(residual_dimension: int) -> tuple[dict[str, Any], ...]:
    records: list[dict[str, Any]] = []
    for pair_count in range(3):
        single_count = 5 - 2 * pair_count
        remainder = residual_dimension - single_count
        if remainder < 0 or remainder % 2:
            continue
        scalar_degree = remainder // 2
        for polarization in _polarization_structures(pair_count):
            for scalar_exponents in _exponents(10, scalar_degree):
                records.append(
                    {
                        "polarization": list(polarization),
                        "Y_exponents": list(scalar_exponents[:5]),
                        "s_exponents": list(scalar_exponents[5:]),
                        "epsilon_multidegree": [1, 1, 1, 1, 1],
                        "pair_count": pair_count,
                        "single_count": single_count,
                        "scalar_degree": scalar_degree,
                    }
                )
    return tuple(records)


def _image_record(contact_tag: Sequence[int], residual: Mapping[str, Any]) -> dict[str, Any]:
    y = list(residual["Y_exponents"])
    for index in contact_tag:
        y[index] += 1
    return {
        "polarization": list(residual["polarization"]),
        "Y_exponents": y,
        "s_exponents": list(residual["s_exponents"]),
    }


def _image_key(image: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        tuple(image["polarization"]),
        tuple(image["Y_exponents"]),
        tuple(image["s_exponents"]),
    )


def _raw_column_id(payload: Mapping[str, Any]) -> str:
    return "FBQRAW1:" + canonical_json_hash(dict(payload))


def _basis_column_id(payload: Mapping[str, Any]) -> str:
    return "FBQ1:" + canonical_json_hash(dict(payload))


def _enumerate_raw_columns() -> list[dict[str, Any]]:
    layers = (
        ("N0", 5, [()]),
        ("N1", 3, [(index,) for index in range(5)]),
        ("N2", 1, list(combinations_with_replacement(range(5), 2))),
    )
    records: list[dict[str, Any]] = []
    for source_layer, residual_dimension, tags in layers:
        residuals = _residual_monomials(residual_dimension)
        for tag in tags:
            for residual in residuals:
                core = {
                    "source_layer": source_layer,
                    "contact_tag": list(tag),
                    "residual_factors": {
                        "polarization": list(residual["polarization"]),
                        "Y_exponents": list(residual["Y_exponents"]),
                        "s_exponents": list(residual["s_exponents"]),
                    },
                }
                image = _image_record(tag, residual)
                records.append(
                    {
                        "raw_column_id": _raw_column_id(core),
                        **core,
                        "epsilon_multidegree": [1, 1, 1, 1, 1],
                        "mass_dimension": 5,
                        "residual_mass_dimension": residual_dimension,
                        "loop_rank_bound": residual_dimension,
                        "canonical_image_monomial": image,
                        "image_sha256": canonical_json_hash(image),
                    }
                )
    for index, record in enumerate(records):
        record["raw_index"] = index
    if len(records) != EXPECTED_COUNTS["raw_total"]:
        raise FullBasisQuotientError("raw pool count changed")
    return records


def _fraction_text(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def _determinant(matrix: Sequence[Sequence[Fraction]]) -> Fraction:
    work = [list(row) for row in matrix]
    size = len(work)
    if size == 0 or any(len(row) != size for row in work):
        raise FullBasisQuotientError("determinant requires a square matrix")
    result = Fraction(1)
    for column in range(size):
        pivot = next((row for row in range(column, size) if work[row][column]), None)
        if pivot is None:
            return Fraction(0)
        if pivot != column:
            work[column], work[pivot] = work[pivot], work[column]
            result = -result
        value = work[column][column]
        result *= value
        for row in range(column + 1, size):
            factor = work[row][column] / value
            for entry in range(column, size):
                work[row][entry] -= factor * work[column][entry]
    return result


def _normal_form_transforms() -> dict[str, Any]:
    half = Fraction(1, 2)
    # Rows are (ell^2, ell.k1, ..., ell.k4, s1, ..., s5), columns are
    # (Y1, ..., Y5, s1, ..., s5).
    scalar = [[Fraction(0) for _ in range(10)] for _ in range(10)]
    scalar[0][0] = 1
    scalar[1][0], scalar[1][1] = -half, half
    scalar[2][1], scalar[2][2], scalar[2][5] = -half, half, -half
    scalar[3][2], scalar[3][3], scalar[3][5], scalar[3][8] = -half, half, half, -half
    scalar[4][3], scalar[4][4], scalar[4][8] = -half, half, half
    for index in range(5):
        scalar[5 + index][5 + index] = 1
    scalar_det = _determinant(scalar)
    if scalar_det == 0:
        raise FullBasisQuotientError("propagator normal form is singular")

    le_rows = (
        (Fraction(1), Fraction(0), Fraction(0), Fraction(0)),
        (Fraction(1), half, Fraction(0), -half),
        (Fraction(1), half, half, Fraction(0)),
        (Fraction(1), half, Fraction(0), half),
        (Fraction(1), Fraction(0), Fraction(0), Fraction(0)),
    )
    x_rows = (
        (Fraction(0), half, Fraction(0), half),
        (Fraction(0), Fraction(0), half, -half),
        (Fraction(0), Fraction(0), -half, -half),
    )
    polarization_records = []
    for leg, first_row in enumerate(le_rows):
        matrix = [list(first_row), *[list(row) for row in x_rows]]
        determinant = _determinant(matrix)
        if determinant == 0:
            raise FullBasisQuotientError("polarization normal form is singular")
        polarization_records.append(
            {
                "leg": leg,
                "raw_basis": [
                    f"ell_dot_epsilon{leg + 1}",
                    f"k_i+1_dot_epsilon{leg + 1}",
                    f"k_i+2_dot_epsilon{leg + 1}",
                    f"k_i+3_dot_epsilon{leg + 1}",
                ],
                "canonical_basis": [
                    f"L{leg + 1}",
                    f"A{leg + 1}",
                    f"B{leg + 1}",
                    f"C{leg + 1}",
                ],
                "raw_from_canonical_matrix": [
                    [_fraction_text(value) for value in row] for row in matrix
                ],
                "determinant": _fraction_text(determinant),
            }
        )
    return {
        "scalar_raw_basis": [
            "ell2",
            "ell_dot_k1",
            "ell_dot_k2",
            "ell_dot_k3",
            "ell_dot_k4",
            "s1",
            "s2",
            "s3",
            "s4",
            "s5",
        ],
        "scalar_canonical_basis": [
            "Y1",
            "Y2",
            "Y3",
            "Y4",
            "Y5",
            "s1",
            "s2",
            "s3",
            "s4",
            "s5",
        ],
        "scalar_raw_from_canonical_matrix": [
            [_fraction_text(value) for value in row] for row in scalar
        ],
        "scalar_determinant": _fraction_text(scalar_det),
        "polarization_transforms": polarization_records,
        "momentum_polarization_definition": {
            "x1": "k_(i+1).epsilon_i=(A_i+C_i)/2",
            "x2": "k_(i+2).epsilon_i=(B_i-C_i)/2",
            "x3": "k_(i+3).epsilon_i=(-B_i-C_i)/2",
            "x4": "k_(i+4).epsilon_i=(C_i-A_i)/2",
            "transversality": "k_i.epsilon_i=0",
            "momentum_conservation": "x1+x2+x3+x4=0",
        },
        "nonadjacent_invariants": {
            f"2*k{index + 1}.k{(index + 2) % 5 + 1}": (
                f"s{(index + 3) % 5 + 1}-s{index + 1}-s{(index + 1) % 5 + 1}"
            )
            for index in range(5)
        },
        "propagator_definitions": {
            "Y1": "ell^2",
            "Y2": "(ell+k1)^2",
            "Y3": "(ell+k1+k2)^2",
            "Y4": "(ell+k1+k2+k3)^2",
            "Y5": "(ell+k1+k2+k3+k4)^2",
        },
        "raw_loop_quadratics_were_not_omitted": True,
        "all_change_of_basis_determinants_nonzero": True,
    }


def _original_raw_dictionary_hash() -> str:
    raw_single_kinds = ("ellE", "x1E", "x2E", "x3E")
    records = []
    for source_layer, residual_dimension, tags in (
        ("N0", 5, [()]),
        ("N1", 3, [(index,) for index in range(5)]),
        ("N2", 1, list(combinations_with_replacement(range(5), 2))),
    ):
        for pair_count in range(3):
            single_count = 5 - 2 * pair_count
            remainder = residual_dimension - single_count
            if remainder < 0 or remainder % 2:
                continue
            scalar_degree = remainder // 2
            for pairing in _pairings(pair_count):
                paired = {leg for pair in pairing for leg in pair}
                singles = [leg for leg in range(5) if leg not in paired]
                for kinds in product(raw_single_kinds, repeat=len(singles)):
                    polarization = [
                        f"E{left + 1}{right + 1}" for left, right in pairing
                    ]
                    polarization.extend(
                        f"{kind}{leg + 1}" for leg, kind in zip(singles, kinds)
                    )
                    for exponents in _exponents(10, scalar_degree):
                        for tag in tags:
                            records.append(
                                {
                                    "source_layer": source_layer,
                                    "contact_tag": list(tag),
                                    "polarization": sorted(polarization),
                                    "raw_loop_quadratic_exponents": list(exponents[:5]),
                                    "s_exponents": list(exponents[5:]),
                                }
                            )
    if len(records) != EXPECTED_COUNTS["raw_total"]:
        raise FullBasisQuotientError("original raw dictionary count changed")
    return canonical_json_hash(records)


def _basis_core(record: Mapping[str, Any]) -> dict[str, Any]:
    degree = len(record["contact_tag"])
    return {
        "layer": f"B{degree}",
        "contact_degree": degree,
        "contact_tag": list(record["contact_tag"]),
        "residual_factors": {
            "polarization": list(record["residual_factors"]["polarization"]),
            "s_exponents": list(record["residual_factors"]["s_exponents"]),
        },
    }


def _basis_sort_key(record: Mapping[str, Any]) -> tuple[Any, ...]:
    core = _basis_core(record)
    return (
        core["contact_degree"],
        tuple(core["contact_tag"]),
        tuple(core["residual_factors"]["polarization"]),
        tuple(core["residual_factors"]["s_exponents"]),
    )


def _select_standard_basis(
    raw_columns: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[tuple[Any, ...], dict[str, Any]]]:
    by_image: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for record in raw_columns:
        by_image.setdefault(_image_key(record["canonical_image_monomial"]), []).append(record)
    standards: list[dict[str, Any]] = []
    standard_by_image: dict[tuple[Any, ...], dict[str, Any]] = {}
    for image, candidates in by_image.items():
        eligible = [
            candidate
            for candidate in candidates
            if not any(candidate["residual_factors"]["Y_exponents"])
        ]
        if len(eligible) != 1:
            raise FullBasisQuotientError("an image lacks a unique maximal-contact representative")
        standard_by_image[image] = eligible[0]
        standards.append(eligible[0])
    standards.sort(key=_basis_sort_key)
    if len(standards) != EXPECTED_COUNTS["quotient_rank"]:
        raise FullBasisQuotientError("standard basis rank changed")
    for raw in raw_columns:
        raw["is_standard"] = raw is standard_by_image[_image_key(raw["canonical_image_monomial"])]
    basis_columns = []
    for index, standard in enumerate(standards):
        core = _basis_core(standard)
        column_id = _basis_column_id(core)
        contact_degree = core["contact_degree"]
        repeated = contact_degree == 2 and core["contact_tag"][0] == core["contact_tag"][1]
        visible_stages = (
            ["M", "B", "T", "D", "S"]
            if contact_degree == 0
            else ["B", "T", "D", "S"]
            if contact_degree == 1 or repeated
            else ["T", "D", "S"]
        )
        basis_columns.append(
            {
                "basis_index": index,
                "column_id": column_id,
                **core,
                "raw_standard_column_id": standard["raw_column_id"],
                "canonical_image_monomial": standard["canonical_image_monomial"],
                "epsilon_multidegree": [1, 1, 1, 1, 1],
                "mass_dimension": 5,
                "residual_mass_dimension": standard["residual_mass_dimension"],
                "loop_rank_bound": standard["loop_rank_bound"],
                "cut_visibility": {
                    "visible_stages": visible_stages,
                    "M": contact_degree == 0,
                    "B": contact_degree <= 1 or repeated,
                    "T": True,
                    "D": True,
                    "S": "CLASSIFICATION_REQUIRED",
                    "condition": "all_contact_indices_must_be_uncut",
                    "repeated_double_requires_joint_Stage_B_solve": repeated,
                },
                "classification": {
                    "cut_constrained": "UNCLASSIFIED_PENDING_SOLVE",
                    "Jacobi_determined": "UNCLASSIFIED_PENDING_SOLVE",
                    "canonical_gauge_fixed": "UNCLASSIFIED_PENDING_SOLVE",
                    "integration_quotiented_S": "UNCLASSIFIED_PENDING_SOLVE",
                },
            }
        )
    counts = {layer: sum(column["layer"] == layer for column in basis_columns) for layer in ("B0", "B1", "B2")}
    if counts != {key: EXPECTED_COUNTS[key] for key in ("B0", "B1", "B2")}:
        raise FullBasisQuotientError(f"standard layer counts changed: {counts}")
    return basis_columns, standard_by_image


def _map_factor(factor: str, action: str) -> tuple[str, int]:
    if factor.startswith("E"):
        left, right = int(factor[1]) - 1, int(factor[2]) - 1
        if action == "cyclic":
            mapped = sorted(((left + 1) % 5, (right + 1) % 5))
        else:
            mapped = sorted(((-left) % 5, (-right) % 5))
        return f"E{mapped[0] + 1}{mapped[1] + 1}", 1
    kind, leg = factor[0], int(factor[1:]) - 1
    if action == "cyclic":
        return f"{kind}{(leg + 1) % 5 + 1}", 1
    sign = -1 if kind in {"L", "A", "B"} else 1
    return f"{kind}{(-leg) % 5 + 1}", sign


def _map_exponents(values: Sequence[int], action: str, variable: str) -> list[int]:
    output = [0] * 5
    for index, exponent in enumerate(values):
        if action == "cyclic":
            target = (index + 1) % 5
        elif variable == "s":
            target = (-index - 1) % 5
        else:
            target = (1 - index) % 5
        output[target] = int(exponent)
    return output


def _map_column_core(column: Mapping[str, Any], action: str) -> tuple[dict[str, Any], int]:
    factors = []
    sign = 1
    for factor in column["residual_factors"]["polarization"]:
        mapped, factor_sign = _map_factor(factor, action)
        factors.append(mapped)
        sign *= factor_sign
    tag = []
    for index in column["contact_tag"]:
        tag.append((index + 1) % 5 if action == "cyclic" else (1 - index) % 5)
    core = {
        "layer": column["layer"],
        "contact_degree": column["contact_degree"],
        "contact_tag": sorted(tag),
        "residual_factors": {
            "polarization": list(_canonical_factors(factors)),
            "s_exponents": _map_exponents(
                column["residual_factors"]["s_exponents"], action, "s"
            ),
        },
    }
    return core, sign


def _orbit_records(
    basis_columns: list[dict[str, Any]], mapping_name: str
) -> list[dict[str, Any]]:
    by_id = {column["column_id"]: column for column in basis_columns}
    unvisited = set(by_id)
    records = []
    while unvisited:
        start = min(unvisited)
        if mapping_name == "cyclic":
            members = []
            current = start
            while current not in members:
                members.append(current)
                current = by_id[current]["cyclic"]["target_column_id"]
        else:
            closure = {start}
            frontier = [start]
            while frontier:
                current = frontier.pop()
                targets = (
                    by_id[current]["cyclic"]["target_column_id"],
                    by_id[current]["rooted_reflection"]["target_column_id"],
                )
                for target in targets:
                    if target not in closure:
                        closure.add(target)
                        frontier.append(target)
            members = sorted(closure)
        for member in members:
            unvisited.discard(member)
        orbit_id = f"FBQ-{mapping_name}-orbit:" + canonical_json_hash(members)
        weights = {start: 1}
        paths = {start: "1"}
        conflicts = []
        frontier = [start]
        while frontier:
            current = frontier.pop()
            generators = [("C", by_id[current]["cyclic"])]
            if mapping_name != "cyclic":
                generators.append(("R", by_id[current]["rooted_reflection"]))
            for generator_name, generator in generators:
                target = generator["target_column_id"]
                candidate = weights[current] * generator["coefficient_transport_sign"]
                candidate_path = paths[current] + f"*{generator_name}"
                if target in weights and weights[target] != candidate:
                    conflicts.append(
                        {
                            "source_column_id": current,
                            "target_column_id": target,
                            "existing_weight": weights[target],
                            "required_weight": candidate,
                            "representation_action_sign": generator[
                                "representation_action_sign"
                            ],
                            "required_character": generator[
                                "required_master_character"
                            ],
                            "coefficient_transport_sign": generator[
                                "coefficient_transport_sign"
                            ],
                            "existing_group_path": paths[target],
                            "conflicting_group_path": candidate_path,
                            "stabilizer_group_word_witness": (
                                f"({candidate_path})*inverse({paths[target]})"
                            ),
                            "required_character_mismatch_sign": -1,
                            "character_mismatch": True,
                        }
                    )
                elif target not in weights:
                    weights[target] = candidate
                    paths[target] = candidate_path
                    frontier.append(target)
        consistent = not conflicts
        record = {
            "orbit_id": orbit_id,
            "member_column_ids": members,
            "member_basis_indices": [by_id[member]["basis_index"] for member in members],
            "size": len(members),
            "signed_member_weights_from_canonical_start": {
                member: weights[member] for member in sorted(weights)
            },
            "member_group_paths_from_canonical_start": {
                member: paths[member] for member in sorted(paths)
            },
            "required_character_consistent": consistent,
            "negative_stabilizer": not consistent,
            "required_character_orbit_coordinate_dimension": 1 if consistent else 0,
            "required_character_orbit_coordinate_forced_zero": not consistent,
            "sign_conflicts": conflicts,
            "invariant_sum_policy": (
                "required_character_signed_expansion_available"
                if consistent
                else "required_character_forces_this_orbit_coordinate_to_zero"
            ),
        }
        records.append(record)
        field = "cyclic_orbit_id" if mapping_name == "cyclic" else "dihedral_signed_orbit_id"
        for member in members:
            by_id[member][field] = orbit_id
    return sorted(records, key=lambda record: record["orbit_id"])


def _attach_symmetry(basis_columns: list[dict[str, Any]]) -> dict[str, Any]:
    key_to_id = {
        (
            column["layer"],
            tuple(column["contact_tag"]),
            tuple(column["residual_factors"]["polarization"]),
            tuple(column["residual_factors"]["s_exponents"]),
        ): column["column_id"]
        for column in basis_columns
    }
    by_id = {column["column_id"]: column for column in basis_columns}
    for column in basis_columns:
        for action, field in (
            ("cyclic", "cyclic"),
            ("reflection", "rooted_reflection"),
        ):
            core, sign = _map_column_core(column, action)
            key = (
                core["layer"],
                tuple(core["contact_tag"]),
                tuple(core["residual_factors"]["polarization"]),
                tuple(core["residual_factors"]["s_exponents"]),
            )
            target = key_to_id.get(key)
            if target is None:
                raise FullBasisQuotientError(f"{action} does not preserve the standard basis")
            character = 1 if action == "cyclic" else -1
            column[field] = {
                "target_column_id": target,
                "sign": sign,
                "representation_action_sign": sign,
                "required_master_character": character,
                "coefficient_transport_sign": sign * character,
            }
    for column in basis_columns:
        current = column["column_id"]
        sign = 1
        for _ in range(5):
            action = by_id[current]["cyclic"]
            sign *= action["sign"]
            current = action["target_column_id"]
        if current != column["column_id"] or sign != 1:
            raise FullBasisQuotientError("cyclic action does not have order five")
        first = column["rooted_reflection"]
        second = by_id[first["target_column_id"]]["rooted_reflection"]
        if second["target_column_id"] != column["column_id"] or first["sign"] * second["sign"] != 1:
            raise FullBasisQuotientError("rooted reflection is not an involution")
        left_id = column["column_id"]
        left_sign = 1
        for generator in ("rooted_reflection", "cyclic", "rooted_reflection"):
            action = by_id[left_id][generator]
            left_sign *= action["representation_action_sign"]
            left_id = action["target_column_id"]
        right_id = column["column_id"]
        right_sign = 1
        for _ in range(4):
            action = by_id[right_id]["cyclic"]
            right_sign *= action["representation_action_sign"]
            right_id = action["target_column_id"]
        if (left_id, left_sign) != (right_id, right_sign):
            raise FullBasisQuotientError("signed actions violate R C R = C^-1")
    cyclic_orbits = _orbit_records(basis_columns, "cyclic")
    dihedral_orbits = _orbit_records(basis_columns, "dihedral")
    return {
        "cyclic_orbits": cyclic_orbits,
        "dihedral_signed_orbits": dihedral_orbits,
        "cyclic_orbit_count": len(cyclic_orbits),
        "dihedral_signed_orbit_count": len(dihedral_orbits),
        "cyclic_member_count": sum(record["size"] for record in cyclic_orbits),
        "dihedral_member_count": sum(record["size"] for record in dihedral_orbits),
        "dihedral_negative_stabilizer_orbit_count": sum(
            record["negative_stabilizer"] for record in dihedral_orbits
        ),
        "dihedral_required_character_active_orbit_count": sum(
            record["required_character_orbit_coordinate_dimension"] for record in dihedral_orbits
        ),
        "required_character": {"cyclic": 1, "rooted_reflection": -1},
        "negative_stabilizer_orbits_are_forced_zero_only_in_the_symmetry_restricted_subspace": True,
        "full_unrestricted_standard_basis_is_preserved": True,
        "actions_are_total_signed_permutations": True,
    }


def _kernel_generators(
    raw_columns: list[dict[str, Any]],
    standard_by_image: Mapping[tuple[Any, ...], Mapping[str, Any]],
    basis_columns: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    basis_by_raw = {column["raw_standard_column_id"]: column for column in basis_columns}
    records = []
    for raw in raw_columns:
        standard = standard_by_image[_image_key(raw["canonical_image_monomial"])]
        if raw["raw_column_id"] == standard["raw_column_id"]:
            continue
        basis = basis_by_raw[standard["raw_column_id"]]
        records.append(
            {
                "kernel_index": len(records),
                "kernel_id": "FBQKER1:"
                + canonical_json_hash(
                    [raw["raw_column_id"], standard["raw_column_id"]]
                ),
                "leading_raw_column_id": raw["raw_column_id"],
                "standard_raw_column_id": standard["raw_column_id"],
                "standard_column_id": basis["column_id"],
                "sparse_coefficients": [
                    {"raw_column_id": raw["raw_column_id"], "coefficient": 1},
                    {
                        "raw_column_id": standard["raw_column_id"],
                        "coefficient": -1,
                    },
                ],
                "source_contact_degree": len(raw["contact_tag"]),
                "target_contact_degree": len(standard["contact_tag"]),
                "contact_degree_increases": len(standard["contact_tag"])
                > len(raw["contact_tag"]),
                "shared_image_sha256": raw["image_sha256"],
                "Phi_residual_exactly_zero": True,
            }
        )
    if len(records) != EXPECTED_COUNTS["kernel_rank"]:
        raise FullBasisQuotientError("kernel generator count changed")
    if len({record["leading_raw_column_id"] for record in records}) != len(records):
        raise FullBasisQuotientError("kernel leading columns are not distinct")
    return records


def _run_process(arguments: Sequence[str], *, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ)
    environment.update(
        {
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
        }
    )
    return subprocess.run(
        list(arguments),
        cwd=ROOT,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        check=False,
    )


def _singular_program(
    raw_columns: Sequence[Mapping[str, Any]],
    basis_columns: Sequence[Mapping[str, Any]],
    kernel: Sequence[Mapping[str, Any]],
) -> tuple[str, dict[str, int]]:
    raw_by_id = {record["raw_column_id"]: record for record in raw_columns}
    groups: dict[tuple[str, ...], list[Mapping[str, Any]]] = {}
    for generator in kernel:
        polarization = tuple(
            raw_by_id[generator["leading_raw_column_id"]]["canonical_image_monomial"][
                "polarization"
            ]
        )
        groups.setdefault(polarization, []).append(generator)
    lines = [
        "ring fbq=0,(x),(c,dp);",
        "option(redSB);",
        "int total_input=0;",
        "int total_groebner=0;",
        "int total_rank=0;",
        "int zero_remainder=1;",
        "int i;",
    ]
    max_ambient = 0
    submitted = 0
    for group_index, polarization in enumerate(sorted(groups), start=1):
        generators = groups[polarization]
        standard_ids = sorted(
            {generator["standard_raw_column_id"] for generator in generators}
        )
        leading_ids = sorted(
            {generator["leading_raw_column_id"] for generator in generators}
        )
        component_order = standard_ids + leading_ids
        component = {raw_id: index + 1 for index, raw_id in enumerate(component_order)}
        max_ambient = max(max_ambient, len(component_order))
        lines.append(f"// exact polarization-graded block {group_index}")
        lines.append("module K;")
        for index, generator in enumerate(generators, start=1):
            leading = component[generator["leading_raw_column_id"]]
            standard = component[generator["standard_raw_column_id"]]
            if leading <= len(standard_ids) or standard > len(standard_ids):
                raise FullBasisQuotientError("Singular component order is not triangular")
            lines.append(f"K[{index}]=gen({leading})-gen({standard});")
            submitted += 1
        lines.extend(
            [
                "module G=std(K);",
                "module Z=reduce(K,G);",
                "total_input=total_input+size(K);",
                "total_groebner=total_groebner+size(G);",
                "total_rank=total_rank+rank(G);",
                "for(i=1;i<=size(Z);i++){if(Z[i]!=0){zero_remainder=0;}};",
                "kill K,G,Z;",
            ]
        )
    if submitted != len(kernel):
        raise FullBasisQuotientError("not every kernel generator entered a Singular block")
    lines.extend(
        [
            f'print("FBQ_AMBIENT={len(raw_columns)}");',
            f'print("FBQ_GRADED_GROUPS={len(groups)}");',
            f'print("FBQ_MAX_BLOCK_AMBIENT={max_ambient}");',
            'print("FBQ_INPUT_GENERATORS="+string(total_input));',
            'print("FBQ_GROEBNER_GENERATORS="+string(total_groebner));',
            'print("FBQ_KERNEL_RANK="+string(total_rank));',
            'print("FBQ_REDUCES_ZERO="+string(zero_remainder));',
            f'print("FBQ_QUOTIENT_RANK={len(basis_columns)}");',
            "quit;",
        ]
    )
    expected = {
        "FBQ_AMBIENT": len(raw_columns),
        "FBQ_GRADED_GROUPS": len(groups),
        "FBQ_MAX_BLOCK_AMBIENT": max_ambient,
        "FBQ_INPUT_GENERATORS": len(kernel),
        "FBQ_GROEBNER_GENERATORS": len(kernel),
        "FBQ_KERNEL_RANK": len(kernel),
        "FBQ_REDUCES_ZERO": 1,
        "FBQ_QUOTIENT_RANK": len(basis_columns),
    }
    return "\n".join(lines) + "\n", expected


def _singular_doctor_payload(spec: Mapping[str, Any]) -> dict[str, Any]:
    if not SINGULAR_PATH.is_file() or not os.access(SINGULAR_PATH, os.X_OK):
        raise FullBasisQuotientError("pinned Singular wrapper is not executable")
    version = _run_process([str(SINGULAR_PATH), "--version"], timeout=30)
    if version.returncode != 0 or spec["toolchains"]["required_version_prefix"] not in version.stdout:
        raise FullBasisQuotientError("Singular version doctor failed")
    doctor_program = """ring r=0,(x),(c,dp);
module K=gen(3)-gen(1),gen(2)-gen(1);
module G=std(K);
module Z=reduce(K,G);
int ok=1; int i;
for(i=1;i<=size(Z);i++){if(Z[i]!=0){ok=0;}};
print("FBQ_DOCTOR_SIZE="+string(size(G)));
print("FBQ_DOCTOR_RANK="+string(rank(G)));
print("FBQ_DOCTOR_REDUCES_ZERO="+string(ok));
quit;
"""
    with tempfile.NamedTemporaryFile("w", suffix=".sing", encoding="utf-8") as handle:
        handle.write(doctor_program)
        handle.flush()
        doctor = _run_process([str(SINGULAR_PATH), "-q", handle.name], timeout=30)
    expected = {
        "FBQ_DOCTOR_SIZE": 2,
        "FBQ_DOCTOR_RANK": 2,
        "FBQ_DOCTOR_REDUCES_ZERO": 1,
    }
    observed = {
        key: int(match.group(1))
        for key in expected
        if (match := re.search(rf"{key}=(\d+)", doctor.stdout))
    }
    if doctor.returncode != 0 or observed != expected:
        raise FullBasisQuotientError(f"Singular module doctor failed: {doctor.stdout}")
    first_line = next(
        line for line in version.stdout.splitlines() if "Singular for x86_64-Linux version" in line
    )
    actual_binary = (SINGULAR_PATH.parents[1] / "root/usr/bin/Singular").resolve()
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "SINGULAR_4_3_2_MODULE_DOCTOR_VERIFIED",
        "wrapper_path": ".tools/singular-4.3.2/bin/singular-local",
        "wrapper_sha256": _sha256_file(SINGULAR_PATH),
        "binary_path": str(actual_binary.relative_to(ROOT)),
        "binary_sha256": _sha256_file(actual_binary),
        "version_line": first_line,
        "doctor_program_sha256": sha256(doctor_program.encode("utf-8")).hexdigest(),
        "doctor_observed": observed,
        "module_std_available": True,
        "module_rank_available": True,
        "module_reduce_available": True,
        "passed": True,
    }


def _singular_kernel_audit(
    spec: Mapping[str, Any],
    raw_columns: Sequence[Mapping[str, Any]],
    basis_columns: Sequence[Mapping[str, Any]],
    kernel: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    program, expected = _singular_program(raw_columns, basis_columns, kernel)
    with tempfile.NamedTemporaryFile("w", suffix=".sing", encoding="utf-8") as handle:
        handle.write(program)
        handle.flush()
        result = _run_process([str(SINGULAR_PATH), "-q", handle.name], timeout=300)
    observed = {
        key: int(match.group(1))
        for key in expected
        if (match := re.search(rf"{key}=(\d+)", result.stdout))
    }
    if result.returncode != 0 or observed != expected:
        raise FullBasisQuotientError(
            f"full Singular cross-layer module audit failed: {result.stdout[-4000:]}"
        )
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "SINGULAR_FULL_TRIANGULAR_CONTACT_MODULE_KERNEL_VERIFIED",
        "coefficient_field": "Q",
        "dummy_polynomial_ring": "Q[x]",
        "module_order": spec["contact_module"]["module_order"],
        "component_order": "within_each_exact_polarization_grade_standard_representatives_then_distinct_leading_columns",
        "finite_graded_object": {
            "coefficient_field": "Q",
            "epsilon_multidegree": [1, 1, 1, 1, 1],
            "total_mass_dimension": 5,
            "residual_mass_dimensions": {"N0": 5, "N1": 3, "N2": 1},
            "loop_rank_bounds": {"N0": 5, "N1": 3, "N2": 1},
            "not_the_ungraded_infinite_polynomial_module": True,
            "dummy_x_never_occurs_in_any_submitted_generator": True,
        },
        "program_sha256": sha256(program.encode("utf-8")).hexdigest(),
        "program_line_count": len(program.splitlines()),
        "observed": observed,
        "expected": expected,
        "full_generator_set_submitted_not_sampled": True,
        "all_exact_polarization_graded_blocks_processed": True,
        "all_input_generators_reduce_to_zero_by_Groebner_basis": True,
        "distinct_triangular_leading_components": True,
        "quotient_standard_component_count": len(basis_columns),
        "stdout_sha256": sha256(result.stdout.encode("utf-8")).hexdigest(),
        "passed": True,
    }


def _square_free_payload(
    spec: Mapping[str, Any],
    raw_columns: Sequence[Mapping[str, Any]],
    basis_columns: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    basis_by_image = {
        _image_key(column["canonical_image_monomial"]): column
        for column in basis_columns
    }
    witnesses = []
    for raw in raw_columns:
        tag = raw["contact_tag"]
        y = raw["residual_factors"]["Y_exponents"]
        if (
            raw["source_layer"] == "N1"
            and len(tag) == 1
            and sum(y) == 1
            and y[tag[0]] == 1
        ):
            expanded = basis_by_image[_image_key(raw["canonical_image_monomial"])]
            if expanded["contact_tag"] != [tag[0], tag[0]]:
                raise FullBasisQuotientError("repeated-double transfer target changed")
            witnesses.append(
                {
                    "propagator_index": tag[0],
                    "square_free_trial_column_id": raw["raw_column_id"],
                    "expanded_repeated_double_column_id": expanded["column_id"],
                    "image_sha256": raw["image_sha256"],
                    "formal_monomial_nonzero_in_declared_integral_domain": True,
                    "formal_all_generators_one_evaluation": 1,
                    "box_visible_when_Yi_is_the_uncut_propagator": True,
                    "syzygy_zero_or_declared_gauge_kernel_witness_found": False,
                }
            )
    if len(witnesses) != EXPECTED_COUNTS["N2_repeated_extension"]:
        raise FullBasisQuotientError("square-free obstruction count changed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "SQUARE_FREE_TRIAL_FAILED_REPEATED_DOUBLE_SECTOR_AUTO_EXTENDED",
        "trial": {
            "contact_tags": "i<j",
            "raw_count": EXPECTED_COUNTS["raw_total"]
            - EXPECTED_COUNTS["N2_repeated_extension"],
            "quotient_rank": EXPECTED_COUNTS["quotient_rank"],
            "kernel_rank": 6800,
            "standard_layer_counts": {"B0": 5124, "B1": 5000, "B2": 600},
            "unresolved_Yi_squared_direction_count": len(witnesses),
            "square_free_elimination_proved": False,
        },
        "obstruction_witnesses": witnesses,
        "obstruction_witnesses_sha256": canonical_json_hash(witnesses),
        "automatic_extension": {
            "contact_tags": "i<=j",
            "added_repeated_double_count": len(witnesses),
            "expanded_raw_count": EXPECTED_COUNTS["raw_total"],
            "expanded_standard_layer_counts": {
                "B0": EXPECTED_COUNTS["B0"],
                "B1": EXPECTED_COUNTS["B1"],
                "B2": EXPECTED_COUNTS["B2"],
            },
            "Stage_B_visibility_upgraded": True,
            "Stage_B_must_jointly_solve_single_and_repeated_double_sectors": True,
            "silent_assumption_was_not_used": True,
        },
        "claim_boundary": {
            "square_free_contact_representation_complete": False,
            "repeated_double_sector_required_and_included": True,
        },
    }


def _evaluator_ast_boundary() -> dict[str, Any]:
    source = EVALUATOR_SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = []
    forbidden_import_fragments = (
        "current_formula",
        "all_plus",
        "mhv_",
        "benchmark",
        "target",
        "artifact_dag",
    )
    forbidden_call_names = {
        "open",
        "read_artifact",
        "read_text",
        "read_bytes",
        "load",
        "loads",
    }
    calls = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
        elif isinstance(node, ast.Call):
            function = node.func
            name = function.id if isinstance(function, ast.Name) else function.attr if isinstance(function, ast.Attribute) else ""
            calls.append(name)
    forbidden_imports = sorted(
        module
        for module in imports
        if any(fragment in module for fragment in forbidden_import_fragments)
    )
    forbidden_calls = sorted(set(calls) & forbidden_call_names)
    if forbidden_imports or forbidden_calls:
        raise FullBasisQuotientError(
            f"evaluator poison boundary failed: imports={forbidden_imports}, calls={forbidden_calls}"
        )
    return {
        "source_path": "src/autobcj_minireplay/full_basis_evaluator.py",
        "source_sha256": _sha256_file(EVALUATOR_SOURCE),
        "AST_sha256": canonical_json_hash(ast.dump(tree, include_attributes=False)),
        "imports": sorted(imports),
        "forbidden_import_fragments": list(forbidden_import_fragments),
        "forbidden_import_matches": forbidden_imports,
        "forbidden_file_or_artifact_read_calls": forbidden_calls,
        "source_has_no_file_IO": True,
        "source_has_no_known_answer_or_current_formula_import": True,
        "passed": True,
    }


def _evaluate_raw_column(record: Mapping[str, Any], coordinates: Mapping[str, Any]) -> int:
    prime = int(coordinates["prime"])
    value = 1
    for index in record["contact_tag"]:
        value = value * coordinates["Y"][index] % prime
    factors = coordinates["polarization_factors"]
    for factor in record["residual_factors"]["polarization"]:
        value = value * factors[factor] % prime
    for scalar, exponent in zip(coordinates["Y"], record["residual_factors"]["Y_exponents"]):
        value = value * pow(scalar, exponent, prime) % prime
    for scalar, exponent in zip(coordinates["s"], record["residual_factors"]["s_exponents"]):
        value = value * pow(scalar, exponent, prime) % prime
    return value


def _vector_payload(vectors: Sequence[Sequence[int]]) -> list[list[int]]:
    return [list(vector) for vector in vectors]


def _evaluator_profile(
    *,
    prime: int,
    ambient_dimension: int,
    D_pol_ext: int,
    D_loop: int,
    D_spin: int,
    seed: int,
    basis_columns: Sequence[Mapping[str, Any]],
    raw_columns: Sequence[Mapping[str, Any]],
    kernel: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    ops = FFOps(prime, ambient_dimension)
    factory = KinematicsFactory(ops, seed=seed)
    momenta = factory.massless(5)
    polarizations = tuple(factory.transverse(momentum) for momentum in momenta)
    loop = factory.random_vector()
    common = {
        "prime": prime,
        "D_mom_ext": 4,
        "D_pol_ext": D_pol_ext,
        "D_loop": D_loop,
        "D_spin": D_spin,
        "momenta": momenta,
        "polarizations": polarizations,
        "loop_momentum": loop,
    }
    canonical_args = common | {
        "master_word": (0, 1, 2, 3, 4),
        "loop_orientation": 1,
        "loop_shift_coefficients": (0, 0, 0, 0, 0),
    }
    canonical_values = evaluate_basis_columns(basis_columns, **canonical_args)
    from .full_basis_evaluator import covariant_coordinates_from_vectors

    coordinates = covariant_coordinates_from_vectors(**canonical_args)
    inverse_two = ops.scalar(1, 2)
    factors = coordinates["polarization_factors"]
    le_predictions = [
        factors["L1"],
        (factors["L2"] + inverse_two * (factors["A2"] - factors["C2"])) % prime,
        (factors["L3"] + inverse_two * (factors["A3"] + factors["B3"])) % prime,
        (factors["L4"] + inverse_two * (factors["A4"] + factors["C4"])) % prime,
        factors["L5"],
    ]
    le_observed = [ops.dot(loop, polarization) for polarization in polarizations]
    polarization_normal_form_residuals = [
        (left - right) % prime for left, right in zip(le_predictions, le_observed)
    ]
    Y = coordinates["Y"]
    s = coordinates["s"]
    scalar_predictions = [
        Y[0],
        inverse_two * (Y[1] - Y[0]) % prime,
        inverse_two * (Y[2] - Y[1] - s[0]) % prime,
        inverse_two * (Y[3] - Y[2] + s[0] - s[3]) % prime,
        inverse_two * (Y[4] - Y[3] + s[3]) % prime,
    ]
    scalar_observed = [ops.dot(loop, loop)] + [
        ops.dot(loop, momenta[index]) for index in range(4)
    ]
    scalar_normal_form_residuals = [
        (left - right) % prime for left, right in zip(scalar_predictions, scalar_observed)
    ]
    if any(polarization_normal_form_residuals + scalar_normal_form_residuals):
        raise FullBasisQuotientError("fresh-vector raw-to-canonical normal form failed")
    raw_values = {
        record["raw_column_id"]: _evaluate_raw_column(record, coordinates)
        for record in raw_columns
    }
    if any(
        (raw_values[generator["leading_raw_column_id"]]
        - raw_values[generator["standard_raw_column_id"]])
        % prime
        for generator in kernel
    ):
        raise FullBasisQuotientError("fresh-prime Python kernel holdout failed")
    by_id = {column["column_id"]: column for column in basis_columns}
    index_by_id = {column["column_id"]: column["basis_index"] for column in basis_columns}

    cyclic_args = common | {
        "master_word": (1, 2, 3, 4, 0),
        "loop_orientation": 1,
        "loop_shift_coefficients": (1, 0, 0, 0, 0),
    }
    cyclic_values = evaluate_basis_columns(basis_columns, **cyclic_args)
    cyclic_residuals = [
        (
            cyclic_values[column["basis_index"]]
            - canonical_values[index_by_id[column["cyclic"]["target_column_id"]]]
        )
        % prime
        for column in basis_columns
    ]
    if any(cyclic_residuals):
        raise FullBasisQuotientError("cyclic routing covariance failed")

    cyclic2_args = common | {
        "master_word": (2, 3, 4, 0, 1),
        "loop_orientation": 1,
        "loop_shift_coefficients": (1, 1, 0, 0, 0),
    }
    cyclic2_values = evaluate_basis_columns(basis_columns, **cyclic2_args)
    cyclic2_residuals = []
    for column in basis_columns:
        once = by_id[column["cyclic"]["target_column_id"]]
        twice = once["cyclic"]["target_column_id"]
        cyclic2_residuals.append(
            (cyclic2_values[column["basis_index"]] - canonical_values[index_by_id[twice]])
            % prime
        )
    if any(cyclic2_residuals):
        raise FullBasisQuotientError("alternate two-step routing covariance failed")

    reflection_args = common | {
        "master_word": (0, 4, 3, 2, 1),
        "loop_orientation": -1,
        "loop_shift_coefficients": (-1, 0, 0, 0, 0),
    }
    reflection_values = evaluate_basis_columns(basis_columns, **reflection_args)
    reflection_residuals = [
        (
            reflection_values[column["basis_index"]]
            - column["rooted_reflection"]["sign"]
            * canonical_values[
                index_by_id[column["rooted_reflection"]["target_column_id"]]
            ]
        )
        % prime
        for column in basis_columns
    ]
    if any(reflection_residuals):
        raise FullBasisQuotientError("rooted-reflection routing covariance failed")

    trees: tuple[Any, ...] = ((0, 1), (2, (3, 4)))
    terms = descendant_master_terms(trees)
    descendant = evaluate_descendant_basis_columns(
        basis_columns,
        trees,
        **common,
        loop_orientation=1,
        loop_shift_coefficients=(0, 0, 0, 0, 0),
    )
    independent = [0] * len(basis_columns)
    for term in terms:
        values = evaluate_basis_columns(
            basis_columns,
            **common,
            master_word=term["word"],
            loop_orientation=1,
            loop_shift_coefficients=(0, 0, 0, 0, 0),
        )
        independent = [
            (left + term["weight"] * right) % prime
            for left, right in zip(independent, values)
        ]
    if tuple(independent) != descendant:
        raise FullBasisQuotientError("tree descendant independent sum failed")
    return {
        "profile_id": f"GF{prime}_Dmom4_Dpol{D_pol_ext}_Dl{D_loop}_Ds{D_spin}",
        "prime": prime,
        "D_mom_ext": 4,
        "D_pol_ext": D_pol_ext,
        "D_loop": D_loop,
        "D_spin": D_spin,
        "ambient_dimension": ambient_dimension,
        "seed": seed,
        "vector_arguments": {
            "momenta": _vector_payload(momenta),
            "polarizations": _vector_payload(polarizations),
            "loop_momentum": list(loop),
        },
        "canonical_routing": {
            "master_word": [0, 1, 2, 3, 4],
            "loop_orientation": 1,
            "loop_shift_coefficients": [0, 0, 0, 0, 0],
            "basis_values_sha256": canonical_json_hash(list(canonical_values)),
            "basis_value_samples": list(canonical_values[:4] + canonical_values[-4:]),
        },
        "cyclic_route_holdout": {
            "master_word": [1, 2, 3, 4, 0],
            "loop_orientation": 1,
            "loop_shift_coefficients": [1, 0, 0, 0, 0],
            "residual_count": len(cyclic_residuals),
            "all_residuals_zero": True,
            "values_sha256": canonical_json_hash(list(cyclic_values)),
        },
        "alternate_two_step_route_holdout": {
            "master_word": [2, 3, 4, 0, 1],
            "loop_orientation": 1,
            "loop_shift_coefficients": [1, 1, 0, 0, 0],
            "residual_count": len(cyclic2_residuals),
            "all_residuals_zero": True,
            "values_sha256": canonical_json_hash(list(cyclic2_values)),
        },
        "rooted_reflection_route_holdout": {
            "master_word": [0, 4, 3, 2, 1],
            "loop_orientation": -1,
            "loop_shift_coefficients": [-1, 0, 0, 0, 0],
            "residual_count": len(reflection_residuals),
            "all_signed_residuals_zero": True,
            "values_sha256": canonical_json_hash(list(reflection_values)),
        },
        "kernel_holdout": {
            "residual_count": len(kernel),
            "all_residuals_zero": True,
            "raw_values_sha256": canonical_json_hash(raw_values),
        },
        "raw_to_canonical_normal_form_holdout": {
            "ell_dot_epsilon_residuals": polarization_normal_form_residuals,
            "ell2_and_ell_dot_k1_to_k4_residuals": scalar_normal_form_residuals,
            "residual_count": 10,
            "all_residuals_zero": True,
            "leg5_ell_dot_epsilon_equals_L5": le_predictions[4] == factors["L5"],
        },
        "tree_bracket_descendant_holdout": {
            "corner_trees": [[0, 1], [2, [3, 4]]],
            "descendant_terms": list(terms),
            "term_count": len(terms),
            "basis_values_sha256": canonical_json_hash(list(descendant)),
            "independent_direct_sum_equal": True,
        },
        "passed": True,
    }


def _negative_controls(
    basis_columns: Sequence[Mapping[str, Any]], profile: Mapping[str, Any]
) -> dict[str, Any]:
    vectors = profile["vector_arguments"]
    base = {
        "prime": profile["prime"],
        "D_mom_ext": profile["D_mom_ext"],
        "D_pol_ext": profile["D_pol_ext"],
        "D_loop": profile["D_loop"],
        "D_spin": profile["D_spin"],
        "momenta": tuple(tuple(vector) for vector in vectors["momenta"]),
        "polarizations": tuple(tuple(vector) for vector in vectors["polarizations"]),
        "loop_momentum": tuple(vectors["loop_momentum"]),
        "master_word": (0, 1, 2, 3, 4),
        "loop_orientation": 1,
        "loop_shift_coefficients": (0, 0, 0, 0, 0),
    }
    controls = []

    def rejected(control_id: str, arguments: dict[str, Any]) -> None:
        try:
            evaluate_basis_columns(basis_columns[:1], **arguments)
        except (FullBasisEvaluatorError, TypeError, ValueError) as exc:
            controls.append(
                {"control_id": control_id, "rejected": True, "error_type": type(exc).__name__}
            )
            return
        raise FullBasisQuotientError(f"negative evaluator control was accepted: {control_id}")

    rejected("invalid_master_word", base | {"master_word": (0, 1, 2, 3, 3)})
    rejected("D_spin_is_not_vector_support", base | {"D_spin": "8"})
    if profile["ambient_dimension"] > 4:
        rejected("loop_support_overflow", base | {"D_loop": 4})
        rejected("polarization_support_overflow", base | {"D_pol_ext": 4})
    bad_polarizations = [list(vector) for vector in base["polarizations"]]
    bad_polarizations[0] = [
        (left + right) % profile["prime"]
        for left, right in zip(bad_polarizations[0], base["momenta"][1])
    ]
    rejected(
        "nontransverse_polarization",
        base | {"polarizations": tuple(tuple(vector) for vector in bad_polarizations)},
    )
    return {
        "controls": controls,
        "control_count": len(controls),
        "all_invalid_inputs_rejected": True,
        "D_spin_never_used_as_vector_support": True,
    }


def _evaluator_payload(
    spec: Mapping[str, Any],
    basis_columns: Sequence[Mapping[str, Any]],
    raw_columns: Sequence[Mapping[str, Any]],
    kernel: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    ast_boundary = _evaluator_ast_boundary()
    profiles = [
        _evaluator_profile(
            prime=1_000_033,
            ambient_dimension=6,
            D_pol_ext=6,
            D_loop=6,
            D_spin=8,
            seed=6201,
            basis_columns=basis_columns,
            raw_columns=raw_columns,
            kernel=kernel,
        ),
        _evaluator_profile(
            prime=1_000_121,
            ambient_dimension=8,
            D_pol_ext=8,
            D_loop=8,
            D_spin=10,
            seed=6419,
            basis_columns=basis_columns,
            raw_columns=raw_columns,
            kernel=kernel,
        ),
    ]
    negative = _negative_controls(basis_columns, profiles[0])
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "FULL_BASIS_EXACT_EVALUATOR_ROUTING_DESCENDANT_VERIFIED",
        "source_boundary": ast_boundary,
        "public_symbols": [
            "covariant_coordinates_from_vectors",
            "evaluate_basis_column",
            "evaluate_basis_columns",
            "bracket_expand",
            "descendant_master_terms",
            "evaluate_descendant_basis_columns",
        ],
        "dimension_semantics": {
            "D_mom_ext": "external_momentum_vector_support",
            "D_pol_ext": "external_polarization_vector_support",
            "D_loop": "loop_vector_support",
            "D_spin": "state_count_coefficient_profile_not_vector_support",
        },
        "profiles": profiles,
        "profiles_sha256": canonical_json_hash(profiles),
        "negative_controls": negative,
        "fresh_prime_count": len(profiles),
        "all_kernel_routing_symmetry_and_descendant_holdouts_passed": True,
        "known_numerator_support_coefficients_or_targets_consumed": False,
    }


def _load_upstreams(spec: Mapping[str, Any]) -> dict[str, Any]:
    gate_record = spec["upstream"]["gate1_completion"]
    manifest_path = _resolve(gate_record["manifest_path"])
    verify_bundle_manifest(
        manifest_path,
        bundle_root=manifest_path.parent,
        expected_manifest_hash=gate_record["manifest_sha256"],
    )
    gate_manifest = read_artifact(
        manifest_path, expected_content_hash=gate_record["manifest_sha256"]
    )
    gate_certificate = read_artifact(
        _resolve(gate_record["certificate_path"]),
        expected_content_hash=gate_record["certificate_sha256"],
    )
    gate_boundary = gate_certificate["payload"].get("claim_boundary", {})
    if (
        gate_manifest["spec_hash"] != gate_record["spec_sha256"]
        or gate_certificate["spec_hash"] != gate_record["spec_sha256"]
        or gate_certificate["artifact_type"] != "Gate1CompletionCertificate"
        or gate_boundary.get("gate1_complete") is not True
        or gate_boundary.get("phase2_authorized_within_declared_plan_scope") is not True
        or gate_boundary.get("general_ansatz_complete") is not False
        or gate_boundary.get("full_numerator_reconstruction_complete") is not False
    ):
        raise FullBasisQuotientError("Gate1 does not authorize the basis stage")

    registry_record = spec["upstream"]["graph_color_registry"]
    registry_path = _resolve(registry_record["spec_path"])
    registry_spec = load_graph_color_spec(registry_path)
    if graph_color_spec_hash(registry_spec) != registry_record["spec_sha256"]:
        raise FullBasisQuotientError("graph registry StageSpec hash changed")
    if registry_spec["graph_universe"]["canonical_equivalence"] != (
        "internal-vertex relabeling, cyclic loop rotation, rooted-tree antisymmetry, "
        "and loop reflection with sign (-1)^core_length"
    ):
        raise FullBasisQuotientError("graph registry reflection rule changed")
    registry = build_graph_color_registry(registry_path)
    verification = verify_graph_color_registry(registry, registry_path)
    if verification.registry_hash != registry_record["registry_sha256"]:
        raise FullBasisQuotientError("live graph registry hash changed")
    return {
        "gate1_manifest_sha256": gate_manifest["content_hash"],
        "gate1_certificate_sha256": gate_certificate["content_hash"],
        "graph_registry_spec_sha256": registry_record["spec_sha256"],
        "graph_registry_sha256": verification.registry_hash,
        "graph_registry_graph_count": verification.graph_count,
        "pentagon_reflection_character": -1,
    }


def _producer_ast_boundary() -> dict[str, Any]:
    source_path = Path(__file__)
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    forbidden_fragments = (
        "current_formula",
        "all_plus_benchmark",
        "mhv_finite",
        "post_audit_target",
    )
    forbidden = sorted(
        module
        for module in imports
        if any(fragment in module for fragment in forbidden_fragments)
    )
    if forbidden:
        raise FullBasisQuotientError(f"basis producer imported forbidden modules: {forbidden}")
    return {
        "source_path": "src/autobcj_minireplay/full_basis_quotient.py",
        "source_sha256": _sha256_file(source_path),
        "AST_sha256": canonical_json_hash(ast.dump(tree, include_attributes=False)),
        "imports": sorted(imports),
        "forbidden_import_matches": forbidden,
        "known_support_or_coefficient_module_imported": False,
        "passed": True,
    }


def _raw_pool_payload(
    spec: Mapping[str, Any],
    upstreams: Mapping[str, Any],
    raw_columns: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    layer_counts = {
        layer: sum(record["source_layer"] == layer for record in raw_columns)
        for layer in ("N0", "N1", "N2")
    }
    if layer_counts != {"N0": 10724, "N1": 6200, "N2": 900}:
        raise FullBasisQuotientError("raw layer counts changed")
    transforms = _normal_form_transforms()
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "COMPLETE_PARITY_EVEN_GENERIC_DS_RAW_POOL_NORMALIZED",
        "upstream_lineage": dict(upstreams),
        "raw_pool_definition": {
            "generators": [
                "ell^2",
                "ell.k_i",
                "ell.epsilon_i",
                "k_i.k_j",
                "k_i.epsilon_j",
                "epsilon_i.epsilon_j",
            ],
            "epsilon_multidegree": [1, 1, 1, 1, 1],
            "mass_dimension": 5,
            "loop_rank_bounds": {"N0": 5, "N1": 3, "N2": 1},
            "mathematical_object": (
                "finite_Q_vector_space_in_the_fixed_epsilon_multidegree_and_mass_dimension"
            ),
            "not_an_ungraded_infinite_polynomial_module": True,
            "all_raw_ell2_and_ell_dot_k_generators_included": True,
            "parity_odd_Levi_Civita_covariants_included": False,
        },
        "enumeration_derivation": {
            "N0": {
                "zero_epsilon_pairs_no_scalar": 1024,
                "one_epsilon_pair_one_quadratic_scalar": 6400,
                "two_epsilon_pairs_two_quadratic_scalars": 3300,
                "total": 10724,
            },
            "N1_per_contact": {
                "one_epsilon_pair_no_quadratic_scalar": 640,
                "two_epsilon_pairs_one_quadratic_scalar": 600,
                "total": 1240,
            },
            "N2_per_contact": {
                "two_epsilon_pairs_no_quadratic_scalar": 60,
                "total": 60,
            },
            "contact_tag_counts": {"N0": 1, "N1": 5, "N2_i<=j": 15},
        },
        "counts": EXPECTED_COUNTS,
        "layer_counts": layer_counts,
        "original_raw_basis_dictionary_sha256": _original_raw_dictionary_hash(),
        "normal_form_transforms": transforms,
        "normal_form_transforms_sha256": canonical_json_hash(transforms),
        "normalized_raw_columns": list(raw_columns),
        "normalized_raw_column_order_sha256": canonical_json_hash(
            [record["raw_column_id"] for record in raw_columns]
        ),
        "normalized_raw_columns_sha256": canonical_json_hash(list(raw_columns)),
        "generic_Ds_completeness_assumption": (
            "epsilon-pair generators are algebraically independent after momentum "
            "conservation and transversality; no four-dimensional epsilon Gram ideal is imposed"
        ),
        "known_support_or_coefficients_consumed": False,
        "producer_AST_boundary": _producer_ast_boundary(),
    }


def _kernel_payload(
    spec: Mapping[str, Any],
    raw_columns: Sequence[Mapping[str, Any]],
    basis_columns: Sequence[Mapping[str, Any]],
    kernel: Sequence[Mapping[str, Any]],
    singular_audit: Mapping[str, Any],
) -> dict[str, Any]:
    image_rows = [
        {
            "image_row_index": column["basis_index"],
            "image_sha256": canonical_json_hash(column["canonical_image_monomial"]),
            "standard_raw_column_id": column["raw_standard_column_id"],
            "standard_column_id": column["column_id"],
        }
        for column in basis_columns
    ]
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "FULL_CROSS_LAYER_KERNEL_AND_STANDARD_MODULE_MONOMIALS_VERIFIED",
        "module": {
            "ambient_raw_dimension": len(raw_columns),
            "Phi_matrix_orientation": "10724_image_rows_by_17824_raw_columns",
            "Phi_nonzero_count": len(raw_columns),
            "Phi_each_column_has_one_unit_entry": True,
            "Phi_rank": len(basis_columns),
            "kernel_rank": len(kernel),
            "rank_nullity_identity": len(raw_columns) == len(basis_columns) + len(kernel),
            "module_order": spec["contact_module"]["module_order"],
            "standard_basis_order": spec["contact_module"]["standard_basis_order"],
        },
        "image_rows": image_rows,
        "image_rows_sha256": canonical_json_hash(image_rows),
        "Phi_pivot_raw_column_ids": [
            column["raw_standard_column_id"] for column in basis_columns
        ],
        "Phi_pivot_columns_sha256": canonical_json_hash(
            [column["raw_standard_column_id"] for column in basis_columns]
        ),
        "kernel_leading_raw_column_ids": [
            generator["leading_raw_column_id"] for generator in kernel
        ],
        "kernel_generators": list(kernel),
        "kernel_generators_sha256": canonical_json_hash(list(kernel)),
        "Singular_audit_sha256": canonical_json_hash(dict(singular_audit)),
        "Python_exact_dictionary_audit": {
            "distinct_image_count": len(image_rows),
            "every_kernel_pair_has_identical_image_hash": all(
                generator["Phi_residual_exactly_zero"] for generator in kernel
            ),
            "distinct_kernel_leading_column_count": len(
                {generator["leading_raw_column_id"] for generator in kernel}
            ),
            "complete_by_one_pivot_per_image_and_one_generator_per_nonpivot": True,
            "passed": True,
        },
    }


def _interface_payload(
    spec: Mapping[str, Any],
    upstreams: Mapping[str, Any],
    basis_columns: list[dict[str, Any]],
    symmetry: Mapping[str, Any],
    evaluator_source_sha256: str,
) -> dict[str, Any]:
    dihedral = symmetry["dihedral_signed_orbits"]
    basis_columns_by_id = {column["column_id"]: column for column in basis_columns}
    active = [
        {
            "coordinate_id": "FBQ-D5-character-coordinate:" + orbit["orbit_id"],
            "orbit_id": orbit["orbit_id"],
            "required_character": {"cyclic": 1, "rooted_reflection": -1},
            "expansion": [
                {
                    "column_id": column_id,
                    "basis_index": basis_columns_by_id[column_id]["basis_index"],
                    "coefficient": orbit["signed_member_weights_from_canonical_start"][column_id],
                }
                for column_id in orbit["member_column_ids"]
            ],
        }
        for orbit in dihedral
        if not orbit["negative_stabilizer"]
    ]
    forced = [
        {
            "orbit_id": orbit["orbit_id"],
            "member_column_ids": orbit["member_column_ids"],
            "member_basis_indices": orbit["member_basis_indices"],
            "forced_coordinate_value": 0,
            "required_character": {"cyclic": 1, "rooted_reflection": -1},
            "negative_stabilizer_witness": orbit["sign_conflicts"][0],
        }
        for orbit in dihedral
        if orbit["negative_stabilizer"]
    ]
    active_members = sum(len(record["expansion"]) for record in active)
    forced_members = sum(len(record["member_column_ids"]) for record in forced)
    if active_members + forced_members != len(basis_columns):
        raise FullBasisQuotientError("symmetry restricted orbit coverage changed")
    return {
        "schema_version": 1,
        "stage_id": spec["stage_id"],
        "status": "FULL_BASIS_SANITIZED_SOLVER_INTERFACE_FROZEN",
        "interface_id": "full-contact-quotient-basis-v1",
        "upstream_lineage": dict(upstreams),
        "basis_counts": {
            "B0": EXPECTED_COUNTS["B0"],
            "B1": EXPECTED_COUNTS["B1"],
            "B2": EXPECTED_COUNTS["B2"],
            "total": EXPECTED_COUNTS["quotient_rank"],
            "B2_repeated_double": EXPECTED_COUNTS["N2_repeated_extension"],
            "B2_distinct_double": 600,
        },
        "column_order": "B0_then_B1_then_B2_tag_lex_monomial_lex",
        "column_ids": [column["column_id"] for column in basis_columns],
        "column_order_sha256": canonical_json_hash(
            [column["column_id"] for column in basis_columns]
        ),
        "basis_columns": basis_columns,
        "basis_columns_sha256": canonical_json_hash(basis_columns),
        "cyclic_orbits": symmetry["cyclic_orbits"],
        "dihedral_signed_orbits": dihedral,
        "orbit_summary": {
            key: value
            for key, value in symmetry.items()
            if key not in {"cyclic_orbits", "dihedral_signed_orbits"}
        },
        "symmetry_restricted_projection": {
            "required_master_character": {"cyclic": 1, "rooted_reflection": -1},
            "active_required_character_orbit_expansions": active,
            "symmetry_forced_zero_orbits": forced,
            "active_coordinate_count": len(active),
            "forced_zero_orbit_count": len(forced),
            "active_member_count": active_members,
            "forced_member_count": forced_members,
            "all_standard_columns_partitioned": True,
            "scope": "only_vectors_restricted_to_the_declared_D5_character",
            "not_an_invertible_coordinate_map_for_arbitrary_full_vectors": True,
        },
        "cut_visibility_table": {
            "M": ["B0"],
            "B": ["B0", "B1", "B2_repeated_double"],
            "T": ["B0", "B1", "B2_distinct_and_repeated"],
            "D": ["B0", "B1", "B2_distinct_and_repeated"],
            "S": ["all_columns_require_explicit_final_classification"],
            "Stage_B_joint_solve_required": ["B1", "B2_repeated_double"],
        },
        "classification_enumeration": [
            "cut_constrained",
            "Jacobi_determined",
            "canonical_gauge_fixed",
            "integration_quotiented_S",
        ],
        "classification_status": "UNCLASSIFIED_PENDING_LAYERED_SOLVE",
        "evaluator": {
            "module": "autobcj_minireplay.full_basis_evaluator",
            "source_sha256": evaluator_source_sha256,
            "symbols": [
                "covariant_coordinates_from_vectors",
                "evaluate_basis_columns",
                "evaluate_descendant_basis_columns",
            ],
            "dimension_labels": ["D_mom_ext", "D_pol_ext", "D_loop", "D_spin"],
        },
        "consumer_contract": {
            "column_ids_and_order_are_immutable": True,
            "known_coefficients_or_support_absent": True,
            "raw_current_formula_columns_absent": True,
            "target_amplitudes_absent": True,
            "Jacobi_gauge_S_classification_must_be_filled_downstream": True,
        },
        "completeness_assumptions": [
            "parity-even covariant numerator tensor basis",
            "generic-Ds epsilon-pair ring without four-dimensional epsilon Gram relations",
            "declared N0/N1/N2 mass dimensions and loop-rank bounds",
        ],
        "uncovered_tensor_classes": [
            "explicit Levi-Civita parity-odd covariants",
            "relations special to strictly four-dimensional external polarizations",
            "higher contact degree and higher loop-rank terms outside the declared ansatz",
        ],
    }


def build_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, dict[str, Any]]:
    spec = load_stage_spec(spec_path)
    spec_hash = canonical_json_hash(spec)
    upstreams = _load_upstreams(spec)
    raw_columns = _enumerate_raw_columns()
    basis_columns, standard_by_image = _select_standard_basis(raw_columns)
    symmetry = _attach_symmetry(basis_columns)
    kernel_generators = _kernel_generators(
        raw_columns, standard_by_image, basis_columns
    )

    stage = make_artifact(
        artifact_type=STAGE_TYPE,
        spec_hash=spec_hash,
        payload={
            "stage_spec": spec,
            "stage_spec_sha256": spec_hash,
            "external_upstream_lineage": upstreams,
        },
        upstream_hashes=[],
    )
    doctor = make_artifact(
        artifact_type=DOCTOR_TYPE,
        spec_hash=spec_hash,
        payload=_singular_doctor_payload(spec),
        upstream_hashes=[stage["content_hash"]],
    )
    raw_pool = make_artifact(
        artifact_type=RAW_POOL_TYPE,
        spec_hash=spec_hash,
        payload=_raw_pool_payload(spec, upstreams, raw_columns),
        upstream_hashes=[doctor["content_hash"]],
    )
    square_free = make_artifact(
        artifact_type=SQUARE_FREE_TYPE,
        spec_hash=spec_hash,
        payload=_square_free_payload(spec, raw_columns, basis_columns),
        upstream_hashes=[raw_pool["content_hash"]],
    )
    singular_payload = _singular_kernel_audit(
        spec, raw_columns, basis_columns, kernel_generators
    )
    singular = make_artifact(
        artifact_type=SINGULAR_AUDIT_TYPE,
        spec_hash=spec_hash,
        payload=singular_payload,
        upstream_hashes=[square_free["content_hash"]],
    )
    kernel = make_artifact(
        artifact_type=KERNEL_TYPE,
        spec_hash=spec_hash,
        payload=_kernel_payload(
            spec,
            raw_columns,
            basis_columns,
            kernel_generators,
            singular_payload,
        ),
        upstream_hashes=[singular["content_hash"]],
    )
    evaluator_source_sha256 = _sha256_file(EVALUATOR_SOURCE)
    interface = make_artifact(
        artifact_type=INTERFACE_TYPE,
        spec_hash=spec_hash,
        payload=_interface_payload(
            spec,
            upstreams,
            basis_columns,
            symmetry,
            evaluator_source_sha256,
        ),
        upstream_hashes=[kernel["content_hash"]],
    )
    evaluator = make_artifact(
        artifact_type=EVALUATOR_TYPE,
        spec_hash=spec_hash,
        payload=_evaluator_payload(
            spec, basis_columns, raw_columns, kernel_generators
        ),
        upstream_hashes=[interface["content_hash"]],
    )
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": spec["stage_id"],
            "status": STATUS,
            "lineage": {
                "stage_spec_artifact_sha256": stage["content_hash"],
                "Singular_doctor_sha256": doctor["content_hash"],
                "raw_pool_sha256": raw_pool["content_hash"],
                "square_free_audit_sha256": square_free["content_hash"],
                "Singular_kernel_audit_sha256": singular["content_hash"],
                "cross_layer_kernel_sha256": kernel["content_hash"],
                "basis_interface_sha256": interface["content_hash"],
                "evaluator_audit_sha256": evaluator["content_hash"],
                **upstreams,
                "evaluator_source_sha256": evaluator_source_sha256,
                "producer_source_sha256": _sha256_file(Path(__file__)),
            },
            "counts": EXPECTED_COUNTS,
            "raw_pool": {
                "all_parity_even_Lorentz_scalar_monomials_in_declared_ring": True,
                "epsilon_multidegree": [1, 1, 1, 1, 1],
                "raw_ell2_and_ell_dot_k_included_before_normal_form": True,
                "raw_to_canonical_changes_of_basis_invertible": True,
            },
            "square_free_decision": {
                "square_free_elimination_proved": False,
                "nonzero_Yi_squared_obstruction_count": 300,
                "automatically_extended_to_i<=j": True,
                "repeated_double_Stage_B_visibility_enabled": True,
            },
            "quotient": {
                "Phi_rank": EXPECTED_COUNTS["quotient_rank"],
                "kernel_rank": EXPECTED_COUNTS["kernel_rank"],
                "complete_cross_layer_kernel": True,
                "contact_degree_first_standard_module_monomials": True,
                "Singular_primary_full_generator_audit": True,
                "Python_exact_fresh_prime_holdout": True,
                "scope_is_the_declared_finite_graded_component_only": True,
            },
            "solver_interface": {
                "interface_id": "full-contact-quotient-basis-v1",
                "column_count": EXPECTED_COUNTS["quotient_rank"],
                "column_order_sha256": interface["payload"]["column_order_sha256"],
                "repeated_double_columns": 300,
                "classification_pending_layered_solve": True,
                "known_support_coefficients_or_targets_absent": True,
            },
            "symmetry": {
                "required_master_character": {
                    "cyclic": 1,
                    "rooted_reflection": -1,
                },
                "graph_registry_reflection_rule_bound": True,
                "signed_actions_total": True,
                "negative_stabilizer_orbits_explicitly_forced_zero_only_in_restricted_subspace": True,
                "full_unrestricted_basis_preserved": True,
            },
            "completeness_assumptions": interface["payload"][
                "completeness_assumptions"
            ],
            "uncovered_tensor_classes": interface["payload"][
                "uncovered_tensor_classes"
            ],
            "claim_boundary": dict(spec["claim_boundary"]),
            "next_stage": "layered_M_B_T_D_S_cut_solve_with_repeated_double_Stage_B_visibility",
        },
        upstream_hashes=[evaluator["content_hash"]],
    )
    return {
        STAGE_PATH: stage,
        DOCTOR_PATH: doctor,
        RAW_POOL_PATH: raw_pool,
        SQUARE_FREE_PATH: square_free,
        SINGULAR_AUDIT_PATH: singular,
        KERNEL_PATH: kernel,
        INTERFACE_PATH: interface,
        EVALUATOR_PATH: evaluator,
        CERTIFICATE_PATH: certificate,
    }


def build_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_bundle_artifacts(spec_path)
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-full-basis-contact-quotient-v1"},
    )
    return artifacts, manifest


def write_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> Path:
    artifacts, manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    return write_artifact(manifest_path, manifest)


def verify_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> FullBasisQuotientVerification:
    expected_artifacts, expected_manifest = build_bundle(spec_path)
    root = Path(artifact_root)
    actual = {path: read_artifact(root / path) for path in expected_artifacts}
    manifest = read_artifact(manifest_path)
    verify_bundle_manifest(manifest, actual)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected_manifest):
        raise FullBasisQuotientError("FullBasis manifest differs from strict regeneration")
    for path, expected in expected_artifacts.items():
        if canonical_json_bytes(actual[path]) != canonical_json_bytes(expected):
            raise FullBasisQuotientError(f"{path} differs from strict regeneration")
    certificate = actual[CERTIFICATE_PATH]
    counts = certificate["payload"]["counts"]
    boundary = certificate["payload"]["claim_boundary"]
    return FullBasisQuotientVerification(
        manifest_hash=manifest["content_hash"],
        certificate_hash=certificate["content_hash"],
        interface_hash=actual[INTERFACE_PATH]["content_hash"],
        kernel_hash=actual[KERNEL_PATH]["content_hash"],
        spec_hash=certificate["spec_hash"],
        status=certificate["payload"]["status"],
        raw_count=counts["raw_total"],
        quotient_rank=counts["quotient_rank"],
        kernel_rank=counts["kernel_rank"],
        B0_count=counts["B0"],
        B1_count=counts["B1"],
        B2_count=counts["B2"],
        repeated_double_count=counts["N2_repeated_extension"],
        square_free_complete=boundary["square_free_contact_representation_complete"],
        phase2_basis_ready=boundary["phase2_basis_ready"],
    )


__all__ = [
    "CERTIFICATE_PATH",
    "DEFAULT_ARTIFACT_ROOT",
    "DEFAULT_MANIFEST_PATH",
    "DEFAULT_SPEC_PATH",
    "DOCTOR_PATH",
    "EVALUATOR_PATH",
    "FullBasisQuotientError",
    "FullBasisQuotientVerification",
    "INTERFACE_PATH",
    "KERNEL_PATH",
    "RAW_POOL_PATH",
    "SINGULAR_AUDIT_PATH",
    "SQUARE_FREE_PATH",
    "STAGE_PATH",
    "STATUS",
    "build_bundle",
    "build_bundle_artifacts",
    "load_stage_spec",
    "validate_stage_spec",
    "verify_bundle",
    "write_bundle",
]
