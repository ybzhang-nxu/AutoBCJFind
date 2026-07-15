"""Independent audit of the generic-Ds five-point full-basis quotient.

The audit regenerates the canonical polynomial ring and contact-transfer map
with pure Python exact combinatorics.  It neither invokes the producer's
Singular program nor imports any solved numerator, amplitude target, or
formula implementation.  FLINT is used only as an independent exact check of
a discovered pivot minor; the full sparse rank/kernel calculation is carried
out directly on the one-hot transfer map.
"""
from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
from hashlib import sha256
import importlib
from itertools import combinations, combinations_with_replacement, product
import json
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_bytes,
    canonical_json_hash,
    make_artifact,
    make_bundle_manifest,
    read_artifact,
    verify_artifact,
    verify_bundle_manifest,
    write_artifact,
)
from .stage04i.finite_field import FFOps, KinematicsFactory


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/full_basis_quotient_independent_audit_5pt.yaml"
DEFAULT_ARTIFACT_ROOT = ROOT / "artifacts"
DEFAULT_PRODUCER_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "full_basis_quotient_bundle.json"
DEFAULT_MANIFEST_PATH = DEFAULT_ARTIFACT_ROOT / "full_basis_quotient_independent_audit_bundle.json"

STAGE_PATH = "full-basis-quotient-independent-audit/dag/stage_spec.json"
ENUMERATION_PATH = "full-basis-quotient-independent-audit/dag/independent_ring_enumeration.json"
TRANSFER_PATH = "full-basis-quotient-independent-audit/dag/independent_contact_transfer.json"
SYMMETRY_PATH = "full-basis-quotient-independent-audit/dag/independent_symmetry_audit.json"
EVALUATOR_PATH = "full-basis-quotient-independent-audit/dag/independent_evaluator_audit.json"
CERTIFICATE_PATH = (
    "full-basis-quotient-independent-audit/certificates/"
    "FullBasisQuotientIndependentAuditCertificate.json"
)

STAGE_ARTIFACT_TYPE = "FullBasisQuotientIndependentAuditStageSpec"
ENUMERATION_ARTIFACT_TYPE = "FullBasisIndependentRingEnumeration"
TRANSFER_ARTIFACT_TYPE = "FullBasisIndependentContactTransferAudit"
SYMMETRY_ARTIFACT_TYPE = "FullBasisIndependentSignedOrbitAudit"
EVALUATOR_ARTIFACT_TYPE = "FullBasisIndependentEvaluatorAudit"
CERTIFICATE_ARTIFACT_TYPE = "FullBasisQuotientIndependentAuditCertificate"
AUTHORIZED_STATUS = "FULL_BASIS_QUOTIENT_INDEPENDENTLY_VERIFIED"

PRODUCER_STAGE_PATH = "full-basis-quotient/dag/stage_spec.json"
PRODUCER_RAW_POOL_PATH = "full-basis-quotient/dag/raw_pool.json"
PRODUCER_SQUARE_FREE_PATH = "full-basis-quotient/dag/square_free_audit.json"
PRODUCER_KERNEL_PATH = "full-basis-quotient/dag/cross_layer_kernel.json"
PRODUCER_INTERFACE_PATH = "full-basis-quotient/dag/basis_interface.json"
PRODUCER_EVALUATOR_PATH = "full-basis-quotient/dag/evaluator_audit.json"
PRODUCER_CERTIFICATE_PATH = (
    "full-basis-quotient/certificates/FullBasisQuotientCertificate.json"
)

STANDARD_LAYERS = ("B0", "B1", "B2")
SOURCE_LAYERS = ("N0", "N1", "N2")
ONE_LEG_KINDS = ("L", "A", "B", "C")


class FullBasisIndependentAuditError(ValueError):
    """Raised when independent enumeration or a producer comparison fails."""


@dataclass(frozen=True, order=True)
class Monomial:
    """A canonical commutative ring monomial."""

    polarization: tuple[str, ...]
    Y_exponents: tuple[int, int, int, int, int]
    s_exponents: tuple[int, int, int, int, int]

    def payload(self) -> dict[str, Any]:
        return {
            "polarization": list(self.polarization),
            "Y_exponents": list(self.Y_exponents),
            "s_exponents": list(self.s_exponents),
        }


@dataclass(frozen=True)
class StandardColumn:
    basis_index: int
    layer: str
    contact_tag: tuple[int, ...]
    residual_polarization: tuple[str, ...]
    residual_s_exponents: tuple[int, int, int, int, int]
    image: Monomial


@dataclass(frozen=True)
class RawPresentation:
    raw_index: int
    source_layer: str
    contact_tag: tuple[int, ...]
    residual_polarization: tuple[str, ...]
    residual_Y_exponents: tuple[int, int, int, int, int]
    residual_s_exponents: tuple[int, int, int, int, int]
    image: Monomial
    is_standard: bool


@dataclass(frozen=True)
class SparseTransferResult:
    row_count: int
    column_count: int
    rank: int
    nullity: int
    pivot_columns: tuple[int, ...]
    kernel_pairs: tuple[tuple[int, int], ...]
    column_rows: tuple[int, ...]


@dataclass(frozen=True)
class SignedOrbitResult:
    cyclic_targets: tuple[tuple[int, int], ...]
    reflection_targets: tuple[tuple[int, int], ...]
    cyclic_orbits: tuple[tuple[int, ...], ...]
    dihedral_orbits: tuple[
        tuple[tuple[int, ...], tuple[tuple[int, int], ...], bool], ...
    ]


@dataclass(frozen=True)
class FullBasisIndependentAuditVerification:
    manifest_hash: str
    certificate_hash: str
    spec_hash: str
    producer_certificate_hash: str
    raw_count: int
    standard_count: int
    rank: int
    kernel_dimension: int
    repeated_contact_witness_count: int
    orbit_count: int
    evaluator_profile_count: int
    status: str


def _perfect_matchings(values: tuple[int, ...]) -> Iterator[tuple[tuple[int, int], ...]]:
    if not values:
        yield ()
        return
    first = values[0]
    for index in range(1, len(values)):
        partner = values[index]
        remaining = values[1:index] + values[index + 1 :]
        for matching in _perfect_matchings(remaining):
            yield ((min(first, partner), max(first, partner)), *matching)


def _weak_compositions(total: int, length: int) -> Iterator[tuple[int, ...]]:
    if length == 1:
        yield (total,)
        return
    for first in range(total + 1):
        for tail in _weak_compositions(total - first, length - 1):
            yield (first, *tail)


def _residual_monomials(residual_mass_dimension: int) -> tuple[tuple[tuple[str, ...], tuple[int, int, int, int, int]], ...]:
    """Enumerate epsilon-multilinear residuals of odd mass dimension 1,3,5."""

    if residual_mass_dimension not in (1, 3, 5):
        raise FullBasisIndependentAuditError("residual mass dimension must be 1, 3, or 5")
    records: set[tuple[tuple[str, ...], tuple[int, int, int, int, int]]] = set()
    for singleton_count in (1, 3, 5):
        if singleton_count > residual_mass_dimension:
            continue
        s_degree = (residual_mass_dimension - singleton_count) // 2
        for singles in combinations(range(5), singleton_count):
            remaining = tuple(index for index in range(5) if index not in singles)
            for matching in _perfect_matchings(remaining):
                pair_factors = tuple(f"E{left + 1}{right + 1}" for left, right in matching)
                for kinds in product(ONE_LEG_KINDS, repeat=singleton_count):
                    single_factors = tuple(
                        f"{kind}{leg + 1}" for leg, kind in zip(singles, kinds)
                    )
                    polarization = tuple(sorted((*single_factors, *pair_factors)))
                    for s_exponents in _weak_compositions(s_degree, 5):
                        records.add((polarization, s_exponents))
    return tuple(sorted(records))


def _raw_residual_monomials(
    residual_mass_dimension: int,
) -> tuple[
    tuple[
        tuple[str, ...],
        tuple[int, int, int, int, int],
        tuple[int, int, int, int, int],
    ],
    ...,
]:
    """Enumerate raw residuals before moving every Y into the contact tag."""

    if residual_mass_dimension not in (1, 3, 5):
        raise FullBasisIndependentAuditError("raw residual dimension must be 1, 3, or 5")
    records: set[
        tuple[
            tuple[str, ...],
            tuple[int, int, int, int, int],
            tuple[int, int, int, int, int],
        ]
    ] = set()
    for singleton_count in (1, 3, 5):
        if singleton_count > residual_mass_dimension:
            continue
        scalar_degree = (residual_mass_dimension - singleton_count) // 2
        for singles in combinations(range(5), singleton_count):
            remaining = tuple(index for index in range(5) if index not in singles)
            for matching in _perfect_matchings(remaining):
                pair_factors = tuple(f"E{left + 1}{right + 1}" for left, right in matching)
                for kinds in product(ONE_LEG_KINDS, repeat=singleton_count):
                    single_factors = tuple(
                        f"{kind}{leg + 1}" for leg, kind in zip(singles, kinds)
                    )
                    polarization = tuple(sorted((*single_factors, *pair_factors)))
                    for exponents in _weak_compositions(scalar_degree, 10):
                        records.add(
                            (
                                polarization,
                                exponents[:5],  # type: ignore[arg-type]
                                exponents[5:],  # type: ignore[arg-type]
                            )
                        )
    return tuple(sorted(records))


def _Y_exponents(contact_tag: Iterable[int]) -> tuple[int, int, int, int, int]:
    values = [0] * 5
    for index in contact_tag:
        if type(index) is not int or not 0 <= index < 5:
            raise FullBasisIndependentAuditError("contact index outside range(5)")
        values[index] += 1
    return tuple(values)  # type: ignore[return-value]


def enumerate_standard_columns() -> tuple[StandardColumn, ...]:
    """Regenerate B0/B1/B2 without consuming producer counts or columns."""

    columns: list[StandardColumn] = []
    for degree, layer in enumerate(STANDARD_LAYERS):
        residual_dimension = 5 - 2 * degree
        residuals = _residual_monomials(residual_dimension)
        tags = ((),) if degree == 0 else tuple(combinations_with_replacement(range(5), degree))
        for contact_tag in tags:
            y_exponents = _Y_exponents(contact_tag)
            for polarization, s_exponents in residuals:
                columns.append(
                    StandardColumn(
                        basis_index=len(columns),
                        layer=layer,
                        contact_tag=tuple(contact_tag),
                        residual_polarization=polarization,
                        residual_s_exponents=s_exponents,
                        image=Monomial(polarization, y_exponents, s_exponents),
                    )
                )
    return tuple(columns)


def enumerate_raw_presentations(
    standard_columns: Sequence[StandardColumn] | None = None,
) -> tuple[RawPresentation, ...]:
    """Regenerate the N0/N1/N2 presentation pool and its canonical images."""

    standard = tuple(standard_columns or enumerate_standard_columns())
    standard_images = {column.image for column in standard}
    raw: list[RawPresentation] = []
    for source_layer, residual_dimension, tags in (
        ("N0", 5, ((),)),
        ("N1", 3, tuple((index,) for index in range(5))),
        ("N2", 1, tuple(combinations_with_replacement(range(5), 2))),
    ):
        for contact_tag in tags:
            explicit_y = _Y_exponents(contact_tag)
            for polarization, residual_y, s_exponents in _raw_residual_monomials(
                residual_dimension
            ):
                image_y = tuple(
                    left + right for left, right in zip(explicit_y, residual_y)
                )
                image = Monomial(polarization, image_y, s_exponents)  # type: ignore[arg-type]
                if image not in standard_images:
                    raise FullBasisIndependentAuditError(
                        "raw normal-form monomial lies outside the standard image set"
                    )
                raw.append(
                    RawPresentation(
                        raw_index=len(raw),
                        source_layer=source_layer,
                        contact_tag=tuple(contact_tag),
                        residual_polarization=polarization,
                        residual_Y_exponents=residual_y,
                        residual_s_exponents=s_exponents,
                        image=image,
                        is_standard=not any(residual_y),
                    )
                )
    return tuple(raw)


def _factor_epsilon_legs(factor: str) -> tuple[int, ...]:
    if len(factor) == 2 and factor[0] in ONE_LEG_KINDS and factor[1].isdigit():
        leg = int(factor[1]) - 1
        if not 0 <= leg < 5:
            raise FullBasisIndependentAuditError("one-leg polarization factor is malformed")
        return (leg,)
    if len(factor) == 3 and factor[0] == "E" and factor[1:].isdigit():
        left, right = int(factor[1]) - 1, int(factor[2]) - 1
        if not 0 <= left < right < 5:
            raise FullBasisIndependentAuditError("two-leg polarization factor is malformed")
        return (left, right)
    raise FullBasisIndependentAuditError(f"unknown polarization factor {factor!r}")


def monomial_audit(image: Monomial) -> dict[str, Any]:
    epsilon_degree = [0] * 5
    loop_rank = 2 * sum(image.Y_exponents)
    mass_dimension = 2 * sum(image.Y_exponents) + 2 * sum(image.s_exponents)
    for factor in image.polarization:
        legs = _factor_epsilon_legs(factor)
        for leg in legs:
            epsilon_degree[leg] += 1
        if factor.startswith("L"):
            loop_rank += 1
            mass_dimension += 1
        elif factor.startswith(("A", "B", "C")):
            mass_dimension += 1
    return {
        "epsilon_multidegree": epsilon_degree,
        "mass_dimension": mass_dimension,
        "loop_rank": loop_rank,
        "epsilon_multilinear": epsilon_degree == [1, 1, 1, 1, 1],
        "dimension_five": mass_dimension == 5,
        "loop_rank_at_most_five": loop_rank <= 5,
    }


def build_sparse_contact_transfer(
    standard_columns: Sequence[StandardColumn],
    raw_presentations: Sequence[RawPresentation],
) -> SparseTransferResult:
    """Construct Phi and derive exact pivots and a sparse integer kernel."""

    standard_by_image: dict[Monomial, int] = {}
    for column in standard_columns:
        if column.image in standard_by_image:
            raise FullBasisIndependentAuditError("standard image enumeration is not unique")
        standard_by_image[column.image] = column.basis_index
    column_rows = []
    pivot_by_row: dict[int, int] = {}
    pivot_columns = []
    kernel_pairs = []
    for raw in raw_presentations:
        try:
            row = standard_by_image[raw.image]
        except KeyError as exc:
            raise FullBasisIndependentAuditError("raw presentation has no standard image") from exc
        column_rows.append(row)
        if row not in pivot_by_row:
            pivot_by_row[row] = raw.raw_index
            pivot_columns.append(raw.raw_index)
        else:
            # e_raw - e_first(row) is an exact sparse kernel vector.
            kernel_pairs.append((raw.raw_index, pivot_by_row[row]))
    rank = len(pivot_by_row)
    result = SparseTransferResult(
        row_count=len(standard_columns),
        column_count=len(raw_presentations),
        rank=rank,
        nullity=len(raw_presentations) - rank,
        pivot_columns=tuple(pivot_columns),
        kernel_pairs=tuple(kernel_pairs),
        column_rows=tuple(column_rows),
    )
    if len(kernel_pairs) != result.nullity:
        raise FullBasisIndependentAuditError("sparse kernel dimension is inconsistent")
    for leading, standard in kernel_pairs:
        if column_rows[leading] != column_rows[standard]:
            raise FullBasisIndependentAuditError("constructed kernel vector does not vanish")
    return result


def _flint_pivot_minor_rank(transfer: SparseTransferResult, size: int = 64) -> int:
    try:
        from flint import fmpz_mat
    except Exception as exc:  # pragma: no cover - environment pin requires FLINT
        raise FullBasisIndependentAuditError("python-flint is required") from exc
    size = min(size, transfer.rank)
    pivot_rows = [transfer.column_rows[column] for column in transfer.pivot_columns[:size]]
    row_position = {row: index for index, row in enumerate(pivot_rows)}
    matrix = [[0] * size for _ in range(size)]
    for column_position, raw_column in enumerate(transfer.pivot_columns[:size]):
        matrix[row_position[transfer.column_rows[raw_column]]][column_position] = 1
    return int(fmpz_mat(matrix).rank())


def independent_enumeration_payload() -> tuple[dict[str, Any], tuple[StandardColumn, ...], tuple[RawPresentation, ...]]:
    standard = enumerate_standard_columns()
    raw = enumerate_raw_presentations(standard)
    standard_layer_counts = {
        layer: sum(column.layer == layer for column in standard) for layer in STANDARD_LAYERS
    }
    raw_layer_counts = {
        layer: sum(column.source_layer == layer for column in raw) for layer in SOURCE_LAYERS
    }
    residual_counts = {
        str(dimension): len(_residual_monomials(dimension)) for dimension in (5, 3, 1)
    }
    all_images = [column.image for column in standard]
    audits = [monomial_audit(image) for image in all_images]
    if not all(
        audit["epsilon_multilinear"]
        and audit["dimension_five"]
        and audit["loop_rank_at_most_five"]
        for audit in audits
    ):
        raise FullBasisIndependentAuditError("independent standard monomial audit failed")
    payload = {
        "schema_version": 1,
        "construction": {
            "polarization_ring": {
                "one_leg_factors_per_leg": list(ONE_LEG_KINDS),
                "two_leg_factors": [f"E{i + 1}{j + 1}" for i, j in combinations(range(5), 2)],
                "epsilon_multidegree": [1, 1, 1, 1, 1],
            },
            "scalar_factors": [f"s{index + 1}" for index in range(5)],
            "contact_factors": [f"Y{index + 1}" for index in range(5)],
            "total_mass_dimension": 5,
            "maximum_loop_rank": 5,
            "producer_counts_consumed_as_generation_inputs": False,
        },
        "residual_counts_by_mass_dimension": residual_counts,
        "standard_layer_counts": standard_layer_counts,
        "standard_column_count": len(standard),
        "raw_source_layer_counts": raw_layer_counts,
        "raw_column_count": len(raw),
        "standard_image_manifest_sha256": canonical_json_hash(
            [column.image.payload() for column in standard]
        ),
        "raw_image_manifest_sha256": canonical_json_hash(
            [column.image.payload() for column in raw]
        ),
        "all_standard_epsilon_multilinear": True,
        "all_standard_mass_dimension_five": True,
        "all_standard_loop_rank_at_most_five": True,
        "loop_rank_histogram": {
            str(rank): sum(audit["loop_rank"] == rank for audit in audits)
            for rank in sorted({audit["loop_rank"] for audit in audits})
        },
    }
    return payload, standard, raw


def independent_transfer_payload(
    standard: Sequence[StandardColumn], raw: Sequence[RawPresentation]
) -> tuple[dict[str, Any], SparseTransferResult]:
    transfer = build_sparse_contact_transfer(standard, raw)
    repeated = [
        column
        for column in standard
        if column.layer == "B2"
        and len(column.contact_tag) == 2
        and column.contact_tag[0] == column.contact_tag[1]
    ]
    if any(
        len(column.contact_tag) != 2 or column.contact_tag[0] > column.contact_tag[1]
        for column in standard
        if column.layer == "B2"
    ):
        raise FullBasisIndependentAuditError("B2 contact tags are not canonically ordered i<=j")
    witnesses = [
        {
            "basis_index": column.basis_index,
            "contact_tag": list(column.contact_tag),
            "polarization": list(column.residual_polarization),
            "Y_exponents": list(column.image.Y_exponents),
            "s_exponents": list(column.residual_s_exponents),
            "contains_Yi_squared": 2 in column.image.Y_exponents,
            "excluded_by_square_free_contact_rule": True,
            "distinct_polynomial_ring_monomial": True,
        }
        for column in repeated
    ]
    if not witnesses or any(record["contains_Yi_squared"] is not True for record in witnesses):
        raise FullBasisIndependentAuditError("repeated-contact obstruction construction failed")
    payload = {
        "schema_version": 1,
        "matrix_orientation": "standard_image_rows_by_raw_presentation_columns",
        "matrix_shape": [transfer.row_count, transfer.column_count],
        "nonzero_entry_count": transfer.column_count,
        "each_column_has_exactly_one_unit_entry": True,
        "rank": transfer.rank,
        "kernel_dimension": transfer.nullity,
        "dimension_balance": transfer.column_count == transfer.rank + transfer.nullity,
        "pivot_column_count": len(transfer.pivot_columns),
        "pivot_columns_sha256": canonical_json_hash(list(transfer.pivot_columns)),
        "column_image_rows_sha256": canonical_json_hash(list(transfer.column_rows)),
        "kernel_pair_count": len(transfer.kernel_pairs),
        "kernel_pairs_sha256": canonical_json_hash(
            [{"leading": leading, "standard": standard} for leading, standard in transfer.kernel_pairs]
        ),
        "every_kernel_vector_is_plus_leading_minus_standard": True,
        "every_kernel_vector_annihilated": True,
        "kernel_leading_coordinates_unique": len({pair[0] for pair in transfer.kernel_pairs}) == len(transfer.kernel_pairs),
        "FLINT_pivot_minor_size": min(64, transfer.rank),
        "FLINT_pivot_minor_rank": _flint_pivot_minor_rank(transfer),
        "square_free_obstruction": {
            "canonical_B2_requires_i_le_j": True,
            "repeated_contact_witness_count": len(witnesses),
            "witnesses": witnesses,
            "witness_manifest_sha256": canonical_json_hash(witnesses),
            "square_free_restriction_is_incomplete": True,
        },
    }
    return payload, transfer


def _semantic_monomial_key(image: Mapping[str, Any] | Monomial) -> Monomial:
    if isinstance(image, Monomial):
        return Monomial(
            tuple(sorted(image.polarization)),
            tuple(image.Y_exponents),  # type: ignore[arg-type]
            tuple(image.s_exponents),  # type: ignore[arg-type]
        )
    if not isinstance(image, Mapping) or set(image) != {
        "polarization",
        "Y_exponents",
        "s_exponents",
    }:
        raise FullBasisIndependentAuditError("malformed canonical image monomial")
    polarization = image["polarization"]
    y = image["Y_exponents"]
    s = image["s_exponents"]
    if not isinstance(polarization, list) or not isinstance(y, list) or not isinstance(s, list):
        raise FullBasisIndependentAuditError("canonical image factors must be lists")
    if len(y) != 5 or len(s) != 5:
        raise FullBasisIndependentAuditError("canonical scalar exponent vectors require length five")
    return Monomial(
        tuple(sorted(str(value) for value in polarization)),
        tuple(int(value) for value in y),  # type: ignore[arg-type]
        tuple(int(value) for value in s),  # type: ignore[arg-type]
    )


def _map_polarization_factor(factor: str, action: str) -> tuple[str, int]:
    if action not in {"cyclic", "reflection"}:
        raise FullBasisIndependentAuditError("unknown signed group action")
    if factor.startswith("E") and len(factor) == 3:
        left, right = int(factor[1]) - 1, int(factor[2]) - 1
        mapped = (
            ((left + 1) % 5, (right + 1) % 5)
            if action == "cyclic"
            else ((-left) % 5, (-right) % 5)
        )
        first, second = sorted(mapped)
        return f"E{first + 1}{second + 1}", 1
    if len(factor) >= 2 and factor[0] in ONE_LEG_KINDS:
        kind = factor[0]
        leg = int(factor[1:]) - 1
        mapped_leg = (leg + 1) % 5 if action == "cyclic" else (-leg) % 5
        sign = -1 if action == "reflection" and kind in {"L", "A", "B"} else 1
        return f"{kind}{mapped_leg + 1}", sign
    raise FullBasisIndependentAuditError(f"cannot transform factor {factor!r}")


def transform_monomial(image: Monomial, action: str) -> tuple[Monomial, int]:
    factors = []
    sign = 1
    for factor in image.polarization:
        transformed, factor_sign = _map_polarization_factor(factor, action)
        factors.append(transformed)
        sign *= factor_sign
    y = [0] * 5
    s = [0] * 5
    for index, exponent in enumerate(image.Y_exponents):
        target = (index + 1) % 5 if action == "cyclic" else (1 - index) % 5
        y[target] = exponent
    for index, exponent in enumerate(image.s_exponents):
        target = (index + 1) % 5 if action == "cyclic" else (-index - 1) % 5
        s[target] = exponent
    return (
        Monomial(
            tuple(sorted(factors)),
            tuple(y),  # type: ignore[arg-type]
            tuple(s),  # type: ignore[arg-type]
        ),
        sign,
    )


def _unsigned_components(targets: Sequence[Sequence[tuple[int, int]]]) -> tuple[tuple[int, ...], ...]:
    if not targets or any(len(generator) != len(targets[0]) for generator in targets):
        raise FullBasisIndependentAuditError("signed generators have inconsistent dimensions")
    unseen = set(range(len(targets[0])))
    records = []
    while unseen:
        seed = min(unseen)
        queue = [seed]
        component = {seed}
        while queue:
            source = queue.pop()
            for generators in targets:
                target = generators[source][0]
                if target not in component:
                    component.add(target)
                    queue.append(target)
        unseen -= component
        records.append(tuple(sorted(component)))
    return tuple(records)


def build_signed_orbits(standard: Sequence[StandardColumn]) -> SignedOrbitResult:
    by_image = {_semantic_monomial_key(column.image): column.basis_index for column in standard}
    if len(by_image) != len(standard):
        raise FullBasisIndependentAuditError("standard monomials are not unique for symmetry")
    cyclic_targets = []
    reflection_targets = []
    for column in standard:
        cyclic_image, cyclic_sign = transform_monomial(column.image, "cyclic")
        reflection_image, reflection_sign = transform_monomial(column.image, "reflection")
        try:
            cyclic_targets.append((by_image[cyclic_image], cyclic_sign))
            reflection_targets.append((by_image[reflection_image], reflection_sign))
        except KeyError as exc:
            raise FullBasisIndependentAuditError("signed group action leaves the standard basis") from exc
    cyclic_tuple = tuple(cyclic_targets)
    reflection_tuple = tuple(reflection_targets)
    cyclic_orbits = _unsigned_components((cyclic_tuple,))
    dihedral_components = _unsigned_components((cyclic_tuple, reflection_tuple))
    dihedral_orbits = []
    for component in dihedral_components:
        seed = component[0]
        # Compute the required five-cycle numerator character projection over
        # C^k and R*C^k.  The graph registry fixes chi(C)=+1 and
        # chi(R)=(-1)^core_length=-1.  A stabilizer whose action sign differs
        # from that character cancels the full average and yields dimension
        # zero; its support orbit is nevertheless retained and audited.
        average: dict[int, int] = {}
        current, current_sign = seed, 1
        for _power in range(5):
            average[current] = average.get(current, 0) + current_sign
            reflected, reflection_sign = reflection_tuple[current]
            average[reflected] = average.get(reflected, 0) - current_sign * reflection_sign
            current, cyclic_sign = cyclic_tuple[current]
            current_sign *= cyclic_sign
        if set(average) != set(component):
            raise FullBasisIndependentAuditError("D5 group average misses orbit support")
        nonzero = {index: value for index, value in average.items() if value}
        negative_stabilizer = not nonzero
        if negative_stabilizer:
            expansion: tuple[tuple[int, int], ...] = ()
        else:
            magnitudes = {abs(value) for value in nonzero.values()}
            if len(magnitudes) != 1 or set(nonzero) != set(component):
                raise FullBasisIndependentAuditError("trivial-character average has irregular weights")
            magnitude = next(iter(magnitudes))
            expansion = tuple(
                sorted((index, value // magnitude) for index, value in nonzero.items())
            )
        dihedral_orbits.append((tuple(component), expansion, negative_stabilizer))
    return SignedOrbitResult(
        cyclic_targets=cyclic_tuple,
        reflection_targets=reflection_tuple,
        cyclic_orbits=cyclic_orbits,
        dihedral_orbits=tuple(dihedral_orbits),
    )


def independent_symmetry_payload(
    standard: Sequence[StandardColumn],
) -> tuple[dict[str, Any], SignedOrbitResult]:
    result = build_signed_orbits(standard)
    cyclic_expansions = [
        {
            "orbit_index": index,
            "member_basis_indices": list(members),
            "size": len(members),
        }
        for index, members in enumerate(result.cyclic_orbits)
    ]
    signed_expansions = [
        {
            "orbit_index": index,
            "member_basis_indices": list(support),
            "members": [
                {"basis_index": basis_index, "coefficient": coefficient}
                for basis_index, coefficient in expansion
            ],
            "size": len(support),
            "negative_stabilizer": negative_stabilizer,
            "signed_required_character_consistent": not negative_stabilizer,
            "required_character_subspace_dimension": 0 if negative_stabilizer else 1,
            "invariant_sum_policy": (
                "do_not_construct_when_negative_stabilizer"
                if negative_stabilizer
                else "explicit_signed_sum"
            ),
        }
        for index, (support, expansion, negative_stabilizer) in enumerate(
            result.dihedral_orbits
        )
    ]
    cyclic_partition = sorted(
        basis_index for orbit in result.cyclic_orbits for basis_index in orbit
    )
    dihedral_partition = sorted(
        basis_index
        for support, _expansion, _negative_stabilizer in result.dihedral_orbits
        for basis_index in support
    )
    if cyclic_partition != list(range(len(standard))) or dihedral_partition != list(range(len(standard))):
        raise FullBasisIndependentAuditError("signed orbit expansions do not partition the basis")
    payload = {
        "schema_version": 1,
        "action_conventions": {
            "cyclic": "leg_i_to_i+1_s_i_to_s_i+1_Y_i_to_Y_i+1_sign_plus",
            "rooted_reflection": (
                "leg_i_to_-i;L_A_B_sign_minus;C_E_sign_plus;"
                "s_i_to_s_-i-1;Y_i_to_Y_1-i"
            ),
        },
        "numerator_representation_character": {
            "source": "graph_registry_loop_reflection_sign=(-1)^core_length",
            "core_length": 5,
            "cyclic_character": 1,
            "rooted_reflection_character": -1,
            "distinct_from_variable_action_sign": True,
        },
        "cyclic_target_manifest_sha256": canonical_json_hash(
            [{"target": target, "sign": sign} for target, sign in result.cyclic_targets]
        ),
        "reflection_target_manifest_sha256": canonical_json_hash(
            [{"target": target, "sign": sign} for target, sign in result.reflection_targets]
        ),
        "cyclic_orbit_count": len(result.cyclic_orbits),
        "dihedral_signed_orbit_count": len(result.dihedral_orbits),
        "cyclic_orbits": cyclic_expansions,
        "dihedral_signed_orbits": signed_expansions,
        "cyclic_expansion_manifest_sha256": canonical_json_hash(cyclic_expansions),
        "dihedral_expansion_manifest_sha256": canonical_json_hash(signed_expansions),
        "cyclic_partition_count": len(cyclic_partition),
        "dihedral_partition_count": len(dihedral_partition),
        "both_orbit_systems_partition_full_standard_basis": True,
        "all_signed_coefficients_are_plus_or_minus_one": all(
            coefficient in (-1, 1)
            for _support, expansion, _negative_stabilizer in result.dihedral_orbits
            for _basis_index, coefficient in expansion
        ),
        "active_required_character_orbit_count": sum(
            not negative_stabilizer
            for _support, _expansion, negative_stabilizer in result.dihedral_orbits
        ),
        "negative_stabilizer_forced_zero_orbit_count": sum(
            negative_stabilizer
            for _support, _expansion, negative_stabilizer in result.dihedral_orbits
        ),
        "forced_zero_orbits_retained_as_noninvariant_support_not_silently_deleted": True,
    }
    return payload, result


def _route_base(
    ops: FFOps,
    loop: Sequence[int],
    momenta: Sequence[Sequence[int]],
    orientation: int,
    shift: Sequence[int],
) -> tuple[int, ...]:
    if orientation not in (-1, 1) or len(shift) != 5:
        raise FullBasisIndependentAuditError("invalid independent loop routing")
    return ops.lincomb(
        [(orientation, tuple(loop))]
        + [(int(coefficient), tuple(momentum)) for coefficient, momentum in zip(shift, momenta)]
    )


def independent_coordinates(arguments: Mapping[str, Any]) -> dict[str, Any]:
    required = {
        "prime",
        "D_mom_ext",
        "D_pol_ext",
        "D_loop",
        "D_spin",
        "momenta",
        "polarizations",
        "loop_momentum",
        "master_word",
        "loop_orientation",
        "loop_shift_coefficients",
    }
    if set(arguments) != required:
        raise FullBasisIndependentAuditError("independent evaluator argument schema changed")
    prime = int(arguments["prime"])
    momenta = tuple(tuple(int(value) % prime for value in row) for row in arguments["momenta"])
    polarizations = tuple(
        tuple(int(value) % prime for value in row) for row in arguments["polarizations"]
    )
    loop = tuple(int(value) % prime for value in arguments["loop_momentum"])
    word = tuple(int(value) for value in arguments["master_word"])
    if sorted(word) != [0, 1, 2, 3, 4] or len(momenta) != 5 or len(polarizations) != 5:
        raise FullBasisIndependentAuditError("independent evaluator received malformed five-point data")
    dimension = len(loop)
    if any(len(vector) != dimension for vector in (*momenta, *polarizations)):
        raise FullBasisIndependentAuditError("independent vectors have inconsistent dimensions")
    for label in ("D_mom_ext", "D_pol_ext", "D_loop"):
        support = int(arguments[label])
        vectors = momenta if label == "D_mom_ext" else polarizations if label == "D_pol_ext" else (loop,)
        if any(any(component for component in vector[support:]) for vector in vectors):
            raise FullBasisIndependentAuditError(f"{label} support is violated")
    if type(arguments["D_spin"]) is not int:
        raise FullBasisIndependentAuditError("D_spin must remain a distinct integer label")
    ops = FFOps(prime, dimension)
    if ops.add(*momenta) != ops.zero() or any(ops.dot(momentum, momentum) for momentum in momenta):
        raise FullBasisIndependentAuditError("independent evaluator kinematics are invalid")
    if any(ops.dot(momentum, epsilon) for momentum, epsilon in zip(momenta, polarizations)):
        raise FullBasisIndependentAuditError("independent polarizations are not transverse")
    ordered_k = tuple(momenta[index] for index in word)
    ordered_e = tuple(polarizations[index] for index in word)
    base = _route_base(
        ops,
        loop,
        momenta,
        int(arguments["loop_orientation"]),
        arguments["loop_shift_coefficients"],
    )
    routed = []
    running = base
    for momentum in ordered_k:
        routed.append(running)
        running = ops.add(running, momentum)
    if running != base:
        raise FullBasisIndependentAuditError("independent routed loop does not close")
    s_values = [
        2 * ops.dot(ordered_k[index], ordered_k[(index + 1) % 5]) % prime
        for index in range(5)
    ]
    y_values = [ops.dot(vector, vector) for vector in routed]
    factors: dict[str, int] = {}
    for index in range(5):
        factors[f"L{index + 1}"] = ops.dot(routed[index], ordered_e[index])
        epsilon = ordered_e[index]
        x1 = ops.dot(ordered_k[(index + 1) % 5], epsilon)
        x2 = ops.dot(ordered_k[(index + 2) % 5], epsilon)
        x3 = ops.dot(ordered_k[(index + 3) % 5], epsilon)
        x4 = ops.dot(ordered_k[(index + 4) % 5], epsilon)
        if (x1 + x2 + x3 + x4) % prime:
            raise FullBasisIndependentAuditError("polarization momentum-conservation relation failed")
        factors[f"A{index + 1}"] = (x1 - x4) % prime
        factors[f"B{index + 1}"] = (x2 - x3) % prime
        factors[f"C{index + 1}"] = (x1 + x4) % prime
    for left, right in combinations(range(5), 2):
        factors[f"E{left + 1}{right + 1}"] = ops.dot(
            ordered_e[left], ordered_e[right]
        )
    return {
        "prime": prime,
        "ops": ops,
        "base_loop": base,
        "ordered_momenta": ordered_k,
        "ordered_polarizations": ordered_e,
        "Y": y_values,
        "s": s_values,
        "polarization_factors": factors,
    }


def independent_evaluate_column(column: Mapping[str, Any], coordinates: Mapping[str, Any]) -> int:
    prime = int(coordinates["prime"])
    value = 1
    tag = column.get("contact_tag")
    residual = column.get("residual_factors")
    if not isinstance(tag, list) or not isinstance(residual, Mapping):
        raise FullBasisIndependentAuditError("malformed producer basis column")
    for index in tag:
        value = value * int(coordinates["Y"][index]) % prime
    for factor in residual.get("polarization", []):
        value = value * int(coordinates["polarization_factors"][factor]) % prime
    s_exponents = residual.get("s_exponents")
    if not isinstance(s_exponents, list) or len(s_exponents) != 5:
        raise FullBasisIndependentAuditError("basis column has malformed s exponents")
    for scalar, exponent in zip(coordinates["s"], s_exponents):
        value = value * pow(int(scalar), int(exponent), prime) % prime
    return value


def independent_evaluate_columns(
    columns: Sequence[Mapping[str, Any]], arguments: Mapping[str, Any]
) -> tuple[int, ...]:
    coordinates = independent_coordinates(arguments)
    return tuple(independent_evaluate_column(column, coordinates) for column in columns)


def _independent_bracket_expand(tree: Any) -> dict[tuple[int, ...], int]:
    if isinstance(tree, int):
        if not 0 <= tree < 5:
            raise FullBasisIndependentAuditError("bracket leaf lies outside range(5)")
        return {(tree,): 1}
    if not isinstance(tree, (list, tuple)) or len(tree) != 2:
        raise FullBasisIndependentAuditError("malformed binary bracket tree")
    left = _independent_bracket_expand(tree[0])
    right = _independent_bracket_expand(tree[1])
    result: dict[tuple[int, ...], int] = {}
    for left_word, left_weight in left.items():
        for right_word, right_weight in right.items():
            direct = left_word + right_word
            reverse = right_word + left_word
            result[direct] = result.get(direct, 0) + left_weight * right_weight
            result[reverse] = result.get(reverse, 0) - left_weight * right_weight
    return {word: coefficient for word, coefficient in result.items() if coefficient}


def independent_descendant_terms(trees: Sequence[Any]) -> tuple[tuple[tuple[int, ...], int], ...]:
    expansions = [tuple(_independent_bracket_expand(tree).items()) for tree in trees]
    result: dict[tuple[int, ...], int] = {}
    for choice in product(*expansions):
        word: tuple[int, ...] = ()
        coefficient = 1
        for subword, weight in choice:
            word += subword
            coefficient *= weight
        result[word] = result.get(word, 0) + coefficient
    return tuple(sorted((word, coefficient) for word, coefficient in result.items() if coefficient))


def independent_descendant_values(
    columns: Sequence[Mapping[str, Any]],
    base_arguments: Mapping[str, Any],
    trees: Sequence[Any],
) -> tuple[int, ...]:
    prime = int(base_arguments["prime"])
    totals = [0] * len(columns)
    for word, coefficient in independent_descendant_terms(trees):
        values = independent_evaluate_columns(
            columns, dict(base_arguments) | {"master_word": list(word)}
        )
        totals = [
            (left + coefficient * right) % prime
            for left, right in zip(totals, values)
        ]
    return tuple(totals)


def _fraction_mod(text: str, prime: int) -> int:
    numerator_text, separator, denominator_text = text.partition("/")
    numerator = int(numerator_text)
    denominator = int(denominator_text) if separator else 1
    return numerator * pow(denominator % prime, -1, prime) % prime


def audit_normal_form_on_vectors(
    transforms: Mapping[str, Any], arguments: Mapping[str, Any]
) -> dict[str, Any]:
    canonical_arguments = dict(arguments) | {
        "master_word": [0, 1, 2, 3, 4],
        "loop_orientation": 1,
        "loop_shift_coefficients": [0, 0, 0, 0, 0],
    }
    coordinates = independent_coordinates(canonical_arguments)
    prime = int(coordinates["prime"])
    ops: FFOps = coordinates["ops"]
    base = coordinates["base_loop"]
    momenta = coordinates["ordered_momenta"]
    polarizations = coordinates["ordered_polarizations"]
    factors = coordinates["polarization_factors"]

    scalar_matrix = transforms.get("scalar_raw_from_canonical_matrix")
    if not isinstance(scalar_matrix, list) or len(scalar_matrix) != 10:
        raise FullBasisIndependentAuditError("producer scalar normal-form matrix is malformed")
    canonical_scalars = [*coordinates["Y"], *coordinates["s"]]
    predicted_scalars = [
        sum(
            _fraction_mod(str(coefficient), prime) * value
            for coefficient, value in zip(row, canonical_scalars)
        )
        % prime
        for row in scalar_matrix
    ]
    observed_scalars = [ops.dot(base, base)] + [
        ops.dot(base, momenta[index]) for index in range(4)
    ] + list(coordinates["s"])
    scalar_residuals = [
        (left - right) % prime
        for left, right in zip(predicted_scalars, observed_scalars)
    ]

    polarization_records = transforms.get("polarization_transforms")
    if not isinstance(polarization_records, list) or len(polarization_records) != 5:
        raise FullBasisIndependentAuditError("producer polarization normal forms are malformed")
    leg_records = []
    for leg, record in enumerate(polarization_records):
        matrix = record.get("raw_from_canonical_matrix")
        if not isinstance(matrix, list) or len(matrix) != 4:
            raise FullBasisIndependentAuditError("polarization normal-form matrix is malformed")
        canonical = [
            factors[f"L{leg + 1}"],
            factors[f"A{leg + 1}"],
            factors[f"B{leg + 1}"],
            factors[f"C{leg + 1}"],
        ]
        predicted = [
            sum(
                _fraction_mod(str(coefficient), prime) * value
                for coefficient, value in zip(row, canonical)
            )
            % prime
            for row in matrix
        ]
        epsilon = polarizations[leg]
        x_values = [
            ops.dot(momenta[(leg + offset) % 5], epsilon)
            for offset in (1, 2, 3)
        ]
        observed = [ops.dot(base, epsilon), *x_values]
        residuals = [
            (left - right) % prime for left, right in zip(predicted, observed)
        ]
        leg_records.append(
            {
                "leg": leg + 1,
                "predicted_raw_values": predicted,
                "observed_raw_values": observed,
                "residuals_mod_prime": residuals,
                "ell_dot_epsilon_residual_mod_prime": residuals[0],
                "passed": not any(residuals),
            }
        )
    return {
        "prime": prime,
        "scalar_residuals_mod_prime": scalar_residuals,
        "scalar_transform_passed": not any(scalar_residuals),
        "polarization_leg_records": leg_records,
        "polarization_transform_passed": all(record["passed"] for record in leg_records),
        "leg5_ell_dot_epsilon_equals_L5": (
            leg_records[4]["observed_raw_values"][0] == factors["L5"]
        ),
        "passed": not any(scalar_residuals)
        and all(record["passed"] for record in leg_records),
    }


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FullBasisIndependentAuditError(message)


def load_independent_stage_spec(
    path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(parsed, Mapping):
        raise FullBasisIndependentAuditError("independent StageSpec must be a mapping")
    spec = json.loads(canonical_json_bytes(dict(parsed)).decode("utf-8"))
    required = {
        "schema_version",
        "stage_id",
        "producer_binding",
        "graph_registry_binding",
        "independence_boundary",
        "fresh_holdout",
        "acceptance",
        "claim_boundary",
    }
    _require(set(spec) == required, "independent StageSpec top-level schema changed")
    _require(spec["schema_version"] == 1, "unsupported independent StageSpec version")
    producer = spec["producer_binding"]
    _require(
        isinstance(producer, Mapping)
        and set(producer)
        == {
            "manifest_path",
            "manifest_sha256",
            "spec_sha256",
            "certificate_path",
            "certificate_sha256",
            "interface_path",
            "interface_sha256",
            "raw_pool_path",
            "raw_pool_sha256",
            "square_free_path",
            "square_free_sha256",
            "kernel_path",
            "kernel_sha256",
            "evaluator_path",
            "evaluator_sha256",
            "producer_source_path",
            "producer_source_sha256",
            "evaluator_source_path",
            "evaluator_source_sha256",
        },
        "producer binding schema changed",
    )
    for field in (
        "manifest_sha256",
        "spec_sha256",
        "certificate_sha256",
        "interface_sha256",
        "raw_pool_sha256",
        "square_free_sha256",
        "kernel_sha256",
        "evaluator_sha256",
        "producer_source_sha256",
        "evaluator_source_sha256",
    ):
        _require(
            isinstance(producer[field], str)
            and len(producer[field]) == 64
            and all(character in "0123456789abcdef" for character in producer[field]),
            f"producer binding {field} is not a SHA-256 digest",
        )
    boundary = spec["independence_boundary"]
    _require(
        boundary
        == {
            "implementation": "pure_Python_exact_combinatorics_plus_FLINT_minor",
            "producer_enumerators_imported": False,
            "producer_Singular_invoked": False,
            "current_formula_imported": False,
            "known_targets_or_coefficients_consumed": False,
        },
        "independence boundary changed",
    )
    graph = spec["graph_registry_binding"]
    _require(
        graph
        == {
            "spec_path": "specs/graph_color_registry_5pt.yaml",
            "spec_sha256": "1996003f1946605b991db136c6d7e4f1f9ad6cacb4fcdee75b6ef6c41ed8d217",
            "required_rule": "loop reflection with sign (-1)^core_length",
            "pentagon_core_length": 5,
            "required_pentagon_character": -1,
        },
        "graph registry reflection binding changed",
    )
    fresh = spec["fresh_holdout"]
    _require(
        isinstance(fresh, Mapping)
        and set(fresh)
        == {"prime", "ambient_dimension", "D_spin", "seed"}
        and fresh["prime"] not in (1_000_033, 1_000_121),
        "fresh holdout schema or prime changed",
    )
    prime = int(fresh["prime"])
    _require(
        prime > 2
        and all(prime % divisor for divisor in range(2, int(prime**0.5) + 1)),
        "fresh holdout modulus is not prime",
    )
    _require(
        type(fresh["ambient_dimension"]) is int
        and fresh["ambient_dimension"] >= 4
        and (fresh["ambient_dimension"] - 4) % 2 == 0
        and type(fresh["D_spin"]) is int
        and type(fresh["seed"]) is int,
        "fresh holdout dimension labels are malformed",
    )
    acceptance_keys = {
        "independently_enumerate_raw_N0_N1_N2_and_standard_B0_B1_B2",
        "verify_epsilon_multilinearity_mass_dimension_and_loop_rank",
        "build_exact_sparse_contact_transfer_without_producer_code",
        "discover_rank_kernel_and_pivots_before_count_comparison",
        "require_all_repeated_Yi_squared_obstructions_and_i_le_j",
        "check_every_producer_kernel_generator_against_independent_Phi",
        "bind_graph_registry_reflection_character_minus_one",
        "distinguish_variable_action_sign_from_numerator_character",
        "require_active_plus_forced_zero_support_to_cover_full_basis",
        "reject_forced_nonzero_orbit_sums",
        "recompute_Burnside_signed_character_projector",
        "recompute_stored_and_fresh_evaluator_routes_and_tree_descendants",
        "polarize_every_normal_form_leg_on_fresh_vectors",
        "require_leg5_ell_dot_epsilon_row_1_0_0_0",
        "require_AST_poison_boundary_and_no_Singular_invocation",
    }
    _require(
        isinstance(spec["acceptance"], Mapping)
        and set(spec["acceptance"]) == acceptance_keys
        and all(value is True for value in spec["acceptance"].values()),
        "independent acceptance contract changed",
    )
    _require(
        spec["claim_boundary"]
        == {
            "producer_full_basis_quotient_independently_audited": True,
            "numerator_solved": False,
            "generic_Ds_completeness_proved": False,
            "parity_odd_covariants_covered": False,
            "gate2_complete": False,
        },
        "independent claim boundary changed",
    )
    return spec


def _load_producer_artifacts(
    manifest_path: str | Path,
    artifact_root: str | Path,
    expected_manifest_hash: str,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    manifest_source = Path(manifest_path)
    verify_bundle_manifest(
        manifest_source,
        bundle_root=artifact_root,
        expected_manifest_hash=expected_manifest_hash,
    )
    manifest = read_artifact(
        manifest_source, expected_content_hash=expected_manifest_hash
    )
    artifacts = {
        member["path"]: read_artifact(
            Path(artifact_root) / member["path"],
            expected_content_hash=member["content_hash"],
        )
        for member in manifest["payload"]["members"]
    }
    required = {
        PRODUCER_STAGE_PATH: "FullBasisQuotientStageSpec",
        PRODUCER_RAW_POOL_PATH: "FullBasisRawCandidatePool",
        PRODUCER_SQUARE_FREE_PATH: "FullBasisSquareFreeAudit",
        PRODUCER_KERNEL_PATH: "FullBasisCrossLayerKernel",
        PRODUCER_INTERFACE_PATH: "FullBasisInterface",
        PRODUCER_EVALUATOR_PATH: "FullBasisEvaluatorAudit",
        PRODUCER_CERTIFICATE_PATH: "FullBasisQuotientCertificate",
    }
    for path, artifact_type in required.items():
        _require(path in artifacts, f"producer bundle is missing {path}")
        _require(
            artifacts[path]["artifact_type"] == artifact_type,
            f"producer artifact type changed at {path}",
        )
    return manifest, artifacts


def _raw_key(record: Mapping[str, Any] | RawPresentation) -> tuple[Any, ...]:
    if isinstance(record, RawPresentation):
        return (
            record.source_layer,
            record.contact_tag,
            tuple(sorted(record.residual_polarization)),
            record.residual_Y_exponents,
            record.residual_s_exponents,
        )
    residual = record.get("residual_factors")
    _require(isinstance(residual, Mapping), "producer raw residual is malformed")
    return (
        str(record.get("source_layer")),
        tuple(int(value) for value in record.get("contact_tag", [])),
        tuple(sorted(str(value) for value in residual.get("polarization", []))),
        tuple(int(value) for value in residual.get("Y_exponents", [])),
        tuple(int(value) for value in residual.get("s_exponents", [])),
    )


def _basis_key(record: Mapping[str, Any] | StandardColumn) -> tuple[Any, ...]:
    if isinstance(record, StandardColumn):
        return (
            record.layer,
            record.contact_tag,
            tuple(sorted(record.residual_polarization)),
            record.residual_s_exponents,
        )
    residual = record.get("residual_factors")
    _require(isinstance(residual, Mapping), "producer basis residual is malformed")
    return (
        str(record.get("layer")),
        tuple(int(value) for value in record.get("contact_tag", [])),
        tuple(sorted(str(value) for value in residual.get("polarization", []))),
        tuple(int(value) for value in residual.get("s_exponents", [])),
    )


def _residual_audit(record: Mapping[str, Any]) -> dict[str, Any]:
    tag = tuple(int(value) for value in record["contact_tag"])
    residual = record["residual_factors"]
    polarization = tuple(str(value) for value in residual["polarization"])
    residual_y = tuple(int(value) for value in residual.get("Y_exponents", [0] * 5))
    s_exponents = tuple(int(value) for value in residual["s_exponents"])
    epsilon_degree = [0] * 5
    for factor in polarization:
        for leg in _factor_epsilon_legs(factor):
            epsilon_degree[leg] += 1
    residual_mass_dimension = (
        sum(factor[0] in ONE_LEG_KINDS for factor in polarization)
        + 2 * sum(residual_y)
        + 2 * sum(s_exponents)
    )
    residual_loop_rank = (
        sum(factor.startswith("L") for factor in polarization)
        + 2 * sum(residual_y)
    )
    return {
        "epsilon_multidegree": epsilon_degree,
        "residual_mass_dimension": residual_mass_dimension,
        "total_mass_dimension": residual_mass_dimension + 2 * len(tag),
        "residual_loop_rank": residual_loop_rank,
    }


def compare_producer_enumeration(
    independent_payload: Mapping[str, Any],
    standard: Sequence[StandardColumn],
    raw: Sequence[RawPresentation],
    raw_payload: Mapping[str, Any],
    interface_payload: Mapping[str, Any],
) -> dict[str, Any]:
    producer_raw = raw_payload.get("normalized_raw_columns")
    producer_basis = interface_payload.get("basis_columns")
    _require(isinstance(producer_raw, list), "producer raw columns are absent")
    _require(isinstance(producer_basis, list), "producer basis columns are absent")
    independent_raw = {_raw_key(record): record for record in raw}
    independent_basis = {_basis_key(record): record for record in standard}
    _require(len(independent_raw) == len(raw), "independent raw keys are not unique")
    _require(len(independent_basis) == len(standard), "independent basis keys are not unique")
    producer_raw_by_key = {_raw_key(record): record for record in producer_raw}
    producer_basis_by_key = {_basis_key(record): record for record in producer_basis}
    _require(
        len(producer_raw_by_key) == len(producer_raw),
        "producer raw semantic keys are not unique",
    )
    _require(
        len(producer_basis_by_key) == len(producer_basis),
        "producer basis semantic keys are not unique",
    )
    _require(
        set(producer_raw_by_key) == set(independent_raw),
        "producer raw pool differs from the independent enumeration",
    )
    _require(
        set(producer_basis_by_key) == set(independent_basis),
        "producer standard pool differs from the independent enumeration",
    )

    for position, record in enumerate(producer_raw):
        key = _raw_key(record)
        independent = independent_raw[key]
        _require(record.get("raw_index") == position, "producer raw index order is malformed")
        tag = tuple(record["contact_tag"])
        _require(tag == tuple(sorted(tag)), "producer contact tag violates i<=j")
        audit = _residual_audit(record)
        _require(
            audit["epsilon_multidegree"] == [1] * 5
            and record.get("epsilon_multidegree") == [1] * 5,
            "producer raw column violates epsilon multilinearity",
        )
        _require(
            audit["total_mass_dimension"] == 5 and record.get("mass_dimension") == 5,
            "producer raw column violates mass dimension five",
        )
        _require(
            audit["residual_mass_dimension"] == record.get("residual_mass_dimension")
            and audit["residual_loop_rank"] <= record.get("loop_rank_bound", -1),
            "producer raw residual dimension or loop-rank bound is invalid",
        )
        expected_image = _semantic_monomial_key(independent.image)
        _require(
            _semantic_monomial_key(record["canonical_image_monomial"])
            == expected_image,
            "producer raw canonical image differs from the independent map",
        )
        _require(
            record.get("is_standard") is independent.is_standard,
            "producer standard-presentation flag differs",
        )
        core = {
            "source_layer": record["source_layer"],
            "contact_tag": record["contact_tag"],
            "residual_factors": record["residual_factors"],
        }
        _require(
            record.get("raw_column_id") == "FBQRAW1:" + canonical_json_hash(core),
            "producer raw column ID is not content-derived",
        )

    repeated_count = 0
    for position, record in enumerate(producer_basis):
        independent = independent_basis[_basis_key(record)]
        _require(record.get("basis_index") == position, "producer basis index order is malformed")
        _require(
            record.get("contact_degree") == len(record["contact_tag"])
            and record["layer"] == f"B{len(record['contact_tag'])}",
            "producer basis layer/contact degree is inconsistent",
        )
        audit = _residual_audit(record)
        _require(
            audit["epsilon_multidegree"] == [1] * 5
            and audit["total_mass_dimension"] == 5
            and audit["residual_loop_rank"] <= record.get("loop_rank_bound", -1),
            "producer standard column violates degree or loop-rank constraints",
        )
        _require(
            _semantic_monomial_key(record["canonical_image_monomial"])
            == _semantic_monomial_key(independent.image),
            "producer standard image differs from independent enumeration",
        )
        core = {
            "layer": record["layer"],
            "contact_degree": record["contact_degree"],
            "contact_tag": record["contact_tag"],
            "residual_factors": record["residual_factors"],
        }
        _require(
            record.get("column_id") == "FBQ1:" + canonical_json_hash(core),
            "producer basis column ID is not content-derived",
        )
        repeated = len(record["contact_tag"]) == 2 and len(set(record["contact_tag"])) == 1
        repeated_count += repeated
        visible = record.get("cut_visibility", {}).get("visible_stages")
        expected_visible = (
            ["M", "B", "T", "D", "S"]
            if not record["contact_tag"]
            else ["B", "T", "D", "S"]
            if len(record["contact_tag"]) == 1 or repeated
            else ["T", "D", "S"]
        )
        _require(visible == expected_visible, "producer cut visibility changed")
        _require(
            set(record.get("classification", {}).values())
            == {"UNCLASSIFIED_PENDING_SOLVE"},
            "producer prematurely classified a solver column",
        )

    return {
        "producer_raw_pool_content_sha256": raw_payload.get(
            "normalized_raw_columns_sha256"
        ),
        "producer_basis_content_sha256": interface_payload.get("basis_columns_sha256"),
        "independent_raw_semantic_count": len(independent_raw),
        "producer_raw_semantic_count": len(producer_raw_by_key),
        "independent_standard_semantic_count": len(independent_basis),
        "producer_standard_semantic_count": len(producer_basis_by_key),
        "raw_semantic_sets_equal": True,
        "standard_semantic_sets_equal": True,
        "producer_counts_used_only_after_independent_generation": True,
        "all_columns_epsilon_multilinear_mass_dimension_five_and_within_loop_rank": True,
        "repeated_B2_count": repeated_count,
        "independent_count_digest": canonical_json_hash(
            {
                "raw": independent_payload["raw_source_layer_counts"],
                "standard": independent_payload["standard_layer_counts"],
            }
        ),
    }


def compare_producer_transfer(
    transfer: SparseTransferResult,
    standard: Sequence[StandardColumn],
    raw: Sequence[RawPresentation],
    raw_payload: Mapping[str, Any],
    interface_payload: Mapping[str, Any],
    kernel_payload: Mapping[str, Any],
    square_free_payload: Mapping[str, Any],
) -> dict[str, Any]:
    producer_raw = raw_payload["normalized_raw_columns"]
    producer_basis = interface_payload["basis_columns"]
    raw_by_id = {record["raw_column_id"]: record for record in producer_raw}
    basis_by_id = {record["column_id"]: record for record in producer_basis}
    _require(len(raw_by_id) == len(producer_raw), "producer raw IDs are not unique")
    _require(len(basis_by_id) == len(producer_basis), "producer basis IDs are not unique")
    module = kernel_payload.get("module", {})
    _require(
        module.get("ambient_raw_dimension") == transfer.column_count
        and module.get("Phi_rank") == transfer.rank
        and module.get("kernel_rank") == transfer.nullity,
        "producer transfer rank/nullity differs from independent sparse elimination",
    )
    standard_id_by_image = {
        _semantic_monomial_key(column["canonical_image_monomial"]): column[
            "raw_standard_column_id"
        ]
        for column in producer_basis
    }
    expected_pivots = set(standard_id_by_image.values())
    _require(
        set(kernel_payload.get("Phi_pivot_raw_column_ids", [])) == expected_pivots,
        "producer maximal-contact pivots are incomplete",
    )
    generators = kernel_payload.get("kernel_generators")
    _require(isinstance(generators, list), "producer kernel generators are absent")
    observed_leading: set[str] = set()
    for generator in generators:
        leading_id = generator["leading_raw_column_id"]
        standard_id = generator["standard_raw_column_id"]
        _require(leading_id in raw_by_id and standard_id in raw_by_id, "kernel ID is unknown")
        leading = raw_by_id[leading_id]
        standard_record = raw_by_id[standard_id]
        image = _semantic_monomial_key(leading["canonical_image_monomial"])
        _require(
            image == _semantic_monomial_key(standard_record["canonical_image_monomial"])
            and standard_id_by_image[image] == standard_id,
            "producer kernel vector does not transfer to the unique maximal-contact image",
        )
        coefficients = {
            entry["raw_column_id"]: entry["coefficient"]
            for entry in generator["sparse_coefficients"]
        }
        _require(
            coefficients == {leading_id: 1, standard_id: -1},
            "producer kernel vector is not leading minus standard",
        )
        _require(leading.get("is_standard") is False, "kernel leading column is standard")
        observed_leading.add(leading_id)
    expected_leading = {
        record["raw_column_id"]
        for record in producer_raw
        if record.get("is_standard") is False
    }
    _require(
        observed_leading == expected_leading and len(generators) == transfer.nullity,
        "producer kernel does not cover every non-pivot exactly once",
    )

    repeated_basis = {
        record["column_id"]
        for record in producer_basis
        if len(record["contact_tag"]) == 2
        and record["contact_tag"][0] == record["contact_tag"][1]
    }
    witnesses = square_free_payload.get("obstruction_witnesses")
    _require(isinstance(witnesses, list), "producer square-free witnesses are absent")
    witnessed_basis: set[str] = set()
    for witness in witnesses:
        trial = raw_by_id[witness["square_free_trial_column_id"]]
        expanded = basis_by_id[witness["expanded_repeated_double_column_id"]]
        index = witness["propagator_index"]
        _require(
            trial["source_layer"] == "N1"
            and trial["contact_tag"] == [index]
            and trial["residual_factors"]["Y_exponents"][index] == 1
            and sum(trial["residual_factors"]["Y_exponents"]) == 1,
            "producer square-free witness is not an explicit Yi times residual Yi",
        )
        _require(
            expanded["contact_tag"] == [index, index]
            and _semantic_monomial_key(trial["canonical_image_monomial"])
            == _semantic_monomial_key(expanded["canonical_image_monomial"]),
            "producer square-free witness does not expand to Yi squared",
        )
        _require(
            witness.get("formal_monomial_nonzero_in_declared_integral_domain") is True
            and witness.get("syzygy_zero_or_declared_gauge_kernel_witness_found") is False,
            "producer square-free obstruction claim is malformed",
        )
        witnessed_basis.add(expanded["column_id"])
    _require(
        witnessed_basis == repeated_basis,
        "producer square-free witnesses do not cover every repeated-contact column",
    )
    independent_repeated = sum(
        column.layer == "B2"
        and column.contact_tag[0] == column.contact_tag[1]
        for column in standard
    )
    _require(
        len(witnesses) == independent_repeated,
        "producer repeated-contact obstruction count differs independently",
    )
    return {
        "matrix_shape": [transfer.row_count, transfer.column_count],
        "independent_rank": transfer.rank,
        "independent_nullity": transfer.nullity,
        "producer_rank_and_nullity_equal": True,
        "producer_maximal_contact_pivot_count": len(expected_pivots),
        "independent_raw_order_pivot_count": len(transfer.pivot_columns),
        "independent_raw_order_pivots_sha256": canonical_json_hash(
            list(transfer.pivot_columns)
        ),
        "all_producer_kernel_generators_annihilated_by_independent_Phi": True,
        "producer_kernel_leading_set_equals_all_nonstandard_raw_columns": True,
        "repeated_contact_witness_count": len(witnesses),
        "witnesses_cover_every_Yi_squared_standard_column": True,
        "canonical_contact_policy_i_le_j_required": True,
    }


def signed_group_traces(result: SignedOrbitResult) -> dict[str, Any]:
    cyclic_traces = []
    reflected_traces = []
    dimension = len(result.cyclic_targets)
    for power in range(5):
        cyclic_trace = 0
        reflected_trace = 0
        for source in range(dimension):
            target = source
            sign = 1
            for _ in range(power):
                target, step_sign = result.cyclic_targets[target]
                sign *= step_sign
            if target == source:
                cyclic_trace += sign
            reflected, reflection_sign = result.reflection_targets[target]
            if reflected == source:
                reflected_trace += sign * reflection_sign
        cyclic_traces.append(cyclic_trace)
        reflected_traces.append(reflected_trace)
    projector_numerator = sum(cyclic_traces) - sum(reflected_traces)
    _require(
        projector_numerator % 10 == 0,
        "required-character Burnside projector is not integral",
    )
    return {
        "cyclic_signed_traces_C_power_0_to_4": cyclic_traces,
        "reflected_signed_traces_R_C_power_0_to_4": reflected_traces,
        "required_character": {
            "C_power": 1,
            "R_C_power": -1,
        },
        "projector_numerator": projector_numerator,
        "group_order": 10,
        "required_character_subspace_dimension": projector_numerator // 10,
    }


def _semantic_orbit_sets(
    orbits: Sequence[Sequence[int]], standard: Sequence[StandardColumn]
) -> set[frozenset[Monomial]]:
    return {
        frozenset(_semantic_monomial_key(standard[index].image) for index in orbit)
        for orbit in orbits
    }


def compare_producer_symmetry(
    standard: Sequence[StandardColumn],
    result: SignedOrbitResult,
    interface_payload: Mapping[str, Any],
    graph_spec_path: str | Path,
    expected_graph_spec_hash: str,
) -> dict[str, Any]:
    graph_spec = yaml.safe_load(Path(graph_spec_path).read_text(encoding="utf-8"))
    _require(isinstance(graph_spec, Mapping), "graph registry StageSpec is malformed")
    _require(
        canonical_json_hash(dict(graph_spec)) == expected_graph_spec_hash,
        "graph registry StageSpec hash differs from the independent pin",
    )
    universe = graph_spec.get("graph_universe", {})
    equivalence = universe.get("canonical_equivalence", "")
    _require(
        "loop reflection with sign (-1)^core_length" in equivalence,
        "graph registry reflection sign rule is absent",
    )
    core_length = 5
    required_reflection_character = -1 if core_length % 2 else 1
    _require(required_reflection_character == -1, "pentagon reflection character changed")

    producer_basis = interface_payload["basis_columns"]
    producer_by_id = {column["column_id"]: column for column in producer_basis}
    independent_by_image = {
        _semantic_monomial_key(column.image): column.basis_index for column in standard
    }
    producer_to_independent = {
        column["column_id"]: independent_by_image[
            _semantic_monomial_key(column["canonical_image_monomial"])
        ]
        for column in producer_basis
    }
    for column in producer_basis:
        source = producer_to_independent[column["column_id"]]
        expected_cyclic_target, expected_cyclic_sign = result.cyclic_targets[source]
        expected_reflection_target, expected_reflection_sign = result.reflection_targets[source]
        cyclic = column.get("cyclic", {})
        reflection = column.get("rooted_reflection", {})
        _require(
            producer_to_independent[cyclic.get("target_column_id")]
            == expected_cyclic_target
            and cyclic.get("representation_action_sign") == expected_cyclic_sign
            and cyclic.get("required_master_character") == 1
            and cyclic.get("coefficient_transport_sign") == expected_cyclic_sign,
            "producer cyclic signed action differs from independent action",
        )
        _require(
            producer_to_independent[reflection.get("target_column_id")]
            == expected_reflection_target
            and reflection.get("representation_action_sign") == expected_reflection_sign
            and reflection.get("required_master_character")
            == required_reflection_character
            and reflection.get("coefficient_transport_sign")
            == expected_reflection_sign * required_reflection_character,
            "producer reflection action conflates variable sign and required character",
        )

    independent_cyclic_sets = {frozenset(orbit) for orbit in result.cyclic_orbits}
    producer_cyclic_sets = {
        frozenset(producer_to_independent[column_id] for column_id in orbit["member_column_ids"])
        for orbit in interface_payload["cyclic_orbits"]
    }
    _require(
        producer_cyclic_sets == independent_cyclic_sets,
        "producer cyclic support orbits differ independently",
    )
    independent_dihedral = {
        frozenset(support): (dict(expansion), negative)
        for support, expansion, negative in result.dihedral_orbits
    }
    producer_dihedral: dict[frozenset[int], Mapping[str, Any]] = {}
    for orbit in interface_payload["dihedral_signed_orbits"]:
        support = frozenset(
            producer_to_independent[column_id]
            for column_id in orbit["member_column_ids"]
        )
        _require(support not in producer_dihedral, "producer duplicated a D5 orbit")
        _require(support in independent_dihedral, "producer D5 orbit support changed")
        expansion, negative = independent_dihedral[support]
        _require(
            orbit.get("negative_stabilizer") is negative
            and orbit.get("required_character_orbit_coordinate_dimension")
            == (0 if negative else 1),
            "producer stabilizer classification differs independently",
        )
        weights = {
            producer_to_independent[column_id]: int(coefficient)
            for column_id, coefficient in orbit[
                "signed_member_weights_from_canonical_start"
            ].items()
        }
        if not negative:
            _require(set(weights) == set(support), "active orbit expansion loses support")
            _require(set(weights.values()) <= {-1, 1}, "active orbit has a non-sign weight")
            anchor = min(support)
            ratio = weights[anchor] * expansion[anchor]
            _require(
                all(weights[index] == ratio * expansion[index] for index in support),
                "producer active signed expansion differs up to an overall sign",
            )
        else:
            _require(
                orbit.get("required_character_orbit_coordinate_forced_zero") is True
                and bool(orbit.get("sign_conflicts")),
                "negative stabilizer lacks an explicit forced-zero witness",
            )
        producer_dihedral[support] = orbit
    _require(
        set(producer_dihedral) == set(independent_dihedral),
        "producer D5 orbit support partition is incomplete",
    )

    projection = interface_payload.get("symmetry_restricted_projection", {})
    _require(
        projection.get("required_master_character")
        == {"cyclic": 1, "rooted_reflection": -1},
        "solver interface uses the wrong pentagon character",
    )
    active_ids: set[str] = set()
    active_orbits: set[str] = set()
    for coordinate in projection.get("active_required_character_orbit_expansions", []):
        _require(
            coordinate.get("orbit_id") not in active_orbits,
            "active orbit appears more than once",
        )
        active_orbits.add(coordinate["orbit_id"])
        for member in coordinate["expansion"]:
            _require(member["coefficient"] in (-1, 1), "active coefficient is not signed")
            _require(member["column_id"] not in active_ids, "active support overlaps")
            active_ids.add(member["column_id"])
    forced_ids: set[str] = set()
    forced_orbits: set[str] = set()
    for record in projection.get("symmetry_forced_zero_orbits", []):
        _require(
            record.get("forced_coordinate_value") == 0
            and record["orbit_id"] not in active_orbits,
            "a forced-zero orbit was emitted as a nonzero active sum",
        )
        forced_orbits.add(record["orbit_id"])
        for column_id in record["member_column_ids"]:
            _require(column_id not in forced_ids, "forced-zero support overlaps")
            forced_ids.add(column_id)
    _require(
        not (active_ids & forced_ids)
        and active_ids | forced_ids == set(producer_by_id),
        "active plus forced-zero supports do not partition every standard column",
    )
    _require(
        active_orbits.isdisjoint(forced_orbits),
        "forced-zero orbit was silently represented by an active coordinate",
    )

    traces = signed_group_traces(result)
    active_count = sum(not negative for _support, _expansion, negative in result.dihedral_orbits)
    forced_count = sum(negative for _support, _expansion, negative in result.dihedral_orbits)
    _require(
        traces["required_character_subspace_dimension"] == active_count,
        "Burnside character projector disagrees with orbit propagation",
    )
    return {
        "graph_registry_spec_sha256": expected_graph_spec_hash,
        "graph_registry_reflection_rule": equivalence,
        "pentagon_core_length": core_length,
        "required_reflection_character": required_reflection_character,
        "variable_action_sign_distinct_from_required_character": True,
        "producer_cyclic_actions_equal_independent_signed_permutation": True,
        "producer_reflection_actions_equal_independent_signed_permutation": True,
        "cyclic_support_partitions_equal": True,
        "dihedral_support_partitions_equal": True,
        "active_required_character_orbit_count": active_count,
        "forced_zero_orbit_count": forced_count,
        "active_member_count": len(active_ids),
        "forced_zero_member_count": len(forced_ids),
        "active_and_forced_zero_jointly_cover_every_standard_column": True,
        "forced_zero_support_retained_and_no_forced_nonzero_orbit_sum_emitted": True,
        "signed_Burnside_character_projector": traces,
    }


def _independent_evaluate_raw_column(
    record: Mapping[str, Any], coordinates: Mapping[str, Any]
) -> int:
    prime = int(coordinates["prime"])
    value = 1
    for index in record["contact_tag"]:
        value = value * int(coordinates["Y"][index]) % prime
    for factor in record["residual_factors"]["polarization"]:
        value = value * int(coordinates["polarization_factors"][factor]) % prime
    for scalar, exponent in zip(
        coordinates["Y"], record["residual_factors"]["Y_exponents"]
    ):
        value = value * pow(int(scalar), int(exponent), prime) % prime
    for scalar, exponent in zip(
        coordinates["s"], record["residual_factors"]["s_exponents"]
    ):
        value = value * pow(int(scalar), int(exponent), prime) % prime
    return value


def _profile_common_arguments(profile: Mapping[str, Any]) -> dict[str, Any]:
    vectors = profile["vector_arguments"]
    return {
        "prime": profile["prime"],
        "D_mom_ext": profile["D_mom_ext"],
        "D_pol_ext": profile["D_pol_ext"],
        "D_loop": profile["D_loop"],
        "D_spin": profile["D_spin"],
        "momenta": vectors["momenta"],
        "polarizations": vectors["polarizations"],
        "loop_momentum": vectors["loop_momentum"],
    }


def _route_arguments(
    common: Mapping[str, Any], route: Mapping[str, Any]
) -> dict[str, Any]:
    return dict(common) | {
        "master_word": route["master_word"],
        "loop_orientation": route["loop_orientation"],
        "loop_shift_coefficients": route["loop_shift_coefficients"],
    }


def _audit_one_producer_profile(
    profile: Mapping[str, Any],
    basis_columns: Sequence[Mapping[str, Any]],
    raw_columns: Sequence[Mapping[str, Any]],
    kernel_generators: Sequence[Mapping[str, Any]],
    normal_form_transforms: Mapping[str, Any],
) -> dict[str, Any]:
    common = _profile_common_arguments(profile)
    canonical_route = profile["canonical_routing"]
    canonical_args = _route_arguments(common, canonical_route)
    canonical_values = independent_evaluate_columns(basis_columns, canonical_args)
    _require(
        canonical_json_hash(list(canonical_values))
        == canonical_route["basis_values_sha256"],
        f"producer canonical evaluator hash failed for {profile['profile_id']}",
    )
    samples = list(canonical_values[:4] + canonical_values[-4:])
    _require(
        samples == canonical_route["basis_value_samples"],
        "producer canonical evaluator samples changed",
    )
    by_id = {column["column_id"]: column for column in basis_columns}
    index_by_id = {
        column["column_id"]: column["basis_index"] for column in basis_columns
    }

    cyclic_route = profile["cyclic_route_holdout"]
    cyclic_values = independent_evaluate_columns(
        basis_columns, _route_arguments(common, cyclic_route)
    )
    _require(
        canonical_json_hash(list(cyclic_values)) == cyclic_route["values_sha256"],
        "producer cyclic route value hash failed independently",
    )
    _require(
        all(
            cyclic_values[column["basis_index"]]
            == canonical_values[index_by_id[column["cyclic"]["target_column_id"]]]
            for column in basis_columns
        ),
        "producer cyclic route covariance failed independently",
    )

    alternate_route = profile["alternate_two_step_route_holdout"]
    alternate_values = independent_evaluate_columns(
        basis_columns, _route_arguments(common, alternate_route)
    )
    _require(
        canonical_json_hash(list(alternate_values))
        == alternate_route["values_sha256"],
        "producer alternate route hash failed independently",
    )
    for column in basis_columns:
        once = by_id[column["cyclic"]["target_column_id"]]
        twice = once["cyclic"]["target_column_id"]
        _require(
            alternate_values[column["basis_index"]]
            == canonical_values[index_by_id[twice]],
            "producer two-step cyclic covariance failed independently",
        )

    reflection_route = profile["rooted_reflection_route_holdout"]
    reflection_values = independent_evaluate_columns(
        basis_columns, _route_arguments(common, reflection_route)
    )
    _require(
        canonical_json_hash(list(reflection_values))
        == reflection_route["values_sha256"],
        "producer reflection route hash failed independently",
    )
    prime = int(profile["prime"])
    _require(
        all(
            (
                reflection_values[column["basis_index"]]
                - column["rooted_reflection"]["representation_action_sign"]
                * canonical_values[
                    index_by_id[
                        column["rooted_reflection"]["target_column_id"]
                    ]
                ]
            )
            % prime
            == 0
            for column in basis_columns
        ),
        "producer reflection routing failed the independent variable action",
    )

    coordinates = independent_coordinates(canonical_args)
    raw_values = {
        record["raw_column_id"]: _independent_evaluate_raw_column(record, coordinates)
        for record in raw_columns
    }
    _require(
        canonical_json_hash(raw_values)
        == profile["kernel_holdout"]["raw_values_sha256"],
        "producer raw evaluator hash failed independently",
    )
    _require(
        all(
            (
                raw_values[generator["leading_raw_column_id"]]
                - raw_values[generator["standard_raw_column_id"]]
            )
            % prime
            == 0
            for generator in kernel_generators
        ),
        "producer kernel failed an independent stored-vector evaluation",
    )
    normal_form = audit_normal_form_on_vectors(normal_form_transforms, canonical_args)
    _require(normal_form["passed"], "producer normal-form matrices fail on stored vectors")
    _require(
        normal_form["polarization_leg_records"][4]["passed"]
        and normal_form["leg5_ell_dot_epsilon_equals_L5"],
        "leg 5 ell-dot-epsilon row is not [1,0,0,0] on fresh vectors",
    )

    descendant_record = profile["tree_bracket_descendant_holdout"]
    independent_terms = independent_descendant_terms(descendant_record["corner_trees"])
    stored_terms = tuple(
        (tuple(term["word"]), int(term["weight"]))
        for term in descendant_record["descendant_terms"]
    )
    _require(independent_terms == stored_terms, "producer bracket expansion changed")
    descendant_values = independent_descendant_values(
        basis_columns,
        dict(common)
        | {
            "master_word": [0, 1, 2, 3, 4],
            "loop_orientation": 1,
            "loop_shift_coefficients": [0, 0, 0, 0, 0],
        },
        descendant_record["corner_trees"],
    )
    _require(
        canonical_json_hash(list(descendant_values))
        == descendant_record["basis_values_sha256"],
        "producer tree descendant hash failed independently",
    )
    return {
        "profile_id": profile["profile_id"],
        "prime": prime,
        "vector_arguments_sha256": canonical_json_hash(profile["vector_arguments"]),
        "canonical_values_sha256": canonical_json_hash(list(canonical_values)),
        "cyclic_values_sha256": canonical_json_hash(list(cyclic_values)),
        "alternate_two_step_values_sha256": canonical_json_hash(
            list(alternate_values)
        ),
        "reflection_values_sha256": canonical_json_hash(list(reflection_values)),
        "raw_values_sha256": canonical_json_hash(raw_values),
        "descendant_values_sha256": canonical_json_hash(list(descendant_values)),
        "descendant_term_count": len(independent_terms),
        "normal_form_vector_audit": normal_form,
        "all_independent_recomputations_equal": True,
    }


def _fresh_vector_arguments(
    *, prime: int, ambient_dimension: int, D_spin: int, seed: int
) -> dict[str, Any]:
    ops = FFOps(prime, ambient_dimension)
    factory = KinematicsFactory(ops, seed=seed)
    momenta = factory.massless(5)
    polarizations = tuple(factory.transverse(momentum) for momentum in momenta)
    loop = factory.random_vector()
    return {
        "prime": prime,
        "D_mom_ext": 4,
        "D_pol_ext": ambient_dimension,
        "D_loop": ambient_dimension,
        "D_spin": D_spin,
        "momenta": [list(vector) for vector in momenta],
        "polarizations": [list(vector) for vector in polarizations],
        "loop_momentum": list(loop),
    }


def _fresh_evaluator_audit(
    fresh_spec: Mapping[str, Any],
    basis_columns: Sequence[Mapping[str, Any]],
    normal_form_transforms: Mapping[str, Any],
) -> dict[str, Any]:
    common = _fresh_vector_arguments(
        prime=int(fresh_spec["prime"]),
        ambient_dimension=int(fresh_spec["ambient_dimension"]),
        D_spin=int(fresh_spec["D_spin"]),
        seed=int(fresh_spec["seed"]),
    )
    routes = {
        "canonical": {
            "master_word": [0, 1, 2, 3, 4],
            "loop_orientation": 1,
            "loop_shift_coefficients": [0, 0, 0, 0, 0],
        },
        "cyclic": {
            "master_word": [1, 2, 3, 4, 0],
            "loop_orientation": 1,
            "loop_shift_coefficients": [1, 0, 0, 0, 0],
        },
        "alternate_two_step": {
            "master_word": [2, 3, 4, 0, 1],
            "loop_orientation": 1,
            "loop_shift_coefficients": [1, 1, 0, 0, 0],
        },
        "reflection": {
            "master_word": [0, 4, 3, 2, 1],
            "loop_orientation": -1,
            "loop_shift_coefficients": [-1, 0, 0, 0, 0],
        },
    }
    independent_values = {
        name: independent_evaluate_columns(
            basis_columns, _route_arguments(common, route)
        )
        for name, route in routes.items()
    }
    evaluator = importlib.import_module("autobcj_minireplay.full_basis_evaluator")
    producer_values = {
        name: tuple(
            evaluator.evaluate_basis_columns(
                basis_columns, **_route_arguments(common, route)
            )
        )
        for name, route in routes.items()
    }
    _require(
        independent_values == producer_values,
        "production evaluator differs from independent evaluator at the fresh prime",
    )
    canonical = independent_values["canonical"]
    index_by_id = {
        column["column_id"]: column["basis_index"] for column in basis_columns
    }
    by_id = {column["column_id"]: column for column in basis_columns}
    _require(
        all(
            independent_values["cyclic"][column["basis_index"]]
            == canonical[index_by_id[column["cyclic"]["target_column_id"]]]
            for column in basis_columns
        ),
        "fresh cyclic route failed",
    )
    for column in basis_columns:
        once = by_id[column["cyclic"]["target_column_id"]]
        twice = once["cyclic"]["target_column_id"]
        _require(
            independent_values["alternate_two_step"][column["basis_index"]]
            == canonical[index_by_id[twice]],
            "fresh alternate route failed",
        )
    prime = int(common["prime"])
    _require(
        all(
            (
                independent_values["reflection"][column["basis_index"]]
                - column["rooted_reflection"]["representation_action_sign"]
                * canonical[
                    index_by_id[
                        column["rooted_reflection"]["target_column_id"]
                    ]
                ]
            )
            % prime
            == 0
            for column in basis_columns
        ),
        "fresh rooted-reflection route failed",
    )
    trees = [[0, 1], [2, [3, 4]]]
    descendant = independent_descendant_values(
        basis_columns,
        dict(common) | routes["canonical"],
        trees,
    )
    producer_descendant = tuple(
        evaluator.evaluate_descendant_basis_columns(
            basis_columns,
            trees,
            **common,
            loop_orientation=1,
            loop_shift_coefficients=[0, 0, 0, 0, 0],
        )
    )
    _require(descendant == producer_descendant, "fresh tree descendant differs")
    normal_form = audit_normal_form_on_vectors(
        normal_form_transforms, dict(common) | routes["canonical"]
    )
    _require(normal_form["passed"], "fresh normal-form polarization failed")

    changed_spin = dict(common) | {"D_spin": int(common["D_spin"]) + 17}
    changed_spin_values = independent_evaluate_columns(
        basis_columns, changed_spin | routes["canonical"]
    )
    production_changed_spin = tuple(
        evaluator.evaluate_basis_columns(
            basis_columns, **(changed_spin | routes["canonical"])
        )
    )
    _require(
        changed_spin_values == canonical == production_changed_spin,
        "D_spin was incorrectly used as vector support",
    )

    negative_controls: list[dict[str, Any]] = []
    mutations: list[tuple[str, dict[str, Any]]] = [
        ("invalid_master_word", dict(common) | routes["canonical"] | {"master_word": [0, 1, 2, 3, 3]}),
        ("D_spin_is_not_vector_support", dict(common) | routes["canonical"] | {"D_spin": "10"}),
        ("loop_support_overflow", dict(common) | routes["canonical"] | {"D_loop": 4}),
        ("polarization_support_overflow", dict(common) | routes["canonical"] | {"D_pol_ext": 4}),
    ]
    bad_polarizations = [list(vector) for vector in common["polarizations"]]
    bad_polarizations[0] = [
        (left + right) % prime
        for left, right in zip(bad_polarizations[0], common["momenta"][1])
    ]
    mutations.append(
        (
            "nontransverse_polarization",
            dict(common)
            | routes["canonical"]
            | {"polarizations": bad_polarizations},
        )
    )
    for control_id, arguments in mutations:
        try:
            independent_coordinates(arguments)
        except (FullBasisIndependentAuditError, TypeError, ValueError) as exc:
            negative_controls.append(
                {
                    "control_id": control_id,
                    "rejected": True,
                    "error_type": type(exc).__name__,
                }
            )
        else:
            raise FullBasisIndependentAuditError(
                f"independent evaluator accepted negative control {control_id}"
            )
    return {
        "prime": prime,
        "ambient_dimension": fresh_spec["ambient_dimension"],
        "D_spin": fresh_spec["D_spin"],
        "seed": fresh_spec["seed"],
        "producer_profile_primes_consumed_for_generation": False,
        "vector_arguments": {
            "momenta": common["momenta"],
            "polarizations": common["polarizations"],
            "loop_momentum": common["loop_momentum"],
        },
        "route_value_hashes": {
            name: canonical_json_hash(list(values))
            for name, values in independent_values.items()
        },
        "tree_descendant_terms": [
            {"word": list(word), "weight": weight}
            for word, weight in independent_descendant_terms(trees)
        ],
        "tree_descendant_values_sha256": canonical_json_hash(list(descendant)),
        "normal_form_vector_audit": normal_form,
        "leg5_raw_ell_dot_epsilon_row_verified_as_1_0_0_0": True,
        "D_spin_value_does_not_change_vector_evaluation": True,
        "negative_controls": negative_controls,
        "independent_and_production_evaluators_equal": True,
        "all_routes_and_tree_descendants_passed": True,
    }


def _source_ast_boundary(
    evaluator_source_sha256: str,
) -> dict[str, Any]:
    records = []
    forbidden_import_fragments = (
        "current_formula",
        "gate0_targets",
        "all_plus",
        "amplitude_profile_integrand_family",
        "full_basis_quotient",
    )
    for role, path in (
        ("independent_auditor", Path(__file__)),
        ("production_evaluator", ROOT / "src/autobcj_minireplay/full_basis_evaluator.py"),
    ):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports = []
        forbidden_calls = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append(node.module or "")
            elif isinstance(node, ast.Call):
                function = node.func
                if (
                    isinstance(function, ast.Attribute)
                    and isinstance(function.value, ast.Name)
                    and function.value.id in {"subprocess", "os"}
                ):
                    forbidden_calls.append(f"{function.value.id}.{function.attr}")
        matches = sorted(
            value
            for value in imports
            if any(fragment in value for fragment in forbidden_import_fragments)
        )
        if role == "independent_auditor":
            _require(not matches, "independent auditor imports producer/known answers")
            _require(not forbidden_calls, "independent auditor can invoke an external process")
        source_hash = sha256(source.encode("utf-8")).hexdigest()
        if role == "production_evaluator":
            _require(
                source_hash == evaluator_source_sha256,
                "production evaluator source differs from producer interface pin",
            )
        records.append(
            {
                "role": role,
                "path": str(path.relative_to(ROOT)),
                "source_sha256": source_hash,
                "AST_sha256": sha256(ast.dump(tree).encode("utf-8")).hexdigest(),
                "imports": sorted(imports),
                "forbidden_import_matches": matches,
                "external_process_calls": forbidden_calls,
            }
        )
    return {
        "files": records,
        "producer_enumerator_or_Singular_code_imported": False,
        "known_formula_target_or_coefficient_imported": False,
        "external_process_invocation_available_to_independent_auditor": False,
        "passed": True,
    }


def independent_evaluator_payload(
    spec: Mapping[str, Any],
    raw_payload: Mapping[str, Any],
    interface_payload: Mapping[str, Any],
    kernel_payload: Mapping[str, Any],
    evaluator_payload: Mapping[str, Any],
) -> dict[str, Any]:
    basis_columns = interface_payload["basis_columns"]
    raw_columns = raw_payload["normalized_raw_columns"]
    kernel_generators = kernel_payload["kernel_generators"]
    transforms = raw_payload["normal_form_transforms"]
    profiles = [
        _audit_one_producer_profile(
            profile,
            basis_columns,
            raw_columns,
            kernel_generators,
            transforms,
        )
        for profile in evaluator_payload["profiles"]
    ]
    fresh = _fresh_evaluator_audit(
        spec["fresh_holdout"], basis_columns, transforms
    )
    evaluator_source_sha256 = interface_payload["evaluator"]["source_sha256"]
    _require(
        evaluator_payload["source_boundary"]["source_sha256"]
        == evaluator_source_sha256,
        "evaluator source pins disagree",
    )
    return {
        "schema_version": 1,
        "stored_producer_profiles_recomputed_independently": profiles,
        "stored_profile_count": len(profiles),
        "fresh_independent_profile": fresh,
        "normal_form_transform_sha256": raw_payload["normal_form_transforms_sha256"],
        "source_AST_independence_boundary": _source_ast_boundary(
            evaluator_source_sha256
        ),
        "all_stored_and_fresh_profiles_passed": True,
        "known_numerator_support_coefficients_or_targets_consumed": False,
    }


def _resolve_workspace_path(value: str) -> Path:
    path = (ROOT / value).resolve()
    _require(path.is_relative_to(ROOT.resolve()), "StageSpec path escapes the workspace")
    return path


def _verify_producer_bindings(
    spec: Mapping[str, Any],
    manifest: Mapping[str, Any],
    artifacts: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    binding = spec["producer_binding"]
    _require(
        manifest["content_hash"] == binding["manifest_sha256"],
        "producer manifest pin changed",
    )
    artifact_pins = {
        PRODUCER_RAW_POOL_PATH: binding["raw_pool_sha256"],
        PRODUCER_SQUARE_FREE_PATH: binding["square_free_sha256"],
        PRODUCER_KERNEL_PATH: binding["kernel_sha256"],
        PRODUCER_INTERFACE_PATH: binding["interface_sha256"],
        PRODUCER_EVALUATOR_PATH: binding["evaluator_sha256"],
        PRODUCER_CERTIFICATE_PATH: binding["certificate_sha256"],
    }
    for path, expected_hash in artifact_pins.items():
        _require(
            artifacts[path]["content_hash"] == expected_hash,
            f"producer binding changed at {path}",
        )
    _require(
        all(
            artifact["spec_hash"] == binding["spec_sha256"]
            for artifact in artifacts.values()
        ),
        "producer bundle members use another StageSpec",
    )
    declared_paths = {
        "certificate_path": PRODUCER_CERTIFICATE_PATH,
        "interface_path": PRODUCER_INTERFACE_PATH,
        "raw_pool_path": PRODUCER_RAW_POOL_PATH,
        "square_free_path": PRODUCER_SQUARE_FREE_PATH,
        "kernel_path": PRODUCER_KERNEL_PATH,
        "evaluator_path": PRODUCER_EVALUATOR_PATH,
    }
    for field, logical_path in declared_paths.items():
        _require(
            binding[field] == f"artifacts/{logical_path}",
            f"producer declared path changed for {field}",
        )
    source_pins = {}
    for role, path_field, hash_field in (
        ("producer", "producer_source_path", "producer_source_sha256"),
        ("evaluator", "evaluator_source_path", "evaluator_source_sha256"),
    ):
        source = _resolve_workspace_path(binding[path_field])
        digest = sha256(source.read_bytes()).hexdigest()
        _require(digest == binding[hash_field], f"live {role} source differs from pin")
        source_pins[f"{role}_source_sha256"] = digest
    certificate_lineage = artifacts[PRODUCER_CERTIFICATE_PATH]["payload"]["lineage"]
    _require(
        certificate_lineage["producer_source_sha256"]
        == binding["producer_source_sha256"]
        and certificate_lineage["evaluator_source_sha256"]
        == binding["evaluator_source_sha256"],
        "producer certificate source lineage differs from the live pins",
    )
    return {
        "producer_manifest_sha256": manifest["content_hash"],
        "producer_spec_sha256": binding["spec_sha256"],
        "producer_certificate_sha256": artifact_pins[PRODUCER_CERTIFICATE_PATH],
        "producer_raw_pool_sha256": artifact_pins[PRODUCER_RAW_POOL_PATH],
        "producer_square_free_sha256": artifact_pins[PRODUCER_SQUARE_FREE_PATH],
        "producer_kernel_sha256": artifact_pins[PRODUCER_KERNEL_PATH],
        "producer_interface_sha256": artifact_pins[PRODUCER_INTERFACE_PATH],
        "producer_evaluator_sha256": artifact_pins[PRODUCER_EVALUATOR_PATH],
        **source_pins,
        "all_content_and_live_source_pins_verified": True,
    }


def build_independent_bundle_artifacts(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    producer_manifest_path: str | Path = DEFAULT_PRODUCER_MANIFEST_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> dict[str, dict[str, Any]]:
    spec = load_independent_stage_spec(spec_path)
    spec_hash = canonical_json_hash(spec)
    binding = spec["producer_binding"]
    _require(
        Path(producer_manifest_path).resolve()
        == _resolve_workspace_path(binding["manifest_path"]),
        "producer manifest argument differs from the StageSpec binding",
    )
    manifest, producer_artifacts = _load_producer_artifacts(
        producer_manifest_path,
        artifact_root,
        binding["manifest_sha256"],
    )
    producer_lineage = _verify_producer_bindings(spec, manifest, producer_artifacts)
    raw_payload = producer_artifacts[PRODUCER_RAW_POOL_PATH]["payload"]
    square_free_payload = producer_artifacts[PRODUCER_SQUARE_FREE_PATH]["payload"]
    kernel_payload = producer_artifacts[PRODUCER_KERNEL_PATH]["payload"]
    interface_payload = producer_artifacts[PRODUCER_INTERFACE_PATH]["payload"]
    producer_evaluator_payload = producer_artifacts[PRODUCER_EVALUATOR_PATH]["payload"]

    enumeration_payload, standard, raw = independent_enumeration_payload()
    enumeration_payload["producer_comparison"] = compare_producer_enumeration(
        enumeration_payload,
        standard,
        raw,
        raw_payload,
        interface_payload,
    )
    transfer_payload, transfer = independent_transfer_payload(standard, raw)
    transfer_payload["producer_comparison"] = compare_producer_transfer(
        transfer,
        standard,
        raw,
        raw_payload,
        interface_payload,
        kernel_payload,
        square_free_payload,
    )
    symmetry_payload, symmetry = independent_symmetry_payload(standard)
    graph_binding = spec["graph_registry_binding"]
    symmetry_payload["signed_Burnside_character_projector"] = signed_group_traces(
        symmetry
    )
    symmetry_payload["producer_comparison"] = compare_producer_symmetry(
        standard,
        symmetry,
        interface_payload,
        _resolve_workspace_path(graph_binding["spec_path"]),
        graph_binding["spec_sha256"],
    )
    evaluator_payload = independent_evaluator_payload(
        spec,
        raw_payload,
        interface_payload,
        kernel_payload,
        producer_evaluator_payload,
    )

    stage = make_artifact(
        artifact_type=STAGE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={
            "stage_spec": spec,
            "stage_spec_sha256": spec_hash,
            "producer_lineage": producer_lineage,
        },
    )
    enumeration_artifact = make_artifact(
        artifact_type=ENUMERATION_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=enumeration_payload,
        upstream_hashes=[stage["content_hash"]],
    )
    transfer_artifact = make_artifact(
        artifact_type=TRANSFER_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=transfer_payload,
        upstream_hashes=[enumeration_artifact["content_hash"]],
    )
    symmetry_artifact = make_artifact(
        artifact_type=SYMMETRY_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=symmetry_payload,
        upstream_hashes=[transfer_artifact["content_hash"]],
    )
    evaluator_artifact = make_artifact(
        artifact_type=EVALUATOR_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload=evaluator_payload,
        upstream_hashes=[symmetry_artifact["content_hash"]],
    )
    traces = symmetry_payload["signed_Burnside_character_projector"]
    certificate = make_artifact(
        artifact_type=CERTIFICATE_ARTIFACT_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "stage_id": spec["stage_id"],
            "status": AUTHORIZED_STATUS,
            "lineage": {
                "stage_spec_artifact_sha256": stage["content_hash"],
                "independent_ring_enumeration_sha256": enumeration_artifact[
                    "content_hash"
                ],
                "independent_contact_transfer_sha256": transfer_artifact[
                    "content_hash"
                ],
                "independent_symmetry_audit_sha256": symmetry_artifact[
                    "content_hash"
                ],
                "independent_evaluator_audit_sha256": evaluator_artifact[
                    "content_hash"
                ],
                **producer_lineage,
            },
            "independently_discovered_counts": {
                "raw_source_layers": enumeration_payload["raw_source_layer_counts"],
                "raw_total": enumeration_payload["raw_column_count"],
                "standard_layers": enumeration_payload["standard_layer_counts"],
                "standard_total": enumeration_payload["standard_column_count"],
                "Phi_rank": transfer_payload["rank"],
                "kernel_dimension": transfer_payload["kernel_dimension"],
                "repeated_contact_obstructions": transfer_payload[
                    "square_free_obstruction"
                ]["repeated_contact_witness_count"],
            },
            "monomial_contract": {
                "epsilon_multidegree": [1, 1, 1, 1, 1],
                "mass_dimension": 5,
                "loop_rank_at_most_five": True,
                "canonical_double_contact_tags": "i<=j",
                "square_free_contact_restriction_complete": False,
            },
            "exact_transfer": {
                "orientation": transfer_payload["matrix_orientation"],
                "shape": transfer_payload["matrix_shape"],
                "one_hot_column_map": True,
                "pure_Python_sparse_rank_kernel_complete": True,
                "FLINT_pivot_minor_rank": transfer_payload[
                    "FLINT_pivot_minor_rank"
                ],
                "all_producer_kernel_generators_independently_annihilated": True,
            },
            "signed_symmetry": {
                "pentagon_reflection_character": -1,
                "variable_action_sign_kept_distinct": True,
                "Burnside_character_projector": traces,
                "active_orbit_count": symmetry_payload[
                    "active_required_character_orbit_count"
                ],
                "forced_zero_orbit_count": symmetry_payload[
                    "negative_stabilizer_forced_zero_orbit_count"
                ],
                "active_and_forced_zero_supports_jointly_cover_full_basis": True,
                "forced_nonzero_orbit_sum_rejected": True,
            },
            "evaluator": {
                "stored_producer_profile_count": evaluator_payload[
                    "stored_profile_count"
                ],
                "fresh_prime": evaluator_payload["fresh_independent_profile"]["prime"],
                "fresh_routes_and_tree_descendants_passed": True,
                "normal_form_polarized_per_leg_on_fresh_vectors": True,
                "leg5_ell_dot_epsilon_row": [1, 0, 0, 0],
                "D_spin_separate_from_vector_support": True,
            },
            "independence_boundary": spec["independence_boundary"],
            "claim_boundary": spec["claim_boundary"],
        },
        upstream_hashes=[evaluator_artifact["content_hash"]],
    )
    return {
        STAGE_PATH: stage,
        ENUMERATION_PATH: enumeration_artifact,
        TRANSFER_PATH: transfer_artifact,
        SYMMETRY_PATH: symmetry_artifact,
        EVALUATOR_PATH: evaluator_artifact,
        CERTIFICATE_PATH: certificate,
    }


def build_independent_bundle(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    producer_manifest_path: str | Path = DEFAULT_PRODUCER_MANIFEST_PATH,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    artifacts = build_independent_bundle_artifacts(
        spec_path,
        producer_manifest_path=producer_manifest_path,
        artifact_root=artifact_root,
    )
    certificate = artifacts[CERTIFICATE_PATH]
    manifest = make_bundle_manifest(
        artifacts,
        spec_hash=certificate["spec_hash"],
        root_hashes=[certificate["content_hash"]],
        metadata={"stage_id": "5pt-full-basis-quotient-independent-audit-v1"},
    )
    return artifacts, manifest


def write_independent_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    producer_manifest_path: str | Path = DEFAULT_PRODUCER_MANIFEST_PATH,
) -> Path:
    artifacts, manifest = build_independent_bundle(
        spec_path,
        producer_manifest_path=producer_manifest_path,
        artifact_root=artifact_root,
    )
    root = Path(artifact_root)
    for logical_path, artifact in artifacts.items():
        write_artifact(root / logical_path, artifact)
    output = write_artifact(manifest_path, manifest)
    verify_independent_bundle(
        output,
        artifact_root=artifact_root,
        spec_path=spec_path,
        producer_manifest_path=producer_manifest_path,
    )
    return output


def verify_independent_bundle(
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    *,
    artifact_root: str | Path = DEFAULT_ARTIFACT_ROOT,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    producer_manifest_path: str | Path = DEFAULT_PRODUCER_MANIFEST_PATH,
) -> FullBasisIndependentAuditVerification:
    expected_artifacts, expected_manifest = build_independent_bundle(
        spec_path,
        producer_manifest_path=producer_manifest_path,
        artifact_root=artifact_root,
    )
    root = Path(artifact_root)
    actual_artifacts = {
        path: read_artifact(root / path) for path in expected_artifacts
    }
    actual_manifest = read_artifact(manifest_path)
    graph = verify_bundle_manifest(actual_manifest, actual_artifacts)
    _require(
        canonical_json_bytes(actual_manifest) == canonical_json_bytes(expected_manifest),
        "independent audit manifest differs from strict regeneration",
    )
    for path, expected in expected_artifacts.items():
        _require(
            canonical_json_bytes(actual_artifacts[path]) == canonical_json_bytes(expected),
            f"independent audit artifact differs from strict regeneration: {path}",
        )
    certificate = actual_artifacts[CERTIFICATE_PATH]
    counts = certificate["payload"]["independently_discovered_counts"]
    symmetry = certificate["payload"]["signed_symmetry"]
    evaluator = certificate["payload"]["evaluator"]
    producer = load_independent_stage_spec(spec_path)["producer_binding"]
    return FullBasisIndependentAuditVerification(
        manifest_hash=graph.manifest_hash,
        certificate_hash=certificate["content_hash"],
        spec_hash=certificate["spec_hash"],
        producer_certificate_hash=producer["certificate_sha256"],
        raw_count=counts["raw_total"],
        standard_count=counts["standard_total"],
        rank=counts["Phi_rank"],
        kernel_dimension=counts["kernel_dimension"],
        repeated_contact_witness_count=counts["repeated_contact_obstructions"],
        orbit_count=(
            symmetry["active_orbit_count"] + symmetry["forced_zero_orbit_count"]
        ),
        evaluator_profile_count=evaluator["stored_producer_profile_count"] + 1,
        status=certificate["payload"]["status"],
    )


def _main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="independently audit the frozen five-point full-basis quotient"
    )
    parser.add_argument("action", choices=("write", "verify"))
    parser.add_argument("--spec", default=str(DEFAULT_SPEC_PATH))
    parser.add_argument("--artifact-root", default=str(DEFAULT_ARTIFACT_ROOT))
    parser.add_argument("--producer-manifest", default=str(DEFAULT_PRODUCER_MANIFEST_PATH))
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST_PATH))
    arguments = parser.parse_args(argv)
    common = {
        "artifact_root": arguments.artifact_root,
        "spec_path": arguments.spec,
        "producer_manifest_path": arguments.producer_manifest,
    }
    if arguments.action == "write":
        path = write_independent_bundle(arguments.manifest, **common)
        print(path)
    else:
        verification = verify_independent_bundle(arguments.manifest, **common)
        print(json.dumps(verification.__dict__, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised by CLI smoke tests
    raise SystemExit(_main())
