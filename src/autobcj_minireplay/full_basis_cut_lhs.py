"""Answer-blind vectorization of the full-basis color-ordered cut LHS.

This module is deliberately narrower than the layered solver.  It consumes
only frozen dimension-cut kinematics and coefficient-free FullBasis column
descriptors.  For every compatible color-ordered cubic graph it reconstructs
the cartesian corner-resolution sum, expands the Lie-bracket descendants, and
divides by the exact uncut propagators.  No known numerator, target amplitude,
or color-dressed graph weight is available on this boundary.

The main row is independent of ``D_spin``: external, polarization, and loop
vectors are zero-padded only to their smallest common ambient vector space.
The grouped helper consequently evaluates one row for three T2 right-hand
sides sharing the same frozen kinematics.
"""

from __future__ import annotations

from dataclasses import dataclass
import functools
from itertools import product
import json
from pathlib import Path
from time import perf_counter
from typing import Any, Mapping, Sequence, TypeAlias

from .artifact_dag import canonical_json_hash, read_artifact
from .full_basis_evaluator import (
    FullBasisEvaluatorError,
    covariant_coordinates_from_vectors,
    descendant_master_terms,
)
from .graph_color_registry import build_graph_color_registry
from .stage04i.cuts import (
    contiguous_compositions,
    corner_graph_terms,
    rooted_trees,
)
from .stage04i.dimension_cut import DimensionCutSample, FrozenDimensionKinematics
from .stage04i.finite_field import FFOps, Vector
from .stage04i.full_cut import hash_full_cut_row


Tree: TypeAlias = int | tuple["Tree", "Tree"]

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INTERFACE_PATH = (
    ROOT / "artifacts/full-basis-quotient/dag/basis_interface.json"
)
EXPECTED_STANDARD_COLUMN_COUNT = 10_724
EXPECTED_LAYER_COUNTS = {"B0": 5_124, "B1": 4_700, "B2": 900}
T2_BACKEND_ID = "T2"


class FullBasisCutLHSError(ValueError):
    """Raised when the frozen basis or graph-sum contract is malformed."""


class FullBasisCutBadPoint(FullBasisCutLHSError):
    """A deterministic bad finite-field point with an immutable blocker ledger."""

    def __init__(self, message: str, manifest: "BadPointManifest") -> None:
        super().__init__(message)
        self.manifest = manifest


def _require_sha256(value: str, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise FullBasisCutLHSError(f"{label} must be a lowercase SHA-256")
    return value


def _json_hash(payload: Mapping[str, Any]) -> str:
    return canonical_json_hash(dict(payload))


def _tree_json(tree: Tree) -> int | list[Any]:
    if isinstance(tree, int):
        return tree
    return [_tree_json(tree[0]), _tree_json(tree[1])]


def _tree_signature(tree: Tree) -> str:
    return json.dumps(_tree_json(tree), separators=(",", ":"))


def _pad(vector: Sequence[int], dimension: int) -> Vector:
    if len(vector) > dimension:
        raise FullBasisCutLHSError("cannot truncate a frozen exact vector")
    return tuple(int(value) for value in vector) + (0,) * (dimension - len(vector))


@dataclass(frozen=True, slots=True)
class StandardColumnDescriptor:
    """The coefficient-free subset of one FullBasis standard column."""

    standard_index: int
    standard_column_id: str
    module: str
    contact_tag: tuple[int, ...]
    polarization_factors: tuple[str, ...]
    s_exponents: tuple[int, ...]
    descriptor_sha256: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "standard_index": self.standard_index,
            "standard_column_id": self.standard_column_id,
            "module": self.module,
            "contact_tag": list(self.contact_tag),
            "residual_factors": {
                "polarization": list(self.polarization_factors),
                "s_exponents": list(self.s_exponents),
            },
            "descriptor_sha256": self.descriptor_sha256,
        }


@dataclass(frozen=True, slots=True)
class FrozenFullBasisColumns:
    interface_sha256: str
    basis_columns_sha256: str
    standard_columns: tuple[StandardColumnDescriptor, ...]


@dataclass(frozen=True, slots=True)
class DenominatorFactorRecord:
    factor_index: int
    corner_index: int
    factor_kind: str
    global_loop_position: int | None
    external_labels: tuple[int, ...]
    momentum: Vector
    value_mod_prime: int

    def as_manifest(self) -> dict[str, Any]:
        return {
            "factor_index": self.factor_index,
            "corner_index": self.corner_index,
            "factor_kind": self.factor_kind,
            "global_loop_position": self.global_loop_position,
            "external_labels": list(self.external_labels),
            "momentum": list(self.momentum),
            "value_mod_prime": self.value_mod_prime,
        }


@dataclass(frozen=True, slots=True)
class CompatibleGraphRecord:
    graph_index: int
    corner_term_indices: tuple[int, ...]
    corner_group_signatures: tuple[tuple[tuple[int, ...], ...], ...]
    corner_tree_signatures: tuple[tuple[str, ...], ...]
    denominator_factor_count: int

    def as_manifest(self) -> dict[str, Any]:
        return {
            "graph_index": self.graph_index,
            "corner_term_indices": list(self.corner_term_indices),
            "corner_group_signatures": [
                [list(group) for group in corner] for corner in self.corner_group_signatures
            ],
            "corner_tree_signatures": [list(corner) for corner in self.corner_tree_signatures],
            "denominator_factor_count": self.denominator_factor_count,
        }


@dataclass(frozen=True, slots=True)
class GraphSelectionManifest:
    topology: tuple[int, ...]
    blocks: tuple[tuple[int, ...], ...]
    corner_compatible_term_counts: tuple[int, ...]
    compatible_graph_count: int
    compatible_graphs: tuple[CompatibleGraphRecord, ...]
    compatible_graph_selection_sha256: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "selection": "cartesian_product_of_planar_cubic_corner_resolutions",
            "topology": list(self.topology),
            "blocks": [list(block) for block in self.blocks],
            "corner_compatible_term_counts": list(self.corner_compatible_term_counts),
            "compatible_graph_count": self.compatible_graph_count,
            "compatible_graphs": [record.as_manifest() for record in self.compatible_graphs],
            "compatible_graph_selection_sha256": self.compatible_graph_selection_sha256,
        }


@dataclass(frozen=True, slots=True)
class GraphRegistryMembershipRecord:
    raw_cycle: str
    local_graph_index: int
    registry_membership_id: str
    registry_graph_id: str
    local_uncut_denominator_factor_count: int
    registry_uncut_propagator_count: int
    membership_and_uncut_count_verified: bool

    def as_manifest(self) -> dict[str, Any]:
        return {
            "raw_cycle": self.raw_cycle,
            "local_graph_index": self.local_graph_index,
            "registry_membership_id": self.registry_membership_id,
            "registry_graph_id": self.registry_graph_id,
            "local_uncut_denominator_factor_count": self.local_uncut_denominator_factor_count,
            "registry_uncut_propagator_count": self.registry_uncut_propagator_count,
            "membership_and_uncut_count_verified": self.membership_and_uncut_count_verified,
        }


@dataclass(frozen=True, slots=True)
class GraphRegistryStructuralCrossAudit:
    registry_sha256: str
    cut_id: str
    topology: tuple[int, ...]
    registry_membership_count: int
    local_compatible_graph_count: int
    memberships: tuple[GraphRegistryMembershipRecord, ...]
    exact_raw_cycle_membership_set_verified: bool
    every_uncut_propagator_count_verified: bool
    color_dressed_graph_weights_consumed: bool
    graph_registry_structural_cross_audit_sha256: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "registry_sha256": self.registry_sha256,
            "cut_id": self.cut_id,
            "topology": list(self.topology),
            "registry_membership_count": self.registry_membership_count,
            "local_compatible_graph_count": self.local_compatible_graph_count,
            "memberships": [record.as_manifest() for record in self.memberships],
            "exact_raw_cycle_membership_set_verified": self.exact_raw_cycle_membership_set_verified,
            "every_uncut_propagator_count_verified": self.every_uncut_propagator_count_verified,
            "color_dressed_graph_weights_consumed": self.color_dressed_graph_weights_consumed,
            "graph_registry_structural_cross_audit_sha256": self.graph_registry_structural_cross_audit_sha256,
        }


@dataclass(frozen=True, slots=True)
class GraphDenominatorRecord:
    graph_index: int
    factors: tuple[DenominatorFactorRecord, ...]
    exact_uncut_denominator_mod_prime: int
    denominator_inverse_weight_mod_prime: int
    product_verified: bool
    inverse_verified: bool

    def as_manifest(self) -> dict[str, Any]:
        return {
            "graph_index": self.graph_index,
            "factors": [factor.as_manifest() for factor in self.factors],
            "exact_uncut_denominator_mod_prime": self.exact_uncut_denominator_mod_prime,
            "denominator_inverse_weight_mod_prime": self.denominator_inverse_weight_mod_prime,
            "product_verified": self.product_verified,
            "inverse_verified": self.inverse_verified,
        }


@dataclass(frozen=True, slots=True)
class DenominatorManifest:
    graph_denominators: tuple[GraphDenominatorRecord, ...]
    exact_uncut_denominators_sha256: str
    denominator_inverse_weights_sha256: str
    all_exact_uncut_denominators_nonzero: bool

    def as_manifest(self) -> dict[str, Any]:
        return {
            "graph_denominators": [record.as_manifest() for record in self.graph_denominators],
            "exact_uncut_denominators_sha256": self.exact_uncut_denominators_sha256,
            "denominator_inverse_weights_sha256": self.denominator_inverse_weights_sha256,
            "all_exact_uncut_denominators_nonzero": self.all_exact_uncut_denominators_nonzero,
        }


@dataclass(frozen=True, slots=True)
class DescendantTermRecord:
    graph_index: int
    descendant_index: int
    master_word: tuple[int, ...]
    Lie_bracket_weight: int
    denominator_inverse_weight_mod_prime: int
    weighted_graph_term_mod_prime: int

    def as_manifest(self) -> dict[str, Any]:
        return {
            "graph_index": self.graph_index,
            "descendant_index": self.descendant_index,
            "master_word": list(self.master_word),
            "Lie_bracket_weight": self.Lie_bracket_weight,
            "denominator_inverse_weight_mod_prime": self.denominator_inverse_weight_mod_prime,
            "weighted_graph_term_mod_prime": self.weighted_graph_term_mod_prime,
        }


@dataclass(frozen=True, slots=True)
class WordEvaluationRecord:
    master_word: tuple[int, ...]
    aggregate_weight_mod_prime: int
    covariant_coordinates_sha256: str
    standard_basis_evaluation_sha256: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "master_word": list(self.master_word),
            "aggregate_weight_mod_prime": self.aggregate_weight_mod_prime,
            "covariant_coordinates_sha256": self.covariant_coordinates_sha256,
            "standard_basis_evaluation_sha256": self.standard_basis_evaluation_sha256,
        }


@dataclass(frozen=True, slots=True)
class DescendantEvaluationManifest:
    descendant_terms: tuple[DescendantTermRecord, ...]
    word_evaluations: tuple[WordEvaluationRecord, ...]
    raw_descendant_term_count: int
    unique_master_word_count: int
    standard_row_evaluation_count_by_master_word: int
    descendant_evaluation_sha256: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "descendant_terms": [record.as_manifest() for record in self.descendant_terms],
            "word_evaluations": [record.as_manifest() for record in self.word_evaluations],
            "raw_descendant_term_count": self.raw_descendant_term_count,
            "unique_master_word_count": self.unique_master_word_count,
            "standard_row_evaluation_count_by_master_word": self.standard_row_evaluation_count_by_master_word,
            "descendant_evaluation_sha256": self.descendant_evaluation_sha256,
        }


@dataclass(frozen=True, slots=True)
class ContactCancellationRecord:
    graph_index: int
    master_word: tuple[int, ...]
    contact_tag: tuple[int, ...]
    status: str
    cut_zero_indices: tuple[int, ...]
    cancelled_uncut_loop_indices: tuple[int, ...]
    residual_contact_tag: tuple[int, ...]
    numerator_contact_value_mod_prime: int
    reduced_numerator_contact_value_mod_prime: int
    reduced_denominator_mod_prime: int
    exact_cancellation_identity_verified: bool

    def as_manifest(self) -> dict[str, Any]:
        return {
            "graph_index": self.graph_index,
            "master_word": list(self.master_word),
            "contact_tag": list(self.contact_tag),
            "status": self.status,
            "cut_zero_indices": list(self.cut_zero_indices),
            "cancelled_uncut_loop_indices": list(self.cancelled_uncut_loop_indices),
            "residual_contact_tag": list(self.residual_contact_tag),
            "numerator_contact_value_mod_prime": self.numerator_contact_value_mod_prime,
            "reduced_numerator_contact_value_mod_prime": self.reduced_numerator_contact_value_mod_prime,
            "reduced_denominator_mod_prime": self.reduced_denominator_mod_prime,
            "exact_cancellation_identity_verified": self.exact_cancellation_identity_verified,
        }


@dataclass(frozen=True, slots=True)
class ContactCancellationManifest:
    cut_loop_indices: tuple[int, ...]
    contact_tags_audited: tuple[tuple[int, ...], ...]
    records: tuple[ContactCancellationRecord, ...]
    repeated_B2_box_Yu2_over_Yu_to_Yu_verified: bool
    distinct_B2_box_cut_vanishing_verified: bool
    contact_denominator_cancellation_sha256: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "cut_loop_indices": list(self.cut_loop_indices),
            "contact_tags_audited": [list(tag) for tag in self.contact_tags_audited],
            "records": [record.as_manifest() for record in self.records],
            "repeated_B2_box_Yu2_over_Yu_to_Yu_verified": self.repeated_B2_box_Yu2_over_Yu_to_Yu_verified,
            "distinct_B2_box_cut_vanishing_verified": self.distinct_B2_box_cut_vanishing_verified,
            "contact_denominator_cancellation_sha256": self.contact_denominator_cancellation_sha256,
        }


@dataclass(frozen=True, slots=True)
class BadPointBlocker:
    blocker_kind: str
    graph_index: int | None
    corner_index: int | None
    factor_kind: str | None
    global_loop_position: int | None
    external_labels: tuple[int, ...]
    value_mod_prime: int | None
    detail: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "blocker_kind": self.blocker_kind,
            "graph_index": self.graph_index,
            "corner_index": self.corner_index,
            "factor_kind": self.factor_kind,
            "global_loop_position": self.global_loop_position,
            "external_labels": list(self.external_labels),
            "value_mod_prime": self.value_mod_prime,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class BadPointManifest:
    accepted: bool
    blockers: tuple[BadPointBlocker, ...]
    predicates_checked: tuple[str, ...]
    bad_point_blockers_sha256: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "blockers": [record.as_manifest() for record in self.blockers],
            "predicates_checked": list(self.predicates_checked),
            "bad_point_blockers_sha256": self.bad_point_blockers_sha256,
        }


@dataclass(frozen=True, slots=True)
class MonomialEvaluationStats:
    standard_column_count: int
    unique_residual_monomial_count: int
    unique_polarization_monomial_count: int
    unique_s_monomial_count: int
    unique_contact_tag_count: int
    raw_descendant_term_count: int
    unique_master_word_count: int

    def as_manifest(self) -> dict[str, Any]:
        return {
            "standard_column_count": self.standard_column_count,
            "unique_residual_monomial_count": self.unique_residual_monomial_count,
            "unique_polarization_monomial_count": self.unique_polarization_monomial_count,
            "unique_s_monomial_count": self.unique_s_monomial_count,
            "unique_contact_tag_count": self.unique_contact_tag_count,
            "raw_descendant_term_count": self.raw_descendant_term_count,
            "unique_master_word_count": self.unique_master_word_count,
        }


@dataclass(frozen=True, slots=True)
class FrozenFullBasisCutLHSRow:
    standard_row: tuple[int, ...]
    standard_row_sha256: str
    standard_column_ids: tuple[str, ...]
    source_interface_content_sha256: str | None
    producer_basis_columns_sha256: str | None
    normalized_descriptor_sha256: str
    kinematics_sha256: str
    topology: tuple[int, ...]
    compatible_graph_count: int
    compatible_graph_selection_sha256: str
    exact_uncut_denominators_sha256: str
    denominator_inverse_weights_sha256: str
    descendant_evaluation_sha256: str
    contact_denominator_cancellation_sha256: str
    color_ordered_cut_lhs_lineage_sha256: str
    graph_registry_structural_cross_audit_sha256: str
    graph_selection: GraphSelectionManifest
    denominators: DenominatorManifest
    descendants: DescendantEvaluationManifest
    contact_cancellation: ContactCancellationManifest
    bad_points: BadPointManifest
    evaluation_stats: MonomialEvaluationStats
    graph_registry_cross_audit: GraphRegistryStructuralCrossAudit
    row_D_spin_independent: bool = True
    color_dressed_graph_assembly_used: bool = False

    def as_manifest(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "standard_row": list(self.standard_row),
            "standard_row_sha256": self.standard_row_sha256,
            "standard_column_ids": list(self.standard_column_ids),
            "source_interface_content_sha256": self.source_interface_content_sha256,
            "producer_basis_columns_sha256": self.producer_basis_columns_sha256,
            "normalized_descriptor_sha256": self.normalized_descriptor_sha256,
            "kinematics_sha256": self.kinematics_sha256,
            "topology": list(self.topology),
            "compatible_graph_count": self.compatible_graph_count,
            "compatible_graph_selection_sha256": self.compatible_graph_selection_sha256,
            "exact_uncut_denominators_sha256": self.exact_uncut_denominators_sha256,
            "denominator_inverse_weights_sha256": self.denominator_inverse_weights_sha256,
            "descendant_evaluation_sha256": self.descendant_evaluation_sha256,
            "contact_denominator_cancellation_sha256": self.contact_denominator_cancellation_sha256,
            "color_ordered_cut_lhs_lineage_sha256": self.color_ordered_cut_lhs_lineage_sha256,
            "graph_registry_structural_cross_audit_sha256": self.graph_registry_structural_cross_audit_sha256,
            "row_D_spin_independent": self.row_D_spin_independent,
            "color_dressed_graph_assembly_used": self.color_dressed_graph_assembly_used,
            "graph_selection": self.graph_selection.as_manifest(),
            "denominators": self.denominators.as_manifest(),
            "descendants": self.descendants.as_manifest(),
            "contact_cancellation": self.contact_cancellation.as_manifest(),
            "bad_points": self.bad_points.as_manifest(),
            "evaluation_stats": self.evaluation_stats.as_manifest(),
            "graph_registry_cross_audit": self.graph_registry_cross_audit.as_manifest(),
        }

    def as_compact_manifest(self) -> dict[str, Any]:
        """Return production lineage without duplicating detailed audit records."""

        return {
            "schema_version": 1,
            "manifest_kind": "full-basis-cut-lhs-compact-production-lineage",
            "standard_row_sha256": self.standard_row_sha256,
            "standard_column_count": len(self.standard_row),
            "source_interface_content_sha256": self.source_interface_content_sha256,
            "producer_basis_columns_sha256": self.producer_basis_columns_sha256,
            "normalized_descriptor_sha256": self.normalized_descriptor_sha256,
            "kinematics_sha256": self.kinematics_sha256,
            "topology": list(self.topology),
            "compatible_graph_count": self.compatible_graph_count,
            "compatible_graph_selection_sha256": self.compatible_graph_selection_sha256,
            "exact_uncut_denominators_sha256": self.exact_uncut_denominators_sha256,
            "denominator_inverse_weights_sha256": self.denominator_inverse_weights_sha256,
            "descendant_evaluation_sha256": self.descendant_evaluation_sha256,
            "contact_denominator_cancellation_sha256": self.contact_denominator_cancellation_sha256,
            "bad_point_blockers_sha256": self.bad_points.bad_point_blockers_sha256,
            "color_ordered_cut_lhs_lineage_sha256": self.color_ordered_cut_lhs_lineage_sha256,
            "graph_registry_structural_cross_audit_sha256": self.graph_registry_structural_cross_audit_sha256,
            "graph_registry_membership_count": self.graph_registry_cross_audit.registry_membership_count,
            "graph_registry_exact_membership_verified": self.graph_registry_cross_audit.exact_raw_cycle_membership_set_verified,
            "graph_registry_uncut_counts_verified": self.graph_registry_cross_audit.every_uncut_propagator_count_verified,
            "evaluation_stats": self.evaluation_stats.as_manifest(),
            "row_D_spin_independent": self.row_D_spin_independent,
            "color_dressed_graph_assembly_used": self.color_dressed_graph_assembly_used,
            "detailed_records_omitted_but_hash_bound": True,
        }


@dataclass(frozen=True, slots=True)
class GroupedSpinRHSRecord:
    D_spin: int
    target_mod_prime: int
    sample_sha256: str
    profile_sha256: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "D_spin": self.D_spin,
            "target_mod_prime": self.target_mod_prime,
            "sample_sha256": self.sample_sha256,
            "profile_sha256": self.profile_sha256,
        }


@dataclass(frozen=True, slots=True)
class FrozenGroupedSpinCutLHS:
    row: FrozenFullBasisCutLHSRow
    T2_RHS: tuple[GroupedSpinRHSRecord, ...]
    row_evaluation_count: int
    T2_RHS_evaluation_count: int
    grouped_manifest_sha256: str

    def as_manifest(self) -> dict[str, Any]:
        return {
            "row": self.row.as_manifest(),
            "T2_RHS": [record.as_manifest() for record in self.T2_RHS],
            "row_evaluation_count": self.row_evaluation_count,
            "T2_RHS_evaluation_count": self.T2_RHS_evaluation_count,
            "grouped_manifest_sha256": self.grouped_manifest_sha256,
        }

    def as_compact_manifest(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "row": self.row.as_compact_manifest(),
            "T2_RHS": [record.as_manifest() for record in self.T2_RHS],
            "row_evaluation_count": self.row_evaluation_count,
            "T2_RHS_evaluation_count": self.T2_RHS_evaluation_count,
            "grouped_manifest_sha256": self.grouped_manifest_sha256,
        }


@dataclass(frozen=True, slots=True)
class FullBasisCutLHSBenchmark:
    elapsed_seconds: float
    standard_column_count: int
    compatible_graph_count: int
    raw_descendant_term_count: int
    unique_master_word_count: int
    effective_column_word_evaluations_per_second: float
    standard_row_sha256: str


@dataclass(frozen=True, slots=True)
class _ResidualPlan:
    polarization: tuple[str, ...]
    s_exponents: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class _CompiledBasis:
    columns: tuple[StandardColumnDescriptor, ...]
    residuals: tuple[_ResidualPlan, ...]
    residual_index_by_column: tuple[int, ...]
    contact_tags: tuple[tuple[int, ...], ...]
    contact_index_by_column: tuple[int, ...]
    polarization_monomials: tuple[tuple[str, ...], ...]
    s_monomials: tuple[tuple[int, ...], ...]
    source_interface_content_sha256: str | None
    producer_basis_columns_sha256: str | None
    normalized_descriptor_sha256: str


@dataclass(frozen=True, slots=True)
class _DetailedCornerTerm:
    corner_term_index: int
    groups: tuple[tuple[int, ...], ...]
    trees: tuple[Tree, ...]
    factors: tuple[DenominatorFactorRecord, ...]
    denominator: int


@dataclass(frozen=True, slots=True)
class _DetailedGraph:
    graph_index: int
    corner_term_indices: tuple[int, ...]
    corner_groups: tuple[tuple[tuple[int, ...], ...], ...]
    corner_trees: tuple[tuple[Tree, ...], ...]
    factors: tuple[DenominatorFactorRecord, ...]
    denominator: int
    inverse: int
    descendants: tuple[tuple[tuple[int, ...], int], ...]


def _parse_standard_column(raw: Mapping[str, Any], index: int) -> StandardColumnDescriptor:
    observed_index = raw.get("basis_index", raw.get("standard_index"))
    column_id = raw.get("column_id", raw.get("standard_column_id"))
    module = raw.get("layer", raw.get("module"))
    if observed_index != index or not isinstance(column_id, str) or not column_id:
        raise FullBasisCutLHSError("FullBasis standard column order/ID changed")
    if module not in EXPECTED_LAYER_COUNTS:
        raise FullBasisCutLHSError("FullBasis standard column module changed")
    contact = raw.get("contact_tag")
    residual = raw.get("residual_factors")
    if not isinstance(contact, list) or not isinstance(residual, Mapping):
        raise FullBasisCutLHSError("FullBasis contact/residual descriptor is malformed")
    tag = tuple(contact)
    required_degree = {"B0": 0, "B1": 1, "B2": 2}[module]
    if (
        len(tag) != required_degree
        or any(type(value) is not int or not 0 <= value < 5 for value in tag)
        or (len(tag) == 2 and tuple(sorted(tag)) != tag)
    ):
        raise FullBasisCutLHSError("FullBasis contact tag changed")
    polarization = residual.get("polarization")
    s_exponents = residual.get("s_exponents")
    if (
        not isinstance(polarization, list)
        or not isinstance(s_exponents, list)
        or len(s_exponents) != 5
        or any(not isinstance(factor, str) or not factor for factor in polarization)
        or any(type(value) is not int or value < 0 for value in s_exponents)
    ):
        raise FullBasisCutLHSError("FullBasis residual monomial changed")
    scientific = {
        "standard_index": index,
        "standard_column_id": column_id,
        "module": module,
        "contact_tag": list(tag),
        "residual_factors": {
            "polarization": list(polarization),
            "s_exponents": list(s_exponents),
        },
    }
    return StandardColumnDescriptor(
        standard_index=index,
        standard_column_id=column_id,
        module=module,
        contact_tag=tag,
        polarization_factors=tuple(polarization),
        s_exponents=tuple(s_exponents),
        descriptor_sha256=_json_hash(scientific),
    )


def _normalise_standard_columns(
    standard_columns: Sequence[Mapping[str, Any] | StandardColumnDescriptor],
) -> tuple[StandardColumnDescriptor, ...]:
    if isinstance(standard_columns, (str, bytes)):
        raise FullBasisCutLHSError("standard_columns must be an ordered sequence")
    parsed = tuple(
        raw
        if isinstance(raw, StandardColumnDescriptor)
        else _parse_standard_column(raw, index)
        for index, raw in enumerate(standard_columns)
    )
    if len(parsed) != EXPECTED_STANDARD_COLUMN_COUNT:
        raise FullBasisCutLHSError("the full 10,724-column basis is required")
    if any(column.standard_index != index for index, column in enumerate(parsed)):
        raise FullBasisCutLHSError("compiled standard column order changed")
    counts = {
        layer: sum(column.module == layer for column in parsed)
        for layer in EXPECTED_LAYER_COUNTS
    }
    if counts != EXPECTED_LAYER_COUNTS:
        raise FullBasisCutLHSError(f"FullBasis layer counts changed: {counts}")
    if len({column.standard_column_id for column in parsed}) != len(parsed):
        raise FullBasisCutLHSError("FullBasis standard column IDs are not unique")
    return parsed


def load_frozen_full_basis_columns(
    path: str | Path = DEFAULT_INTERFACE_PATH,
) -> FrozenFullBasisColumns:
    """Load and hash-check the coefficient-free producer interface."""

    artifact = read_artifact(path)
    if artifact["artifact_type"] != "FullBasisInterface":
        raise FullBasisCutLHSError("expected a FullBasisInterface artifact")
    payload = artifact["payload"]
    if (
        payload.get("status") != "FULL_BASIS_SANITIZED_SOLVER_INTERFACE_FROZEN"
        or payload.get("basis_counts", {}).get("total") != EXPECTED_STANDARD_COLUMN_COUNT
        or payload.get("consumer_contract", {}).get("known_coefficients_or_support_absent")
        is not True
        or payload.get("consumer_contract", {}).get("target_amplitudes_absent") is not True
    ):
        raise FullBasisCutLHSError("FullBasis coefficient-free consumer boundary changed")
    raw_columns = payload.get("basis_columns")
    if not isinstance(raw_columns, list) or payload.get(
        "basis_columns_sha256"
    ) != canonical_json_hash(raw_columns):
        raise FullBasisCutLHSError("FullBasis column commitment is stale")
    columns = _normalise_standard_columns(raw_columns)
    return FrozenFullBasisColumns(
        interface_sha256=artifact["content_hash"],
        basis_columns_sha256=payload["basis_columns_sha256"],
        standard_columns=columns,
    )


def _compile_basis(
    standard_columns: (
        Sequence[Mapping[str, Any] | StandardColumnDescriptor]
        | FrozenFullBasisColumns
    ),
    *,
    source_interface_content_sha256: str | None,
    producer_basis_columns_sha256: str | None,
) -> _CompiledBasis:
    if isinstance(standard_columns, FrozenFullBasisColumns):
        if (
            source_interface_content_sha256 is not None
            and source_interface_content_sha256 != standard_columns.interface_sha256
        ):
            raise FullBasisCutLHSError("explicit interface hash differs from the frozen basis")
        if (
            producer_basis_columns_sha256 is not None
            and producer_basis_columns_sha256 != standard_columns.basis_columns_sha256
        ):
            raise FullBasisCutLHSError("explicit producer basis hash differs from the frozen basis")
        source_interface_content_sha256 = standard_columns.interface_sha256
        producer_basis_columns_sha256 = standard_columns.basis_columns_sha256
        column_sequence = standard_columns.standard_columns
    else:
        column_sequence = standard_columns
    if source_interface_content_sha256 is not None:
        _require_sha256(source_interface_content_sha256, "source interface content")
    if producer_basis_columns_sha256 is not None:
        _require_sha256(producer_basis_columns_sha256, "producer basis columns")
    columns = _normalise_standard_columns(column_sequence)
    residuals: list[_ResidualPlan] = []
    residual_lookup: dict[tuple[tuple[str, ...], tuple[int, ...]], int] = {}
    residual_indices: list[int] = []
    contacts: list[tuple[int, ...]] = []
    contact_lookup: dict[tuple[int, ...], int] = {}
    contact_indices: list[int] = []
    for column in columns:
        residual_key = (column.polarization_factors, column.s_exponents)
        if residual_key not in residual_lookup:
            residual_lookup[residual_key] = len(residuals)
            residuals.append(_ResidualPlan(*residual_key))
        residual_indices.append(residual_lookup[residual_key])
        if column.contact_tag not in contact_lookup:
            contact_lookup[column.contact_tag] = len(contacts)
            contacts.append(column.contact_tag)
        contact_indices.append(contact_lookup[column.contact_tag])
    column_manifest = [column.as_manifest() for column in columns]
    return _CompiledBasis(
        columns=columns,
        residuals=tuple(residuals),
        residual_index_by_column=tuple(residual_indices),
        contact_tags=tuple(contacts),
        contact_index_by_column=tuple(contact_indices),
        polarization_monomials=tuple(dict.fromkeys(plan.polarization for plan in residuals)),
        s_monomials=tuple(dict.fromkeys(plan.s_exponents for plan in residuals)),
        source_interface_content_sha256=source_interface_content_sha256,
        producer_basis_columns_sha256=producer_basis_columns_sha256,
        normalized_descriptor_sha256=canonical_json_hash(column_manifest),
    )


def _tree_factor_data(
    ops: FFOps,
    momenta: Sequence[Vector],
    tree: Tree,
    *,
    corner_index: int,
) -> list[tuple[str, int | None, tuple[int, ...], Vector, int]]:
    if isinstance(tree, int):
        return []
    labels = tuple(_tree_leaves(tree))
    momentum = ops.add(*(momenta[index] for index in labels))
    value = ops.dot(momentum, momentum)
    return [
        ("external_tree", None, labels, momentum, value),
        *_tree_factor_data(ops, momenta, tree[0], corner_index=corner_index),
        *_tree_factor_data(ops, momenta, tree[1], corner_index=corner_index),
    ]


def _tree_leaves(tree: Tree) -> tuple[int, ...]:
    if isinstance(tree, int):
        return (tree,)
    return _tree_leaves(tree[0]) + _tree_leaves(tree[1])


def _detailed_corner_terms(
    ops: FFOps,
    momenta: Sequence[Vector],
    block: Sequence[int],
    loop_start: Vector,
    *,
    corner_index: int,
) -> tuple[_DetailedCornerTerm, ...]:
    local: list[_DetailedCornerTerm] = []
    block_start = int(block[0])
    for groups in contiguous_compositions(block):
        path_factors: list[tuple[str, int | None, tuple[int, ...], Vector, int]] = []
        prefix: list[int] = []
        for group in groups[:-1]:
            prefix.extend(group)
            momentum = ops.add(loop_start, *(momenta[index] for index in prefix))
            path_factors.append(
                (
                    "loop_path",
                    block_start + len(prefix),
                    tuple(prefix),
                    momentum,
                    ops.dot(momentum, momentum),
                )
            )
        choices = [rooted_trees(tuple(group)) for group in groups]
        for trees in product(*choices):
            raw_factors = list(path_factors)
            for tree in trees:
                raw_factors.extend(
                    _tree_factor_data(
                        ops,
                        momenta,
                        tree,
                        corner_index=corner_index,
                    )
                )
            factors = tuple(
                DenominatorFactorRecord(
                    factor_index=index,
                    corner_index=corner_index,
                    factor_kind=kind,
                    global_loop_position=position,
                    external_labels=labels,
                    momentum=momentum,
                    value_mod_prime=value % ops.prime,
                )
                for index, (kind, position, labels, momentum, value) in enumerate(raw_factors)
            )
            denominator = 1
            for factor in factors:
                denominator = denominator * factor.value_mod_prime % ops.prime
            local.append(
                _DetailedCornerTerm(
                    corner_term_index=len(local),
                    groups=tuple(tuple(group) for group in groups),
                    trees=tuple(trees),
                    factors=factors,
                    denominator=denominator,
                )
            )
    direct = corner_graph_terms(ops, momenta, block, loop_start)
    if len(direct) != len(local) or any(
        direct[index][0] != record.trees or direct[index][1] != record.denominator
        for index, record in enumerate(local)
    ):
        raise FullBasisCutLHSError("local corner graph selection differs from cuts.corner_graph_terms")
    return tuple(local)


def _bad_point_manifest(blockers: Sequence[BadPointBlocker]) -> BadPointManifest:
    predicates = (
        "every_exact_uncut_cubic_propagator_is_nonzero_before_cancellation",
        "every_cut_loop_propagator_is_exactly_zero",
        "every_loop_path_factor_matches_the_routed_master_Y_coordinate",
        "every_contact_denominator_cancellation_identity_holds_mod_prime",
    )
    science = {
        "accepted": not blockers,
        "blockers": [blocker.as_manifest() for blocker in blockers],
        "predicates_checked": list(predicates),
    }
    return BadPointManifest(
        accepted=not blockers,
        blockers=tuple(blockers),
        predicates_checked=predicates,
        bad_point_blockers_sha256=_json_hash(science),
    )


def _build_graphs(
    ops: FFOps,
    momenta: Sequence[Vector],
    blocks: Sequence[Sequence[int]],
    cuts: Sequence[Vector],
) -> tuple[tuple[_DetailedGraph, ...], GraphSelectionManifest, DenominatorManifest]:
    corner_terms = tuple(
        _detailed_corner_terms(
            ops,
            momenta,
            block,
            cuts[corner_index],
            corner_index=corner_index,
        )
        for corner_index, block in enumerate(blocks)
    )
    graphs: list[_DetailedGraph] = []
    graph_records: list[CompatibleGraphRecord] = []
    denominator_records: list[GraphDenominatorRecord] = []
    blockers: list[BadPointBlocker] = []
    for combination in product(*corner_terms):
        graph_index = len(graphs)
        # Reindex factors globally within the graph while preserving the exact
        # corner/path/tree order used in the denominator product.
        factors = tuple(
            DenominatorFactorRecord(
                factor_index=index,
                corner_index=factor.corner_index,
                factor_kind=factor.factor_kind,
                global_loop_position=factor.global_loop_position,
                external_labels=factor.external_labels,
                momentum=factor.momentum,
                value_mod_prime=factor.value_mod_prime,
            )
            for index, factor in enumerate(
                factor for corner in combination for factor in corner.factors
            )
        )
        denominator = 1
        for factor in factors:
            denominator = denominator * factor.value_mod_prime % ops.prime
            if factor.value_mod_prime == 0:
                blockers.append(
                    BadPointBlocker(
                        blocker_kind="ZERO_EXACT_UNCUT_PROPAGATOR",
                        graph_index=graph_index,
                        corner_index=factor.corner_index,
                        factor_kind=factor.factor_kind,
                        global_loop_position=factor.global_loop_position,
                        external_labels=factor.external_labels,
                        value_mod_prime=0,
                        detail="cuts.cut_lhs would reject this graph denominator before cancellation",
                    )
                )
        if denominator == 0:
            inverse = 0
        else:
            inverse = ops.inv(denominator)
        flat_trees = tuple(tree for corner in combination for tree in corner.trees)
        descendant = tuple(
            (tuple(record["word"]), int(record["weight"]))
            for record in descendant_master_terms(flat_trees)
        )
        graphs.append(
            _DetailedGraph(
                graph_index=graph_index,
                corner_term_indices=tuple(corner.corner_term_index for corner in combination),
                corner_groups=tuple(corner.groups for corner in combination),
                corner_trees=tuple(corner.trees for corner in combination),
                factors=factors,
                denominator=denominator,
                inverse=inverse,
                descendants=descendant,
            )
        )
        graph_records.append(
            CompatibleGraphRecord(
                graph_index=graph_index,
                corner_term_indices=tuple(corner.corner_term_index for corner in combination),
                corner_group_signatures=tuple(corner.groups for corner in combination),
                corner_tree_signatures=tuple(
                    tuple(_tree_signature(tree) for tree in corner.trees)
                    for corner in combination
                ),
                denominator_factor_count=len(factors),
            )
        )
        denominator_records.append(
            GraphDenominatorRecord(
                graph_index=graph_index,
                factors=factors,
                exact_uncut_denominator_mod_prime=denominator,
                denominator_inverse_weight_mod_prime=inverse,
                product_verified=denominator
                == _product_mod((factor.value_mod_prime for factor in factors), ops.prime),
                inverse_verified=denominator != 0 and denominator * inverse % ops.prime == 1,
            )
        )
    if blockers:
        manifest = _bad_point_manifest(blockers)
        raise FullBasisCutBadPoint("an exact uncut propagator vanished", manifest)

    graph_science = {
        "selection": "cartesian_product_of_planar_cubic_corner_resolutions",
        "topology": list(len(block) for block in blocks),
        "blocks": [list(block) for block in blocks],
        "corner_compatible_term_counts": [len(records) for records in corner_terms],
        "compatible_graph_count": len(graph_records),
        "compatible_graphs": [record.as_manifest() for record in graph_records],
    }
    graph_hash = _json_hash(graph_science)
    graph_manifest = GraphSelectionManifest(
        topology=tuple(len(block) for block in blocks),
        blocks=tuple(tuple(block) for block in blocks),
        corner_compatible_term_counts=tuple(len(records) for records in corner_terms),
        compatible_graph_count=len(graph_records),
        compatible_graphs=tuple(graph_records),
        compatible_graph_selection_sha256=graph_hash,
    )
    exact_science = {
        "prime": ops.prime,
        "graph_denominators": [
            {
                "graph_index": record.graph_index,
                "factors": [factor.as_manifest() for factor in record.factors],
                "exact_uncut_denominator_mod_prime": record.exact_uncut_denominator_mod_prime,
            }
            for record in denominator_records
        ],
    }
    inverse_science = {
        "prime": ops.prime,
        "inverse_weights": [
            {
                "graph_index": record.graph_index,
                "denominator_inverse_weight_mod_prime": record.denominator_inverse_weight_mod_prime,
                "inverse_verified": record.inverse_verified,
            }
            for record in denominator_records
        ],
    }
    denominator_manifest = DenominatorManifest(
        graph_denominators=tuple(denominator_records),
        exact_uncut_denominators_sha256=_json_hash(exact_science),
        denominator_inverse_weights_sha256=_json_hash(inverse_science),
        all_exact_uncut_denominators_nonzero=True,
    )
    return tuple(graphs), graph_manifest, denominator_manifest


@functools.lru_cache(maxsize=1)
def _coefficient_free_graph_registry() -> Mapping[str, Any]:
    """Regenerate the coefficient-free structural registry once per process."""

    return build_graph_color_registry()


def _registry_tree_key(tree: Tree) -> str:
    if isinstance(tree, int):
        return str(tree + 1)
    return f"[{_registry_tree_key(tree[0])},{_registry_tree_key(tree[1])}]"


def _local_raw_cycle(graph: _DetailedGraph) -> str:
    trees = tuple(tree for corner in graph.corner_trees for tree in corner)
    return "Ring(" + ",".join(_registry_tree_key(tree) for tree in trees) + ")"


def _cross_audit_graph_registry(
    *,
    registry_sha256: str,
    topology: tuple[int, ...],
    graphs: Sequence[_DetailedGraph],
) -> GraphRegistryStructuralCrossAudit:
    registry = _coefficient_free_graph_registry()
    if registry.get("registry_hash") != registry_sha256:
        raise FullBasisCutLHSError(
            "the regenerated coefficient-free graph registry hash differs from its lineage pin"
        )
    topology_matches = [
        record
        for record in registry["cut_topologies"]
        if tuple(record["sizes"]) == topology
    ]
    if len(topology_matches) != 1:
        raise FullBasisCutLHSError("topology is absent or duplicated in the graph registry")
    cut_id = topology_matches[0]["cut_id"]
    registry_members = [
        membership
        for membership in registry["cut_descendants"]
        if membership["cut_id"] == cut_id
    ]
    local_by_cycle = {_local_raw_cycle(graph): graph for graph in graphs}
    registry_by_cycle = {
        membership["raw_cycle"]: membership for membership in registry_members
    }
    if len(local_by_cycle) != len(graphs) or len(registry_by_cycle) != len(registry_members):
        raise FullBasisCutLHSError("a cut descendant raw-cycle encoding is not unique")
    membership_set_verified = set(local_by_cycle) == set(registry_by_cycle)
    if not membership_set_verified:
        raise FullBasisCutLHSError(
            "local planar corner cartesian product differs from registry cut membership"
        )
    records: list[GraphRegistryMembershipRecord] = []
    for raw_cycle in sorted(local_by_cycle):
        graph = local_by_cycle[raw_cycle]
        membership = registry_by_cycle[raw_cycle]
        registry_uncut_count = len(membership["uncut_propagator_edge_ids"])
        local_uncut_count = len(graph.factors)
        verified = local_uncut_count == registry_uncut_count
        records.append(
            GraphRegistryMembershipRecord(
                raw_cycle=raw_cycle,
                local_graph_index=graph.graph_index,
                registry_membership_id=membership["membership_id"],
                registry_graph_id=membership["graph_id"],
                local_uncut_denominator_factor_count=local_uncut_count,
                registry_uncut_propagator_count=registry_uncut_count,
                membership_and_uncut_count_verified=verified,
            )
        )
    counts_verified = all(record.membership_and_uncut_count_verified for record in records)
    if not counts_verified:
        raise FullBasisCutLHSError(
            "local exact denominator factors differ from registry uncut propagator counts"
        )
    science = {
        "registry_sha256": registry_sha256,
        "cut_id": cut_id,
        "topology": list(topology),
        "registry_membership_count": len(registry_members),
        "local_compatible_graph_count": len(graphs),
        "memberships": [record.as_manifest() for record in records],
        "exact_raw_cycle_membership_set_verified": membership_set_verified,
        "every_uncut_propagator_count_verified": counts_verified,
        "color_dressed_graph_weights_consumed": False,
    }
    return GraphRegistryStructuralCrossAudit(
        registry_sha256=registry_sha256,
        cut_id=cut_id,
        topology=topology,
        registry_membership_count=len(registry_members),
        local_compatible_graph_count=len(graphs),
        memberships=tuple(records),
        exact_raw_cycle_membership_set_verified=membership_set_verified,
        every_uncut_propagator_count_verified=counts_verified,
        color_dressed_graph_weights_consumed=False,
        graph_registry_structural_cross_audit_sha256=_json_hash(science),
    )


def _product_mod(values: Sequence[int] | Any, prime: int) -> int:
    result = 1
    for value in values:
        result = result * int(value) % prime
    return result


def _routed_vectors(
    ops: FFOps,
    loop: Vector,
    momenta: Sequence[Vector],
    word: Sequence[int],
) -> tuple[Vector, ...]:
    routed = []
    running = loop
    for label in word:
        routed.append(running)
        running = ops.add(running, momenta[label])
    if running != loop:
        raise FullBasisCutLHSError("descendant word failed routed loop closure")
    return tuple(routed)


def _evaluate_residuals(
    compiled: _CompiledBasis,
    coordinates: Mapping[str, Any],
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    prime = int(coordinates["prime"])
    factor_values = coordinates["polarization_factors"]
    polarization_cache = {
        monomial: _product_mod((factor_values[factor] for factor in monomial), prime)
        for monomial in compiled.polarization_monomials
    }
    s = coordinates["s"]
    s_cache = {
        monomial: _product_mod(
            (pow(int(value), exponent, prime) for value, exponent in zip(s, monomial)),
            prime,
        )
        for monomial in compiled.s_monomials
    }
    residual_values = tuple(
        polarization_cache[plan.polarization] * s_cache[plan.s_exponents] % prime
        for plan in compiled.residuals
    )
    Y = tuple(int(value) % prime for value in coordinates["Y"])
    contact_values = tuple(
        _product_mod((Y[index] for index in tag), prime)
        for tag in compiled.contact_tags
    )
    return residual_values, contact_values


def _basis_values(
    compiled: _CompiledBasis,
    coordinates: Mapping[str, Any],
) -> tuple[int, ...]:
    prime = int(coordinates["prime"])
    residuals, contacts = _evaluate_residuals(compiled, coordinates)
    return tuple(
        residuals[residual_index] * contacts[contact_index] % prime
        for residual_index, contact_index in zip(
            compiled.residual_index_by_column,
            compiled.contact_index_by_column,
        )
    )


def _coordinates_payload(coordinates: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "prime": coordinates["prime"],
        "D_mom_ext": coordinates["D_mom_ext"],
        "D_pol_ext": coordinates["D_pol_ext"],
        "D_loop": coordinates["D_loop"],
        "master_word": list(coordinates["master_word"]),
        "s": list(coordinates["s"]),
        "Y": list(coordinates["Y"]),
        "polarization_factors": dict(coordinates["polarization_factors"]),
    }


def _contact_cancellation_records(
    *,
    ops: FFOps,
    graphs: Sequence[_DetailedGraph],
    coordinates_by_word: Mapping[tuple[int, ...], Mapping[str, Any]],
    momenta: Sequence[Vector],
    loop: Vector,
    cuts: Sequence[Vector],
    blocks: Sequence[Sequence[int]],
    contact_tags: Sequence[tuple[int, ...]],
) -> ContactCancellationManifest:
    cut_positions = tuple(int(block[0]) for block in blocks)
    records: list[ContactCancellationRecord] = []
    repeated_box_witnesses = 0
    distinct_box_records = 0
    distinct_box_zero_records = 0
    for graph in graphs:
        loop_factor_by_position = {
            factor.global_loop_position: factor
            for factor in graph.factors
            if factor.factor_kind == "loop_path"
        }
        for word, _weight in graph.descendants:
            coordinates = coordinates_by_word[word]
            Y = tuple(int(value) % ops.prime for value in coordinates["Y"])
            routed = _routed_vectors(ops, loop, momenta, word)
            for corner_index, position in enumerate(cut_positions):
                if routed[position] != cuts[corner_index] or Y[position] != 0:
                    blocker = BadPointBlocker(
                        blocker_kind="CUT_ROUTING_MISMATCH",
                        graph_index=graph.graph_index,
                        corner_index=corner_index,
                        factor_kind=None,
                        global_loop_position=position,
                        external_labels=(),
                        value_mod_prime=Y[position],
                        detail="routed master cut does not equal the frozen corner cut",
                    )
                    manifest = _bad_point_manifest((blocker,))
                    raise FullBasisCutBadPoint("cut routing mismatch", manifest)
            for position, factor in loop_factor_by_position.items():
                if position is None or routed[position] != factor.momentum or Y[position] != factor.value_mod_prime:
                    blocker = BadPointBlocker(
                        blocker_kind="LOOP_PATH_Y_MISMATCH",
                        graph_index=graph.graph_index,
                        corner_index=factor.corner_index,
                        factor_kind=factor.factor_kind,
                        global_loop_position=position,
                        external_labels=factor.external_labels,
                        value_mod_prime=factor.value_mod_prime,
                        detail="an exact uncut loop path differs from its routed Y coordinate",
                    )
                    manifest = _bad_point_manifest((blocker,))
                    raise FullBasisCutBadPoint("loop path/Y mismatch", manifest)
            for tag in contact_tags:
                cut_zero = tuple(index for index in tag if index in cut_positions)
                remaining = list(tag)
                cancelled: list[int] = []
                cancelled_factor_indices: set[int] = set()
                if not cut_zero:
                    for position in tuple(remaining):
                        factor = loop_factor_by_position.get(position)
                        if factor is not None and factor.factor_index not in cancelled_factor_indices:
                            remaining.remove(position)
                            cancelled.append(position)
                            cancelled_factor_indices.add(factor.factor_index)
                numerator = _product_mod((Y[index] for index in tag), ops.prime)
                reduced_numerator = _product_mod((Y[index] for index in remaining), ops.prime)
                reduced_denominator = _product_mod(
                    (
                        factor.value_mod_prime
                        for factor in graph.factors
                        if factor.factor_index not in cancelled_factor_indices
                    ),
                    ops.prime,
                )
                if cut_zero:
                    status = "CUT_CONTACT_ZERO"
                    equality = numerator == 0
                elif cancelled:
                    status = "UNCUT_LOOP_CONTACT_CANCELLED"
                    equality = (
                        numerator * graph.inverse
                        - reduced_numerator * ops.inv(reduced_denominator)
                    ) % ops.prime == 0
                else:
                    status = "NO_LOOP_DENOMINATOR_MATCH"
                    equality = numerator * graph.inverse % ops.prime == (
                        reduced_numerator * ops.inv(reduced_denominator) % ops.prime
                    )
                if not equality:
                    blocker = BadPointBlocker(
                        blocker_kind="CONTACT_CANCELLATION_IDENTITY_FAILED",
                        graph_index=graph.graph_index,
                        corner_index=None,
                        factor_kind=None,
                        global_loop_position=None,
                        external_labels=(),
                        value_mod_prime=None,
                        detail=f"contact tag {tag} failed exact denominator cancellation",
                    )
                    manifest = _bad_point_manifest((blocker,))
                    raise FullBasisCutBadPoint("contact cancellation failed", manifest)
                record = ContactCancellationRecord(
                    graph_index=graph.graph_index,
                    master_word=word,
                    contact_tag=tag,
                    status=status,
                    cut_zero_indices=cut_zero,
                    cancelled_uncut_loop_indices=tuple(cancelled),
                    residual_contact_tag=tuple(remaining),
                    numerator_contact_value_mod_prime=numerator,
                    reduced_numerator_contact_value_mod_prime=reduced_numerator,
                    reduced_denominator_mod_prime=reduced_denominator,
                    exact_cancellation_identity_verified=equality,
                )
                records.append(record)
                if len(blocks) == 4 and len(tag) == 2:
                    if tag[0] == tag[1] and cancelled == [tag[0]] and remaining == [tag[0]]:
                        repeated_box_witnesses += 1
                    elif tag[0] != tag[1]:
                        distinct_box_records += 1
                        if status == "CUT_CONTACT_ZERO" and numerator == 0:
                            distinct_box_zero_records += 1
    repeated_verified = len(blocks) != 4 or repeated_box_witnesses > 0
    distinct_verified = len(blocks) != 4 or (
        distinct_box_records > 0 and distinct_box_records == distinct_box_zero_records
    )
    science = {
        "cut_loop_indices": list(cut_positions),
        "contact_tags_audited": [list(tag) for tag in contact_tags],
        "records": [record.as_manifest() for record in records],
        "repeated_B2_box_Yu2_over_Yu_to_Yu_verified": repeated_verified,
        "distinct_B2_box_cut_vanishing_verified": distinct_verified,
    }
    return ContactCancellationManifest(
        cut_loop_indices=cut_positions,
        contact_tags_audited=tuple(contact_tags),
        records=tuple(records),
        repeated_B2_box_Yu2_over_Yu_to_Yu_verified=repeated_verified,
        distinct_B2_box_cut_vanishing_verified=distinct_verified,
        contact_denominator_cancellation_sha256=_json_hash(science),
    )


def _vectorize_compiled_full_basis_cut_lhs(
    kinematics: FrozenDimensionKinematics,
    compiled: _CompiledBasis,
    *,
    graph_registry_sha256: str,
) -> FrozenFullBasisCutLHSRow:
    """Evaluate one already-compiled exact color-ordered cut row."""

    registry_hash = _require_sha256(graph_registry_sha256, "graph registry")
    prime = kinematics.prime
    ambient_dimension = max(
        kinematics.D_mom_ext,
        kinematics.D_pol_ext,
        kinematics.D_loop,
    )
    ops = FFOps(prime, ambient_dimension)
    momenta = tuple(_pad(vector, ambient_dimension) for vector in kinematics.momenta)
    polarizations = tuple(
        _pad(vector, ambient_dimension) for vector in kinematics.polarizations
    )
    cuts = tuple(_pad(vector, ambient_dimension) for vector in kinematics.cuts)
    graphs, graph_manifest, denominator_manifest = _build_graphs(
        ops,
        momenta,
        kinematics.blocks,
        cuts,
    )
    registry_cross_audit = _cross_audit_graph_registry(
        registry_sha256=registry_hash,
        topology=kinematics.topology,
        graphs=graphs,
    )

    descendant_records: list[DescendantTermRecord] = []
    word_weights: dict[tuple[int, ...], int] = {}
    for graph in graphs:
        for descendant_index, (word, weight) in enumerate(graph.descendants):
            weighted = weight * graph.inverse % prime
            descendant_records.append(
                DescendantTermRecord(
                    graph_index=graph.graph_index,
                    descendant_index=descendant_index,
                    master_word=word,
                    Lie_bracket_weight=weight,
                    denominator_inverse_weight_mod_prime=graph.inverse,
                    weighted_graph_term_mod_prime=weighted,
                )
            )
            word_weights[word] = (word_weights.get(word, 0) + weighted) % prime

    coordinates_by_word: dict[tuple[int, ...], Mapping[str, Any]] = {}
    basis_values_by_word: dict[tuple[int, ...], tuple[int, ...]] = {}
    word_records: list[WordEvaluationRecord] = []
    row = [0] * len(compiled.columns)
    for word in sorted(word_weights):
        try:
            coordinates = covariant_coordinates_from_vectors(
                prime=prime,
                D_mom_ext=kinematics.D_mom_ext,
                D_pol_ext=kinematics.D_pol_ext,
                D_loop=kinematics.D_loop,
                # D_spin is intentionally a neutral label here.  The evaluator
                # contract guarantees it is not ambient vector support.
                D_spin=ambient_dimension,
                momenta=momenta,
                polarizations=polarizations,
                loop_momentum=cuts[0],
                master_word=word,
            )
        except FullBasisEvaluatorError as exc:
            blocker = BadPointBlocker(
                blocker_kind="FULL_BASIS_COVARIANT_EVALUATOR_REJECTED",
                graph_index=None,
                corner_index=None,
                factor_kind=None,
                global_loop_position=None,
                external_labels=(),
                value_mod_prime=None,
                detail=str(exc),
            )
            manifest = _bad_point_manifest((blocker,))
            raise FullBasisCutBadPoint("FullBasis coordinate evaluator rejected the cut", manifest) from exc
        values = _basis_values(compiled, coordinates)
        coordinates_by_word[word] = coordinates
        basis_values_by_word[word] = values
        scale = word_weights[word]
        if scale:
            row = [
                (current + scale * value) % prime
                for current, value in zip(row, values)
            ]
        word_records.append(
            WordEvaluationRecord(
                master_word=word,
                aggregate_weight_mod_prime=scale,
                covariant_coordinates_sha256=canonical_json_hash(
                    _coordinates_payload(coordinates)
                ),
                standard_basis_evaluation_sha256=hash_full_cut_row(values, prime),
            )
        )

    descendant_science = {
        "prime": prime,
        "descendant_terms": [record.as_manifest() for record in descendant_records],
        "word_evaluations": [record.as_manifest() for record in word_records],
        "raw_descendant_term_count": len(descendant_records),
        "unique_master_word_count": len(word_records),
        "standard_row_evaluation_count_by_master_word": len(word_records),
    }
    descendant_hash = _json_hash(descendant_science)
    descendant_manifest = DescendantEvaluationManifest(
        descendant_terms=tuple(descendant_records),
        word_evaluations=tuple(word_records),
        raw_descendant_term_count=len(descendant_records),
        unique_master_word_count=len(word_records),
        standard_row_evaluation_count_by_master_word=len(word_records),
        descendant_evaluation_sha256=descendant_hash,
    )
    contact_manifest = _contact_cancellation_records(
        ops=ops,
        graphs=graphs,
        coordinates_by_word=coordinates_by_word,
        momenta=momenta,
        loop=cuts[0],
        cuts=cuts,
        blocks=kinematics.blocks,
        contact_tags=compiled.contact_tags,
    )
    bad_manifest = _bad_point_manifest(())
    stats = MonomialEvaluationStats(
        standard_column_count=len(compiled.columns),
        unique_residual_monomial_count=len(compiled.residuals),
        unique_polarization_monomial_count=len(compiled.polarization_monomials),
        unique_s_monomial_count=len(compiled.s_monomials),
        unique_contact_tag_count=len(compiled.contact_tags),
        raw_descendant_term_count=len(descendant_records),
        unique_master_word_count=len(word_records),
    )
    graph_cross_hash = (
        registry_cross_audit.graph_registry_structural_cross_audit_sha256
    )
    lineage_science = {
        "schema": "autobcj.full-basis-color-ordered-cut-lhs.v1",
        "kinematics_sha256": kinematics.kinematics_hash,
        "source_interface_content_sha256": compiled.source_interface_content_sha256,
        "producer_basis_columns_sha256": compiled.producer_basis_columns_sha256,
        "normalized_descriptor_sha256": compiled.normalized_descriptor_sha256,
        "graph_registry_structural_cross_audit_sha256": graph_cross_hash,
        "compatible_graph_selection_sha256": graph_manifest.compatible_graph_selection_sha256,
        "exact_uncut_denominators_sha256": denominator_manifest.exact_uncut_denominators_sha256,
        "denominator_inverse_weights_sha256": denominator_manifest.denominator_inverse_weights_sha256,
        "descendant_evaluation_sha256": descendant_hash,
        "contact_denominator_cancellation_sha256": contact_manifest.contact_denominator_cancellation_sha256,
        "row_D_spin_independent": True,
        "color_dressed_graph_assembly_used": False,
        "known_numerator_or_target_consumed": False,
    }
    lineage_hash = _json_hash(lineage_science)
    canonical_row = tuple(value % prime for value in row)
    return FrozenFullBasisCutLHSRow(
        standard_row=canonical_row,
        standard_row_sha256=hash_full_cut_row(canonical_row, prime),
        standard_column_ids=tuple(column.standard_column_id for column in compiled.columns),
        source_interface_content_sha256=compiled.source_interface_content_sha256,
        producer_basis_columns_sha256=compiled.producer_basis_columns_sha256,
        normalized_descriptor_sha256=compiled.normalized_descriptor_sha256,
        kinematics_sha256=kinematics.kinematics_hash,
        topology=kinematics.topology,
        compatible_graph_count=graph_manifest.compatible_graph_count,
        compatible_graph_selection_sha256=graph_manifest.compatible_graph_selection_sha256,
        exact_uncut_denominators_sha256=denominator_manifest.exact_uncut_denominators_sha256,
        denominator_inverse_weights_sha256=denominator_manifest.denominator_inverse_weights_sha256,
        descendant_evaluation_sha256=descendant_hash,
        contact_denominator_cancellation_sha256=contact_manifest.contact_denominator_cancellation_sha256,
        color_ordered_cut_lhs_lineage_sha256=lineage_hash,
        graph_registry_structural_cross_audit_sha256=graph_cross_hash,
        graph_selection=graph_manifest,
        denominators=denominator_manifest,
        descendants=descendant_manifest,
        contact_cancellation=contact_manifest,
        bad_points=bad_manifest,
        evaluation_stats=stats,
        graph_registry_cross_audit=registry_cross_audit,
    )


@dataclass(frozen=True, slots=True)
class CompiledFullBasisCutLHS:
    """Reusable immutable monomial/contact plan for production row streams."""

    _basis: _CompiledBasis
    graph_registry_sha256: str
    compilation_sha256: str

    @property
    def standard_column_count(self) -> int:
        return len(self._basis.columns)

    @property
    def standard_column_ids(self) -> tuple[str, ...]:
        return tuple(column.standard_column_id for column in self._basis.columns)

    @property
    def source_interface_content_sha256(self) -> str | None:
        return self._basis.source_interface_content_sha256

    @property
    def producer_basis_columns_sha256(self) -> str | None:
        return self._basis.producer_basis_columns_sha256

    @property
    def normalized_descriptor_sha256(self) -> str:
        return self._basis.normalized_descriptor_sha256

    def evaluate(
        self, kinematics: FrozenDimensionKinematics
    ) -> FrozenFullBasisCutLHSRow:
        """Evaluate one kinematics point without recompiling 10,724 columns."""

        return _vectorize_compiled_full_basis_cut_lhs(
            kinematics,
            self._basis,
            graph_registry_sha256=self.graph_registry_sha256,
        )

    def evaluate_sample(
        self, sample: DimensionCutSample
    ) -> FrozenFullBasisCutLHSRow:
        """Evaluate only the sample kinematics; the RHS target is not consumed."""

        return self.evaluate(sample.kinematics)

    def as_manifest(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "compiler_id": "full-basis-cut-lhs-compiled-monomial-plan-v1",
            "standard_column_count": self.standard_column_count,
            "source_interface_content_sha256": self.source_interface_content_sha256,
            "producer_basis_columns_sha256": self.producer_basis_columns_sha256,
            "normalized_descriptor_sha256": self.normalized_descriptor_sha256,
            "graph_registry_sha256": self.graph_registry_sha256,
            "unique_residual_monomial_count": len(self._basis.residuals),
            "unique_polarization_monomial_count": len(
                self._basis.polarization_monomials
            ),
            "unique_s_monomial_count": len(self._basis.s_monomials),
            "unique_contact_tag_count": len(self._basis.contact_tags),
            "compilation_sha256": self.compilation_sha256,
            "immutable_reusable_across_kinematics": True,
            "D_spin_absent_from_compiled_plan": True,
        }


def compile_full_basis_cut_lhs(
    standard_columns: (
        Sequence[Mapping[str, Any] | StandardColumnDescriptor]
        | FrozenFullBasisColumns
    ),
    *,
    graph_registry_sha256: str,
    source_interface_content_sha256: str | None = None,
    producer_basis_columns_sha256: str | None = None,
) -> CompiledFullBasisCutLHS:
    """Compile the full basis once for a long production row stream."""

    registry_hash = _require_sha256(graph_registry_sha256, "graph registry")
    basis = _compile_basis(
        standard_columns,
        source_interface_content_sha256=source_interface_content_sha256,
        producer_basis_columns_sha256=producer_basis_columns_sha256,
    )
    # Strict registry regeneration is also warmed at compile time, so the
    # first production row does not absorb that one-off structural audit cost.
    registry = _coefficient_free_graph_registry()
    if registry.get("registry_hash") != registry_hash:
        raise FullBasisCutLHSError(
            "the regenerated coefficient-free graph registry differs from its lineage pin"
        )
    science = {
        "compiler_id": "full-basis-cut-lhs-compiled-monomial-plan-v1",
        "source_interface_content_sha256": basis.source_interface_content_sha256,
        "producer_basis_columns_sha256": basis.producer_basis_columns_sha256,
        "normalized_descriptor_sha256": basis.normalized_descriptor_sha256,
        "graph_registry_sha256": registry_hash,
        "standard_column_count": len(basis.columns),
        "unique_residual_monomial_count": len(basis.residuals),
        "unique_polarization_monomial_count": len(basis.polarization_monomials),
        "unique_s_monomial_count": len(basis.s_monomials),
        "unique_contact_tag_count": len(basis.contact_tags),
        "immutable_reusable_across_kinematics": True,
        "D_spin_absent_from_compiled_plan": True,
    }
    return CompiledFullBasisCutLHS(
        _basis=basis,
        graph_registry_sha256=registry_hash,
        compilation_sha256=_json_hash(science),
    )


def vectorize_full_basis_cut_lhs(
    kinematics: FrozenDimensionKinematics,
    standard_columns: (
        Sequence[Mapping[str, Any] | StandardColumnDescriptor]
        | FrozenFullBasisColumns
    ),
    *,
    graph_registry_sha256: str,
    source_interface_content_sha256: str | None = None,
    producer_basis_columns_sha256: str | None = None,
) -> FrozenFullBasisCutLHSRow:
    """Convenience wrapper; production streams should compile once explicitly."""

    compiler = compile_full_basis_cut_lhs(
        standard_columns,
        graph_registry_sha256=graph_registry_sha256,
        source_interface_content_sha256=source_interface_content_sha256,
        producer_basis_columns_sha256=producer_basis_columns_sha256,
    )
    return compiler.evaluate(kinematics)


def vectorize_dimension_cut_sample_lhs(
    sample: DimensionCutSample,
    standard_columns: (
        Sequence[Mapping[str, Any] | StandardColumnDescriptor]
        | FrozenFullBasisColumns
    ),
    *,
    graph_registry_sha256: str,
    source_interface_content_sha256: str | None = None,
    producer_basis_columns_sha256: str | None = None,
) -> FrozenFullBasisCutLHSRow:
    """DimensionCutSample convenience boundary; its target is never consumed."""

    return vectorize_full_basis_cut_lhs(
        sample.kinematics,
        standard_columns,
        graph_registry_sha256=graph_registry_sha256,
        source_interface_content_sha256=source_interface_content_sha256,
        producer_basis_columns_sha256=producer_basis_columns_sha256,
    )


def group_three_T2_spin_samples(
    samples: Sequence[DimensionCutSample],
    standard_columns: (
        Sequence[Mapping[str, Any] | StandardColumnDescriptor]
        | FrozenFullBasisColumns
    ),
    *,
    graph_registry_sha256: str,
    source_interface_content_sha256: str | None = None,
    producer_basis_columns_sha256: str | None = None,
) -> FrozenGroupedSpinCutLHS:
    """Evaluate one D_spin-independent row and retain three direct T2 RHS."""

    compiler = compile_full_basis_cut_lhs(
        standard_columns,
        graph_registry_sha256=graph_registry_sha256,
        source_interface_content_sha256=source_interface_content_sha256,
        producer_basis_columns_sha256=producer_basis_columns_sha256,
    )
    return group_three_T2_spin_samples_compiled(samples, compiler)


def group_three_T2_spin_samples_compiled(
    samples: Sequence[DimensionCutSample],
    compiler: CompiledFullBasisCutLHS,
) -> FrozenGroupedSpinCutLHS:
    """Production grouped path using an already-compiled full basis plan."""

    if len(samples) != 3:
        raise FullBasisCutLHSError("exactly three D_spin samples are required")
    ordered = tuple(sorted(samples, key=lambda sample: sample.profile.D_spin))
    first = ordered[0]
    if (
        any(sample.backend_id != T2_BACKEND_ID for sample in ordered)
        or len({sample.profile.D_spin for sample in ordered}) != 3
        or any(sample.kinematics_hash != first.kinematics_hash for sample in ordered)
        or any(sample.kinematics != first.kinematics for sample in ordered)
    ):
        raise FullBasisCutLHSError(
            "three T2 RHS must share one exact frozen kinematics object and distinct D_spin"
        )
    row = compiler.evaluate(first.kinematics)
    rhs = tuple(
        GroupedSpinRHSRecord(
            D_spin=sample.profile.D_spin,
            target_mod_prime=sample.target,
            sample_sha256=sample.sample_hash,
            profile_sha256=sample.profile_hash,
        )
        for sample in ordered
    )
    science = {
        "standard_row_sha256": row.standard_row_sha256,
        "kinematics_sha256": row.kinematics_sha256,
        "T2_RHS": [record.as_manifest() for record in rhs],
        "row_evaluation_count": 1,
        "T2_RHS_evaluation_count": 3,
        "row_D_spin_independent": True,
    }
    return FrozenGroupedSpinCutLHS(
        row=row,
        T2_RHS=rhs,
        row_evaluation_count=1,
        T2_RHS_evaluation_count=3,
        grouped_manifest_sha256=_json_hash(science),
    )


def benchmark_full_basis_cut_lhs(
    kinematics: FrozenDimensionKinematics,
    standard_columns: (
        Sequence[Mapping[str, Any] | StandardColumnDescriptor]
        | FrozenFullBasisColumns
    ),
    *,
    graph_registry_sha256: str,
    source_interface_content_sha256: str | None = None,
    producer_basis_columns_sha256: str | None = None,
) -> tuple[FrozenFullBasisCutLHSRow, FullBasisCutLHSBenchmark]:
    """Run one wall-clock benchmark while preserving the exact row result."""

    start = perf_counter()
    result = vectorize_full_basis_cut_lhs(
        kinematics,
        standard_columns,
        graph_registry_sha256=graph_registry_sha256,
        source_interface_content_sha256=source_interface_content_sha256,
        producer_basis_columns_sha256=producer_basis_columns_sha256,
    )
    elapsed = perf_counter() - start
    effective = (
        result.evaluation_stats.standard_column_count
        * result.evaluation_stats.unique_master_word_count
    )
    benchmark = FullBasisCutLHSBenchmark(
        elapsed_seconds=elapsed,
        standard_column_count=result.evaluation_stats.standard_column_count,
        compatible_graph_count=result.compatible_graph_count,
        raw_descendant_term_count=result.evaluation_stats.raw_descendant_term_count,
        unique_master_word_count=result.evaluation_stats.unique_master_word_count,
        effective_column_word_evaluations_per_second=(
            effective / elapsed if elapsed else float("inf")
        ),
        standard_row_sha256=result.standard_row_sha256,
    )
    return result, benchmark


def benchmark_compiled_full_basis_cut_lhs(
    kinematics: FrozenDimensionKinematics,
    compiler: CompiledFullBasisCutLHS,
) -> tuple[FrozenFullBasisCutLHSRow, FullBasisCutLHSBenchmark]:
    """Benchmark only per-row work after basis and registry compilation."""

    start = perf_counter()
    result = compiler.evaluate(kinematics)
    elapsed = perf_counter() - start
    effective = (
        result.evaluation_stats.standard_column_count
        * result.evaluation_stats.unique_master_word_count
    )
    return result, FullBasisCutLHSBenchmark(
        elapsed_seconds=elapsed,
        standard_column_count=result.evaluation_stats.standard_column_count,
        compatible_graph_count=result.compatible_graph_count,
        raw_descendant_term_count=result.evaluation_stats.raw_descendant_term_count,
        unique_master_word_count=result.evaluation_stats.unique_master_word_count,
        effective_column_word_evaluations_per_second=(
            effective / elapsed if elapsed else float("inf")
        ),
        standard_row_sha256=result.standard_row_sha256,
    )


__all__ = [
    "BadPointManifest",
    "CompiledFullBasisCutLHS",
    "ContactCancellationManifest",
    "DenominatorManifest",
    "DescendantEvaluationManifest",
    "FrozenFullBasisColumns",
    "FrozenFullBasisCutLHSRow",
    "FrozenGroupedSpinCutLHS",
    "FullBasisCutBadPoint",
    "FullBasisCutLHSBenchmark",
    "FullBasisCutLHSError",
    "GraphSelectionManifest",
    "StandardColumnDescriptor",
    "benchmark_compiled_full_basis_cut_lhs",
    "benchmark_full_basis_cut_lhs",
    "compile_full_basis_cut_lhs",
    "group_three_T2_spin_samples",
    "group_three_T2_spin_samples_compiled",
    "load_frozen_full_basis_columns",
    "vectorize_dimension_cut_sample_lhs",
    "vectorize_full_basis_cut_lhs",
]
