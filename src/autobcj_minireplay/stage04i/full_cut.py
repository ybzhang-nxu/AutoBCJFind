"""Content-addressed raw cut equations for full-numerator reconstruction.

This module is a deliberately narrow trust boundary.  A target is the direct
physical-state tree cut supplied either by the T1 Berends--Giele/projector
backend or the independent T2 explicit-tree/physical-basis backend; there is
no subtraction of a recorded numerator sector.  Ansatz code remains outside
this boundary and supplies either an already evaluated row or a list of column
evaluators.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Callable, Iterable, Sequence

from .cuts import partition_by_sizes, state_sum_cut
from .explicit_tree import T2_BACKEND_ID, explicit_state_sum_cut
from .finite_field import FFOps, KinematicsFactory, Vector, solve_cut_loop


T1_BACKEND_ID = "T1"
SUPPORTED_BACKEND_IDS = frozenset((T1_BACKEND_ID, T2_BACKEND_ID))
_HASH_SCHEMA = "autobcj.full-cut.v1"


def _stable_hash(payload: object) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def _vectors(values: Iterable[Sequence[int]]) -> tuple[Vector, ...]:
    return tuple(tuple(int(component) for component in vector) for vector in values)


@dataclass(frozen=True, slots=True)
class FullCutProfile:
    """Finite-field profile understood by the existing cut implementation."""

    prime: int
    dimension: int

    def __post_init__(self) -> None:
        # Delegate the convention checks to the arithmetic implementation.
        FFOps(self.prime, self.dimension)


@dataclass(frozen=True, slots=True)
class FullCutSeeds:
    """Independent seeds for external and on-shell cut kinematics."""

    external: int
    cut: int


def _kinematics_hash(
    *,
    topology: tuple[int, ...],
    profile: FullCutProfile,
    momenta: tuple[Vector, ...],
    polarizations: tuple[Vector, ...],
    blocks: tuple[tuple[int, ...], ...],
    cuts: tuple[Vector, ...],
    references: tuple[Vector, ...],
) -> str:
    return _stable_hash(
        {
            "schema": _HASH_SCHEMA,
            "kind": "kinematics",
            "profile": {
                "prime": profile.prime,
                "dimension": profile.dimension,
            },
            "topology": topology,
            "momenta": momenta,
            "polarizations": polarizations,
            "blocks": blocks,
            "cuts": cuts,
            "references": references,
        }
    )


def hash_full_cut_row(row: Sequence[int], prime: int) -> str:
    """Hash a row after canonical reduction in ``GF(prime)``."""

    canonical_row = tuple(int(value) % prime for value in row)
    return _stable_hash(
        {
            "schema": _HASH_SCHEMA,
            "kind": "row",
            "prime": prime,
            "values": canonical_row,
        }
    )


@dataclass(frozen=True, slots=True)
class FullCutSample:
    """One immutable finite-field cut and its direct raw target."""

    topology: tuple[int, ...]
    profile: FullCutProfile
    seeds: FullCutSeeds
    kinematics_hash: str
    backend_id: str
    target: int
    momenta: tuple[Vector, ...]
    polarizations: tuple[Vector, ...]
    blocks: tuple[tuple[int, ...], ...]
    cuts: tuple[Vector, ...]
    references: tuple[Vector, ...]

    def __post_init__(self) -> None:
        topology = tuple(int(size) for size in self.topology)
        momenta = _vectors(self.momenta)
        polarizations = _vectors(self.polarizations)
        blocks = tuple(tuple(int(label) for label in block) for block in self.blocks)
        cuts = _vectors(self.cuts)
        references = _vectors(self.references)
        object.__setattr__(self, "topology", topology)
        object.__setattr__(self, "momenta", momenta)
        object.__setattr__(self, "polarizations", polarizations)
        object.__setattr__(self, "blocks", blocks)
        object.__setattr__(self, "cuts", cuts)
        object.__setattr__(self, "references", references)

        expected_blocks = partition_by_sizes(len(momenta), topology)
        if len(momenta) != 5:
            raise ValueError("the current raw-cut boundary supports five external legs")
        if blocks != expected_blocks:
            raise ValueError("blocks do not match the rooted topology")
        if len(polarizations) != len(momenta):
            raise ValueError("momentum and polarization counts differ")
        if len(cuts) != len(blocks) or len(references) != len(cuts):
            raise ValueError("cut and projector-reference counts must match the topology")
        if any(len(vector) != self.profile.dimension for vector in (
            momenta + polarizations + cuts + references
        )):
            raise ValueError("kinematic vector dimension does not match the profile")
        if self.backend_id not in SUPPORTED_BACKEND_IDS:
            raise ValueError(f"unsupported raw-target backend: {self.backend_id!r}")
        if not 0 <= self.target < self.profile.prime:
            raise ValueError("target is not canonically reduced in the finite field")

        expected_hash = _kinematics_hash(
            topology=topology,
            profile=self.profile,
            momenta=momenta,
            polarizations=polarizations,
            blocks=blocks,
            cuts=cuts,
            references=references,
        )
        if self.kinematics_hash != expected_hash:
            raise ValueError("kinematics hash does not match the frozen cut data")


@dataclass(frozen=True, slots=True)
class FullCutEquation:
    """An ansatz row paired with a raw target and complete sample lineage."""

    topology: tuple[int, ...]
    profile: FullCutProfile
    seeds: FullCutSeeds
    kinematics_hash: str
    backend_id: str
    row: tuple[int, ...]
    row_hash: str
    target: int

    def __post_init__(self) -> None:
        topology = tuple(int(size) for size in self.topology)
        row = tuple(int(value) % self.profile.prime for value in self.row)
        object.__setattr__(self, "topology", topology)
        object.__setattr__(self, "row", row)
        if sum(topology) != 5 or any(size <= 0 for size in topology):
            raise ValueError("invalid five-point cut topology")
        if self.backend_id not in SUPPORTED_BACKEND_IDS:
            raise ValueError(f"unsupported raw-target backend: {self.backend_id!r}")
        if not row:
            raise ValueError("a full-cut equation row cannot be empty")
        if self.row_hash != hash_full_cut_row(row, self.profile.prime):
            raise ValueError("row hash does not match the canonical equation row")
        if not 0 <= self.target < self.profile.prime:
            raise ValueError("target is not canonically reduced in the finite field")


ColumnEvaluator = Callable[[FullCutSample], int]


def build_full_cut_sample(
    *,
    prime: int,
    dimension: int,
    topology: Sequence[int],
    external_seed: int,
    cut_seed: int,
    backend_id: str = T1_BACKEND_ID,
) -> FullCutSample:
    """Generate frozen cut kinematics and evaluate a raw T1 or T2 target."""

    if backend_id not in SUPPORTED_BACKEND_IDS:
        raise ValueError(f"unsupported raw-target backend: {backend_id!r}")
    profile = FullCutProfile(prime=int(prime), dimension=int(dimension))
    seeds = FullCutSeeds(external=int(external_seed), cut=int(cut_seed))
    rooted_topology = tuple(int(size) for size in topology)
    ops = FFOps(profile.prime, profile.dimension)

    external_factory = KinematicsFactory(ops, seeds.external)
    momenta = external_factory.massless(5)
    polarizations = tuple(
        external_factory.transverse(momentum) for momentum in momenta
    )
    blocks = partition_by_sizes(5, rooted_topology)

    cut_factory = KinematicsFactory(ops, seeds.cut)
    _, cuts = solve_cut_loop(cut_factory, momenta, blocks)
    references = tuple(cut_factory.reference_for(cut) for cut in cuts)

    # This direct call is the trust boundary: no recorded numerator sector is
    # evaluated or subtracted to manufacture the right-hand side.
    if backend_id == T1_BACKEND_ID:
        target = state_sum_cut(
            ops,
            momenta,
            polarizations,
            blocks,
            cuts,
            cut_factory,
            references=references,
        )
    else:
        target = explicit_state_sum_cut(
            ops,
            momenta,
            polarizations,
            blocks,
            cuts,
            references=references,
        )
    kinematics_hash = _kinematics_hash(
        topology=rooted_topology,
        profile=profile,
        momenta=momenta,
        polarizations=polarizations,
        blocks=blocks,
        cuts=cuts,
        references=references,
    )
    return FullCutSample(
        topology=rooted_topology,
        profile=profile,
        seeds=seeds,
        kinematics_hash=kinematics_hash,
        backend_id=backend_id,
        target=target,
        momenta=momenta,
        polarizations=polarizations,
        blocks=blocks,
        cuts=cuts,
        references=references,
    )


def build_full_cut_equation(
    sample: FullCutSample,
    *,
    row: Sequence[int] | None = None,
    column_evaluators: Sequence[ColumnEvaluator] | None = None,
) -> FullCutEquation:
    """Attach an ansatz row without allowing ansatz data into the target path.

    Exactly one row source is required.  Column evaluators receive only the
    frozen sample and are evaluated in the caller-provided order.
    """

    if (row is None) == (column_evaluators is None):
        raise ValueError("provide exactly one of row or column_evaluators")
    if row is None:
        assert column_evaluators is not None
        canonical_row = tuple(
            int(evaluator(sample)) % sample.profile.prime
            for evaluator in column_evaluators
        )
    else:
        canonical_row = tuple(int(value) % sample.profile.prime for value in row)
    return FullCutEquation(
        topology=sample.topology,
        profile=sample.profile,
        seeds=sample.seeds,
        kinematics_hash=sample.kinematics_hash,
        backend_id=sample.backend_id,
        row=canonical_row,
        row_hash=hash_full_cut_row(canonical_row, sample.profile.prime),
        target=sample.target,
    )


__all__ = [
    "ColumnEvaluator",
    "FullCutEquation",
    "FullCutProfile",
    "FullCutSample",
    "FullCutSeeds",
    "T1_BACKEND_ID",
    "T2_BACKEND_ID",
    "SUPPORTED_BACKEND_IDS",
    "build_full_cut_equation",
    "build_full_cut_sample",
    "hash_full_cut_row",
]
