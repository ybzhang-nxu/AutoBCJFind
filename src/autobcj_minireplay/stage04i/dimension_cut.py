"""Raw cut targets with independently controlled kinematic dimensions.

The legacy finite-field cut code carries one ambient dimension in
``FFOps``.  This module supplies the stricter boundary needed by the full
reconstruction:

* external momenta are stored in their four-dimensional subspace;
* external polarizations are generated and stored in ``D_pol_ext``;
* cut momenta and their null references are solved and stored in ``D_loop``;
* tree amplitudes and internal physical-state sums are evaluated in
  ``D_spin`` after checked, explicit zero-padding.

The frozen native kinematics are shared by the independent T1 projector and
T2 explicit-state backends.  No numerator ansatz or recorded coefficient data
crosses this target boundary.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
from typing import Sequence

from .cuts import partition_by_sizes, state_sum_cut
from .dimensions import DimensionProfile, project_embedded_vector
from .explicit_tree import T2_BACKEND_ID, explicit_state_sum_cut
from .finite_field import FFOps, KinematicsFactory, Vector, solve_cut_loop


T1_BACKEND_ID = "T1"
SUPPORTED_BACKEND_IDS = frozenset((T1_BACKEND_ID, T2_BACKEND_ID))
_HASH_SCHEMA = "autobcj.dimension-cut.v1"


def _stable_hash(payload: object) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def _vectors(values: Sequence[Sequence[int]]) -> tuple[Vector, ...]:
    return tuple(tuple(int(component) for component in vector) for vector in values)


def _profile_payload(profile: DimensionProfile) -> dict[str, int]:
    return {
        "D_mom_ext": profile.D_mom_ext,
        "D_pol_ext": profile.D_pol_ext,
        "D_loop": profile.D_loop,
        "D_spin": profile.D_spin,
    }


def hash_dimension_profile(profile: DimensionProfile) -> str:
    """Return a canonical hash of all four independent dimensions."""

    return _stable_hash(
        {
            "schema": _HASH_SCHEMA,
            "kind": "dimension-profile",
            "profile": _profile_payload(profile),
        }
    )


def hash_backend_id(backend_id: str) -> str:
    """Return a domain-separated hash of the raw-target backend identity."""

    if backend_id not in SUPPORTED_BACKEND_IDS:
        raise ValueError(f"unsupported dimension-cut backend: {backend_id!r}")
    return _stable_hash(
        {
            "schema": _HASH_SCHEMA,
            "kind": "backend",
            "backend_id": backend_id,
        }
    )


@dataclass(frozen=True, slots=True)
class DimensionCutSeeds:
    """Independent deterministic seeds for external and cut kinematics."""

    external: int
    cut: int

    def __post_init__(self) -> None:
        if isinstance(self.external, bool) or not isinstance(self.external, int):
            raise TypeError("external seed must be an integer")
        if isinstance(self.cut, bool) or not isinstance(self.cut, int):
            raise TypeError("cut seed must be an integer")

    @property
    def hash(self) -> str:
        return _stable_hash(
            {
                "schema": _HASH_SCHEMA,
                "kind": "seeds",
                "external": self.external,
                "cut": self.cut,
            }
        )


def _kinematics_hash(
    *,
    prime: int,
    D_mom_ext: int,
    D_pol_ext: int,
    D_loop: int,
    topology: tuple[int, ...],
    seeds: DimensionCutSeeds,
    momenta: tuple[Vector, ...],
    polarizations: tuple[Vector, ...],
    blocks: tuple[tuple[int, ...], ...],
    cuts: tuple[Vector, ...],
    references: tuple[Vector, ...],
) -> str:
    # D_spin and backend are intentionally absent: this object is the frozen
    # input shared by all spin samples and both raw-target implementations.
    return _stable_hash(
        {
            "schema": _HASH_SCHEMA,
            "kind": "frozen-kinematics",
            "prime": prime,
            "native_dimensions": {
                "D_mom_ext": D_mom_ext,
                "D_pol_ext": D_pol_ext,
                "D_loop": D_loop,
            },
            "topology": topology,
            "seed_hash": seeds.hash,
            "momenta": momenta,
            "polarizations": polarizations,
            "blocks": blocks,
            "cuts": cuts,
            "references": references,
        }
    )


@dataclass(frozen=True, slots=True)
class FrozenDimensionKinematics:
    """Native-space cut data reusable across ``D_spin`` and backend choices."""

    prime: int
    D_mom_ext: int
    D_pol_ext: int
    D_loop: int
    topology: tuple[int, ...]
    seeds: DimensionCutSeeds
    momenta: tuple[Vector, ...]
    polarizations: tuple[Vector, ...]
    blocks: tuple[tuple[int, ...], ...]
    cuts: tuple[Vector, ...]
    references: tuple[Vector, ...]
    kinematics_hash: str

    def __post_init__(self) -> None:
        # FFOps validates the finite-field and split-signature dimension
        # conventions.  D_mom_ext is independently pinned to four below.
        pol_ops = FFOps(self.prime, self.D_pol_ext)
        loop_ops = FFOps(self.prime, self.D_loop)
        if self.D_mom_ext != 4:
            raise ValueError("external momenta must occupy the four-dimensional subspace")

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

        if len(momenta) != 5 or len(polarizations) != 5:
            raise ValueError("dimension-cut kinematics require five external legs")
        if blocks != partition_by_sizes(5, topology):
            raise ValueError("blocks do not match the rooted topology")
        if len(cuts) != len(blocks) or len(references) != len(cuts):
            raise ValueError("cut and reference counts must match the topology")
        if any(len(vector) != self.D_mom_ext for vector in momenta):
            raise ValueError("external momentum escaped its four-dimensional subspace")
        if any(len(vector) != self.D_pol_ext for vector in polarizations):
            raise ValueError("external polarization dimension mismatch")
        if any(len(vector) != self.D_loop for vector in cuts + references):
            raise ValueError("cut/reference dimension mismatch")

        mom_pol = tuple(
            tuple(momentum) + (0,) * (self.D_pol_ext - self.D_mom_ext)
            for momentum in momenta
        )
        mom_loop = tuple(
            tuple(momentum) + (0,) * (self.D_loop - self.D_mom_ext)
            for momentum in momenta
        )
        if pol_ops.add(*mom_pol) != pol_ops.zero():
            raise ValueError("external momenta do not conserve momentum")
        if any(pol_ops.dot(momentum, momentum) for momentum in mom_pol):
            raise ValueError("an external momentum is not null")
        if any(
            pol_ops.dot(momentum, polarization)
            for momentum, polarization in zip(mom_pol, polarizations)
        ):
            raise ValueError("an external polarization is not transverse")
        if any(loop_ops.dot(cut, cut) for cut in cuts):
            raise ValueError("a cut momentum is not null in D_loop")
        if any(loop_ops.dot(reference, reference) for reference in references):
            raise ValueError("a projector reference is not null in D_loop")
        if any(
            loop_ops.dot(cut, reference) == 0
            for cut, reference in zip(cuts, references)
        ):
            raise ValueError("a projector reference is orthogonal to its cut")
        if loop_ops.add(*mom_loop) != loop_ops.zero():
            raise ValueError("embedded loop-space momenta do not conserve momentum")

        expected_hash = _kinematics_hash(
            prime=self.prime,
            D_mom_ext=self.D_mom_ext,
            D_pol_ext=self.D_pol_ext,
            D_loop=self.D_loop,
            topology=topology,
            seeds=self.seeds,
            momenta=momenta,
            polarizations=polarizations,
            blocks=blocks,
            cuts=cuts,
            references=references,
        )
        if self.kinematics_hash != expected_hash:
            raise ValueError("kinematics hash does not match the frozen native data")

    @property
    def seed_hash(self) -> str:
        return self.seeds.hash


def build_frozen_dimension_kinematics(
    *,
    prime: int,
    profile: DimensionProfile,
    topology: Sequence[int],
    external_seed: int,
    cut_seed: int,
) -> FrozenDimensionKinematics:
    """Generate native-space data once, independently of ``D_spin``."""

    prime = int(prime)
    rooted_topology = tuple(int(size) for size in topology)
    seeds = DimensionCutSeeds(external=int(external_seed), cut=int(cut_seed))

    pol_ops = FFOps(prime, profile.D_pol_ext)
    external_factory = KinematicsFactory(pol_ops, seeds.external)
    momenta_in_pol_space = external_factory.massless(5)
    polarizations = tuple(
        external_factory.transverse(momentum) for momentum in momenta_in_pol_space
    )
    # The checked projection rejects any accidental nonzero evanescent
    # component instead of silently truncating it.
    momenta = tuple(
        project_embedded_vector(momentum, profile.D_mom_ext)
        for momentum in momenta_in_pol_space
    )

    loop_ops = FFOps(prime, profile.D_loop)
    momenta_in_loop_space = tuple(
        profile.embed_momentum_to_loop(momentum) for momentum in momenta
    )
    blocks = partition_by_sizes(5, rooted_topology)
    cut_factory = KinematicsFactory(loop_ops, seeds.cut)
    _, cuts = solve_cut_loop(cut_factory, momenta_in_loop_space, blocks)
    references = tuple(cut_factory.reference_for(cut) for cut in cuts)

    kinematics_hash = _kinematics_hash(
        prime=prime,
        D_mom_ext=profile.D_mom_ext,
        D_pol_ext=profile.D_pol_ext,
        D_loop=profile.D_loop,
        topology=rooted_topology,
        seeds=seeds,
        momenta=tuple(momenta),
        polarizations=tuple(polarizations),
        blocks=blocks,
        cuts=tuple(cuts),
        references=references,
    )
    return FrozenDimensionKinematics(
        prime=prime,
        D_mom_ext=profile.D_mom_ext,
        D_pol_ext=profile.D_pol_ext,
        D_loop=profile.D_loop,
        topology=rooted_topology,
        seeds=seeds,
        momenta=tuple(momenta),
        polarizations=tuple(polarizations),
        blocks=blocks,
        cuts=tuple(cuts),
        references=references,
        kinematics_hash=kinematics_hash,
    )


def _validate_profile_for_kinematics(
    profile: DimensionProfile,
    kinematics: FrozenDimensionKinematics,
) -> None:
    observed = (profile.D_mom_ext, profile.D_pol_ext, profile.D_loop)
    required = (
        kinematics.D_mom_ext,
        kinematics.D_pol_ext,
        kinematics.D_loop,
    )
    if observed != required:
        raise ValueError(
            "profile native dimensions do not match the frozen kinematics: "
            f"observed {observed}, required {required}"
        )


@lru_cache(maxsize=512)
def _evaluate_target_cached(
    kinematics: FrozenDimensionKinematics,
    profile: DimensionProfile,
    backend_id: str,
) -> int:
    _validate_profile_for_kinematics(profile, kinematics)
    if backend_id not in SUPPORTED_BACKEND_IDS:
        raise ValueError(f"unsupported dimension-cut backend: {backend_id!r}")

    spin_ops = FFOps(kinematics.prime, profile.D_spin)
    momenta = tuple(profile.embed_momentum_to_spin(v) for v in kinematics.momenta)
    polarizations = tuple(
        profile.embed_polarization_to_spin(v) for v in kinematics.polarizations
    )
    cuts = tuple(profile.embed_loop_to_spin(v) for v in kinematics.cuts)
    references = tuple(
        profile.embed_loop_to_spin(v) for v in kinematics.references
    )

    # The factory is required by T1's stable API but is not consulted when
    # explicit references are supplied.  Both backends therefore consume the
    # exact same frozen references above.
    if backend_id == T1_BACKEND_ID:
        target = state_sum_cut(
            spin_ops,
            momenta,
            polarizations,
            kinematics.blocks,
            cuts,
            KinematicsFactory(spin_ops, kinematics.seeds.cut),
            references=references,
        )
    else:
        target = explicit_state_sum_cut(
            spin_ops,
            momenta,
            polarizations,
            kinematics.blocks,
            cuts,
            references=references,
        )
    return int(target) % kinematics.prime


def hash_dimension_cut_sample(
    *,
    prime: int,
    topology: tuple[int, ...],
    profile_hash: str,
    seed_hash: str,
    backend_hash: str,
    kinematics_hash: str,
    target: int,
) -> str:
    """Hash the complete lineage and canonical raw target."""

    return _stable_hash(
        {
            "schema": _HASH_SCHEMA,
            "kind": "raw-dimension-cut-sample",
            "prime": prime,
            "topology": topology,
            "profile_hash": profile_hash,
            "seed_hash": seed_hash,
            "backend_hash": backend_hash,
            "kinematics_hash": kinematics_hash,
            "target": int(target) % prime,
        }
    )


@dataclass(frozen=True, slots=True)
class DimensionCutSample:
    """One raw target with complete dimension/backend/kinematics lineage."""

    profile: DimensionProfile
    kinematics: FrozenDimensionKinematics
    backend_id: str
    target: int
    profile_hash: str
    seed_hash: str
    backend_hash: str
    kinematics_hash: str
    sample_hash: str

    def __post_init__(self) -> None:
        _validate_profile_for_kinematics(self.profile, self.kinematics)
        if self.backend_id not in SUPPORTED_BACKEND_IDS:
            raise ValueError(f"unsupported dimension-cut backend: {self.backend_id!r}")
        if not 0 <= self.target < self.kinematics.prime:
            raise ValueError("target is not canonically reduced in the finite field")
        expected_profile_hash = hash_dimension_profile(self.profile)
        expected_seed_hash = self.kinematics.seed_hash
        expected_backend_hash = hash_backend_id(self.backend_id)
        if self.profile_hash != expected_profile_hash:
            raise ValueError("profile hash does not match the dimension profile")
        if self.seed_hash != expected_seed_hash:
            raise ValueError("seed hash does not match the frozen kinematics")
        if self.backend_hash != expected_backend_hash:
            raise ValueError("backend hash does not match the backend identity")
        if self.kinematics_hash != self.kinematics.kinematics_hash:
            raise ValueError("kinematics hash does not match the frozen data")
        expected_sample_hash = hash_dimension_cut_sample(
            prime=self.kinematics.prime,
            topology=self.kinematics.topology,
            profile_hash=self.profile_hash,
            seed_hash=self.seed_hash,
            backend_hash=self.backend_hash,
            kinematics_hash=self.kinematics_hash,
            target=self.target,
        )
        if self.sample_hash != expected_sample_hash:
            raise ValueError("sample hash does not match the raw target lineage")

    def as_metadata(self) -> dict[str, object]:
        """Return JSON-serializable complete lineage metadata."""

        return {
            "schema": _HASH_SCHEMA,
            "prime": self.kinematics.prime,
            "topology": self.kinematics.topology,
            "profile": _profile_payload(self.profile),
            "seeds": {
                "external": self.kinematics.seeds.external,
                "cut": self.kinematics.seeds.cut,
            },
            "backend_id": self.backend_id,
            "target": self.target,
            "profile_hash": self.profile_hash,
            "seed_hash": self.seed_hash,
            "backend_hash": self.backend_hash,
            "kinematics_hash": self.kinematics_hash,
            "sample_hash": self.sample_hash,
        }


def evaluate_dimension_cut(
    kinematics: FrozenDimensionKinematics,
    *,
    profile: DimensionProfile,
    backend_id: str = T1_BACKEND_ID,
) -> DimensionCutSample:
    """Evaluate frozen data in ``D_spin`` with T1 or independent T2."""

    target = _evaluate_target_cached(kinematics, profile, backend_id)
    profile_hash = hash_dimension_profile(profile)
    seed_hash = kinematics.seed_hash
    backend_hash = hash_backend_id(backend_id)
    sample_hash = hash_dimension_cut_sample(
        prime=kinematics.prime,
        topology=kinematics.topology,
        profile_hash=profile_hash,
        seed_hash=seed_hash,
        backend_hash=backend_hash,
        kinematics_hash=kinematics.kinematics_hash,
        target=target,
    )
    return DimensionCutSample(
        profile=profile,
        kinematics=kinematics,
        backend_id=backend_id,
        target=target,
        profile_hash=profile_hash,
        seed_hash=seed_hash,
        backend_hash=backend_hash,
        kinematics_hash=kinematics.kinematics_hash,
        sample_hash=sample_hash,
    )


def build_dimension_cut_sample(
    *,
    prime: int,
    profile: DimensionProfile,
    topology: Sequence[int],
    external_seed: int,
    cut_seed: int,
    backend_id: str = T1_BACKEND_ID,
) -> DimensionCutSample:
    """Build frozen native kinematics and evaluate one raw cut target."""

    kinematics = build_frozen_dimension_kinematics(
        prime=prime,
        profile=profile,
        topology=topology,
        external_seed=external_seed,
        cut_seed=cut_seed,
    )
    return evaluate_dimension_cut(
        kinematics,
        profile=profile,
        backend_id=backend_id,
    )


__all__ = [
    "DimensionCutSample",
    "DimensionCutSeeds",
    "FrozenDimensionKinematics",
    "SUPPORTED_BACKEND_IDS",
    "T1_BACKEND_ID",
    "T2_BACKEND_ID",
    "build_dimension_cut_sample",
    "build_frozen_dimension_kinematics",
    "evaluate_dimension_cut",
    "hash_backend_id",
    "hash_dimension_cut_sample",
    "hash_dimension_profile",
]
